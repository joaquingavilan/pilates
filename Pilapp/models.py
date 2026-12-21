from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.functional import cached_property


class TenantQuerySet(models.QuerySet):
    """Acotado explícito a un negocio. Falla si no recibe un Negocio guardado."""

    def del_negocio(self, negocio):
        if not isinstance(negocio, Negocio) or negocio.pk is None:
            raise TypeError(f"del_negocio() exige un Negocio guardado; recibió {negocio!r}.")
        return self.filter(negocio=negocio)


def heredar_negocio(objeto, update_fields, *campos):
    """El negocio de un registro sale de sus padres (p. ej. la clase sale de su turno).
    Si ya tiene uno distinto al de algún padre, se rechaza: no se mezclan negocios."""
    if update_fields is not None and not set(update_fields) & {'negocio', *campos}:
        return
    for campo in campos:
        padre = getattr(objeto, campo)
        if padre is None:
            continue
        if objeto.negocio_id is None:
            objeto.negocio_id = padre.negocio_id
        elif objeto.negocio_id != padre.negocio_id:
            raise ValidationError(f'{objeto.__class__.__name__}: no se pueden mezclar datos de negocios distintos.')


class HorarioDisponible(models.Model):
    """
    Define los horarios potencialmente disponibles para configurar turnos.

    Usado como plantilla o referencia para la creación de objetos `Turno`.
    No tiene relación directa con clases o alumnos.

    Campos:
        dia (str): Día de la semana (Lunes–Sábado).
        horario (TimeField): Hora de inicio del turno.

    Ejemplo de representación:
        "Martes 19:00"
    """

    DIAS_CHOICES = [
        ('Lunes', 'Lunes'),
        ('Martes', 'Martes'),
        ('Miércoles', 'Miércoles'),
        ('Jueves', 'Jueves'),
        ('Viernes', 'Viernes'),
        ('Sábado', 'Sábado'),
        ('Domingo', 'Domingo'),
    ]

    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    dia = models.CharField(max_length=10, choices=DIAS_CHOICES)
    horario = models.TimeField()

    objects = TenantQuerySet.as_manager()

    def __str__(self):
        return f"{self.dia} {self.horario.strftime('%H:%M')}"


class Persona(models.Model):
    """
    Representa una persona física (alumno, instructor o contacto).

    Campos:
        id_persona (PK)
        nombre, apellido
        telefono: identificador principal de contacto.
        ruc: número de contribuyente (puede actualizarse luego).
        observaciones: notas generales (comentarios administrativos).

    Relaciona con:
        - Alumno
        - Instructor
        - Pago (indirectamente vía facturación)
    """    
    id_persona = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    telefono = models.CharField(max_length=20, blank=True, null=True)
    ruc = models.CharField(max_length=20, blank=True, null=True)
    razon_social = models.CharField(max_length=150, blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)

    objects = TenantQuerySet.as_manager()

    def __str__(self):
        return f"{self.nombre} {self.apellido}"

class Alumno(models.Model):
    """
    Representa un alumno inscrito en el estudio.

    Campos:
        id_alumno (PK)
        id_persona (FK Persona)
        canal_captacion: medio de llegada (ej. Instagram, referido, etc.)
        ultima_clase: última asistencia registrada.
        estado:
            - 'ocasional': asiste por clase suelta.
            - 'regular': posee paquete activo.
            - 'inactivo': sin actividad reciente.

    Relaciones:
        - AlumnoPaquete (paquetes activos o vencidos)
        - AlumnoClase / AlumnoClaseOcasional (historial de clases)
    """
    id_alumno = models.AutoField(primary_key=True)
    id_persona = models.ForeignKey(Persona, on_delete=models.CASCADE)
    canal_captacion = models.CharField(max_length=100, blank=True, null=True)
    ultima_clase = models.DateField(blank=True, null=True)
    estado = models.CharField(max_length=50, choices=[
        ('ocasional', 'Ocasional'),  # Attends without package
        ('regular', 'Regular'),       # Has an active package
        ('inactivo', 'Inactivo')      # No active packages
    ], default='ocasional')
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_persona')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Alumno: {self.id_persona}"


