"""Tripwire de consultas sin ámbito de negocio (mismo criterio que INNIA Kitchen).

PROTECCIÓN COMPLEMENTARIA, NO UNA GARANTÍA: es un análisis estático por texto
(no ve consultas dinámicas, relaciones inversas ni `raw()`). El aislamiento se
sostiene con autorización explícita, restricciones de integridad y pruebas de
aislamiento; esto solo evita olvidar consultas pendientes durante la
transformación. Ver Pilapp/excepciones_ambito.py.
"""
import re
from collections import Counter
from pathlib import Path

from django.test import SimpleTestCase

from Pilapp.excepciones_ambito import EXCEPCIONES, MODULOS_CERRADOS

RAIZ = Path(__file__).resolve().parents[2]
CARPETAS = ("Pilapp", "TuPilates")

MODELOS = (
    "HorarioDisponible|Persona|Alumno|RelacionAlumno|Instructor|Turno|Clase|Paquete|AlumnoPaquete|"
    "AlumnoPaqueteTurno|AlumnoClase|AlumnoClaseOcasional|Pago|PagoAlumno|PagoInstructor|FacturaPago|"
    "Conversacion|ClienteProspecto|Feriado|ReemplazoDia|ExAlumno|HonorarioInstructor|Producto|"
    "MovimientoProducto|Gasto"
)
PATRON = re.compile(
    rf"\b(?:{MODELOS})\.objects\b(?!\.(?:del_negocio|none)\()|\bself\.model\.objects\b"
    rf"|\bget_object_or_404\(\s*(?:{MODELOS})\s*,"
)
MODULOS_VALIDOS = {"A3", "A4", "A5", "A6", "permanente"}


def _excluido(ruta):
    relativa = ruta.relative_to(RAIZ).as_posix()
    return (
        "/migrations/" in relativa
        or "/tests/" in relativa
        or ruta.name == "excepciones_ambito.py"
        or "__pycache__" in relativa
    )


def consultas_encontradas():
    encontradas = Counter()
    for carpeta in CARPETAS:
        for ruta in sorted((RAIZ / carpeta).rglob("*.py")):
            if _excluido(ruta):
                continue
            for linea in ruta.read_text(encoding="utf-8").splitlines():
                if PATRON.search(linea):
                    encontradas[(ruta.relative_to(RAIZ).as_posix(), linea.strip())] += 1
    return encontradas


class TripwireDeAmbitoTests(SimpleTestCase):
    def test_toda_consulta_sin_ambito_esta_registrada(self):
        registradas = Counter((a, l) for a, l, _, _ in EXCEPCIONES)
        nuevas = consultas_encontradas() - registradas
        self.assertFalse(
            nuevas,
            "Consultas sin ámbito de negocio que no están en Pilapp/excepciones_ambito.py. "
            "Usá .del_negocio(negocio) o, si es una excepción justificada, registrala con su motivo:\n"
            f"{dict(nuevas)}",
        )

    def test_no_quedan_entradas_obsoletas(self):
        registradas = Counter((a, l) for a, l, _, _ in EXCEPCIONES)
        obsoletas = registradas - consultas_encontradas()
        self.assertFalse(obsoletas, f"Entradas que ya no existen en el código (borralas): {dict(obsoletas)}")

    def test_las_entradas_tienen_modulo_valido_y_las_permanentes_un_motivo(self):
        for archivo, linea, modulo, motivo in EXCEPCIONES:
            with self.subTest(archivo=archivo, linea=linea):
                self.assertIn(modulo, MODULOS_VALIDOS)
                if modulo == "permanente":
                    self.assertTrue(motivo.strip(), "Una excepción permanente exige justificación.")

    def test_un_modulo_cerrado_no_puede_tener_pendientes(self):
        pendientes = [e for e in EXCEPCIONES if e[2] in MODULOS_CERRADOS]
        self.assertFalse(pendientes, f"Módulos cerrados con consultas sin acotar: {pendientes}")

    def test_el_patron_detecta_los_casos_conocidos(self):
        for texto in ("Alumno.objects.filter(pk=1)", "x = Clase.objects.all()", "self.model.objects.get(pk=1)",
                      "get_object_or_404(Pago, pk=1)"):
            with self.subTest(texto=texto):
                self.assertTrue(PATRON.search(texto))
        for texto in ("Alumno.objects.del_negocio(n)", "Negocio.objects.all()", "MembresiaNegocio.objects.all()",
                      "get_object_or_404(Pago.objects.del_negocio(n), pk=1)"):
            with self.subTest(texto=texto):
                self.assertFalse(PATRON.search(texto))
