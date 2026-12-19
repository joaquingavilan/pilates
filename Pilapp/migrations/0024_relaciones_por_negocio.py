import django.db.models.deletion
from django.db import migrations, models


def asegurar_tabla(apps, schema_editor):
    """La 0002 registró RelacionAlumno solo en el estado de Django y nunca creó su
    tabla. Si la base no la tiene (por ejemplo una base nueva), se crea ahora."""
    tabla = apps.get_model("Pilapp", "RelacionAlumno")._meta.db_table
    if tabla not in schema_editor.connection.introspection.table_names():
        schema_editor.create_model(apps.get_model("Pilapp", "RelacionAlumno"))


def asignar(apps, schema_editor):
    """Cada relación es del negocio de sus alumnos. La tabla pudo haberse creado a
    mano sin claves foráneas: una relación cuyo alumno ya no existe no tiene a quién
    pertenecer y se borra."""
    alias = schema_editor.connection.alias
    RelacionAlumno = apps.get_model("Pilapp", "RelacionAlumno")
    negocio_de = dict(apps.get_model("Pilapp", "Alumno").objects.using(alias).values_list("id_alumno", "negocio_id"))
    pendientes = RelacionAlumno.objects.using(alias).filter(negocio__isnull=True)
    for pk, alumno_1, alumno_2 in pendientes.values_list("pk", "id_alumno_1_id", "id_alumno_2_id"):
        negocio_1, negocio_2 = negocio_de.get(alumno_1), negocio_de.get(alumno_2)
        if negocio_1 is None or negocio_2 is None:
            RelacionAlumno.objects.using(alias).filter(pk=pk).delete()
        elif negocio_1 != negocio_2:
            raise RuntimeError(f"La relación {pk} une alumnos de negocios distintos.")
        else:
            RelacionAlumno.objects.using(alias).filter(pk=pk).update(negocio_id=negocio_1)

class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0023_administracion_negocio_obligatorio")]

    operations = [
        migrations.RunPython(asegurar_tabla, migrations.RunPython.noop),
        migrations.AddField(model_name="relacionalumno", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.RunPython(asignar, migrations.RunPython.noop),
    ]
