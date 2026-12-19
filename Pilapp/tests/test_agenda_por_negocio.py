"""A4: personas, alumnos, instructoras, clases, asistencias, feriados y reemplazos por negocio."""
from datetime import date, time

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings

from Pilapp.models import (
    Alumno, AlumnoClase, AlumnoClaseOcasional, AlumnoPaquete, Clase, Disciplina, Feriado,
    Instructor, Negocio, Paquete, Persona, ReemplazoDia, Turno,
)
from Pilapp.tests.base import LUNES, dar_membresia, negocio_de_prueba
from Pilapp.utils import crear_clases_para_fecha


def estudio(negocio, prefijo):
    """Un estudio mínimo: instructora, turno de los lunes, clase, alumno con paquete y ocasional."""
    Disciplina.objects.get_or_create(negocio=negocio, nombre="Reformer", defaults={"cupo": 4})
    profe = Instructor.objects.create(id_persona=Persona.objects.create(negocio=negocio, nombre=f"{prefijo}Profe", apellido="X"))
    turno = Turno.objects.create(negocio=negocio, dia="Lunes", horario=time(8, 0), disciplina="Reformer")
    clase = Clase.objects.create(id_instructor=profe, id_turno=turno, fecha=LUNES)
    alumno = Alumno.objects.create(id_persona=Persona.objects.create(negocio=negocio, nombre=f"{prefijo}Alumna", apellido="X"), estado="regular")
    paquete = AlumnoPaquete.objects.create(
        id_alumno=alumno, id_paquete=Paquete.objects.create(negocio=negocio, cantidad_clases=4, costo=1),
        estado="activo", fecha_inicio=LUNES,
    )
    inscripcion = AlumnoClase.objects.create(id_alumno_paquete=paquete, id_clase=clase, estado="pendiente")
    ocasional = Alumno.objects.create(id_persona=Persona.objects.create(negocio=negocio, nombre=f"{prefijo}Ocasional", apellido="X"))
    reserva = AlumnoClaseOcasional.objects.create(id_alumno=ocasional, id_clase=clase, estado="reservado")
    return {"profe": profe, "turno": turno, "clase": clase, "alumno": alumno, "inscripcion": inscripcion, "reserva": reserva}


@override_settings(MULTIEMPRESA_HABILITADO=True)
class HerenciaDeNegocioTests(TestCase):
    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5")
        self.ea = estudio(self.a, "A")

    def test_los_hijos_heredan_el_negocio_de_su_padre(self):
        for objeto in (self.ea["profe"], self.ea["clase"], self.ea["alumno"], self.ea["inscripcion"], self.ea["reserva"]):
            with self.subTest(modelo=type(objeto).__name__):
                self.assertEqual(objeto.negocio, self.a)

    def test_no_se_mezclan_negocios(self):
        eb = estudio(self.b, "B")
        with self.assertRaises(ValidationError):
            Clase.objects.create(id_instructor=eb["profe"], id_turno=self.ea["turno"], fecha=LUNES)
        with self.assertRaises(ValidationError):
            AlumnoClaseOcasional.objects.create(id_alumno=eb["alumno"], id_clase=self.ea["clase"], estado="reservado")
        with self.assertRaises(ValidationError):
            Alumno.objects.create(negocio=self.b, id_persona=self.ea["alumno"].id_persona)

    def test_feriados_y_reemplazos_son_por_negocio(self):
        Feriado.objects.create(negocio=self.a, fecha=LUNES)
        Feriado.objects.create(negocio=self.b, fecha=LUNES)
        ReemplazoDia.objects.create(negocio=self.a, fecha=LUNES)
        ReemplazoDia.objects.create(negocio=self.b, fecha=LUNES)
        self.assertEqual(Feriado.objects.del_negocio(self.a).count(), 1)
        self.assertEqual(ReemplazoDia.objects.del_negocio(self.b).count(), 1)

    def test_las_clases_se_generan_con_una_instructora_del_negocio(self):
        Clase.objects.all().delete()
        crear_clases_para_fecha(self.a, LUNES)
        self.assertEqual(Clase.objects.get().id_instructor, self.ea["profe"])
        Turno.objects.create(negocio=self.b, dia="Lunes", horario=time(9, 0), disciplina="Reformer")
        resultado = crear_clases_para_fecha(self.b, LUNES)
        self.assertIn("error", resultado)
        self.assertFalse(Clase.objects.filter(negocio=self.b).exists())