class RelacionAlumno(models.Model):
    """
    Representa un vínculo simétrico entre dos alumnos del sistema.

    Aplica tanto para alumnos regulares como ocasionales, e incluso
    inactivos, ya que la relación puede seguir siendo útil a nivel
    histórico y administrativo.

    Ejemplos:
        - familiares
        - amigos
        - pareja

    El orden del par se normaliza automáticamente para evitar
    duplicados invertidos.
    """

    TIPOS_RELACION = [
        ('familiares', 'Familiares'),
        ('amigos', 'Amigos'),
        ('pareja', 'Pareja'),
        ('otro', 'Otro'),
    ]

    id_relacion_alumno = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()
    id_alumno_1 = models.ForeignKey(
        Alumno,
        on_delete=models.CASCADE,
        related_name='relaciones_como_alumno_1'
    )
    id_alumno_2 = models.ForeignKey(
        Alumno,
        on_delete=models.CASCADE,
        related_name='relaciones_como_alumno_2'
    )
    tipo_relacion = models.CharField(max_length=20, choices=TIPOS_RELACION)
    observaciones = models.TextField(blank=True, null=True)
    activa = models.BooleanField(default=True)
    fecha_alta = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=~models.Q(id_alumno_1=models.F('id_alumno_2')),
                name='evitar_autorelacion_alumno'
            ),
            models.UniqueConstraint(
                fields=['id_alumno_1', 'id_alumno_2'],
                name='unique_par_alumnos'
            )
        ]

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_alumno_1', 'id_alumno_2')
        if self.id_alumno_1_id and self.id_alumno_2_id:
            if self.id_alumno_1_id > self.id_alumno_2_id:
                self.id_alumno_1, self.id_alumno_2 = self.id_alumno_2, self.id_alumno_1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.id_alumno_1} - {self.id_alumno_2} ({self.tipo_relacion})"



class Instructor(models.Model):
    """
    Representa un instructor del estudio, asociado a una persona.

    Campos:
        id_instructor (PK)
        id_persona (FK Persona)
    """
    id_instructor = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    id_persona = models.ForeignKey(Persona, on_delete=models.CASCADE)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_persona')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Instructor: {self.id_persona}"

class Turno(models.Model):
    """
    Define un turno recurrente semanal (día + hora), base para generar clases.

    Campos:
        id_turno (PK)
        horario (TimeField)
        dia (CharField): Lunes–Sábado.

    Propiedades:
        - lugares_ocupados: cantidad de alumnos asignados vía AlumnoPaqueteTurno.
        - estado: "Libre" (<4 lugares) o "Ocupado" (>=4).

    Ejemplo:
        Lunes 19:00 → usado semanalmente para crear clases concretas (Clase).
    """
    DIAS_CHOICES = [
        ('Lunes', 'Lunes'),
        ('Martes', 'Martes'),
        ('Miércoles', 'Miércoles'),
        ('Jueves', 'Jueves'),
        ('Viernes', 'Viernes'),
        ('Sábado', 'Sábado'),
        ('Domingo', 'Domingo'),
    ]

    id_turno = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    horario = models.TimeField()
    dia = models.CharField(max_length=10, choices=DIAS_CHOICES)
    # Nombre de una Disciplina del negocio (de ahí sale el cupo).
    disciplina = models.CharField(max_length=50)

    objects = TenantQuerySet.as_manager()

    def __str__(self):
        return f"{self.dia} - {self.horario.strftime('%H:%M')}"

    @property
    def lugares_ocupados(self):
        return AlumnoPaqueteTurno.objects.del_negocio(self.negocio).filter(
        id_turno_id=self.id_turno,
        id_alumno_paquete__estado='activo'
    ).count()

    # En models.py -> class Turno

    def obtener_inscripciones_activas(self):
        """
        Retorna solo los objetos AlumnoPaqueteTurno cuyos paquetes 
        están activos, evitando duplicados de alumnos que renovaron.
        """
        return self.alumnopaqueteturno_set.filter(
            id_alumno_paquete__estado='activo'
        ).select_related('id_alumno_paquete__id_alumno__id_persona')

    @cached_property
    def cupo(self):
        """Cupo de la disciplina del turno en su negocio. Sin disciplina configurada: 0 (no se reserva)."""
        cupo = Disciplina.objects.filter(negocio_id=self.negocio_id, nombre=self.disciplina).values_list('cupo', flat=True).first()
        return cupo or 0

    @property
    def estado(self):
        return 'Ocupado' if self.lugares_ocupados >= self.cupo else 'Libre'



class Clase(models.Model):
    """
    Instancia concreta de un turno en una fecha determinada.

    Campos:
        id_clase (PK)
        id_instructor (FK Instructor)
        id_turno (FK Turno)
        fecha (DateField)

    Propiedades:
        - total_inscriptos: suma de alumnos regulares y ocasionales asignados.

    Ejemplo:
        Turno: "Martes 19:00" → Clase: "Martes 2025-11-11 19:00"
    """
    id_clase = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    id_instructor = models.ForeignKey(Instructor, on_delete=models.CASCADE)
    id_turno = models.ForeignKey(Turno, on_delete=models.CASCADE)
    fecha = models.DateField()
    
    # Campo de la base de datos
    total_inscriptos = models.IntegerField(default=0)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_turno', 'id_instructor')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Clase {self.id_clase} - {self.fecha}"

    @property
    def cupo(self):
        return self.id_turno.cupo

    # Renombramos la propiedad para evitar el conflicto
    @property
    def obtener_total_inscriptos(self):
        from .models import AlumnoClase, AlumnoClaseOcasional
        cantidad_regulares = AlumnoClase.objects.filter(
            id_clase_id=self.id_clase
        ).exclude(estado__in={"canceló", "reprogramó", "feriado"}).count()
        cantidad_ocasionales = AlumnoClaseOcasional.objects.filter(
            id_clase_id=self.id_clase
        ).exclude(estado="canceló").count()
        return cantidad_regulares + cantidad_ocasionales


