"""A6: /api/v1/, las herramientas del CRM por negocio."""
import json

from django.test import TestCase, override_settings
from django.urls import resolve

from Pilapp import api_v1
from Pilapp.models import AlumnoClaseOcasional, CredencialAcceso, Negocio, Paquete, Persona, SolicitudIdempotente
from Pilapp.tests.base import LUNES, negocio_de_prueba
from Pilapp.tests.test_agenda_por_negocio import estudio

RESERVA = {"nombre": "Nueva", "apellido": "Persona", "telefono": "0981000111", "hora_turno": "08:00",
           "fecha": LUNES.isoformat()}


@override_settings(MULTIEMPRESA_HABILITADO=True, DJANGO_API_KEY="clave-heredada")
class ApiV1Tests(TestCase):
    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5")
        self.ea, self.eb = estudio(self.a, "A"), estudio(self.b, "B")
        Paquete.objects.create(negocio=self.a, cantidad_clases=8, costo=111)
        Paquete.objects.create(negocio=self.b, cantidad_clases=8, costo=222)
        _, self.token_b = CredencialAcceso.emitir(self.b, CredencialAcceso.API, "CRM de B")

    def get(self, url, token=None, **params):
        return self.client.get(url, params, HTTP_AUTHORIZATION=f"Bearer {token or self.token_b}")

    def post(self, url, data, token=None, **headers):
        return self.client.post(url, json.dumps(data), content_type="application/json",
                                HTTP_AUTHORIZATION=f"Bearer {token or self.token_b}", **headers)

    def test_cada_contrato_tiene_su_ruta(self):
        for nombre in api_v1.HERRAMIENTAS:
            with self.subTest(herramienta=nombre):
                c = api_v1.contrato(nombre)
                self.assertEqual(c["name"], nombre)
                self.assertEqual(resolve(c["path"]).func.herramienta, nombre)
                self.assertIn(c["method"], ("GET", "POST"))
                self.assertEqual(c["parameters"]["type"], "object")
                self.assertTrue(c["description"])

    def test_catalogo_exige_credencial(self):
        self.assertEqual(self.client.get("/api/v1/herramientas/").status_code, 401)
        r = self.get("/api/v1/herramientas/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["negocio"], "Otro")
        self.assertEqual([h["name"] for h in r.json()["herramientas"]], list(api_v1.HERRAMIENTAS))

    def test_el_negocio_sale_de_la_credencial(self):
        r = self.get("/api/v1/precios/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("222", r.content.decode())
        self.assertNotIn("111", r.content.decode())
        self.assertIn("111", self.get("/api/v1/precios/", token="clave-heredada").content.decode())

    def test_ubicacion_es_la_del_negocio_de_la_credencial(self):
        Negocio.objects.filter(pk=self.b.pk).update(direccion="Calle de B")
        Negocio.objects.filter(pk=self.a.pk).update(direccion="Calle de A")
        r = self.get("/api/v1/ubicacion/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Calle de B", r.content.decode())

    def test_valida_argumentos(self):
        casos = [
            ({"telefono": ""}, "telefono"),
            ({"telefono": "1", "extra": 1}, "extra"),
            ({"telefono": 123}, "telefono"),
        ]
        for datos, campo in casos:
            with self.subTest(datos=datos):
                r = self.post("/api/v1/clientes/identificar/", datos)
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.json()["campo"], campo)
        self.assertEqual(self.client.post("/api/v1/clientes/identificar/", "no-json", content_type="application/json",
                                          HTTP_AUTHORIZATION=f"Bearer {self.token_b}").status_code, 400)
        self.assertEqual(self.get("/api/v1/clientes/identificar/").status_code, 405)

    def test_get_convierte_enteros(self):
        r = self.get("/api/v1/precios/", cantidad="8")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.get("/api/v1/precios/", cantidad="ocho").status_code, 400)

    def test_ids_de_otro_negocio_no_existen(self):
        r = self.post("/api/v1/clientes/clases/", {"id_alumno": self.ea["alumno"].id_alumno})
        self.assertNotEqual(r.status_code, 200)
        self.assertNotIn("AAlumna", r.content.decode())

    def test_reserva_crea_en_el_negocio_de_la_credencial(self):
        r = self.post("/api/v1/reservas/ocasional/", RESERVA)
        self.assertEqual(r.status_code, 200, r.content)
        persona = Persona.objects.get(nombre="Nueva")
        self.assertEqual(persona.negocio, self.b)
        self.assertEqual(AlumnoClaseOcasional.objects.get(id_alumno__id_persona=persona).id_clase, self.eb["clase"])

    def test_reintento_con_la_misma_clave_no_duplica(self):
        primera = self.post("/api/v1/reservas/ocasional/", RESERVA, HTTP_IDEMPOTENCY_KEY="msg-1")
        segunda = self.post("/api/v1/reservas/ocasional/", RESERVA, HTTP_IDEMPOTENCY_KEY="msg-1")
        self.assertEqual(segunda.status_code, primera.status_code)
        self.assertEqual(segunda.json(), primera.json())
        self.assertEqual(segunda["Idempotent-Replayed"], "true")
        self.assertEqual(Persona.objects.filter(nombre="Nueva").count(), 1)
        otra = self.post("/api/v1/reservas/ocasional/", {**RESERVA, "nombre": "Otra"}, HTTP_IDEMPOTENCY_KEY="msg-1")
        self.assertEqual(otra.status_code, 409)

    def test_reintento_sin_clave_tampoco_duplica(self):
        self.post("/api/v1/reservas/ocasional/", RESERVA)
        self.post("/api/v1/reservas/ocasional/", RESERVA)
        self.assertEqual(Persona.objects.filter(nombre="Nueva").count(), 1)
        self.assertTrue(SolicitudIdempotente.objects.get(negocio=self.b).automatica)

    def test_la_misma_clave_en_otro_negocio_es_otra_operacion(self):
        self.post("/api/v1/reservas/ocasional/", RESERVA, HTTP_IDEMPOTENCY_KEY="msg-1")
        r = self.post("/api/v1/reservas/ocasional/", RESERVA, token="clave-heredada", HTTP_IDEMPOTENCY_KEY="msg-1")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Persona.objects.filter(nombre="Nueva").count(), 2)

    def test_un_alta_que_falla_no_deja_la_clave_usada(self):
        malo = {**RESERVA, "hora_turno": "23:00"}
        self.assertEqual(self.post("/api/v1/reservas/ocasional/", malo, HTTP_IDEMPOTENCY_KEY="msg-2").status_code, 400)
        self.assertFalse(SolicitudIdempotente.objects.exists())
        self.assertEqual(self.post("/api/v1/reservas/ocasional/", RESERVA, HTTP_IDEMPOTENCY_KEY="msg-2").status_code, 200)

    def test_rutas_viejas_siguen_igual(self):
        self.assertEqual(self.get("/listar_precios_paquetes/", token="clave-heredada").status_code, 200)

    def test_consultas_de_disponibilidad(self):
        r = self.get("/api/v1/disponibilidad/turno/", dia="Lunes", horario="08:00")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.get("/api/v1/disponibilidad/", hora_minima="07:00", dia="Lunes")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.get("/api/v1/disponibilidad/turno/", dia="Lunes").json()["campo"], "horario")
