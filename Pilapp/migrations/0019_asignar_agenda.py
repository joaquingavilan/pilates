from django.db import migrations

MODELOS = ("Persona", "Alumno", "Instructor", "Clase",
           "AlumnoClase", "AlumnoClaseOcasional", "ReemplazoDia")


def asignar(apps, schema_editor):
    """Todo lo existente es de TuPilates, el único negocio."""
    alias = schema_editor.connection.alias
    Negocio = apps.get_model("Pilapp", "Negocio")
    FeriadoAnterior = apps.get_model("Pilapp", "FeriadoAnterior")
    Feriado = apps.get_model("Pilapp", "Feriado")
    modelos = [apps.get_model("Pilapp", m) for m in MODELOS]

    hay_datos = FeriadoAnterior.objects.using(alias).exists() or any(
        m.objects.using(alias).filter(negocio__isnull=True).exists() for m in modelos)
    if not hay_datos:
        return
    negocios = list(Negocio.objects.using(alias).all())
    if len(negocios) != 1:
        raise RuntimeError(f"Hay datos de agenda sin negocio y {len(negocios)} negocios: no se puede saber a cuál asignarlos.")
    negocio = negocios[0]
    for modelo in modelos:
        modelo.objects.using(alias).filter(negocio__isnull=True).update(negocio=negocio)
    Feriado.objects.using(alias).bulk_create(
        Feriado(negocio=negocio, fecha=f.fecha, descripcion=f.descripcion)
        for f in FeriadoAnterior.objects.using(alias).all())


def revertir(apps, schema_editor):
    alias = schema_editor.connection.alias
    FeriadoAnterior = apps.get_model("Pilapp", "FeriadoAnterior")
    Feriado = apps.get_model("Pilapp", "Feriado")
    for f in Feriado.objects.using(alias).all():
        FeriadoAnterior.objects.using(alias).update_or_create(fecha=f.fecha, defaults={"descripcion": f.descripcion})
    Feriado.objects.using(alias).all().delete()


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0018_agenda_por_negocio")]

    operations = [migrations.RunPython(asignar, revertir)]
