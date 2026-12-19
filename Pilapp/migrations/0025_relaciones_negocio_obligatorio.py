import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0024_relaciones_por_negocio")]

    operations = [
        migrations.AlterField(model_name="relacionalumno", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
    ]
