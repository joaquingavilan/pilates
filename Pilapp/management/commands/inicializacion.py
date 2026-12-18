from django.core.management.base import BaseCommand
from django.db import transaction
from datetime import date, timedelta
from django.utils import timezone
from Pilapp.models import Negocio, Persona, Instructor
from Pilapp.utils import crear_turnos, crear_clases_rango_fechas


class Command(BaseCommand):
    help = "Inicializa la BD de TuPilates: instructora, turnos y clases."

    def handle(self, *args, **kwargs):

        self.stdout.write(self.style.MIGRATE_HEADING("== Bootstrapping TuPilates =="))

        negocios = Negocio.objects.filter(activo=True)

        # 1) Instructora por defecto de cada negocio
        for negocio in negocios:
            with transaction.atomic():
                if not Instructor.objects.del_negocio(negocio).exists():
                    persona = Persona.objects.del_negocio(negocio).create(
                        negocio=negocio,
                        nombre="Instructora",
                        apellido="General",
                        telefono="000"
                    )
                    Instructor.objects.del_negocio(negocio).create(id_persona=persona)
                    self.stdout.write(self.style.SUCCESS(f"✓ Instructora creada para {negocio}"))
                else:
                    self.stdout.write(f"✓ {negocio} ya tiene instructora")

        # 2) Turnos
        # # result_turnos = crear_turnos()
        # # self.stdout.write(self.style.SUCCESS(f"✓ {result_turnos['mensaje']}"))

        # 3) Clases para un año, por negocio activo
        hoy = timezone.localdate()
        rango_fin = hoy + timedelta(days=365)

        for negocio in negocios:
            self.stdout.write(f"Generando clases de {negocio} desde {hoy} hasta {rango_fin}...")
            result_clases = crear_clases_rango_fechas(negocio, hoy, rango_fin)

            self.stdout.write(self.style.SUCCESS(
                f"✓ {result_clases['mensaje']}"
            ))

        self.stdout.write(self.style.MIGRATE_LABEL("== Bootstrap completo =="))
