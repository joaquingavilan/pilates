from django.core.management.base import BaseCommand, CommandError

from Pilapp.models import CredencialAcceso, Negocio


class Command(BaseCommand):
    help = (
        "Emite una credencial para un negocio: 'api' (bot o CRM, va en Authorization: Bearer), "
        "'profes' o 'reemplazo' (van en el link /panel/profes/<token>/clases/). "
        "El token se muestra UNA sola vez; solo se guarda su hash."
    )

    def add_arguments(self, parser):
        parser.add_argument("--negocio", required=True, help="Slug del negocio, p. ej. tupilates.")
        parser.add_argument("--tipo", required=True, choices=[t for t, _ in CredencialAcceso.TIPOS])
        parser.add_argument("--nombre", required=True, help='Para identificarla, p. ej. "CRM INNIA - producción".')

    def handle(self, *args, negocio, tipo, nombre, **options):
        try:
            negocio = Negocio.objects.get(slug=negocio)
        except Negocio.DoesNotExist:
            raise CommandError(f"No existe un negocio con slug '{negocio}'.")
        credencial, token = CredencialAcceso.emitir(negocio, tipo, nombre)
        self.stdout.write(self.style.SUCCESS(f"Credencial creada: {credencial}"))
        if tipo == CredencialAcceso.API:
            self.stdout.write(f"Encabezado: Authorization: Bearer {token}")
        else:
            self.stdout.write(f"Link: /panel/profes/{token}/clases/")
        self.stdout.write(self.style.WARNING("Guardalo ahora: no se puede volver a ver."))
