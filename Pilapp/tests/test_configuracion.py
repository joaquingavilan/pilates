"""A3: configuración por negocio (disciplinas y cupos, días, paquetes, ubicación)."""
from datetime import time

from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings

from Pilapp.models import Clase, Disciplina, Instructor, Negocio, Paquete, Persona, Turno
from Pilapp.tests.base import LUNES, BaseAPITest, dar_membresia, negocio_de_prueba
from Pilapp.utils import crear_clases_rango_fechas, crear_turnos


class CupoPorDisciplinaTests(BaseAPITest):
    def test_el_cupo_sale_de_la_disciplina(self):
        Disciplina.objects.filter(negocio=self.negocio, nombre="Reformer").update(cupo=6)
        self.inscribir_fijo(self.crear_alumno(), self.lunes_18)
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "18:00"})
        self.assertEqual(r.json(), {"message": "Hay 5 lugares disponibles."})
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "19:00", "disciplina": "MAT"})
        self.assertEqual(r.json(), {"message": "Hay 4 lugares disponibles."})

    def test_una_clase_con_cupo_chico_se_llena_antes(self):
        Disciplina.objects.filter(negocio=self.negocio, nombre="Reformer").update(cupo=1)
        clase = self.crear_clase(self.lunes_18, LUNES)
        self.inscribir_fijo(self.crear_alumno(), self.lunes_18, clases=[clase])
        datos = {"nombre": "Eva", "apellido": "Paz", "telefono": "0981999999", "hora_turno": "18:00", "fecha": LUNES.isoformat()}
        r = self.post("/registrar_alumno_ocasional/", datos)
        self.assertIn("llena", r.content.decode())
        self.assertEqual(clase.alumnoclaseocasional_set.count(), 0)

    def test_turno_sin_disciplina_configurada_no_tiene_lugares(self):
        turno = Turno.objects.create(negocio=self.negocio, dia="Martes", horario=time(7, 0), disciplina="Yoga")
        self.assertEqual(turno.cupo, 0)
        self.assertEqual(turno.estado, "Ocupado")


class UbicacionYApiTests(BaseAPITest):
    def test_la_ubicacion_es_la_del_negocio(self):
        Negocio.objects.filter(pk=self.negocio.pk).update(
            direccion="Calle 1", google_maps_url="https://maps.example/x", mensaje_ubicacion="Estamos en Calle 1."
        )
        for url in ("/obtener_ubicacion/", "/api/v1/sucursales/ubicacion/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).json(), {
                    "direccion": "Calle 1", "google_maps": "https://maps.example/x", "mensaje": "Estamos en Calle 1.",
                })

    def test_los_precios_son_los_del_negocio(self):
        r = self.get("/listar_precios_paquetes/")
        self.assertIn("180.000", r.content.decode())
        self.assertIn("340.000", r.content.decode())


class ApiSinNegocioTests(TestCase):
    @override_settings(DJANGO_API_KEY="clave")
    def test_sin_negocio_la_api_responde_503(self):
        r = self.client.get("/listar_precios_paquetes/", HTTP_AUTHORIZATION="Bearer clave")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.client.get("/obtener_ubicacion/").status_code, 503)

    @override_settings(DJANGO_API_KEY="clave", MULTIEMPRESA_HABILITADO=True)
    def test_con_dos_negocios_la_clave_heredada_atiende_a_tupilates(self):
        negocio_de_prueba()
        Negocio.objects.create(nombre="Otro", slug="otro")
        r = self.client.get("/listar_precios_paquetes/", HTTP_AUTHORIZATION="Bearer clave")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.wsgi_request.negocio.slug, "tupilates")

    @override_settings(DJANGO_API_KEY="clave", MULTIEMPRESA_HABILITADO=True)
    def test_sin_tupilates_y_con_dos_negocios_no_elige_ninguno(self):
        Negocio.objects.create(nombre="Uno", slug="uno")
        Negocio.objects.create(nombre="Otro", slug="otro")
        r = self.client.get("/listar_precios_paquetes/", HTTP_AUTHORIZATION="Bearer clave")
        self.assertEqual(r.status_code, 503)