@override_settings(MULTIEMPRESA_HABILITADO=True)
class PanelAisladoTests(TestCase):
    """Con membresía en A, lo de B no se ve ni se toca: se comporta como inexistente."""

    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5")
        self.ea, self.eb = estudio(self.a, "A"), estudio(self.b, "B")
        usuario = User.objects.create_user("ana", password="una-clave-larga-1")
        dar_membresia(usuario, self.a, es_administrador=True)
        self.client.force_login(usuario)

    def test_listados_solo_muestran_el_negocio_activo(self):
        for url in ("/panel/", "/panel/alumnos/", f"/panel/clases/{self.ea['clase'].pk}/"):
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200)
                self.assertContains(r, "AAlumna")
                self.assertNotContains(r, "BAlumna")
                self.assertNotContains(r, "BOcasional")

    def test_los_ids_de_otro_negocio_dan_404(self):
        alumno_b, clase_b, turno_b = self.eb["alumno"].pk, self.eb["clase"].pk, self.eb["turno"].pk
        for url in (f"/panel/alumnos/{alumno_b}/", f"/panel/alumnos/{alumno_b}/editar/",
                    f"/panel/clases/{clase_b}/", f"/panel/api/clase/{clase_b}/alumnos/",
                    f"/panel/api/turno/{turno_b}/alumnos/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_no_se_puede_agendar_ni_cambiar_asistencia_ajena(self):
        alumno_b = self.eb["alumno"].pk
        r = self.client.post(f"/panel/alumnos/{alumno_b}/clase/crear/", {"fecha": LUNES.isoformat(), "horario": "08:00"})
        self.assertEqual(r.status_code, 404)
        r = self.client.post(f"/panel/alumnos/{self.ea['alumno'].pk}/clase/regular/{self.eb['inscripcion'].pk}/editar/",
                             {"estado": "faltó"})
        self.assertEqual(r.status_code, 404)
        r = self.client.post(f"/panel/alumnos/{alumno_b}/eliminar/")
        self.assertEqual(r.status_code, 404)
        self.eb["inscripcion"].refresh_from_db()
        self.assertEqual(self.eb["inscripcion"].estado, "pendiente")
        self.assertEqual(AlumnoClase.objects.filter(id_clase=self.eb["clase"]).count(), 1)
        self.assertTrue(Alumno.objects.filter(pk=alumno_b).exists())

    def test_agendar_en_el_propio_negocio_usa_sus_turnos(self):
        nueva = date(2027, 1, 11)
        r = self.client.post(f"/panel/alumnos/{self.ea['alumno'].pk}/clase/crear/", {"fecha": nueva.isoformat(), "horario": "08:00"})
        self.assertEqual(r.status_code, 302)
        clase = Clase.objects.get(fecha=nueva)
        self.assertEqual((clase.negocio, clase.id_turno, clase.id_instructor), (self.a, self.ea["turno"], self.ea["profe"]))

    def test_alta_de_alumno_queda_en_el_negocio_activo(self):
        self.client.post("/panel/alumnos/crear/", {"nombre": "Nueva", "apellido": "Alumna", "telefono": "0981", "paquete": "ocasional"})
        self.assertEqual(Persona.objects.get(nombre="Nueva").negocio, self.a)
        self.assertEqual(Alumno.objects.get(id_persona__nombre="Nueva").negocio, self.a)

    def test_feriados_y_reemplazos_del_panel(self):
        Feriado.objects.create(negocio=self.b, fecha=LUNES, descripcion="FeriadoDeB")
        ReemplazoDia.objects.create(negocio=self.b, fecha=LUNES)
        self.assertNotContains(self.client.get("/panel/feriados/"), "FeriadoDeB")
        self.client.post("/panel/feriados/", {"fecha": LUNES.isoformat(), "descripcion": "FeriadoDeA"})
        self.assertTrue(Feriado.objects.filter(negocio=self.a, fecha=LUNES).exists())
        self.client.post(f"/panel/feriados/{LUNES.isoformat()}/eliminar/")
        self.client.post(f"/panel/reemplazos/{LUNES.isoformat()}/eliminar/")
        self.assertFalse(Feriado.objects.filter(negocio=self.a).exists())
        self.assertTrue(Feriado.objects.filter(negocio=self.b, fecha=LUNES).exists())
        self.assertTrue(ReemplazoDia.objects.filter(negocio=self.b, fecha=LUNES).exists())


@override_settings(PROFES_TOKENS=["secreto-profes"], MULTIEMPRESA_HABILITADO=True)
class ProfesPorNegocioTests(TestCase):
    def test_los_tokens_heredados_atienden_a_tupilates(self):
        negocio_de_prueba()
        Negocio.objects.create(nombre="Otro", slug="otro")
        r = self.client.get("/panel/profes/secreto-profes/clases/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.wsgi_request.negocio.slug, "tupilates")

    def test_sin_negocio_heredado_los_tokens_no_entran(self):
        Negocio.objects.create(nombre="Uno", slug="uno")
        Negocio.objects.create(nombre="Otro", slug="otro")
        self.assertEqual(self.client.get("/panel/profes/secreto-profes/clases/").status_code, 403)


class MigracionAgendaTests(TransactionTestCase):
    """0019 asigna la agenda existente a TuPilates (probada sobre el esquema de 0018)."""

    ANTES = [("Pilapp", "0017_negocio_obligatorio")]

    def migrar(self, destino):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(destino)
        return executor.loader.project_state(destino).apps

    def ultima(self):
        return MigrationExecutor(connection).loader.graph.leaf_nodes()

    def tearDown(self):
        self.migrar(self.ultima())

    def cargar(self, apps, negocio):
        m = lambda nombre: apps.get_model("Pilapp", nombre)
        persona = m("Persona").objects.create(nombre="Ana", apellido="G")
        profe = m("Instructor").objects.create(id_persona=m("Persona").objects.create(nombre="P", apellido="G"))
        turno = m("Turno").objects.create(negocio=negocio, dia="Lunes", horario=time(8, 0), disciplina="Reformer")
        clase = m("Clase").objects.create(id_instructor=profe, id_turno=turno, fecha=LUNES)
        alumno = m("Alumno").objects.create(id_persona=persona, estado="regular")
        paquete = m("AlumnoPaquete").objects.create(
            id_alumno=alumno, id_paquete=m("Paquete").objects.create(negocio=negocio, cantidad_clases=4, costo=1),
            estado="activo", estado_pago="pendiente", clases_usadas=0)
        m("AlumnoClase").objects.create(id_alumno_paquete=paquete, id_clase=clase, estado="pendiente")
        m("AlumnoClaseOcasional").objects.create(id_alumno=alumno, id_clase=clase, estado="reservado")
        m("Feriado").objects.create(fecha=LUNES, descripcion="Feriado")
        m("ReemplazoDia").objects.create(fecha=LUNES)

    def test_asigna_toda_la_agenda_a_tupilates_y_copia_los_feriados(self):
        apps = self.migrar(self.ANTES)
        negocio = apps.get_model("Pilapp", "Negocio").objects.create(nombre="TuPilates", slug="tupilates")
        self.cargar(apps, negocio)
        self.migrar(self.ultima())
        n = Negocio.objects.get()
        for modelo in (Persona, Alumno, Instructor, Clase, AlumnoClase, AlumnoClaseOcasional, ReemplazoDia):
            with self.subTest(modelo=modelo.__name__):
                self.assertTrue(modelo.objects.exists())
                self.assertFalse(modelo.objects.exclude(negocio=n).exists())
        self.assertEqual(list(Feriado.objects.values_list("negocio", "fecha", "descripcion")), [(n.pk, LUNES, "Feriado")])

    def test_con_varios_negocios_no_adivina(self):
        apps = self.migrar(self.ANTES)
        Negocio_ = apps.get_model("Pilapp", "Negocio")
        negocio = Negocio_.objects.create(nombre="TuPilates", slug="tupilates")
        Negocio_.objects.create(nombre="Otro", slug="otro")
        self.cargar(apps, negocio)
        with self.assertRaises(RuntimeError):
            self.migrar(self.ultima())
        Negocio_.objects.filter(slug="otro").delete()  # con un solo negocio, tearDown termina de migrar
