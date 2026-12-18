"""A2: negocios, membresías y negocio activo en el panel."""
import importlib

from django.apps import apps
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings

from Pilapp.models import MembresiaNegocio, Negocio, Persona, TenantQuerySet
from Pilapp.seguridad import CLAVE_SESION_NEGOCIO
from Pilapp.tests.base import dar_membresia, negocio_de_prueba

migracion = importlib.import_module("Pilapp.migrations.0014_negocios")


def usuario(nombre="ana", **campos):
    return User.objects.create_user(nombre, password="una-clave-larga-1", **campos)


class NegocioTests(TestCase):
    def test_sin_multiempresa_no_se_puede_crear_un_segundo_negocio(self):
        negocio_de_prueba()
        with self.assertRaises(ValidationError):
            Negocio.objects.create(nombre="Otro", slug="otro")
        self.assertEqual(Negocio.objects.count(), 1)

    @override_settings(MULTIEMPRESA_HABILITADO=True)
    def test_con_multiempresa_se_puede(self):
        negocio_de_prueba()
        Negocio.objects.create(nombre="Otro", slug="otro")
        self.assertEqual(Negocio.objects.count(), 2)

    def test_editar_el_negocio_existente_no_choca_con_el_interruptor(self):
        negocio = negocio_de_prueba()
        negocio.nombre = "TuPilates Centro"
        negocio.save()
        self.assertEqual(Negocio.objects.get().nombre, "TuPilates Centro")

    @override_settings(MULTIEMPRESA_HABILITADO=True)
    def test_del_negocio_acota_y_exige_un_negocio_guardado(self):
        a, b = negocio_de_prueba(), Negocio.objects.create(nombre="Otro", slug="otro")
        ma, mb = dar_membresia(usuario("ana"), a), dar_membresia(usuario("beto"), b)
        qs = TenantQuerySet(model=MembresiaNegocio)
        self.assertEqual(list(qs.del_negocio(a)), [ma])
        self.assertEqual(list(qs.del_negocio(b)), [mb])
        for invalido in (None, a.pk, Negocio(nombre="Sin guardar", slug="x")):
            with self.subTest(invalido=invalido), self.assertRaises(TypeError):
                qs.del_negocio(invalido)