class Paquete(models.Model):
    """
    Define un tipo de paquete de clases (por ejemplo, 4, 8 o 12 clases).

    Campos:
        id_paquete (PK)
        cantidad_clases (int)
        costo (decimal)
    """
    id_paquete = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    cantidad_clases = models.IntegerField()
    costo = models.DecimalField(max_digits=10, decimal_places=2)

    objects = TenantQuerySet.as_manager()

    def __str__(self):
        return f"Paquete {self.id_paquete} - {self.cantidad_clases} clases"

class AlumnoPaquete(models.Model):
    """
    Relaciona a un alumno con un paquete adquirido.

    Campos:
        id_alumno_paquete (PK)
        id_alumno (FK Alumno)
        id_paquete (FK Paquete)
        estado: 'activo' o 'expirado'
        estado_pago: 'pendiente', 'pagado', 'parcial'
        fecha_inicio: inicio del ciclo de clases

    Relaciona con:
        - AlumnoPaqueteTurno (turnos asignados)
        - AlumnoClase (clases generadas)
        - PagoAlumno (pagos asociados)
    """
    id_alumno_paquete = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_alumno', 'id_paquete')
        super().save(*args, **kwargs)

    id_alumno = models.ForeignKey(Alumno, on_delete=models.CASCADE)
    id_paquete = models.ForeignKey(Paquete, on_delete=models.CASCADE)
    estado = models.CharField(max_length=50, choices=[("activo", "Activo"), ("expirado", "Expirado")])
    estado_pago = models.CharField(max_length=50, choices=[
        ("pendiente", "Pendiente"),
        ("pagado", "Pagado"),
        ("parcial", "Pago Parcial")
    ], default="pendiente")
    clases_usadas = models.IntegerField(default=0)
    fecha_inicio = models.DateField(null=True)

    # Dentro de class AlumnoPaquete(models.Model):

    def expirar_y_liberar(self):
        """
        Cambia el estado a expirado y elimina los turnos asociados 
        para liberar cupos en el gimnasio inmediatamente.
        """
        with transaction.atomic():
            self.alumnopaqueteturno_set.all().delete()
            
            self.alumnoclase_set.filter(
                id_clase__fecha__gte=timezone.now().date(),
                estado='pendiente'
            ).delete()
            
            self.estado = "expirado"
            self.save()
    def __str__(self):
        return f"AlumnoPaquete {self.id_alumno_paquete}"

# models.py
class AlumnoPaqueteTurno(models.Model):
    """
    Relaciona un paquete con los turnos seleccionados por el alumno.

    Campos:
        id_alumno_paquete_turno (PK)
        id_alumno_paquete (FK)
        id_turno (FK)
    """
    id_alumno_paquete_turno = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_alumno_paquete', 'id_turno')
        super().save(*args, **kwargs)

    id_alumno_paquete = models.ForeignKey(AlumnoPaquete, on_delete=models.CASCADE)
    id_turno = models.ForeignKey(Turno, on_delete=models.CASCADE)

    def __str__(self):
        return f"AlumnoPaqueteTurno {self.id_alumno_paquete_turno}"

class AlumnoClase(models.Model):
    """
    Registra la participación de un alumno regular en una clase.

    Campos:
        id_alumno_clase (PK)
        id_alumno_paquete (FK)
        id_clase (FK)
        estado:
            'asistió', 'faltó', 'canceló', 'recuperó', 'reprogramó', 'pendiente'

    Representa el detalle de asistencia dentro de un paquete.
    """
    id_alumno_clase = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    id_alumno_paquete = models.ForeignKey(AlumnoPaquete, on_delete=models.CASCADE)
    id_clase = models.ForeignKey(Clase, on_delete=models.CASCADE)
    estado = models.CharField(max_length=50, choices=[("asistió", "Asistió"), ("faltó", "Faltó"), ("canceló", "Canceló"), ("recuperó", "Recuperó"), ("reprogramó","Reprogramó"), ("pendiente", "Pendiente"), ("feriado", "Feriado")])

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_clase', 'id_alumno_paquete')
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"AlumnoClase {self.id_alumno_clase}"


