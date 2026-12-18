"""Autenticación del panel, de la API del bot y de los links de profesores."""
import hmac
from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render

# Rutas del panel que no exigen sesión: los links de profesores llevan su propio token.
PANEL_PREFIJO = "/panel/"
PANEL_PUBLICO = ("/panel/profes/",)
PANEL_SELECTOR = "/panel/negocio/"
CLAVE_SESION_NEGOCIO = "negocio_activo_id"


def membresias_activas(usuario):
    """Membresías con las que el usuario puede operar hoy (membresía y negocio activos)."""
    from .models import MembresiaNegocio

    if not (getattr(usuario, "is_authenticated", False) and usuario.is_active):
        return MembresiaNegocio.objects.none()
    return (
        MembresiaNegocio.objects.filter(usuario=usuario, activa=True, negocio__activo=True)
        .select_related("negocio")
        .order_by("negocio__nombre", "negocio_id")
    )


def resolver_negocio(request, membresias):
    """Negocio activo de la petición, o None si hay que elegir.

    El id guardado en sesión es solo una pista: se revalida en cada petición
    contra las membresías vigentes y se descarta si ya no corresponde.
    """
    por_negocio = {m.negocio_id: m.negocio for m in membresias}
    elegido = request.session.get(CLAVE_SESION_NEGOCIO)
    if elegido in por_negocio:
        return por_negocio[elegido]
    request.session.pop(CLAVE_SESION_NEGOCIO, None)
    if len(membresias) == 1:
        return membresias[0].negocio
    return None


def seleccionar_negocio(request, negocio_id):
    """Fija el negocio activo si el usuario tiene acceso vigente. Devuelve el negocio o None."""
    try:
        negocio_id = int(negocio_id)
    except (TypeError, ValueError):
        return None
    for membresia in membresias_activas(request.user):
        if membresia.negocio_id == negocio_id:
            request.session[CLAVE_SESION_NEGOCIO] = negocio_id
            return membresia.negocio
    return None


class PanelLoginMiddleware:
    """Exige un usuario autenticado y activo en todo /panel/ salvo los links de profesores,
    y una membresía activa en un negocio activo: deja el negocio en `request.negocio`."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path.startswith(PANEL_PREFIJO) and not path.startswith(PANEL_PUBLICO):
            user = request.user
            if not (user.is_authenticated and user.is_active):
                return redirect_to_login(request.get_full_path())
            membresias = tuple(membresias_activas(user))
            if not membresias:
                request.session.pop(CLAVE_SESION_NEGOCIO, None)
                return render(request, "registration/sin_negocio.html", status=403)
            request.membresias = membresias
            request.negocio = resolver_negocio(request, membresias)
            if request.negocio is None and path != PANEL_SELECTOR:
                return redirect(PANEL_SELECTOR)
        elif path.startswith(PANEL_PUBLICO):
            # Los tokens de profesores todavía son globales (A6): atienden al único negocio activo.
            request.negocio = negocio_de_la_api()
            if request.negocio is None:
                return HttpResponse("Links de profesores sin negocio configurado.", status=503)
        return self.get_response(request)


def _iguales(a, b):
    return hmac.compare_digest(a.encode(), b.encode())


def negocio_de_la_api():
    """Hasta A6 la clave de la API es una sola y atiende al único negocio activo."""
    from .models import Negocio

    negocios = list(Negocio.objects.filter(activo=True)[:2])
    return negocios[0] if len(negocios) == 1 else None


def requiere_api_key(view):
    """La API del bot exige `Authorization: Bearer <DJANGO_API_KEY>`.

    Sin clave configurada responde 503: nunca queda abierta por omisión.
    Deja en `request.negocio` el negocio que atiende la API.
    """

    @wraps(view)
    def envoltura(request, *args, **kwargs):
        clave = settings.DJANGO_API_KEY
        if not clave:
            return JsonResponse({"error": "API no configurada"}, status=503)
        encabezado = request.headers.get("Authorization", "")
        tipo, _, recibido = encabezado.partition(" ")
        if tipo.lower() != "bearer" or not recibido or not _iguales(recibido.strip(), clave):
            return JsonResponse({"error": "No autorizado"}, status=401)
        request.negocio = negocio_de_la_api()
        if request.negocio is None:
            return JsonResponse({"error": "API sin negocio configurado"}, status=503)
        return view(request, *args, **kwargs)

    return envoltura


def es_token_profe(token):
    return any(_iguales(token, t) for t in settings.PROFES_TOKENS)


def es_token_reemplazo(token):
    return bool(settings.PROFES_TOKEN_REEMPLAZO) and _iguales(token, settings.PROFES_TOKEN_REEMPLAZO)
