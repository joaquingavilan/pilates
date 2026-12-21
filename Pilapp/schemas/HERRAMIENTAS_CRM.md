# Herramientas de INNIA Agenda para el CRM

La API `/api/v1/` expone la agenda de cada negocio como herramientas (tools) para el
asistente de IA del CRM. Cada herramienta tiene su contrato en
`Pilapp/schemas/<herramienta>.json`: nombre, descripción para el modelo, método,
ruta y JSON Schema de los argumentos.

## Autenticación

Cada negocio tiene su propia credencial de tipo `api`. Se emite una vez y el token
se muestra solo en ese momento:

```bash
python manage.py crear_credencial --negocio <slug> --tipo api --nombre "CRM"
```

Todas las llamadas llevan el encabezado `Authorization: Bearer <token>`. El negocio
sale siempre de la credencial, nunca de los argumentos: con el token de un negocio
no se puede leer ni modificar otro.

## Catálogo

`GET /api/v1/herramientas/` devuelve todos los contratos juntos, listos para cargar
en el CRM.

| Herramienta | Ruta | Solo lectura | Obligatorios |
|---|---|---|---|
| `consultar_precios` | `GET /api/v1/precios/` | sí | — |
| `ubicacion_negocio` | `GET /api/v1/ubicacion/` | sí | — |
| `consultar_disponibilidad` | `GET /api/v1/disponibilidad/` | sí | `hora_minima` |
| `verificar_turno` | `GET /api/v1/disponibilidad/turno/` | sí | `dia`, `horario` |
| `identificar_cliente` | `POST /api/v1/clientes/identificar/` | sí | `telefono` |
| `consultar_mis_clases` | `POST /api/v1/clientes/clases/` | sí | `id_alumno` |
| `registrar_alumno` | `POST /api/v1/alumnos/` | no (alta) | `nombre`, `apellido`, `telefono`, `paquete`, `turnos` |
| `reservar_clase_ocasional` | `POST /api/v1/reservas/ocasional/` | no (alta) | `nombre`, `apellido`, `telefono`, `hora_turno` |
| `reprogramar_o_cancelar_clase` | `POST /api/v1/reservas/reprogramar/` | no (alta) | `id_alumno`, `id_clase_origen` |
| `renovar_paquete` | `POST /api/v1/paquetes/renovar/` | no (alta) | `id_alumno`, `tipo_paquete` |

En los `GET` los argumentos van como parámetros de la URL; en los `POST`, como
cuerpo JSON.

## Errores

| Código | Significado |
|---|---|
| 400 | Argumentos inválidos (`{"error", "campo"}`) o la operación no se pudo hacer (clase llena, turno inexistente). |
| 401 | Token ausente, inválido o desactivado. |
| 404 | El id pedido no existe en este negocio. |
| 405 | Método equivocado. |
| 409 | `Idempotency-Key` repetida con otro contenido, o la misma operación todavía en curso. |

## Idempotencia en las altas

Las herramientas que crean datos aceptan el encabezado `Idempotency-Key`. Conviene
mandar uno único por operación (por ejemplo, el id del mensaje de WhatsApp): un
reintento con la misma clave y el mismo contenido devuelve la respuesta original,
con el encabezado `Idempotent-Replayed: true`, sin repetir el alta.

Si no se manda clave, un reintento con exactamente el mismo contenido dentro de 10
minutos también devuelve la respuesta original. Un alta que falla no consume la
clave: se puede corregir y reintentar.

## Rutas anteriores

Las rutas que ya usa TuPilates (`/registrar_alumno/`, `/listar_precios_paquetes/`,
etc.) siguen funcionando igual.
