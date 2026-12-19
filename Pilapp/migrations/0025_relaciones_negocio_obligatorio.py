import django.db.models.deletion
from importlib import import_module

from django.db import migrations, models

asignar = import_module("Pilapp.migrations.0024_relaciones_por_negocio").asignar


def asignar_pendientes(apps, schema_editor):
    """Repite la asignación de 0024, que en una tabla creada a mano podía dejar
    relaciones huérfanas sin negocio. Las restricciones se verifican al momento para
    que el ALTER siguiente no choque con eventos pendientes de Postgres."""
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    asignar(apps, schema_editor)


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0024_relaciones_por_negocio")]

    operations = [
        migrations.RunPython(asignar_pendientes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="relacionalumno",
            name="negocio",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio"),
        ),
    ]