class AlumnoClaseOcasional(models.Model):
    """
    Registra la participación de un alumno ocasional en una clase puntual.

    Campos:
        id_alumno_clase_ocasional (PK)
        id_alumno (FK)
        id_clase (FK)
        estado: 'reservado', 'asistió', 'faltó', 'canceló'

    Restricciones:
        unique_together = ('id_alumno', 'id_clase')
        → Un alumno ocasional no puede anotarse dos veces a la misma clase.
    """
    id_alumno_clase_ocasional = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    id_alumno = models.ForeignKey(Alumno, on_delete=models.CASCADE)
    id_clase = models.ForeignKey(Clase, on_delete=models.CASCADE)
    estado = models.CharField(max_length=50, choices=[
        ('reservado', 'Reservado'),
        ('asistió', 'Asistió'), 
        ('faltó', 'Faltó'),
        ('canceló', 'Canceló')
    ])
    
    class Meta:
        unique_together = ('id_alumno', 'id_clase')  # <-- agrega esto

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_clase', 'id_alumno')
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Clase Ocasional: {self.id_alumno} - {self.id_clase}"

class Pago(models.Model):
    """
    Representa un pago realizado (por alumno o instructor).

    Campos:
        id_pago (PK)
        fecha, monto, nro_pago
        estado: 'pendiente', 'pagado', 'rechazado', 'parcial'
        metodo_pago: 'efectivo', 'tarjeta', 'transferencia'
        comprobante (str): identificador opcional.
        id_factura (FK FacturaPago, nullable)

    Es la entidad raíz de todos los movimientos económicos.
    """
    id_pago = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    fecha = models.DateField()
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    nro_pago = models.CharField(max_length=50)
    estado = models.CharField(max_length=50, choices=[
        ("pendiente", "Pendiente"),
        ("pagado", "Pagado"),
        ("rechazado", "Rechazado"),
        ("parcial", "Pago Parcial")
    ])
    id_factura = models.ForeignKey("FacturaPago", on_delete=models.SET_NULL, blank=True, null=True)
    metodo_pago = models.CharField(max_length=50, choices=[("efectivo", "Efectivo"), ("tarjeta", "Tarjeta"), ("transferencia", "Transferencia")])
    comprobante = models.CharField(max_length=100, blank=True, null=True)

    def __str__(self):
        return f"Pago {self.id_pago}"

class PagoAlumno(models.Model):
    """
    Relaciona un pago con el paquete de un alumno.

    Campos:
        id_pago_alumno (PK)
        id_pago (FK Pago)
        id_alumno (FK Alumno)
        id_alumno_paquete (FK) (Opcional, si es saldo a favor)
        observaciones (texto opcional)
    """
    id_pago_alumno = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_pago', 'id_alumno', 'id_alumno_paquete')
        super().save(*args, **kwargs)

    id_pago = models.ForeignKey(Pago, on_delete=models.CASCADE)
    id_alumno = models.ForeignKey(Alumno, on_delete=models.SET_NULL, null=True, blank=True)
    id_alumno_paquete = models.ForeignKey(AlumnoPaquete, on_delete=models.SET_NULL, null=True, blank=True)
    nombre_alumno = models.CharField(max_length=200, blank=True, null=True, help_text="Nombre del alumno para constancia histórica si se elimina")
    ruc = models.CharField(max_length=50, blank=True, null=True)
    razon_social = models.CharField(max_length=255, blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"PagoAlumno {self.id_pago_alumno}"

class PagoInstructor(models.Model):
    """
    Relaciona un pago con un instructor (por honorarios u otros conceptos).

    Campos:
        id_pago_instructor (PK)
        id_pago (FK Pago)
        id_instructor (FK Instructor)
    """
    id_pago_instructor = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_pago', 'id_instructor')
        super().save(*args, **kwargs)

    id_pago = models.ForeignKey(Pago, on_delete=models.CASCADE)
    id_instructor = models.ForeignKey(Instructor, on_delete=models.CASCADE)

    def __str__(self):
        return f"PagoInstructor {self.id_pago_instructor}"

class FacturaPago(models.Model):
    """
    Representa la factura asociada a un pago emitido.

    Campos:
        id_factura (PK)
        id_pago (FK Pago)
        fecha (DateField)
        identificador (número interno o UUID)
        razon_social, ruc

    Usada para control fiscal y registro contable.
    """
    id_factura = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'id_pago')
        super().save(*args, **kwargs)

    id_pago = models.ForeignKey(Pago, on_delete=models.CASCADE)
    fecha = models.DateField()
    identificador = models.CharField(max_length=100)
    razon_social = models.CharField(max_length=255)
    ruc = models.CharField(max_length=50)

    def __str__(self):
        return f"Factura {self.id_factura}"

