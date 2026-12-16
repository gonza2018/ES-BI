import json

from django.core.management.base import BaseCommand

from resumen.servicio_indicadores import actualizar_todo


class Command(BaseCommand):
    help = "Baja las series del cuadro de indicadores (BCRA y riesgo país) y carga las iniciales."

    def handle(self, *args, **opciones):
        self.stdout.write(json.dumps(actualizar_todo(), ensure_ascii=False, indent=2))