class GeneracionPorNegocioTests(BaseAPITest):
    def test_solo_genera_clases_en_los_dias_del_negocio(self):
        Negocio.objects.filter(pk=self.negocio.pk).update(dias_atencion="1")  # solo martes
        self.negocio.refresh_from_db()
        resultado = crear_clases_rango_fechas(self.negocio, LUNES, LUNES.replace(day=10))
        self.assertEqual(resultado["dias_con_clases"], 1)
        self.assertEqual(set(Clase.objects.values_list("id_turno", flat=True)), {self.martes_18.pk})

    def test_domingo_si_el_negocio_lo_tiene(self):
        Negocio.objects.filter(pk=self.negocio.pk).update(dias_atencion="6")
        self.negocio.refresh_from_db()
        domingo = Turno.objects.create(negocio=self.negocio, dia="Domingo", horario=time(10, 0), disciplina="Reformer")
        crear_clases_rango_fechas(self.negocio, LUNES, LUNES.replace(day=10))
        self.assertEqual(list(Clase.objects.values_list("id_turno", flat=True)), [domingo.pk])

    @override_settings(MULTIEMPRESA_HABILITADO=True)
    def test_no_toca_turnos_de_otro_negocio(self):
        otro = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5,6")
        Disciplina.objects.create(negocio=otro, nombre="Yoga", cupo=10)
        ajeno = Turno.objects.create(negocio=otro, dia="Lunes", horario=time(8, 0), disciplina="Yoga")
        crear_clases_rango_fechas(self.negocio, LUNES, LUNES)
        self.assertFalse(Clase.objects.filter(id_turno=ajeno).exists())
        self.assertEqual(crear_turnos(otro)["creados"], 0)


class PantallaConfiguracionTests(TestCase):
    URL = "/panel/configuracion/"

    def setUp(self):
        self.negocio = negocio_de_prueba()
        self.admin = User.objects.create_user("admin", password="una-clave-larga-1")
        dar_membresia(self.admin, es_administrador=True)
        self.client.force_login(self.admin)

    def post(self, **datos):
        return self.client.post(self.URL, datos)

    def test_solo_administradores_del_negocio(self):
        operador = User.objects.create_user("operador", password="una-clave-larga-1")
        dar_membresia(operador)
        self.client.force_login(operador)
        self.assertEqual(self.client.get(self.URL).status_code, 403)
        self.assertEqual(self.post(accion="negocio", nombre="Hackeado").status_code, 403)
        self.assertEqual(Negocio.objects.get().nombre, "TuPilates")

    def test_muestra_la_configuracion(self):
        Paquete.objects.create(negocio=self.negocio, cantidad_clases=4, costo=180000)
        r = self.client.get(self.URL)
        self.assertContains(r, "Configuración de TuPilates")
        self.assertContains(r, 'value="Reformer"')
        self.assertContains(r, 'value="180000"')

    def test_guarda_datos_y_dias(self):
        self.post(accion="negocio", nombre="TuPilates Centro", direccion="Calle 1",
                  google_maps_url="https://maps.example/x", mensaje_ubicacion="Hola", dias=["0", "2", "6", "9", "x"])
        n = Negocio.objects.get()
        self.assertEqual((n.nombre, n.direccion, n.dias_atencion, n.dias_con_clases),
                         ("TuPilates Centro", "Calle 1", "0,2,6", [0, 2, 6]))

    def test_nombre_vacio_no_se_guarda(self):
        self.post(accion="negocio", nombre="  ")
        self.assertEqual(Negocio.objects.get().nombre, "TuPilates")

    def test_disciplinas(self):
        self.post(accion="disciplina_crear", nombre="Yoga", cupo="10")
        self.post(accion="disciplina_crear", nombre="yoga", cupo="3")  # repetida
        self.post(accion="disciplina_crear", nombre="Barre", cupo="0")  # cupo inválido
        self.assertEqual(
            list(Disciplina.objects.del_negocio(self.negocio).values_list("nombre", "cupo")),
            [("Reformer", 4), ("MAT", 4), ("Yoga", 10)],
        )

    def test_renombrar_disciplina_renombra_sus_turnos(self):
        turno = Turno.objects.create(negocio=self.negocio, dia="Lunes", horario=time(19, 0), disciplina="MAT")
        mat = Disciplina.objects.get(nombre="MAT")
        self.post(accion="disciplina_editar", id=mat.pk, nombre="Mat Pilates", cupo="8")
        turno.refresh_from_db()
        self.assertEqual(turno.disciplina, "Mat Pilates")
        self.assertEqual(Turno.objects.get(pk=turno.pk).cupo, 8)

    def test_no_se_elimina_una_disciplina_con_turnos(self):
        Turno.objects.create(negocio=self.negocio, dia="Lunes", horario=time(19, 0), disciplina="MAT")
        mat = Disciplina.objects.get(nombre="MAT")
        self.post(accion="disciplina_eliminar", id=mat.pk)
        self.assertTrue(Disciplina.objects.filter(pk=mat.pk).exists())
        reformer = Disciplina.objects.get(nombre="Reformer")
        self.post(accion="disciplina_eliminar", id=reformer.pk)
        self.assertFalse(Disciplina.objects.filter(pk=reformer.pk).exists())

    def test_paquetes(self):
        self.post(accion="paquete_crear", cantidad_clases="4", costo="180000")
        self.post(accion="paquete_crear", cantidad_clases="4", costo="1")  # repetido
        p = Paquete.objects.get()
        self.post(accion="paquete_editar", id=p.pk, cantidad_clases="4", costo="200000")
        self.assertEqual(list(Paquete.objects.values_list("cantidad_clases", "costo")), [(4, 200000)])

    @override_settings(MULTIEMPRESA_HABILITADO=True)
    def test_no_se_pueden_tocar_datos_de_otro_negocio(self):
        otro = Negocio.objects.create(nombre="Estudio Beta", slug="beta")
        disciplina = Disciplina.objects.create(negocio=otro, nombre="Yoga", cupo=10)
        paquete = Paquete.objects.create(negocio=otro, cantidad_clases=10, costo=500000)
        r = self.client.get(self.URL)
        self.assertNotContains(r, "Yoga")
        self.assertNotContains(r, "500000")
        for datos in (
            {"accion": "disciplina_editar", "id": disciplina.pk, "nombre": "X", "cupo": "1"},
            {"accion": "disciplina_eliminar", "id": disciplina.pk},
            {"accion": "paquete_editar", "id": paquete.pk, "cantidad_clases": "1", "costo": "1"},
        ):
            with self.subTest(accion=datos["accion"]):
                self.assertEqual(self.post(**datos).status_code, 404)
        disciplina.refresh_from_db()
        paquete.refresh_from_db()
        self.assertEqual((disciplina.nombre, disciplina.cupo, paquete.costo), ("Yoga", 10, 500000))


