from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0003_indicadores_ambientales'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='deteccion',
            name='balance_ambiental',
        ),
        migrations.RemoveField(
            model_name='deteccion',
            name='co2_generado',
        ),
        migrations.RemoveField(
            model_name='deteccion',
            name='co2_mitigado',
        ),
        migrations.RemoveField(
            model_name='deteccion',
            name='ims',
        ),
    ]
