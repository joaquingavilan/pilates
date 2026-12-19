"""Consultas SIN ámbito de negocio que todavía existen (mismo criterio que INNIA Kitchen).

IMPORTANTE: el tripwire que usa esta lista es una protección COMPLEMENTARIA, no
una garantía: es un análisis estático por texto. La seguridad del aislamiento
descansa en la autorización explícita (membresía), en las restricciones de la
base y en las pruebas de aislamiento. Esta lista solo ayuda a no olvidar
consultas durante la transformación.

Cada entrada: (archivo, texto de la línea sin espacios en los extremos, módulo
que la acotará o 'permanente', motivo). Una entrada 'permanente' exige motivo.
Cuando un módulo se cierra se agrega a MODULOS_CERRADOS y el test falla si le
queda alguna entrada. A3: configuración; A4: núcleo de agenda; A5: paquetes,
pagos y administración; A6: API del bot (Pilapp/views.py).
"""

# Módulos ya completados (ninguna entrada puede apuntar a ellos).
MODULOS_CERRADOS = ("A3", "A4", "A5", "A6")

EXCEPCIONES = [
    ('Pilapp/models.py', 'cantidad_ocasionales = AlumnoClaseOcasional.objects.filter(', 'permanente', 'Cuenta inscriptos de esta clase (self.id_clase): ya está dentro de su negocio.'),
    ('Pilapp/models.py', 'cantidad_regulares = AlumnoClase.objects.filter(', 'permanente', 'Cuenta inscriptos de esta clase (self.id_clase): ya está dentro de su negocio.'),
    ('Pilapp/models.py', 'clase = Clase.objects.get(pk=instance.id_clase_id)', 'permanente', 'Señal: recalcula la clase del propio registro guardado (el negocio lo fija su clase).'),
    ('Pilapp/models.py', 'clase = Clase.objects.get(pk=instance.id_clase_id)', 'permanente', 'Señal: recalcula la clase del propio registro guardado (el negocio lo fija su clase).'),
]
