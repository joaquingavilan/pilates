"""A5: paquetes de alumnos, pagos, honorarios, inventario, gastos, ex alumnos y prospectos por negocio."""
from datetime import date

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from Pilapp.models import (
    AlumnoPaquete, AlumnoPaqueteTurno, ClienteProspecto, ExAlumno, FacturaPago, Gasto, HonorarioInstructor,
    MovimientoProducto, Negocio, Pago, PagoAlumno, PagoInstructor, Paquete, Producto,
)
from Pilapp.tests.base import dar_membresia, negocio_de_prueba
from Pilapp.tests.test_agenda_por_negocio import estudio

HOY = date(2027, 1, 4)


def administracion(negocio, prefijo, agenda):
    """Pagos, inventario, gastos, honorarios, ex alumnos y prospectos de un negocio."""
    paquete = AlumnoPaquete.objects.get(id_alumno=agenda["alumno"])
    AlumnoPaqueteTurno.objects.create(id_alumno_paquete=paquete, id_turno=agenda["turno"])
    pago = Pago.objects.create(negocio=negocio, fecha=HOY, monto=1000, nro_pago=f"{prefijo}-1", estado="pagado", metodo_pago="efectivo")
    pago_alumno = PagoAlumno.objects.create(id_pago=pago, id_alumno=agenda["alumno"], id_alumno_paquete=paquete,
                                            nombre_alumno=f"{prefijo}Alumna X")
    producto = Producto.objects.create(negocio=negocio, nombre=f"{prefijo}Producto", stock_actual=5)
    movimiento = MovimientoProducto.objects.create(producto=producto, tipo="venta", cantidad=1, fecha=HOY)
    return {
        "paquete": paquete, "pago": pago, "pago_alumno": pago_alumno, "producto": producto, "movimiento": movimiento,
        "gasto": Gasto.objects.create(negocio=negocio, fecha=HOY, descripcion=f"{prefijo}Gasto", monto=10),
        "honorario": HonorarioInstructor.objects.create(negocio=negocio, nombre_profesora=f"{prefijo}Honorario", fecha=HOY, turno="mañana"),
        "ex": ExAlumno.objects.create(negocio=negocio, nombre=f"{prefijo}Ex", apellido="X"),
        "prospecto": ClienteProspecto.objects.create(negocio=negocio, telefono="1", nombre=f"{prefijo}Prospecto", estado="nuevo"),
    }


@override_settings(MULTIEMPRESA_HABILITADO=True)
class HerenciaAdministracionTests(TestCase):
    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5")
        self.ea, self.eb = estudio(self.a, "A"), estudio(self.b, "B")
        self.xa = administracion(self.a, "A", self.ea)

    def test_los_hijos_heredan_el_negocio(self):
        pago_instructor = PagoInstructor.objects.create(id_pago=self.xa["pago"], id_instructor=self.ea["profe"])
        factura = FacturaPago.objects.create(id_pago=self.xa["pago"], fecha=HOY, identificador="F", razon_social="X", ruc="1")
        for objeto in (self.xa["paquete"], self.xa["pago_alumno"], self.xa["movimiento"], pago_instructor, factura,
                       AlumnoPaqueteTurno.objects.get(id_alumno_paquete=self.xa["paquete"])):
            with self.subTest(modelo=type(objeto).__name__):
                self.assertEqual(objeto.negocio, self.a)

    def test_no_se_mezclan_negocios(self):
        paquete_b = Paquete.objects.create(negocio=self.b, cantidad_clases=4, costo=1)
        casos = {
            "paquete de otro negocio": lambda: AlumnoPaquete.objects.create(
                id_alumno=self.ea["alumno"], id_paquete=paquete_b, estado="activo"),
            "turno de otro negocio": lambda: AlumnoPaqueteTurno.objects.create(
                id_alumno_paquete=self.xa["paquete"], id_turno=self.eb["turno"]),
            "pago de otro negocio": lambda: PagoAlumno.objects.create(id_pago=self.xa["pago"], id_alumno=self.eb["alumno"]),
            "instructora de otro negocio": lambda: PagoInstructor.objects.create(
                id_pago=self.xa["pago"], id_instructor=self.eb["profe"]),
            "alumno de otro negocio": lambda: MovimientoProducto.objects.create(
                producto=self.xa["producto"], tipo="venta", id_alumno=self.eb["alumno"]),
            "clase de otro negocio": lambda: self.ea["inscripcion"].__class__.objects.create(
                id_alumno_paquete=self.xa["paquete"], id_clase=self.eb["clase"], estado="pendiente"),
        }
        for nombre, crear in casos.items():
            with self.subTest(nombre):
                with self.assertRaises(ValidationError):
                    crear()


