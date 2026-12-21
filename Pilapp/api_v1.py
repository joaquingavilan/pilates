"""/api/v1/: las herramientas que INNIA Agenda expone al CRM, por negocio.

Cada herramienta tiene su contrato en `Pilapp/schemas/<herramienta>.json` (nombre,
descripción para el modelo de IA, método, ruta, JSON Schema de los argumentos y
respuesta): es lo que se carga como tool en el CRM. Esta capa:

- autentica con la credencial del negocio (`requiere_api_key`): el negocio sale
  SIEMPRE de la credencial, nunca de los argumentos;
- valida los argumentos contra el JSON Schema (sin dependencias nuevas: cubre
  el subconjunto que usan nuestros schemas);
- en las altas aplica idempotencia por `Idempotency-Key` (o, si no llega, por el
  contenido durante unos minutos), en la misma transacción que el alta;
- delega en la lógica existente del bot (Pilapp/views.py), que sigue sirviendo
  las rutas viejas como alias para TuPilates.
"""
import hashlib
import json
import re
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse, QueryDict
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from . import views
from .models import SolicitudIdempotente
from .seguridad import requiere_api_key

CARPETA_SCHEMAS = Path(__file__).resolve().parent / "schemas"
MINUTOS_IDEMPOTENCIA_AUTOMATICA = 10
MAXIMO_CLAVE = 200

# Orden del flujo típico de una conversación, y la lógica existente de cada herramienta.
HERRAMIENTAS = {
    "consultar_precios": views.listar_precios_paquetes,
    "ubicacion_negocio": views.obtener_ubicacion,
    "consultar_disponibilidad": views.verificar_turno_a_partir_de,
    "verificar_turno": views.verificar_turno,
    "identificar_cliente": views.obtener_id_alumno,
    "consultar_mis_clases": views.obtener_clases_agendadas,
    "registrar_alumno": views.registrar_alumno,
    "reservar_clase_ocasional": views.registrar_alumno_ocasional,
    "reprogramar_o_cancelar_clase": views.reprogramar_clase,
    "renovar_paquete": views.renovar_paquete,
}


@lru_cache(maxsize=None)
def contrato(nombre):
    return json.loads((CARPETA_SCHEMAS / f"{nombre}.json").read_text(encoding="utf-8"))


def catalogo():
    return [contrato(nombre) for nombre in HERRAMIENTAS]


# --- Validación (subconjunto de JSON Schema que usan nuestros contratos) ---

class ErrorValidacion(Exception):
    def __init__(self, detalle, campo=None):
        super().__init__(detalle)
        self.detalle, self.campo = detalle, campo


_TIPOS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


def _validar_valor(valor, esquema, campo):
    tipos = esquema.get("type")
    if tipos:
        tipos = tipos if isinstance(tipos, list) else [tipos]
        if not any(_TIPOS[t](valor) for t in tipos):
            raise ErrorValidacion(f'"{campo}" debe ser de tipo {" o ".join(tipos)}.', campo)
    if "enum" in esquema and valor not in esquema["enum"]:
        raise ErrorValidacion(f'"{campo}" debe ser uno de: {", ".join(map(str, esquema["enum"]))}.', campo)
    if isinstance(valor, str):
        if len(valor) < esquema.get("minLength", 0):
            raise ErrorValidacion(f'"{campo}" no puede estar vacío.' if not valor else f'"{campo}" es demasiado corto.', campo)
        if "maxLength" in esquema and len(valor) > esquema["maxLength"]:
            raise ErrorValidacion(f'"{campo}" no puede superar los {esquema["maxLength"]} caracteres.', campo)
        if "pattern" in esquema and not re.search(esquema["pattern"], valor):
            raise ErrorValidacion(f'"{campo}" no tiene el formato esperado.', campo)
    if _TIPOS["number"](valor):
        if "minimum" in esquema and valor < esquema["minimum"]:
            raise ErrorValidacion(f'"{campo}" debe ser al menos {esquema["minimum"]}.', campo)
        if "maximum" in esquema and valor > esquema["maximum"]:
            raise ErrorValidacion(f'"{campo}" no puede superar {esquema["maximum"]}.', campo)
    if isinstance(valor, list):
        if len(valor) < esquema.get("minItems", 0):
            raise ErrorValidacion(f'"{campo}" necesita al menos {esquema["minItems"]} elemento(s).', campo)
        if "maxItems" in esquema and len(valor) > esquema["maxItems"]:
            raise ErrorValidacion(f'"{campo}" admite como máximo {esquema["maxItems"]} elementos.', campo)
        for i, item in enumerate(valor):
            _validar_valor(item, esquema.get("items", {}), f"{campo}[{i}]")


def validar(esquema, datos):
    if not isinstance(datos, dict):
        raise ErrorValidacion("El cuerpo debe ser un objeto JSON.")
    propiedades = esquema.get("properties", {})
    if esquema.get("additionalProperties") is False:
        desconocidos = sorted(set(datos) - set(propiedades))
        if desconocidos:
            raise ErrorValidacion(f'Campo no permitido: "{desconocidos[0]}".', desconocidos[0])
    for campo in esquema.get("required", []):
        if datos.get(campo) in (None, ""):
            raise ErrorValidacion(f'Falta el campo "{campo}".', campo)
    for campo, valor in datos.items():
        _validar_valor(valor, propiedades[campo], campo)


