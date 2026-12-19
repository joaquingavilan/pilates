"""A1: el panel exige sesión, la API exige clave y los links de profesores exigen token."""
import json

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from Pilapp.models import Persona
from Pilapp.tests.base import API_KEY, AUTH, dar_membresia, negocio_de_prueba

ALTA = {"nombre": "X", "apellido": "Y", "telefono": "1", "hora_turno": "18:00", "fecha": "2027-01-04"}


@override_settings(DJANGO_API_KEY=API_KEY)
class ApiKeyTests(TestCase):
    def setUp(self):
        negocio_de_prueba()

    def post(self, url, **headers):
        return self.client.post(url, json.dumps(ALTA), content_type="application/json", **headers)

    def test_sin_clave_401_y_sin_efecto(self):
        r = self.post("/registrar_alumno_ocasional/")
        self.assertEqual(r.status_code, 401)
        self.assertFalse(Persona.objects.exists())

    def test_clave_incorrecta_o_mal_formada(self):
        for valor in ("Bearer otra", API_KEY, "Token " + API_KEY, "Bearer "):
            self.assertEqual(self.post("/registrar_alumno_ocasional/", HTTP_AUTHORIZATION=valor).status_code, 401)

    def test_clave_correcta_pasa(self):
        self.assertEqual(self.client.get("/listar_precios_paquetes/", **AUTH).status_code, 200)

    def test_todas_las_rutas_del_bot_estan_protegidas(self):
        rutas = ["registrar_alumno", "actualizar_ruc", "verificar_turno", "guardar_registro_personalizado",
                 "verificar_clase_hoy", "registrar_alumno_ocasional", "verificar_turno_a_partir_de",
                 "verificar_turno_manana", "verificar_turno_antes_de", "listar_precios_paquetes",
                 "obtener_alumnos_turno", "obtener_alumnos_dia", "obtener_alumnos_clase", "obtener_id_alumno",
                 "registrar_asistencias", "obtener_clases_agendadas", "reprogramar_clase", "registrar_pago",
                 "renovar_paquete", "relacionar_alumnos", "obtener_relacionados", "cambiar_turnos_paquete"]
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                self.assertEqual(self.post(f"/{ruta}/").status_code, 401)

    def test_ubicacion_sigue_publica(self):
        self.assertNotIn(self.client.get("/obtener_ubicacion/").status_code, (401, 503))

    @override_settings(DJANGO_API_KEY="")
    def test_sin_clave_configurada_la_api_queda_cerrada(self):
        r = self.post("/registrar_alumno_ocasional/", HTTP_AUTHORIZATION="Bearer ")
        self.assertEqual(r.status_code, 503)


class PanelLoginTests(TestCase):
    def test_panel_redirige_al_login(self):
        for url in ("/panel/", "/panel/alumnos/", "/panel/api/calendario/", "/panel/pagos/"):
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 302)
                self.assertTrue(r["Location"].startswith("/login/?next="))

    def test_post_sin_sesion_no_llega_a_la_vista(self):
        r = self.client.post("/panel/gastos/registrar/", {"descripcion": "x", "monto": 1})
        self.assertEqual(r.status_code, 302)

    def test_login_y_logout(self):
        dar_membresia(User.objects.create_user("admin", password="una-clave-larga-1"))
        r = self.client.post("/login/", {"username": "admin", "password": "una-clave-larga-1", "next": "/panel/alumnos/"})
        self.assertRedirects(r, "/panel/alumnos/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/panel/alumnos/").status_code, 200)
        self.client.post("/logout/")
        self.assertEqual(self.client.get("/panel/alumnos/").status_code, 302)

    def test_usuario_inactivo_no_entra(self):
        u = User.objects.create_user("baja", password="una-clave-larga-1")
        self.client.force_login(u)
        u.is_active = False
        u.save()
        self.assertEqual(self.client.get("/panel/").status_code, 302)

    def test_login_incorrecto(self):
        r = self.client.post("/login/", {"username": "nadie", "password": "x"})
        self.assertContains(r, "Usuario o contraseña incorrectos.")


@override_settings(PROFES_TOKENS=["secreto-profes"], PROFES_TOKEN_REEMPLAZO="secreto-reemplazo")
class ProfesTokenTests(TestCase):
    def setUp(self):
        negocio_de_prueba()

    def test_token_configurado_entra_sin_sesion(self):
        self.assertEqual(self.client.get("/panel/profes/secreto-profes/clases/").status_code, 200)

    def test_todas_las_pantallas_de_profes_cargan(self):
        for pantalla in ("clases", "pagos", "honorarios"):
            with self.subTest(pantalla=pantalla):
                self.assertEqual(self.client.get(f"/panel/profes/secreto-profes/{pantalla}/").status_code, 200)

    def test_tokens_historicos_ya_no_sirven(self):
        for token in ("acceso-profes", "acceso-profes-mat", "otro"):
            with self.subTest(token=token):
                self.assertEqual(self.client.get(f"/panel/profes/{token}/clases/").status_code, 403)

    def test_reemplazo_requiere_dia_habilitado(self):
        r = self.client.get("/panel/profes/secreto-reemplazo/clases/")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get("/panel/profes/reemplazo/clases/").status_code, 403)