class Conversacion(models.Model):
    """
    Mantiene el estado de una conversación interactiva con un usuario (WhatsApp o web).

    Campos:
        estado (str): flujo actual (ej. 'MenuPrincipal', 'RegistroAlumno', etc.)
        paso (int): número de paso dentro del flujo.
        datos (JSONField): información recolectada (nombre, turno, paquete...).

    Usado por el motor conversacional o agentes MCP.
    """
    estado = models.CharField(max_length=50, default="MenuPrincipal")  # Estado actual del flujo
    paso = models.IntegerField(default=0)  # Paso en el proceso de registro
    datos = models.JSONField(default=dict)  # Datos recolectados

    def __str__(self):
        return f"Conversación {self.estado} - Paso {self.paso}"

class ClienteProspecto(models.Model):
    """
    Representa un cliente potencial antes de registrarse como alumno.

    Campos:
        id_prospecto (PK)
        telefono (str)
        nombre, apellido (opcionales)
        fecha_contacto (auto_now_add)
        canal_captacion: medio de llegada (ej. Instagram, recomendado, etc.)
        estado: 'interesado', 'contactado', 'no_interesado'
        notas: comentarios del equipo.

    Flujo:
        Prospecto → Alumno ocasional → Alumno regular
    """
    id_prospecto = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    telefono = models.CharField(max_length=20)
    nombre = models.CharField(max_length=100, blank=True, null=True)
    apellido = models.CharField(max_length=100, blank=True, null=True)
    fecha_contacto = models.DateField(auto_now_add=True)
    canal_captacion = models.CharField(max_length=100, blank=True, null=True)
    estado = models.CharField(max_length=50, choices=[
        ('interesado', 'Interesado'),
        ('contactado', 'Contactado'),
        ('no_interesado', 'No Interesado')
    ])
    notas = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Prospecto: {self.telefono}"

from django.db import transaction
from django.utils import timezone
from .models import AlumnoPaquete, Pago, PagoAlumno, AlumnoPaqueteTurno

class RenovadorPaqueteService:
    def __init__(self, alumno_obj, paquete_base_obj, monto_pago, metodo_pago, fecha_inicio=None, observaciones_pago=""):
        self.alumno = alumno_obj
        self.paquete_base = paquete_base_obj
        self.monto = monto_pago
        self.metodo = metodo_pago
        self.fecha_inicio = fecha_inicio or timezone.now().date()
        self.observaciones_pago = observaciones_pago

    def ejecutar(self):
        with transaction.atomic():
            # 1. CAPTURAR TURNOS ACTUALES (Sin borrar nada todavía)
            paquetes_activos = AlumnoPaquete.objects.del_negocio(self.alumno.negocio).filter(
                id_alumno=self.alumno, 
                estado="activo"
            )

            turnos_a_mantener = []
            for p_viejo in paquetes_activos:
                # Extraemos los IDs de los turnos antes de tocar la base de datos
                ids = list(p_viejo.alumnopaqueteturno_set.values_list('id_turno_id', flat=True))
                turnos_a_mantener.extend(ids)

            # 2. CREAR EL NUEVO PAQUETE (Nace como pendiente)
            nuevo_paquete = AlumnoPaquete.objects.del_negocio(self.alumno.negocio).create(
                id_alumno=self.alumno,
                id_paquete=self.paquete_base,
                estado="activo",
                estado_pago="pendiente",
                fecha_inicio=self.fecha_inicio
            )

            # 3. TRASPASO DE TURNOS AL NUEVO PAQUETE
            # Si el script falla aquí, los turnos del paquete viejo siguen existiendo
            for t_id in set(turnos_a_mantener):
                AlumnoPaqueteTurno.objects.del_negocio(self.alumno.negocio).create(
                    id_alumno_paquete=nuevo_paquete,
                    id_turno_id=t_id
                )

            # 4. AHORA SÍ, LIMPIAR Y EXPIRAR LOS PAQUETES VIEJOS
            # Hacemos esto al final para que sea lo último en confirmarse
            for p_viejo in paquetes_activos:
                p_viejo.expirar_y_liberar()

            # 5. REGISTRAR EL PAGO Y VINCULAR
            nuevo_pago = Pago.objects.del_negocio(self.alumno.negocio).create(
                negocio=self.alumno.negocio,
                fecha=timezone.now().date(),
                monto=self.monto,
                metodo_pago=self.metodo,
                estado="pagado",
                nro_pago=f"REN-{nuevo_paquete.id_alumno_paquete}"
            )

            PagoAlumno.objects.del_negocio(self.alumno.negocio).create(
                id_pago=nuevo_pago,
                id_alumno_paquete=nuevo_paquete,
                observaciones=self.observaciones_pago or "Renovación procesada con éxito y traspaso de turnos"
            )

            # 6. FINALIZAR: Marcamos como pagado el nuevo paquete
            nuevo_paquete.estado_pago = "pagado"
            nuevo_paquete.save()

            # --- NUEVO PASO 7: GENERAR INSCRIPCIONES A CLASES ---
            # Esto es lo que activa el contador 4/4 en la web
            from .models import Clase, AlumnoClase
            
            # Buscamos clases desde la fecha de inicio en adelante que coincidan con los turnos del paquete
            clases_futuras = Clase.objects.del_negocio(self.alumno.negocio).filter(
                id_turno_id__in=turnos_a_mantener,
                fecha__gte=self.fecha_inicio
            ).order_by('fecha')[:self.paquete_base.cantidad_clases]

            for clase in clases_futuras:
                AlumnoClase.objects.del_negocio(self.alumno.negocio).get_or_create(
                    id_alumno_paquete=nuevo_paquete,
                    id_clase=clase,
                    defaults={'estado': 'pendiente'} # O 'confirmado' según prefieras
                )
                
                # Opcional: Forzar el refresco del contador denso de la clase
                clase.save() 

            return nuevo_paquete

