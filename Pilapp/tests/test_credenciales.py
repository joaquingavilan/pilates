"""A6: credenciales por negocio para la API del bot y los links de profesoras."""
import json
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from Pilapp.models import Alumno, CredencialAcceso, Negocio, Paquete, Persona, RelacionAlumno
from Pilapp.tests.base import LUNES, negocio_de_prueba
from Pilapp.tests.test_agenda_por_negocio import estudio


@override_settings(MULTIEMPRESA_HABILITADO=True, DJANGO_API_KEY="clave-heredada", PROFES_TOKENS=["secreto-profes"],
                   PROFES_TOKEN_REEMPLAZO="")
class CredencialesPorNegocioTests(TestCase):
    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5")
        self.ea, self.eb = estudio(self.a, "A"), estudio(self.b, "B")
        Paquete.objects.create(negocio=self.a, cantidad_clases=8, costo=111)
        Paquete.objects.create(negocio=self.b, cantidad_clases=8, costo=222)
        _, self.token_b = CredencialAcceso.emitir(self.b, CredencialAcceso.API, "CRM de B")

    def api(self, url, data=None, token=None):
        auth = {"HTTP_AUTHORIZATION": f"Bearer {token or self.token_b}"}
        if data is None:
            return self.client.get(url, **auth)
        return self.client.post(url, json.dumps(data), content_type="application/json", **auth)

    def test_solo_se_guarda_el_hash(self):
        credencial = CredencialAcceso.objects.get(negocio=self.b)
        self.assertNotEqual(credencial.token_hash, self.token_b)
        self.assertEqual(credencial.prefijo, self.token_b[:8])
        self.assertFalse(CredencialAcceso.objects.filter(token_hash=self.token_b).exists())

    def test_la_credencial_define_el_negocio(self):
        r = self.api("/listar_precios_paquetes/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.wsgi_request.negocio, self.b)
        self.assertIn("222", r.content.decode())
        self.assertNotIn("111", r.content.decode())
        self.assertEqual(CredencialAcceso.objects.get(negocio=self.b).ultimo_uso_en is not None, True)

    def test_la_clave_heredada_sigue_atendiendo_a_tupilates(self):
        r = self.api("/listar_precios_paquetes/", token="clave-heredada")
        self.assertEqual(r.wsgi_request.negocio, self.a)
        self.assertIn("111", r.content.decode())

    def test_credencial_inactiva_o_negocio_inactivo_no_entra(self):
        CredencialAcceso.objects.update(activa=False)
        self.assertEqual(self.api("/listar_precios_paquetes/").status_code, 401)
        CredencialAcceso.objects.update(activa=True)
        Negocio.objects.filter(pk=self.b.pk).update(activo=False)
        self.assertEqual(self.api("/listar_precios_paquetes/").status_code, 401)

    def test_una_credencial_de_profes_no_sirve_para_la_api(self):
        _, token = CredencialAcceso.emitir(self.b, CredencialAcceso.PROFES, "Profes de B")
        self.assertEqual(self.api("/listar_precios_paquetes/", token=token).status_code, 401)

    def test_los_ids_de_otro_negocio_no_existen_para_la_api(self):
        alumno_a = self.ea["alumno"].pk
        r = self.api("/obtener_clases_agendadas/", {"id_alumno": alumno_a})
        self.assertEqual(r.status_code, 404)
        r = self.api("/relacionar_alumnos/", {"id_alumno_1": alumno_a, "id_alumno_2": self.eb["alumno"].pk,
                                               "tipo_relacion": "amigos"})
        self.assertEqual(r.status_code, 404)
        self.assertFalse(RelacionAlumno.objects.exists())
        Persona.objects.filter(pk=self.ea["alumno"].id_persona_id).update(telefono="0981111111")
        self.assertEqual(self.api("/obtener_id_alumno/", {"telefono": "0981111111"}).status_code, 404)

    def test_los_listados_del_bot_solo_muestran_el_negocio(self):
        from django.utils import timezone

        from Pilapp.models import AlumnoClase, AlumnoPaquete, AlumnoPaqueteTurno, Clase, Turno

        hoy = timezone.localdate()
        dia = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"][hoy.weekday()]
        for e in (self.ea, self.eb):
            negocio = e["turno"].negocio
            turno = Turno.objects.create(negocio=negocio, dia=dia, horario="09:00", disciplina="Reformer")
            clase = Clase.objects.create(id_instructor=e["profe"], id_turno=turno, fecha=hoy)
            paquete = AlumnoPaquete.objects.get(id_alumno=e["alumno"])
            AlumnoPaqueteTurno.objects.create(id_alumno_paquete=paquete, id_turno=turno)
            AlumnoClase.objects.create(id_alumno_paquete=paquete, id_clase=clase, estado="pendiente")
        for url, datos in (("/obtener_alumnos_dia/", {"dia": dia}),
                           ("/obtener_alumnos_turno/", {"dia": dia, "horario": "09:00"})):
            with self.subTest(url=url):
                r = self.api(url, datos)
                self.assertEqual(r.status_code, 200, r.content)
                contenido = r.content.decode()
                self.assertIn("BAlumna", contenido)
                self.assertNotIn("AAlumna", contenido)

    def test_las_altas_quedan_en_el_negocio_de_la_credencial(self):
        r = self.api("/registrar_alumno_ocasional/", {
            "nombre": "Nueva", "apellido": "B", "telefono": "0982", "hora_turno": "08:00",
            "fecha": LUNES.isoformat(),
        })
        self.assertEqual(r.status_code, 200, r.content)
        alumno = Alumno.objects.get(id_persona__nombre="Nueva")
        self.assertEqual(alumno.negocio, self.b)
        self.assertEqual(alumno.alumnoclaseocasional_set.get().id_clase, self.eb["clase"])

    def test_relaciones_dentro_del_negocio(self):
        otro = Alumno.objects.create(id_persona=Persona.objects.create(negocio=self.b, nombre="Hermana", apellido="B"))
        r = self.api("/relacionar_alumnos/", {"id_alumno_1": self.eb["alumno"].pk, "id_alumno_2": otro.pk,
                                               "tipo_relacion": "familiares"})
        self.assertIn(r.status_code, (200, 201), r.content)
        self.assertEqual(RelacionAlumno.objects.get().negocio, self.b)

    def test_links_de_profes_por_negocio(self):
        _, token = CredencialAcceso.emitir(self.b, CredencialAcceso.PROFES, "Profes de B")
        r = self.client.get(f"/panel/profes/{token}/clases/?fecha={LUNES.isoformat()}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.wsgi_request.negocio, self.b)
        self.assertNotContains(r, "AAlumna")
        r = self.client.get(f"/panel/profes/secreto-profes/clases/?fecha={LUNES.isoformat()}")
        self.assertEqual(r.wsgi_request.negocio, self.a)
        self.assertEqual(self.client.get("/panel/profes/cualquiera/clases/").status_code, 403)
        self.assertEqual(self.client.get(f"/panel/profes/{self.token_b}/clases/").status_code, 403)

    def test_reemplazo_por_negocio_requiere_su_dia(self):
        from Pilapp.models import ReemplazoDia
        from django.utils import timezone

        _, token = CredencialAcceso.emitir(self.b, CredencialAcceso.REEMPLAZO, "Reemplazo de B")
        url = f"/panel/profes/{token}/clases/"
        self.assertEqual(self.client.get(url).status_code, 403)
        ReemplazoDia.objects.create(negocio=self.a, fecha=timezone.now().date())
        self.assertEqual(self.client.get(url).status_code, 403)
        ReemplazoDia.objects.create(negocio=self.b, fecha=timezone.now().date())
        self.assertEqual(self.client.get(url).status_code, 200)


class ComandoCrearCredencialTests(TestCase):
    def test_emite_y_muestra_el_token_una_vez(self):
        negocio_de_prueba()
        salida = StringIO()
        call_command("crear_credencial", negocio="tupilates", tipo="api", nombre="CRM", stdout=salida)
        token = salida.getvalue().split("Bearer ")[1].split()[0]
        self.assertEqual(CredencialAcceso.autenticar(token, ["api"]).negocio.slug, "tupilates")
