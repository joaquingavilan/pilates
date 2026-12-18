import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0019_asignar_agenda")]

    operations = [
        migrations.AlterField(model_name="persona", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="alumno", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="instructor", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="clase", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="alumnoclase", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="alumnoclaseocasional", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="reemplazodia", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="feriado", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddConstraint(
            model_name="feriado",
            constraint=models.UniqueConstraint(fields=("negocio", "fecha"), name="feriado_unico_por_negocio"),
        ),
        migrations.AddConstraint(
            model_name="reemplazodia",
            constraint=models.UniqueConstraint(fields=("negocio", "fecha"), name="reemplazo_unico_por_negocio"),
        ),
        migrations.DeleteModel(name="FeriadoAnterior"),
    ]
