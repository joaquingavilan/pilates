from django.db import migrations

# Turnos que la migración 0006 crea en toda base (son de TuPilates).
TURNOS_SEMILLA = {("Martes", "18:30"), ("Martes", "19:30"), ("Jueves", "18:30"), ("Jueves", "19:30")}

UBICACION_TUPILATES = {
    "direccion": "Avenida Blas Garay (Cuarta Proyectada) entre México y Paraguarí, Asunción. Barrio General Díaz.",
    "google_maps_url": "https://maps.app.goo.gl/xp4iYmajzRCujGpKA",
    "mensaje_ubicacion": (
        "Estamos sobre la avenida Blas Garay (Cuarta Proyectada), entre México y Paraguarí, Asunción. "
        "Barrio General Diaz. Google Maps: https://maps.app.goo.gl/xp4iYmajzRCujGpKA"
    ),
}


def _es_semilla(turno):
    return turno.disciplina == "MAT" and (turno.dia, turno.horario.strftime("%H:%M")) in TURNOS_SEMILLA


def asignar_a_tupilates(apps, schema_editor):
    """La configuración que hoy está fija en el código pasa a TuPilates:
    disciplinas Reformer y MAT con cupo 4, lunes a sábado, su ubicación, y
    sus turnos, horarios y paquetes. En una base nueva (sin negocio) los
    únicos datos son los turnos semilla de 0006, que se borran."""
    alias = schema_editor.connection.alias
    Negocio = apps.get_model("Pilapp", "Negocio")
    Disciplina = apps.get_model("Pilapp", "Disciplina")
    modelos = [apps.get_model("Pilapp", m) for m in ("Turno", "Paquete", "HorarioDisponible")]

    negocios = list(Negocio.objects.using(alias).all())
    if len(negocios) > 1:
        raise RuntimeError("Hay más de un negocio: no se puede saber a cuál asignar la configuración existente.")
    if not negocios:
        Turno = modelos[0]
        huerfanos = [t for t in Turno.objects.using(alias).all() if not _es_semilla(t)]
        otros = any(m.objects.using(alias).exists() for m in modelos[1:])
        if huerfanos or otros:
            raise RuntimeError("Hay turnos, paquetes u horarios sin negocio y no existe TuPilates.")
        Turno.objects.using(alias).all().delete()
        return

    negocio = negocios[0]
    for campo, valor in UBICACION_TUPILATES.items():
        setattr(negocio, campo, valor)
    negocio.dias_atencion = "0,1,2,3,4,5"
    negocio.save()

    nombres = ["Reformer", "MAT"]
    for nombre in modelos[0].objects.using(alias).values_list("disciplina", flat=True).distinct():
        if nombre and nombre not in nombres:
            nombres.append(nombre)
    for orden, nombre in enumerate(nombres, start=1):
        Disciplina.objects.using(alias).get_or_create(negocio=negocio, nombre=nombre, defaults={"cupo": 4, "orden": orden})

    for modelo in modelos:
        modelo.objects.using(alias).filter(negocio__isnull=True).update(negocio=negocio)


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0015_configuracion")]

    operations = [migrations.RunPython(asignar_a_tupilates, migrations.RunPython.noop)]
