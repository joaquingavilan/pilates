import json
from datetime import date, time

from django.test import TestCase, override_settings

from Pilapp.models import (
    Alumno, AlumnoClase, AlumnoClaseOcasional, AlumnoPaquete, AlumnoPaqueteTurno,
    Clase, Disciplina, Instructor, MembresiaNegocio, Negocio, Paquete, Persona, Turno,
)

# Lunes de referencia, siempre en el futuro respecto de los datos de prueba.
LUNES = date(2027, 1, 4)
MARTES = date(2027, 1, 5)


API_KEY = "clave-de-prueba"
AUTH = {"HTTP_AUTHORIZATION": f"Bearer {API_KEY}"}


def negocio_de_prueba():
    """TuPilates con su configuración actual: Reformer y MAT con cupo 4, de lunes a sábado."""
    negocio = Negocio.objects.filter(slug="tupilates").first()
    if negocio is None:
        negocio = Negocio.objects.create(nombre="TuPilates", slug="tupilates", dias_atencion="0,1,2,3,4,5")
        Disciplina.objects.create(negocio=negocio, nombre="Reformer", cupo=4, orden=1)
        Disciplina.objects.create(negocio=negocio, nombre="MAT", cupo=4, orden=2)
    return negocio


def dar_membresia(usuario, negocio=None, **campos):
    membresia, _ = MembresiaNegocio.objects.update_or_create(
        usuario=usuario, negocio=negocio or negocio_de_prueba(), defaults=campos
    )
    return membresia


@override_settings(DJANGO_API_KEY=API_KEY)
class BaseAPITest(TestCase):
    """Datos mínimos de un estudio: instructora, turnos y paquetes."""

    @classmethod
    def setUpTestData(cls):
        cls.negocio = n = negocio_de_prueba()
        persona = Persona.objects.create(negocio=n, nombre="Ana", apellido="Profe")
        cls.instructora = Instructor.objects.create(id_persona=persona)
        cls.lunes_08 = Turno.objects.create(negocio=n, dia="Lunes", horario=time(8, 0), disciplina="Reformer")
        cls.lunes_18 = Turno.objects.create(negocio=n, dia="Lunes", horario=time(18, 0), disciplina="Reformer")
        cls.lunes_19_mat = Turno.objects.create(negocio=n, dia="Lunes", horario=time(19, 0), disciplina="MAT")
        cls.martes_18 = Turno.objects.create(negocio=n, dia="Martes", horario=time(18, 0), disciplina="Reformer")
        cls.p4 = Paquete.objects.create(negocio=n, cantidad_clases=4, costo=180000)
        cls.p8 = Paquete.objects.create(negocio=n, cantidad_clases=8, costo=340000)

    def post(self, url, data):
        return self.client.post(url, json.dumps(data), content_type="application/json", **AUTH)

    def get(self, url):
        return self.client.get(url, **AUTH)

    def crear_clase(self, turno, fecha):
        return Clase.objects.create(id_instructor=self.instructora, id_turno=turno, fecha=fecha)

    def crear_alumno(self, nombre="Maria", apellido="Gomez", telefono="0981000000", estado="regular"):
        persona = Persona.objects.create(negocio=self.negocio, nombre=nombre, apellido=apellido, telefono=telefono)
        return Alumno.objects.create(id_persona=persona, estado=estado)

    def inscribir_fijo(self, alumno, turno, clases=(), paquete=None):
        """Alumno con paquete activo, turno fijo y clases pendientes."""
        ap = AlumnoPaquete.objects.create(
            id_alumno=alumno, id_paquete=paquete or self.p4, estado="activo", fecha_inicio=LUNES,
        )
        AlumnoPaqueteTurno.objects.create(id_alumno_paquete=ap, id_turno=turno)
        for clase in clases:
            AlumnoClase.objects.create(id_alumno_paquete=ap, id_clase=clase, estado="pendiente")
        return ap

    def llenar_turno(self, turno, n=4):
        for i in range(n):
            self.inscribir_fijo(self.crear_alumno(nombre=f"Lleno{i}", telefono=f"09810{i:05d}"), turno)

    def llenar_clase(self, clase, n=4):
        for i in range(n):
            alumno = self.crear_alumno(nombre=f"Ocas{i}", telefono=f"09820{i:05d}", estado="ocasional")
            AlumnoClaseOcasional.objects.create(id_alumno=alumno, id_clase=clase, estado="reservado")