class Feriado(models.Model):
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    fecha = models.DateField()
    descripcion = models.CharField(max_length=200, blank=True, null=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['negocio', 'fecha'], name='feriado_unico_por_negocio')]

    def __str__(self):
        return f"{self.fecha} - {self.descripcion}"

class ReemplazoDia(models.Model):
    """
    Fechas en las que está habilitado el acceso para la profesora reemplazante.
    """
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)
    fecha = models.DateField(verbose_name="Fecha habilitada")

    objects = TenantQuerySet.as_manager()
    
    def __str__(self):
        return f"Reemplazo habilitado: {self.fecha.strftime('%d/%m/%Y')}"
    
    class Meta:
        verbose_name = "Día de Reemplazo"
        verbose_name_plural = "Días de Reemplazo"
        constraints = [models.UniqueConstraint(fields=['negocio', 'fecha'], name='reemplazo_unico_por_negocio')]

from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver

@receiver([post_save, post_delete], sender=AlumnoClase)
def update_clase_total_regulares(sender, instance, **kwargs):
    if instance.id_clase_id:
        clase = Clase.objects.get(pk=instance.id_clase_id)
        clase.total_inscriptos = clase.obtener_total_inscriptos
        clase.save(update_fields=['total_inscriptos'])

@receiver([post_save, post_delete], sender=AlumnoClaseOcasional)
def update_clase_total_ocasionales(sender, instance, **kwargs):
    if instance.id_clase_id:
        clase = Clase.objects.get(pk=instance.id_clase_id)
        clase.total_inscriptos = clase.obtener_total_inscriptos
        clase.save(update_fields=['total_inscriptos'])

class ExAlumno(models.Model):
    """
    Guarda el historial de un alumno que fue eliminado del sistema.
    """
    id_ex_alumno = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    telefono = models.CharField(max_length=50, blank=True, null=True)
    horarios = models.TextField(blank=True, null=True, help_text="Turnos que tenía asignados")
    fecha_baja = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nombre} {self.apellido}"


class HonorarioInstructor(models.Model):
    """
    Registra el pago u honorario de una instructora por turno/día.
    """
    TURNO_CHOICES = [
        ('Mañana', 'Mañana'),
        ('Tarde', 'Tarde'),
        ('Otro', 'Otro')
    ]
    
    id_honorario = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    nombre_profesora = models.CharField(max_length=100, default="Instructora General")
    fecha = models.DateField()
    turno = models.CharField(max_length=10, choices=TURNO_CHOICES)
    cantidad_clases = models.IntegerField(default=1)
    monto_total = models.DecimalField(max_digits=10, decimal_places=0, default=0)
    observacion = models.CharField(max_length=255, blank=True, null=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nombre_profesora} - {self.fecha} ({self.turno}) - {self.monto_total}"


class Producto(models.Model):
    """
    Representa un producto para la venta o inventario en el estudio (medias, mats, toallas, etc.).
    """
    id_producto = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True, null=True)
    precio_venta = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    stock_actual = models.IntegerField(default=0)
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nombre} (Stock: {self.stock_actual})"


class MovimientoProducto(models.Model):
    """
    Registra entradas (compras de stock) y salidas (ventas) de productos.
    """
    TIPO_CHOICES = [
        ('entrada', 'Entrada / Reposición de Stock'),
        ('venta', 'Venta / Salida'),
    ]
    METODO_PAGO_CHOICES = [
        ('efectivo', 'Efectivo'),
        ('transferencia', 'Transferencia'),
        ('tarjeta', 'Tarjeta'),
        ('otro', 'Otro'),
    ]

    id_movimiento = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    def save(self, *args, **kwargs):
        heredar_negocio(self, kwargs.get('update_fields'), 'producto', 'id_alumno')
        super().save(*args, **kwargs)

    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='movimientos')
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES)
    cantidad = models.IntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    monto_total = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    metodo_pago = models.CharField(max_length=50, choices=METODO_PAGO_CHOICES, blank=True, null=True, default='efectivo')
    id_alumno = models.ForeignKey('Alumno', on_delete=models.SET_NULL, blank=True, null=True)
    cliente_nombre = models.CharField(max_length=150, blank=True, null=True)
    fecha = models.DateField(default=timezone.now)
    observaciones = models.TextField(blank=True, null=True)
    creado_el = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.tipo.upper()}: {self.cantidad}x {self.producto.nombre} - Gs. {self.monto_total}"


