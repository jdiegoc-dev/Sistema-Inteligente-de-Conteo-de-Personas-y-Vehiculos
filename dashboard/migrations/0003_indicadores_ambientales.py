from django.db import migrations, models


FACTOR_CO2_AUTO_G = 960
FACTOR_CO2_PERSONA_G = 96


def completar_indicadores_historicos(apps, schema_editor):
    Deteccion = apps.get_model('dashboard', 'Deteccion')
    personas = autos_entrada = autos_salida = 0
    co2_generado = co2_mitigado = 0

    for deteccion in Deteccion.objects.order_by('id').iterator():
        personas_evento = deteccion.personas_entrada + deteccion.personas_salida
        autos_evento = deteccion.autos_entrada + deteccion.autos_salida

        personas += personas_evento
        autos_entrada += deteccion.autos_entrada
        autos_salida += deteccion.autos_salida
        deteccion.co2_generado = autos_evento * FACTOR_CO2_AUTO_G
        deteccion.co2_mitigado = personas_evento * FACTOR_CO2_PERSONA_G
        co2_generado += deteccion.co2_generado
        co2_mitigado += deteccion.co2_mitigado
        denominador = autos_entrada + autos_salida + personas
        deteccion.ims = personas / denominador if denominador else 0
        deteccion.balance_ambiental = co2_generado - co2_mitigado
        deteccion.save(
            update_fields=[
                'co2_generado',
                'co2_mitigado',
                'ims',
                'balance_ambiental',
            ]
        )


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0002_rename_autos_deteccion_autos_entrada_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='deteccion',
            name='balance_ambiental',
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name='deteccion',
            name='co2_generado',
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name='deteccion',
            name='co2_mitigado',
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name='deteccion',
            name='ims',
            field=models.FloatField(default=0),
        ),
        migrations.RunPython(
            completar_indicadores_historicos,
            migrations.RunPython.noop,
        ),
    ]
