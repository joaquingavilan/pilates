import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0022_asignar_administracion")]

    operations = [
        migrations.AlterField(model_name="alumnopaquete", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="alumnopaqueteturno", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="pago", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="pagoalumno", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="pagoinstructor", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="facturapago", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="clienteprospecto", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="exalumno", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="honorarioinstructor", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="producto", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="movimientoproducto", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AlterField(model_name="gasto", name="negocio", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
    ]
