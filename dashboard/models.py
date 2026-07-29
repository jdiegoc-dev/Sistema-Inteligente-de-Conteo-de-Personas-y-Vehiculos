from django.db import models


class Deteccion(models.Model):
    personas_entrada = models.IntegerField(default=0)
    autos_entrada = models.IntegerField(default=0)

    personas_salida = models.IntegerField(default=0)
    autos_salida = models.IntegerField(default=0)

    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Entrada P:{self.personas_entrada} A:{self.autos_entrada}"


class ConteoDiario(models.Model):
    """Resumen único de los cruces registrados durante una jornada."""
    fecha = models.DateField(unique=True)
    personas_entrada = models.IntegerField(default=0)
    personas_salida = models.IntegerField(default=0)
    autos_entrada = models.IntegerField(default=0)
    autos_salida = models.IntegerField(default=0)
    finalizado = models.BooleanField(default=False)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-fecha']

    def __str__(self):
        return f"Conteo diario {self.fecha}"
