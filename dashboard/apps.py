from django.apps import AppConfig
import os
import sys


class DashboardConfig(AppConfig):
    name = 'dashboard'

    def ready(self):
        # El autoreloader de Django crea un proceso padre y otro hijo.
        # Solo el hijo inicia el único procesador de la cámara.
        if (
            'runserver' in sys.argv
            and (os.environ.get('RUN_MAIN') == 'true' or '--noreload' in sys.argv)
        ):
            from .camera import _iniciar_procesador
            _iniciar_procesador()
