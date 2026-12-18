import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("Pilapp", "0017_negocio_obligatorio"),
        # RenameModel renombra su ContentType: necesita el esquema actual de contenttypes.
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.AddField(model_name="persona", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="alumno", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="instructor", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="clase", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="alumnoclase", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="alumnoclaseocasional", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="reemplazodia", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(
            model_name="reemplazodia",
            name="fecha",
            field=models.DateField(verbose_name="Fecha habilitada"),
        ),
        # El feriado era único por fecha en todo el sistema (la fecha era la PK).
        # Pasa a ser por negocio: tabla nueva con id y la vieja se copia y se borra.
        migrations.RenameModel(old_name="Feriado", new_name="FeriadoAnterior"),
        migrations.CreateModel(
            name="Feriado",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fecha", models.DateField()),
                ("descripcion", models.CharField(blank=True, max_length=200, null=True)),
                ("negocio", models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
            ],
        ),
    ]