class PanelSinNegocioTests(TestCase):
    def entrar(self, u):
        self.client.force_login(u)
        return self.client.get("/panel/alumnos/")

    def test_sin_membresia_no_entra_ni_siendo_superusuario(self):
        negocio_de_prueba()
        for u in (usuario("ana"), User.objects.create_superuser("root", password="una-clave-larga-1")):
            with self.subTest(usuario=u.username):
                r = self.entrar(u)
                self.assertEqual(r.status_code, 403)
                self.assertContains(r, "Sin acceso al panel", status_code=403)

    def test_membresia_inactiva_o_negocio_inactivo(self):
        u = usuario()
        dar_membresia(u, activa=False)
        self.assertEqual(self.entrar(u).status_code, 403)
        dar_membresia(u, activa=True)
        Negocio.objects.update(activo=False)
        self.assertEqual(self.entrar(u).status_code, 403)

    def test_un_post_sin_membresia_no_llega_a_la_vista(self):
        from Pilapp.models import Gasto

        self.client.force_login(usuario())
        r = self.client.post("/panel/gastos/registrar/", {"descripcion": "x", "monto": 1, "categoria": "otros"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Gasto.objects.exists())

    def test_los_links_de_profes_no_dependen_de_membresias(self):
        negocio_de_prueba()
        with override_settings(PROFES_TOKENS=["secreto-profes"]):
            self.assertEqual(self.client.get("/panel/profes/secreto-profes/clases/").status_code, 200)


class PanelConUnNegocioTests(TestCase):
    def test_con_una_membresia_entra_directo_y_sin_escribir_la_sesion(self):
        u = usuario()
        dar_membresia(u)
        self.client.force_login(u)
        r = self.client.get("/panel/alumnos/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.wsgi_request.negocio, negocio_de_prueba())
        self.assertNotIn(CLAVE_SESION_NEGOCIO, self.client.session)
        self.assertNotContains(r, "· cambiar")


@override_settings(MULTIEMPRESA_HABILITADO=True)
class PanelConVariosNegociosTests(TestCase):
    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Estudio Beta", slug="beta")
        self.ajeno = Negocio.objects.create(nombre="Estudio Gamma", slug="gamma")
        self.u = usuario()
        dar_membresia(self.u, self.a)
        dar_membresia(self.u, self.b)
        self.client.force_login(self.u)

    def test_sin_elegir_va_al_selector_con_sus_negocios(self):
        r = self.client.get("/panel/alumnos/")
        self.assertRedirects(r, "/panel/negocio/", fetch_redirect_response=False)
        r = self.client.get("/panel/negocio/")
        self.assertContains(r, "TuPilates")
        self.assertContains(r, "Estudio Beta")
        self.assertNotContains(r, "Estudio Gamma")

    def test_elegir_uno_propio(self):
        r = self.client.post("/panel/negocio/", {"negocio": self.b.pk})
        self.assertRedirects(r, "/panel/", fetch_redirect_response=False)
        r = self.client.get("/panel/alumnos/")
        self.assertEqual(r.wsgi_request.negocio, self.b)
        self.assertContains(r, "Estudio Beta · cambiar")

    def test_elegir_uno_ajeno_o_invalido_no_cambia_nada(self):
        for valor in (self.ajeno.pk, "x", ""):
            with self.subTest(valor=valor):
                r = self.client.post("/panel/negocio/", {"negocio": valor})
                self.assertEqual(r.status_code, 400)
                self.assertNotIn(CLAVE_SESION_NEGOCIO, self.client.session)

    def test_la_pista_de_la_sesion_se_revalida(self):
        self.client.post("/panel/negocio/", {"negocio": self.b.pk})
        MembresiaNegocio.objects.filter(negocio=self.b).update(activa=False)
        r = self.client.get("/panel/alumnos/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.wsgi_request.negocio, self.a)
        self.assertNotIn(CLAVE_SESION_NEGOCIO, self.client.session)

    def test_pista_manipulada_hacia_un_negocio_ajeno(self):
        sesion = self.client.session
        sesion[CLAVE_SESION_NEGOCIO] = self.ajeno.pk
        sesion.save()
        r = self.client.get("/panel/alumnos/")
        self.assertRedirects(r, "/panel/negocio/", fetch_redirect_response=False)


class MigracionTuPilatesTests(TestCase):
    class Editor:
        connection = connection

    def correr(self):
        migracion.crear_tupilates(apps, self.Editor())

    def test_base_nueva_no_crea_negocios(self):
        usuario()
        self.correr()
        self.assertFalse(Negocio.objects.exists())


class MigracionTuPilatesConDatosTests(TransactionTestCase):
    """0014 sobre el esquema real de 0013 y hasta la última migración."""

    def migrar(self, destino):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(destino)
        return executor.loader.project_state(destino).apps

    def tearDown(self):
        self.migrar(MigrationExecutor(connection).loader.graph.leaf_nodes())

    def test_con_datos_crea_tupilates_y_habilita_a_los_usuarios_activos(self):
        historicas = self.migrar([("Pilapp", "0013_pagoalumno_nombre_alumno_pagoalumno_razon_social_and_more")])
        historicas.get_model("Pilapp", "Persona").objects.create(nombre="Ana", apellido="Gómez", telefono="0981000000")
        activo, inactivo = usuario("activo"), usuario("inactivo", is_active=False)
        self.migrar(MigrationExecutor(connection).loader.graph.leaf_nodes())
        negocio = Negocio.objects.get()
        self.assertEqual(Persona.objects.get().negocio, negocio)
        self.assertEqual((negocio.nombre, negocio.slug, negocio.activo), ("TuPilates", "tupilates", True))
        self.assertEqual(
            list(MembresiaNegocio.objects.values_list("usuario__username", "es_administrador", "activa")),
            [("activo", True, True)],
        )
        self.client.force_login(activo)
        self.assertEqual(self.client.get("/panel/alumnos/").status_code, 200)
        self.client.force_login(inactivo)
        self.assertEqual(self.client.get("/panel/alumnos/").status_code, 302)
