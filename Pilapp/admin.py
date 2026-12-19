from django.contrib import admin
from .models import *

admin.site.register(Persona)
admin.site.register(Alumno)
admin.site.register(Instructor)
admin.site.register(Turno)
admin.site.register(Clase)
admin.site.register(Paquete)
admin.site.register(AlumnoPaquete)
admin.site.register(AlumnoClase)
admin.site.register(Pago)
admin.site.register(PagoAlumno)
admin.site.register(PagoInstructor)
admin.site.register(FacturaPago)
admin.site.register(AlumnoPaqueteTurno)
admin.site.register(Conversacion)
admin.site.register(HorarioDisponible)
from .models import Feriado

@admin.register(Feriado)
class FeriadoAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'descripcion')
    search_fields = ('fecha', 'descripcion')
admin.site.register(ReemplazoDia)


class MembresiaNegocioInline(admin.TabularInline):
    model = MembresiaNegocio
    extra = 0
    autocomplete_fields = ('usuario',)


@admin.register(Negocio)
class NegocioAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'slug', 'activo')
    search_fields = ('nombre', 'slug')
    inlines = [MembresiaNegocioInline]


@admin.register(MembresiaNegocio)
class MembresiaNegocioAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'negocio', 'activa', 'es_administrador')
    list_filter = ('negocio', 'activa')


@admin.register(CredencialAcceso)
class CredencialAccesoAdmin(admin.ModelAdmin):
    """Las credenciales se emiten con `manage.py crear_credencial` (el token se ve una sola vez).
    Acá solo se consultan y se revocan desmarcando "activa"."""
    list_display = ('nombre', 'negocio', 'tipo', 'prefijo', 'activa', 'creado_en', 'ultimo_uso_en')
    list_filter = ('negocio', 'tipo', 'activa')
    readonly_fields = ('negocio', 'tipo', 'prefijo', 'creado_en', 'ultimo_uso_en')
    fields = ('nombre', 'negocio', 'tipo', 'prefijo', 'activa', 'creado_en', 'ultimo_uso_en')

    def has_add_permission(self, request):
        return False
