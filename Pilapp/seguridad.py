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
            # El token del link define el negocio; un token desconocido no entra.
            token = path[len(PANEL_PUBLICO[0]):].split("/", 1)[0]
            request.negocio, request.tipo_acceso_profes = acceso_de_profes(token)
            if request.negocio is None:
                return HttpResponse("Acceso denegado. Token inválido.", status=403)
        return self.get_response(request)


def _iguales(a, b):
    return hmac.compare_digest(a.encode(), b.encode())


def negocio_legado():
    """El negocio que atienden las claves de entorno (DJANGO_API_KEY, PROFES_TOKENS):
    TuPilates, que las usa desde antes de las credenciales por negocio. Si el slug
    configurado no existe y hay un solo negocio activo, ese."""
    from .models import Negocio

    negocio = Negocio.objects.filter(activo=True, slug=settings.NEGOCIO_LEGADO_SLUG).first()
    if negocio is None:
        negocios = list(Negocio.objects.filter(activo=True)[:2])
        negocio = negocios[0] if len(negocios) == 1 else None
    return negocio


def _token_bearer(request):
    tipo, _, recibido = request.headers.get("Authorization", "").partition(" ")
    return recibido.strip() if tipo.lower() == "bearer" else ""


def negocio_de_la_api(request):
    """Negocio que atiende una llamada a la API: el de su credencial o, con la clave
    heredada (o sin clave, en rutas públicas), el negocio heredado."""
    from .models import CredencialAcceso

    credencial = CredencialAcceso.autenticar(_token_bearer(request), [CredencialAcceso.API])
    return credencial.negocio if credencial else negocio_legado()


def requiere_api_key(view):
    """La API del bot exige `Authorization: Bearer <token>`: el de una credencial de
    tipo API (atiende a su negocio) o la clave heredada DJANGO_API_KEY (atiende al
    negocio heredado). Sin ninguna configurada responde 503: nunca queda abierta.
    Deja en `request.negocio` el negocio que atiende la API.
    """
    from .models import CredencialAcceso

    @wraps(view)
    def envoltura(request, *args, **kwargs):
        recibido = _token_bearer(request)
        credencial = CredencialAcceso.autenticar(recibido, [CredencialAcceso.API])
        if credencial is not None:
            request.negocio = credencial.negocio
            return view(request, *args, **kwargs)
        clave = settings.DJANGO_API_KEY
        if not clave and not CredencialAcceso.objects.filter(tipo=CredencialAcceso.API, activa=True).exists():
            return JsonResponse({"error": "API no configurada"}, status=503)
        if not clave or not recibido or not _iguales(recibido, clave):
            return JsonResponse({"error": "No autorizado"}, status=401)
        request.negocio = negocio_legado()
        if request.negocio is None:
            return JsonResponse({"error": "API sin negocio configurado"}, status=503)
        return view(request, *args, **kwargs)

    return envoltura


def acceso_de_profes(token):
    """(negocio, tipo) de un token de link de profesoras: "profes" o "reemplazo".
    Primero las credenciales por negocio; después los tokens heredados del entorno,
    que atienden al negocio heredado. (None, None) si no vale."""
    from .models import CredencialAcceso

    credencial = CredencialAcceso.autenticar(token, [CredencialAcceso.PROFES, CredencialAcceso.REEMPLAZO])
    if credencial is not None:
        return credencial.negocio, credencial.tipo
    if token and any(_iguales(token, t) for t in settings.PROFES_TOKENS):
        tipo = CredencialAcceso.PROFES
    elif token and settings.PROFES_TOKEN_REEMPLAZO and _iguales(token, settings.PROFES_TOKEN_REEMPLAZO):
        tipo = CredencialAcceso.REEMPLAZO
    else:
        return None, None
    negocio = negocio_legado()
    return (negocio, tipo) if negocio else (None, None)


def es_token_profe(token):
    return acceso_de_profes(token)[1] == "profes"


def es_token_reemplazo(token):
    return acceso_de_profes(token)[1] == "reemplazo"