@override_settings(MULTIEMPRESA_HABILITADO=True)
class PanelAdministracionAisladoTests(TestCase):
    """Con membresía en A, la administración de B no se ve ni se toca."""

    def setUp(self):
        self.a = negocio_de_prueba()
        self.b = Negocio.objects.create(nombre="Otro", slug="otro", dias_atencion="0,1,2,3,4,5")
        self.ea, self.eb = estudio(self.a, "A"), estudio(self.b, "B")
        self.xa, self.xb = administracion(self.a, "A", self.ea), administracion(self.b, "B", self.eb)
        usuario = User.objects.create_user("ana", password="una-clave-larga-1")
        dar_membresia(usuario, self.a, es_administrador=True)
        self.client.force_login(usuario)

    def test_listados_solo_muestran_el_negocio_activo(self):
        casos = {
            "/panel/inventario/": "Producto",
            "/panel/gastos/?mes=2027-01": "Gasto",
            "/panel/ex-alumnos/": "Ex",
            "/panel/prospectos/": "Prospecto",
            "/panel/honorarios/resumen/?mes=2027-01": "Honorario",
            "/panel/vencimientos/?filtro_estado=todos": "Alumna",
        }
        for url, texto in casos.items():
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200)
                contenido = r.content.decode().upper()
                self.assertIn(f"A{texto}".upper(), contenido)
                self.assertNotIn(f"B{texto}".upper(), contenido)

    def test_los_ids_de_otro_negocio_dan_404(self):
        xb = self.xb
        alumno_a = self.ea["alumno"].pk
        for url, datos in ((f"/panel/inventario/{xb['producto'].pk}/editar/", {"nombre": "x"}),
                           (f"/panel/alumnos/{alumno_a}/paquete/{xb['paquete'].pk}/editar/", {"estado": "expirado"}),
                           (f"/panel/inventario/{xb['producto'].pk}/eliminar/", {}),
                           (f"/panel/inventario/movimiento/{xb['movimiento'].pk}/eliminar/", {}),
                           (f"/panel/gastos/{xb['gasto'].pk}/eliminar/", {}),
                           ("/panel/inventario/stock/agregar/", {"id_producto": xb["producto"].pk, "cantidad": "3"}),
                           (f"/panel/alumnos/{alumno_a}/paquete/{xb['paquete'].pk}/eliminar/", {})):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, datos).status_code, 404)

    def test_nada_de_otro_negocio_se_modifica_ni_se_borra(self):
        xb = self.xb
        self.client.post(f"/panel/pagos/{xb['pago'].pk}/eliminar/")
        self.client.post(f"/panel/pagos/{xb['pago'].pk}/factura/", {"tiene_factura": "on"})
        self.client.post("/panel/honorarios/eliminar/", {"id_honorario": xb["honorario"].pk})
        self.client.post(f"/panel/gastos/{xb['gasto'].pk}/editar/", {"descripcion": "cambiado", "monto": "1"})
        self.client.post("/panel/inventario/stock/agregar/", {"id_producto": xb["producto"].pk, "cantidad": "3"})
        for objeto in (xb["pago"], xb["honorario"], xb["gasto"], xb["producto"], xb["movimiento"], xb["paquete"]):
            with self.subTest(modelo=type(objeto).__name__):
                self.assertTrue(type(objeto).objects.filter(pk=objeto.pk).exists())
        xb["gasto"].refresh_from_db()
        xb["producto"].refresh_from_db()
        self.assertEqual((xb["gasto"].descripcion, xb["producto"].stock_actual), ("BGasto", 5))

    def test_lo_que_se_registra_queda_en_el_negocio_activo(self):
        self.client.post("/panel/gastos/registrar/", {"fecha": "2027-01-04", "descripcion": "Nuevo gasto", "monto": "500"})
        self.client.post("/panel/inventario/crear/", {"nombre": "Nuevo producto", "precio_venta": "100", "stock_actual": "2"})
        self.assertEqual(Gasto.objects.get(descripcion="Nuevo gasto").negocio, self.a)
        producto = Producto.objects.get(nombre="Nuevo producto")
        self.assertEqual(producto.negocio, self.a)
        self.assertFalse(MovimientoProducto.objects.filter(producto=producto).exclude(negocio=self.a).exists())