def _desde_query(esquema, query):
    """Los GET llegan como texto: se convierten los enteros antes de validar."""
    datos = {}
    for campo, valor in query.items():
        tipo = esquema.get("properties", {}).get(campo, {}).get("type")
        if tipo == "integer" and re.fullmatch(r"-?\d+", valor):
            valor = int(valor)
        datos[campo] = valor
    return datos


# --- Ejecución sobre la lógica existente ---

def _llamar(funcion, request, datos, metodo):
    interna = HttpRequest()
    interna.method = metodo
    interna.negocio = request.negocio
    interna.META = {"CONTENT_TYPE": "application/json", "REMOTE_ADDR": request.META.get("REMOTE_ADDR", "")}
    if metodo == "GET":
        interna.GET = QueryDict(mutable=True)
        for campo, valor in datos.items():
            interna.GET[campo] = str(valor)
    else:
        interna._body = json.dumps(datos).encode()
    return funcion(interna)


def _json(respuesta):
    try:
        return json.loads(respuesta.content or b"{}")
    except ValueError:
        return {"respuesta": respuesta.content.decode(errors="replace")}


def _con_idempotencia(request, nombre, datos, ejecutar):
    cuerpo_hash = hashlib.sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()
    clave = request.headers.get("Idempotency-Key", "").strip()
    automatica = not clave
    if automatica:
        clave = f"auto:{nombre}:{cuerpo_hash}"
    elif len(clave) > MAXIMO_CLAVE:
        return JsonResponse({"error": f"Idempotency-Key no puede superar {MAXIMO_CLAVE} caracteres."}, status=400)

    with transaction.atomic():
        previas = SolicitudIdempotente.objects.del_negocio(request.negocio).select_for_update()
        previa = previas.filter(clave=clave).first()
        vencida = timezone.now() - timedelta(minutes=MINUTOS_IDEMPOTENCIA_AUTOMATICA)
        if previa is not None and previa.automatica and previa.creado_en < vencida:
            previa.delete()
            previa = None
        if previa is not None:
            if previa.cuerpo_hash != cuerpo_hash:
                return JsonResponse(
                    {"error": "Esta Idempotency-Key ya se usó con otro contenido. Usá una clave nueva por operación."},
                    status=409,
                )
            respuesta = JsonResponse(previa.respuesta_json, status=previa.estado_http)
            respuesta["Idempotent-Replayed"] = "true"
            return respuesta
        try:
            with transaction.atomic():
                fila = SolicitudIdempotente.objects.create(
                    negocio=request.negocio, clave=clave, cuerpo_hash=cuerpo_hash, automatica=automatica
                )
        except IntegrityError:
            # Otra petición con la misma clave terminó primero: se responde lo que ella grabó.
            transaction.set_rollback(True)
            return JsonResponse({"error": "Operación en curso con esta clave; reintentá en unos segundos."}, status=409)
        respuesta = ejecutar()
        if 200 <= respuesta.status_code < 300:
            fila.respuesta_json, fila.estado_http = _json(respuesta), respuesta.status_code
            fila.save(update_fields=["respuesta_json", "estado_http"])
        else:
            # Un alta que falla no deja nada: ni datos a medias ni la clave usada.
            transaction.set_rollback(True)
        return respuesta


def _vista(nombre):
    funcion = HERRAMIENTAS[nombre]

    @csrf_exempt
    @requiere_api_key
    def vista(request):
        c = contrato(nombre)
        if request.method != c["method"]:
            return JsonResponse({"error": f"Método no permitido: usá {c['method']}."}, status=405)
        esquema = c["parameters"]
        if request.method == "GET":
            datos = _desde_query(esquema, request.GET)
        else:
            try:
                datos = json.loads(request.body or b"{}")
            except ValueError:
                return JsonResponse({"error": "El cuerpo no es JSON válido."}, status=400)
        try:
            validar(esquema, datos)
        except ErrorValidacion as e:
            return JsonResponse({"error": e.detalle, "campo": e.campo}, status=400)
        metodo_interno = "GET" if funcion is views.listar_precios_paquetes else "POST"
        ejecutar = lambda: _llamar(funcion, request, datos, metodo_interno)
        if c["solo_lectura"]:
            return ejecutar()
        return _con_idempotencia(request, nombre, datos, ejecutar)

    vista.herramienta = nombre
    return vista


VISTAS = {nombre: _vista(nombre) for nombre in HERRAMIENTAS}


@csrf_exempt
@requiere_api_key
def herramientas(request):
    """GET /api/v1/herramientas/: el catálogo completo, para cargarlo en el CRM."""
    if request.method != "GET":
        return JsonResponse({"error": "Método no permitido: usá GET."}, status=405)
    return JsonResponse({"negocio": request.negocio.nombre, "herramientas": catalogo()})
