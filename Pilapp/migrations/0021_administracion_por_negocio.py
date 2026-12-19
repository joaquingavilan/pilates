import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0020_agenda_negocio_obligatorio")]

    operations = [
        migrations.AddField(model_name="alumnopaquete", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="alumnopaqueteturno", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="pago", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="pagoalumno", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="pagoinstructor", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="facturapago", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="clienteprospecto", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="exalumno", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="honorarioinstructor", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="producto", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="movimientoproducto", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
        migrations.AddField(model_name="gasto", name="negocio", field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="Pilapp.negocio")),
    ]
