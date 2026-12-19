from django.db import migrations

MODELOS = ("AlumnoPaquete", "AlumnoPaqueteTurno", "Pago", "PagoAlumno",
           "PagoInstructor", "FacturaPago", "ClienteProspecto", "ExAlumno",
           "HonorarioInstructor", "Producto", "MovimientoProducto", "Gasto")


def asignar(apps, schema_editor):
    """Paquetes de alumnos, pagos, honorarios, inventario, gastos, ex alumnos y
    prospectos existentes son de TuPilates, el único negocio."""
    alias = schema_editor.connection.alias
    Negocio = apps.get_model("Pilapp", "Negocio")
    modelos = [apps.get_model("Pilapp", m) for m in MODELOS]
    if not any(m.objects.using(alias).filter(negocio__isnull=True).exists() for m in modelos):
        return
    negocios = list(Negocio.objects.using(alias).all())
    if len(negocios) != 1:
        raise RuntimeError(f"Hay datos de administración sin negocio y {len(negocios)} negocios: no se puede saber a cuál asignarlos.")
    for modelo in modelos:
        modelo.objects.using(alias).filter(negocio__isnull=True).update(negocio=negocios[0])


class Migration(migrations.Migration):
    dependencies = [("Pilapp", "0021_administracion_por_negocio")]

    operations = [migrations.RunPython(asignar, migrations.RunPython.noop)]
