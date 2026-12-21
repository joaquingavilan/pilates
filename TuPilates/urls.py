from django.contrib import admin
from django.urls import path
from Pilapp.views import *
from django.urls import include
from django.shortcuts import redirect
from django.contrib.auth import views as auth_views
from Pilapp.seguridad import requiere_api_key
from Pilapp import api_v1

urlpatterns = [
    path('', lambda request: redirect('panel_dashboard')),  # Redirige / a /panel/
    path('admin/', admin.site.urls),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('registrar_alumno/', requiere_api_key(registrar_alumno), name='registrar_alumno'),
    path('actualizar_ruc/', requiere_api_key(actualizar_ruc), name='actualizar_ruc'),
    path('verificar_turno/', requiere_api_key(verificar_turno), name='verificar_turno'),
    path('guardar_registro_personalizado/', requiere_api_key(guardar_registro_personalizado), name='guardar_registro_personalizado'), #ready
    path('verificar_clase_hoy/', requiere_api_key(verificar_clase_hoy), name='verificar_clase_hoy'), #lista
    path('registrar_alumno_ocasional/', requiere_api_key(registrar_alumno_ocasional), name='registrar_alumno_ocasional'),
    path('verificar_turno_a_partir_de/', requiere_api_key(verificar_turno_a_partir_de), name='verificar_turno_a_partir_de'), #listo
    path('verificar_turno_manana/', requiere_api_key(verificar_turno_manana), name='verificar_turno_manana'), #done
    path('verificar_turno_antes_de/', requiere_api_key(verificar_turno_antes_de), name='verificar_turno_antes_de'), #creado
    path('listar_precios_paquetes/', requiere_api_key(listar_precios_paquetes), name='listar_precios_paquetes'), #done
    path('obtener_alumnos_turno/', requiere_api_key(obtener_alumnos_turno), name='obtener_alumnos_turno'), #listo
    path('obtener_alumnos_dia/', requiere_api_key(obtener_alumnos_dia), name='obtener_alumnos_dia'), #done
    path('obtener_alumnos_clase/', requiere_api_key(obtener_alumnos_clase), name='obtener_alumnos_clase'), #yeeesh
    path('obtener_id_alumno/', requiere_api_key(obtener_id_alumno), name='obtener_id_alumno'), #ready
    path('registrar_asistencias/', requiere_api_key(registrar_asistencias), name='registrar_asistencias'),
    path('obtener_clases_agendadas/', requiere_api_key(obtener_clases_agendadas), name='obtener_clases_agendadas'), #donezo
    path('reprogramar_clase/', requiere_api_key(reprogramar_clase), name='reprogramar_clase'),
    path('panel/', include('Pilapp.urls_panel')),
    path('registrar_pago/', requiere_api_key(registrar_pago), name='registrar_pago'),
    path('renovar_paquete/', requiere_api_key(renovar_paquete), name='renovar_paquete'),
    path("relacionar_alumnos/", requiere_api_key(relacionar_alumnos), name="relacionar_alumnos"),    
    path("obtener_relacionados/", requiere_api_key(obtener_relacionados), name="obtener_relacionados"),
    path('cambiar_turnos_paquete/', requiere_api_key(cambiar_turnos_paquete), name='cambiar_turnos_paquete'),
    path('obtener_ubicacion/', obtener_ubicacion, name='obtener_ubicacion'),
    path('api/v1/sucursales/ubicacion/', obtener_ubicacion, name='api_v1_ubicacion'),
    path('api/v1/herramientas/', api_v1.herramientas, name='api_v1_herramientas'),
] + [
    path(api_v1.contrato(nombre)['path'].lstrip('/'), vista, name=f'api_v1_{nombre}')
    for nombre, vista in api_v1.VISTAS.items()
]
