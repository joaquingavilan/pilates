"""Caracterización: alta de alumnos, ocasionales, identificación, reprogramación, pagos y renovación."""
from datetime import date, timedelta

from Pilapp.models import (
    Alumno, AlumnoClase, AlumnoClaseOcasional, AlumnoPaquete, AlumnoPaqueteTurno,
    Clase, Feriado, Pago, PagoAlumno, Persona,
)
from Pilapp.tests.base import LUNES, MARTES, BaseAPITest


class RegistrarAlumnoTests(BaseAPITest):
    def datos(self, **extra):
        base = {
            "nombre": "Maria", "apellido": "Gomez", "telefono": "0981111111",
            "paquete": 4, "turnos": ["Lunes 18:00"], "fecha_inicio": str(LUNES),
        }
        base.update(extra)
        return base

    def test_crea_alumno_paquete_y_clases_semanales(self):
        r = self.post("/registrar_alumno/", self.datos())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"message": "Alumno registrado exitosamente"})
        alumno = Alumno.objects.get(id_persona__telefono="0981111111")
        self.assertEqual(alumno.estado, "regular")
        ap = AlumnoPaquete.objects.get(id_alumno=alumno)
        self.assertEqual((ap.estado, ap.estado_pago, ap.fecha_inicio), ("activo", "pendiente", LUNES))
        self.assertTrue(AlumnoPaqueteTurno.objects.filter(id_alumno_paquete=ap, id_turno=self.lunes_18).exists())
        fechas = sorted(AlumnoClase.objects.filter(id_alumno_paquete=ap).values_list("id_clase__fecha", flat=True))
        self.assertEqual(fechas, [LUNES + timedelta(weeks=i) for i in range(4)])
        # Las clases que no existían se crean y llevan el conteo de inscriptos.
        self.assertEqual(Clase.objects.get(id_turno=self.lunes_18, fecha=LUNES).total_inscriptos, 1)

    def test_reparte_el_paquete_entre_turnos(self):
        self.post("/registrar_alumno/", self.datos(paquete=8, turnos=["Lunes 18:00", "Martes 18:00"]))
        clases = AlumnoClase.objects.all()
        self.assertEqual(clases.filter(id_clase__id_turno=self.lunes_18).count(), 4)
        self.assertEqual(clases.filter(id_clase__id_turno=self.martes_18).count(), 4)

    def test_acepta_id_de_turno_desde_el_panel_y_disciplina_mat(self):
        r = self.post("/registrar_alumno/", self.datos(turnos=[str(self.lunes_18.id_turno)]))
        self.assertEqual(r.status_code, 200)
        r = self.post("/registrar_alumno/", self.datos(telefono="0982", turnos=["Lunes 19:00 Mat"]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(AlumnoClase.objects.filter(id_clase__id_turno=self.lunes_19_mat).count(), 4)

    def test_saltea_feriados(self):
        Feriado.objects.create(negocio=self.negocio, fecha=LUNES + timedelta(weeks=1))
        self.post("/registrar_alumno/", self.datos())
        fechas = sorted(AlumnoClase.objects.values_list("id_clase__fecha", flat=True))
        self.assertEqual(fechas, [LUNES, LUNES + timedelta(weeks=2), LUNES + timedelta(weeks=3), LUNES + timedelta(weeks=4)])

    def test_turno_completo_no_registra_nada(self):
        self.llenar_turno(self.lunes_18)
        personas = Persona.objects.count()
        r = self.post("/registrar_alumno/", self.datos())
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya tiene su cupo general completo", r.json()["error"])
        self.assertEqual(Persona.objects.count(), personas)

    def test_clase_llena_en_una_fecha(self):
        self.llenar_clase(self.crear_clase(self.lunes_18, LUNES))
        r = self.post("/registrar_alumno/", self.datos())
        self.assertEqual(r.status_code, 400)
        self.assertIn(f"La clase del {LUNES} a las 18:00:00 ya está llena.", r.json()["error"])
        self.assertFalse(Alumno.objects.filter(id_persona__telefono="0981111111").exists())

    def test_turno_y_paquete_inexistentes(self):
        r = self.post("/registrar_alumno/", self.datos(paquete=5, turnos=["Domingo 10:00"]))
        error = r.json()["error"]
        self.assertIn("El turno Domingo 10:00 no existe.", error)
        self.assertIn("Paquete con 5 clases no existe.", error)


class OcasionalTests(BaseAPITest):
    def datos(self, **extra):
        base = {"nombre": "Lu", "apellido": "Paz", "telefono": "0983", "hora_turno": "18:00", "fecha": str(LUNES)}
        base.update(extra)
        return base

    def test_reserva_en_clase_existente_deduciendo_el_dia(self):
        clase = self.crear_clase(self.lunes_18, LUNES)
        r = self.post("/registrar_alumno_ocasional/", self.datos())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["turno"], "Lunes 18:00")
        ocasional = AlumnoClaseOcasional.objects.get(id_clase=clase)
        self.assertEqual(ocasional.estado, "reservado")
        self.assertEqual(ocasional.id_alumno.estado, "ocasional")
        clase.refresh_from_db()
        self.assertEqual(clase.total_inscriptos, 1)

    def test_sin_clase_generada_es_error(self):
        r = self.post("/registrar_alumno_ocasional/", self.datos())
        self.assertEqual(r.status_code, 400)
        self.assertIn("No existe clase programada", r.json()["error"])

    def test_clase_llena(self):
        self.llenar_clase(self.crear_clase(self.lunes_18, LUNES))
        r = self.post("/registrar_alumno_ocasional/", self.datos())
        self.assertIn("ya está llena", r.json()["error"])

    def test_campos_obligatorios(self):
        r = self.post("/registrar_alumno_ocasional/", {"fecha": str(LUNES)})
        self.assertIn("Debe proporcionar un nombre.", r.json()["error"])


class ObtenerIdAlumnoTests(BaseAPITest):
    def test_por_telefono(self):
        alumno = self.crear_alumno(telefono="0984")
        r = self.post("/obtener_id_alumno/", {"telefono": "0984"})
        self.assertEqual(r.json(), {"id_alumno": alumno.id_alumno, "estado": "regular"})

    def test_telefono_compartido_desempata_por_nombre(self):
        self.crear_alumno(nombre="Ana", telefono="0984")
        hija = self.crear_alumno(nombre="Sofi", telefono="0984")
        r = self.post("/obtener_id_alumno/", {"telefono": "0984", "nombre": "sofi", "apellido": "GOMEZ"})
        self.assertEqual(r.json()["id_alumno"], hija.id_alumno)

    def test_inexistente(self):
        self.assertEqual(self.post("/obtener_id_alumno/", {"telefono": "000"}).status_code, 404)


class ReprogramarTests(BaseAPITest):
    def setUp(self):
        self.alumno = self.crear_alumno()
        self.origen = self.crear_clase(self.lunes_18, LUNES)
        self.ap = self.inscribir_fijo(self.alumno, self.lunes_18, clases=[self.origen])

    def test_cancelar_libera_el_cupo(self):
        r = self.post("/reprogramar_clase/", {"id_alumno": self.alumno.id_alumno, "id_clase_origen": self.origen.id_clase})
        self.assertEqual(r.json()["message"], "Clase cancelada y cupo liberado correctamente.")
        self.assertEqual(AlumnoClase.objects.get(id_clase=self.origen).estado, "canceló")
        self.origen.refresh_from_db()
        self.assertEqual(self.origen.total_inscriptos, 0)

    def test_reprogramar_crea_la_clase_destino_como_recuperacion(self):
        r = self.post("/reprogramar_clase/", {
            "id_alumno": self.alumno.id_alumno, "id_clase_origen": self.origen.id_clase,
            "dia_destino": "Martes", "hora_destino": "18:00", "fecha_destino": str(MARTES),
        })
        self.assertEqual(r.json()["message"], "Clase reprogramada correctamente.")
        self.assertEqual(AlumnoClase.objects.get(id_clase=self.origen).estado, "reprogramó")
        destino = Clase.objects.get(id_turno=self.martes_18, fecha=MARTES)
        self.assertEqual(AlumnoClase.objects.get(id_clase=destino).estado, "recuperó")

    def test_destino_lleno(self):
        self.llenar_clase(self.crear_clase(self.martes_18, MARTES))
        r = self.post("/reprogramar_clase/", {
            "id_alumno": self.alumno.id_alumno, "id_clase_origen": self.origen.id_clase,
            "dia_destino": "Martes", "hora_destino": "18:00", "fecha_destino": str(MARTES),
        })
        self.assertEqual(r.status_code, 400)
        self.assertEqual(AlumnoClase.objects.get(id_clase=self.origen).estado, "pendiente")

    def test_alumno_no_inscripto(self):
        otro = self.crear_alumno(telefono="0985")
        r = self.post("/reprogramar_clase/", {"id_alumno": otro.id_alumno, "id_clase_origen": self.origen.id_clase})
        self.assertEqual(r.status_code, 400)


class RegistrarPagoTests(BaseAPITest):
    def test_marca_pagado_el_paquete_activo(self):
        alumno = self.crear_alumno(telefono="0986")
        ap = self.inscribir_fijo(alumno, self.lunes_18)
        r = self.post("/registrar_pago/", {"telefono": "0986", "monto": 180000, "metodo_pago": "transferencia"})
        self.assertEqual(r.status_code, 200)
        ap.refresh_from_db()
        self.assertEqual(ap.estado_pago, "pagado")
        pago = Pago.objects.get()
        self.assertEqual((pago.monto, pago.metodo_pago, pago.estado), (180000, "transferencia", "pagado"))
        self.assertEqual(PagoAlumno.objects.get().id_alumno_paquete, ap)

    def test_sin_paquete_crea_uno_con_cant_clases(self):
        alumno = self.crear_alumno(telefono="0987")
        r = self.post("/registrar_pago/", {"id_alumno": alumno.id_alumno, "monto": 340000,
                                           "metodo_pago": "efectivo", "cant_clases": 8})
        self.assertEqual(r.status_code, 200)
        ap = AlumnoPaquete.objects.get(id_alumno=alumno)
        self.assertEqual((ap.id_paquete, ap.estado_pago), (self.p8, "pagado"))

    def test_alumno_inexistente(self):
        r = self.post("/registrar_pago/", {"telefono": "000", "monto": 1, "metodo_pago": "efectivo"})
        self.assertEqual(r.status_code, 404)
        self.assertFalse(Pago.objects.exists())


class RenovarPaqueteTests(BaseAPITest):
    def setUp(self):
        self.alumno = self.crear_alumno()
        self.viejo = self.inscribir_fijo(self.alumno, self.lunes_18)
        self.inicio = LUNES + timedelta(weeks=4)

    def test_mantiene_los_turnos_y_expira_el_paquete_anterior(self):
        r = self.post("/renovar_paquete/", {"id_alumno": self.alumno.id_alumno, "tipo_paquete": "4 clases",
                                             "fecha_inicio": str(self.inicio)})
        self.assertEqual(r.status_code, 200, r.content)
        self.viejo.refresh_from_db()
        self.assertEqual(self.viejo.estado, "expirado")
        nuevo = AlumnoPaquete.objects.get(id_alumno=self.alumno, estado="activo")
        self.assertTrue(AlumnoPaqueteTurno.objects.filter(id_alumno_paquete=nuevo, id_turno=self.lunes_18).exists())
        fechas = sorted(AlumnoClase.objects.filter(id_alumno_paquete=nuevo).values_list("id_clase__fecha", flat=True))
        self.assertEqual(fechas, [self.inicio + timedelta(weeks=i) for i in range(4)])

    def test_agrega_un_turno_nuevo(self):
        r = self.post("/renovar_paquete/", {"id_alumno": self.alumno.id_alumno, "tipo_paquete": 8,
                                             "turnos_nuevos": ["Martes 18:00"], "fecha_inicio": str(self.inicio)})
        self.assertEqual(r.status_code, 200, r.content)
        nuevo = AlumnoPaquete.objects.get(id_alumno=self.alumno, estado="activo")
        turnos = set(AlumnoPaqueteTurno.objects.filter(id_alumno_paquete=nuevo).values_list("id_turno", flat=True))
        self.assertEqual(turnos, {self.lunes_18.id_turno, self.martes_18.id_turno})
        self.assertEqual(AlumnoClase.objects.filter(id_alumno_paquete=nuevo).count(), 8)

    def test_turno_nuevo_sin_cupo(self):
        self.llenar_turno(self.martes_18)
        r = self.post("/renovar_paquete/", {"id_alumno": self.alumno.id_alumno, "tipo_paquete": 8,
                                             "turnos_nuevos": ["Martes 18:00"], "fecha_inicio": str(self.inicio)})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json(), {"errores": ["No hay cupo para Martes 18:00"]})
        self.viejo.refresh_from_db()
        self.assertEqual(self.viejo.estado, "activo")

    def test_paquete_inexistente(self):
        r = self.post("/renovar_paquete/", {"id_alumno": self.alumno.id_alumno, "tipo_paquete": 5})
        self.assertEqual(r.json(), {"errores": ["Paquete no encontrado."]})
