"""Caracterización: consulta de precios y de turnos disponibles (API del bot)."""
from datetime import date
from unittest import mock

from Pilapp.tests.base import LUNES, BaseAPITest


class PreciosTests(BaseAPITest):
    def test_lista_todos_ordenados_con_separador_de_miles(self):
        r = self.client.get("/listar_precios_paquetes/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"paquetes": [
            {"cantidad_clases": 4, "costo": "180.000"},
            {"cantidad_clases": 8, "costo": "340.000"},
        ]})

    def test_filtra_por_cantidad(self):
        r = self.client.get("/listar_precios_paquetes/?cantidad=8")
        self.assertEqual(r.json(), {"paquetes": [{"cantidad_clases": 8, "costo": "340.000"}]})

    def test_cantidad_inexistente(self):
        r = self.client.get("/listar_precios_paquetes/?cantidad=5")
        self.assertEqual(r.json(), {"message": "No existe paquete de 5 clases."})

    def test_post_no_permitido(self):
        self.assertEqual(self.post("/listar_precios_paquetes/", {}).status_code, 405)


class VerificarTurnoTests(BaseAPITest):
    def test_turno_libre_informa_lugares(self):
        self.inscribir_fijo(self.crear_alumno(), self.lunes_18)
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "18:00"})
        self.assertEqual(r.json(), {"message": "Hay 3 lugares disponibles."})

    def test_turno_completo_con_cuatro_fijos(self):
        self.llenar_turno(self.lunes_18)
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "18:00"})
        self.assertEqual(r.json(), {"message": "No hay lugares disponibles."})

    def test_paquete_expirado_no_ocupa_lugar(self):
        ap = self.inscribir_fijo(self.crear_alumno(), self.lunes_18)
        ap.estado = "expirado"
        ap.save()
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "18:00"})
        self.assertEqual(r.json(), {"message": "Hay 4 lugares disponibles."})

    def test_disciplina_por_defecto_es_reformer(self):
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "19:00"})
        self.assertIn("No tenemos clases en ese horario", r.json()["message"])
        r = self.post("/verificar_turno/", {"dia": "Lunes", "horario": "19:00", "disciplina": "MAT"})
        self.assertEqual(r.json(), {"message": "Hay 4 lugares disponibles."})

    def test_faltan_parametros(self):
        r = self.post("/verificar_turno/", {"dia": "Lunes"})
        self.assertEqual(r.status_code, 400)


class BuscarTurnosTests(BaseAPITest):
    def test_manana_solo_antes_de_las_12(self):
        r = self.post("/verificar_turno_manana/", {"dia": "Lunes"})
        self.assertEqual(r.json(), {
            "dia": "Lunes",
            "turnos_disponibles_mañana": [
                {"horario": "08:00", "lugares_disponibles": 4, "disciplina": "Reformer"},
            ],
        })

    def test_a_partir_de_excluye_turnos_completos(self):
        self.llenar_turno(self.lunes_18)
        r = self.post("/verificar_turno_a_partir_de/", {"dia": "Lunes", "hora_minima": "07:00"})
        horarios = [t["horario"] for t in r.json()["resultados"][0]["turnos_disponibles"]]
        self.assertEqual(horarios, ["08:00"])

    def test_a_partir_de_sin_dia_recorre_la_semana(self):
        r = self.post("/verificar_turno_a_partir_de/", {"hora_minima": "17:00"})
        self.assertEqual([x["dia"] for x in r.json()["resultados"]], ["Lunes", "Martes"])

    def test_antes_de(self):
        r = self.post("/verificar_turno_antes_de/", {"dia": "Lunes", "hora_maxima": "18:00"})
        horarios = [t["horario"] for t in r.json()["turnos_disponibles"]]
        self.assertEqual(horarios, ["08:00"])

    def test_sin_resultados(self):
        r = self.post("/verificar_turno_a_partir_de/", {"dia": "Lunes", "hora_minima": "21:00"})
        self.assertEqual(r.json(), {"message": "No hay turnos disponibles después de 21:00."})


class ClaseHoyTests(BaseAPITest):
    def _hoy(self, fecha):
        return mock.patch("Pilapp.views.now", return_value=mock.Mock(date=lambda: fecha))

    def test_cuenta_inscriptos_de_la_clase_de_hoy(self):
        clase = self.crear_clase(self.lunes_18, LUNES)
        self.llenar_clase(clase, n=3)
        with self._hoy(LUNES):
            r = self.post("/verificar_clase_hoy/", {"horario": "18:00"})
        self.assertEqual(r.json(), {"message": "Hay 1 lugares disponibles para hoy a las 18:00."})

    def test_domingo(self):
        with self._hoy(date(2027, 1, 3)):
            r = self.post("/verificar_clase_hoy/", {"horario": "18:00"})
        self.assertEqual(r.json(), {"message": "Hoy es domingo y no hay clases."})

    def test_sin_clase_generada(self):
        with self._hoy(LUNES):
            r = self.post("/verificar_clase_hoy/", {"horario": "18:00"})
        self.assertEqual(r.json(), {"message": "No hay clase programada hoy a ese horario."})