class MigracionConfiguracionTests(TransactionTestCase):
    """0016 asigna la configuración existente a TuPilates (probada sobre el esquema de 0015)."""

    ANTES = [("Pilapp", "0015_configuracion")]
    DESPUES = [("Pilapp", "0017_negocio_obligatorio")]

    def migrar(self, destino):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(destino)
        return executor.loader.project_state(destino).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_con_tupilates_asigna_todo_y_crea_reformer_y_mat(self):
        apps = self.migrar(self.ANTES)
        Negocio_ = apps.get_model("Pilapp", "Negocio")
        Persona_ = apps.get_model("Pilapp", "Persona")
        Persona_.objects.create(nombre="Ana", apellido="G")
        negocio = Negocio_.objects.create(nombre="TuPilates", slug="tupilates")
        apps.get_model("Pilapp", "Paquete").objects.create(cantidad_clases=4, costo=180000)
        apps.get_model("Pilapp", "HorarioDisponible").objects.create(dia="Lunes", horario=time(8, 0))
        apps.get_model("Pilapp", "Turno").objects.create(dia="Lunes", horario=time(8, 0), disciplina="Reformer")
        self.migrar(self.DESPUES)

        n = Negocio.objects.get(pk=negocio.pk)
        self.assertEqual(n.dias_con_clases, [0, 1, 2, 3, 4, 5])
        self.assertIn("Blas Garay", n.direccion)
        self.assertEqual(list(Disciplina.objects.values_list("nombre", "cupo")), [("Reformer", 4), ("MAT", 4)])
        self.assertFalse(Turno.objects.exclude(negocio=n).exists())
        self.assertEqual(Paquete.objects.get().negocio, n)
        self.assertEqual(Turno.objects.get(dia="Lunes").cupo, 4)

    def test_base_nueva_borra_los_turnos_semilla(self):
        apps = self.migrar(self.ANTES)
        Turno_ = apps.get_model("Pilapp", "Turno")
        for dia in ("Martes", "Jueves"):  # los que crea 0006
            for hora in (time(18, 30), time(19, 30)):
                Turno_.objects.create(dia=dia, horario=hora, disciplina="MAT")
        self.migrar(self.DESPUES)
        self.assertFalse(Turno.objects.exists())
        self.assertFalse(Negocio.objects.exists())

    def test_datos_sin_negocio_detienen_la_migracion(self):
        apps = self.migrar(self.ANTES)
        apps.get_model("Pilapp", "Paquete").objects.create(cantidad_clases=4, costo=1)
        with self.assertRaises(RuntimeError):
            self.migrar(self.DESPUES)
        apps.get_model("Pilapp", "Paquete").objects.all().delete()
