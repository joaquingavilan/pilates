"""Autenticación del panel, de la API del bot y de los links de profesores."""
import hmac
from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import JsonResponse

# Rutas del panel que no exigen sesión: los links de profesores llevan su propio token.
PANEL_PREFIJO = "/panel/"
PANEL_PUBLICO = ("/panel/profes/",)


class PanelLoginMiddleware:
    """Exige un usuario autenticado y activo en todo /panel/ salvo los links de profesores."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path.startswith(PANEL_PREFIJO) and not path.startswith(PANEL_PUBLICO):
            user = request.user
            if not (user.is_authenticated and user.is_active):
                return redirect_to_login(request.get_full_path())
        return self.get_response(request)


def _iguales(a, b):
    return hmac.compare_digest(a.encode(), b.encode())


def requiere_api_key(view):
    """La API del bot exige `Authorization: Bearer <DJANGO_API_KEY>`.

    Sin clave configurada responde 503: nunca queda abierta por omisión.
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
        return view(request, *args, **kwargs)

    return envoltura


def es_token_profe(token):
    return any(_iguales(token, t) for t in settings.PROFES_TOKENS)


def es_token_reemplazo(token):
    return bool(settings.PROFES_TOKEN_REEMPLAZO) and _iguales(token, settings.PROFES_TOKEN_REEMPLAZO)
