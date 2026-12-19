import django.db.models.deletion
from django.db import migrations, models


def asegurar_tabla(apps, schema_editor):
    """La 0002 registró RelacionAlumno solo en el estado de Django y nunca creó su
    tabla. Si la base no la tiene (por ejemplo una base nueva), se crea ahora."""
    tabla = apps.get_model("Pilapp", "RelacionAlumno")._meta.db_table
    if tabla not in schema_editor.connection.introspection.table_names():
        schema_editor.create_model(apps.get_model("Pilapp", "RelacionAlumno"))


def asignar(apps, schema_editor):
    """Cada relación es del negocio de sus alumnos."""
    alias = schema_editor.connection.alias
    RelacionAlumno = apps.get_model("Pilapp", "RelacionAlumno")
    for relacion in RelacionAlumno.objects.using(alias).filter(negocio__isnull=True).select_related("id_alumno_1", "id_alumno_2"):
        if relacion.id_alumno_1.negocio_id != relacion.id_alumno_2.negocio_id:
            raise RuntimeError(f"La relación {relacion.pk} une alumnos de negocios distintos.")
        relacion.negocio_id = relacion.id_alumno_1.negocio_id
        relacion.save(update_fields=["negocio"])


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0023_administracion_negocio_obligatorio")]

    operations = [
        migrations.RunPython(asegurar_tabla, migrations.RunPython.noop),
        migrations.AddField(model_name="relacionalumno", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.RunPython(asignar, migrations.RunPython.noop),
    ]