class Gasto(models.Model):
    """
    Registra los gastos y egresos del estudio (servicios, mantenimientos, insumos, etc.).
    """
    CATEGORIA_CHOICES = [
        ('servicios', 'Servicios Básicos (Luz, Agua, Internet)'),
        ('mantenimiento', 'Mantenimiento y Reparaciones (Aires, Pintura, Camas)'),
        ('insumos', 'Insumos y Limpieza'),
        ('compra_stock', 'Compra de Mercadería / Stock'),
        ('alquiler', 'Alquiler y Expensas'),
        ('honorarios_extra', 'Honorarios / Mano de Obra'),
        ('otros', 'Otros Gastos'),
    ]
    METODO_PAGO_CHOICES = [
        ('efectivo', 'Efectivo'),
        ('transferencia', 'Transferencia'),
        ('tarjeta', 'Tarjeta'),
        ('debito_automatico', 'Débito Automático'),
        ('otro', 'Otro'),
    ]

    id_gasto = models.AutoField(primary_key=True)
    negocio = models.ForeignKey('Negocio', on_delete=models.PROTECT)

    objects = TenantQuerySet.as_manager()

    fecha = models.DateField(default=timezone.now)
    categoria = models.CharField(max_length=50, choices=CATEGORIA_CHOICES, default='servicios')
    descripcion = models.CharField(max_length=255)
    monto = models.DecimalField(max_digits=12, decimal_places=0)
    metodo_pago = models.CharField(max_length=50, choices=METODO_PAGO_CHOICES, default='transferencia')
    nro_comprobante = models.CharField(max_length=100, blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    creado_el = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_categoria_display()} - Gs. {self.monto} ({self.fecha})"


# --- Multiempresa (A2) --------------------------------------------------------
# Mismo diseño que los restaurantes de INNIA Kitchen: el negocio (la empresa
# cliente) y la membresía que autoriza a un usuario a operarlo. Los modelos de
# arriba todavía no apuntan a Negocio: cada módulo (A3 a A5) agrega su campo.

class Negocio(models.Model):
    nombre = models.CharField('nombre comercial', max_length=150)
    slug = models.SlugField('identificador', max_length=50, unique=True)
    activo = models.BooleanField('activo', default=True, help_text='Desactivar corta el acceso al panel de este negocio.')
    whatsapp_numero = models.CharField('número de WhatsApp', max_length=20, blank=True)
    direccion = models.CharField('dirección', max_length=255, blank=True)
    google_maps_url = models.URLField('link de Google Maps', blank=True)
    mensaje_ubicacion = models.TextField('mensaje de ubicación', blank=True, help_text='Lo que responde el bot cuando preguntan dónde queda.')
    dias_atencion = models.CharField(
        'días con clases', max_length=20, blank=True,
        help_text='Números de día separados por coma: 0=lunes … 6=domingo.',
    )
    creado_en = models.DateTimeField('alta', auto_now_add=True)

    class Meta:
        verbose_name = 'negocio'
        verbose_name_plural = 'negocios'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    @property
    def dias_con_clases(self):
        """Índices de día de la semana (0=lunes) en los que se generan clases."""
        return sorted({int(d) for d in self.dias_atencion.split(',') if d.strip().isdigit() and int(d) <= 6})

    def _verificar_interruptor(self):
        """Mientras MULTIEMPRESA_HABILITADO esté apagado solo puede existir un negocio."""
        if self._state.adding and not settings.MULTIEMPRESA_HABILITADO and Negocio.objects.exists():
            raise ValidationError(
                'Todavía no se puede crear un segundo negocio: el modo multiempresa está deshabilitado.',
                code='multiempresa_deshabilitado',
            )

    def clean(self):
        super().clean()
        self._verificar_interruptor()

    def save(self, *args, **kwargs):
        self._verificar_interruptor()
        super().save(*args, **kwargs)


class MembresiaNegocio(models.Model):
    """Autoriza a un usuario a operar un negocio."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='membresias')
    negocio = models.ForeignKey(Negocio, on_delete=models.PROTECT, related_name='membresias')
    activa = models.BooleanField('activa', default=True)
    es_administrador = models.BooleanField('administrador del negocio', default=False)
    creado_en = models.DateTimeField('alta', auto_now_add=True)

    class Meta:
        verbose_name = 'membresía'
        verbose_name_plural = 'membresías'
        ordering = ['negocio__nombre', 'usuario__username']
        constraints = [models.UniqueConstraint(fields=['usuario', 'negocio'], name='membresia_negocio_unica')]

    def __str__(self):
        return f'{self.usuario} → {self.negocio}'


class CredencialAcceso(models.Model):
    """Acceso sin usuario y contraseña, siempre atado a un negocio: la API del bot
    o del CRM (`Authorization: Bearer <token>`) y los links de profesoras.

    Solo se guarda el hash del token: se emite con `manage.py crear_credencial`, se
    muestra una vez y no se puede recuperar. Revocar = desmarcar "activa".
    """

    API = "api"
    PROFES = "profes"
    REEMPLAZO = "reemplazo"
    TIPOS = [(API, "API del bot / CRM"), (PROFES, "Link de profesoras"), (REEMPLAZO, "Link de reemplazo")]

    negocio = models.ForeignKey(Negocio, on_delete=models.PROTECT, related_name="credenciales")
    nombre = models.CharField(max_length=100, help_text='Para identificarla, p. ej. "CRM INNIA - producción".')
    tipo = models.CharField(max_length=20, choices=TIPOS)
    token_hash = models.CharField("hash del token", max_length=64, unique=True, editable=False)
    prefijo = models.CharField(max_length=12, editable=False, help_text="Primeros caracteres del token, solo para reconocerlo.")
    activa = models.BooleanField(default=True)
    creado_en = models.DateTimeField("creada el", auto_now_add=True)
    ultimo_uso_en = models.DateTimeField("último uso", null=True, blank=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        verbose_name = "credencial de acceso"
        verbose_name_plural = "credenciales de acceso"
        ordering = ["negocio", "tipo", "-creado_en"]

    def __str__(self):
        return f"{self.nombre} ({self.get_tipo_display()}, {self.prefijo}…)"

    @staticmethod
    def hash_de(token):
        import hashlib

        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def emitir(cls, negocio, tipo, nombre):
        """Crea la credencial y devuelve (credencial, token). El token no se guarda."""
        import secrets

        token = secrets.token_urlsafe(32)
        credencial = cls.objects.create(
            negocio=negocio, tipo=tipo, nombre=nombre, token_hash=cls.hash_de(token), prefijo=token[:8]
        )
        return credencial, token

    @classmethod
    def autenticar(cls, token, tipos):
        """La credencial activa, de un negocio activo, cuyo token es este; si no, None."""
        if not token:
            return None
        credencial = (
            cls.objects.filter(token_hash=cls.hash_de(token), tipo__in=tipos, activa=True, negocio__activo=True)
            .select_related("negocio")
            .first()
        )
        if credencial is not None:
            from django.utils import timezone as tz

            cls.objects.filter(pk=credencial.pk).update(ultimo_uso_en=tz.now())
        return credencial


class SolicitudIdempotente(models.Model):
    """Resultado de un alta hecha por /api/v1/ (alumno, reserva, reprogramación,
    renovación), por negocio y clave de idempotencia. Se graba en la MISMA
    transacción que el alta: si el alta falla, no queda. Un reintento con la misma
    clave y el mismo cuerpo recibe esta respuesta sin ejecutar nada de nuevo.
    """

    negocio = models.ForeignKey(Negocio, on_delete=models.CASCADE, related_name="solicitudes_idempotentes")
    clave = models.CharField("clave de idempotencia", max_length=200)
    cuerpo_hash = models.CharField("hash del cuerpo", max_length=64)
    respuesta_json = models.JSONField("respuesta", default=dict, blank=True)
    estado_http = models.PositiveSmallIntegerField("estado HTTP", default=200)
    automatica = models.BooleanField(
        "clave automática", default=False,
        help_text="El CRM no envió Idempotency-Key: la clave sale del contenido y solo vale unos minutos.",
    )
    creado_en = models.DateTimeField("creada el", auto_now_add=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        verbose_name = "solicitud idempotente"
        verbose_name_plural = "solicitudes idempotentes"
        constraints = [models.UniqueConstraint(fields=["negocio", "clave"], name="idempotencia_unica_por_negocio")]

    def __str__(self):
        return f"{self.negocio} · {self.clave}"


class Disciplina(models.Model):
    """Tipo de clase o servicio de un negocio (p. ej. Reformer, MAT), con su cupo por clase."""

    negocio = models.ForeignKey(Negocio, on_delete=models.PROTECT, related_name='disciplinas')
    nombre = models.CharField('nombre', max_length=50)
    cupo = models.PositiveSmallIntegerField('cupo por clase')
    orden = models.PositiveSmallIntegerField('orden', default=0)

    objects = TenantQuerySet.as_manager()

    class Meta:
        verbose_name = 'disciplina'
        verbose_name_plural = 'disciplinas'
        ordering = ['orden', 'nombre']
        constraints = [models.UniqueConstraint(fields=['negocio', 'nombre'], name='disciplina_unica_por_negocio')]

    def __str__(self):
        return f'{self.nombre} (cupo {self.cupo})'
