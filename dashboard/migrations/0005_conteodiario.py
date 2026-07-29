from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0004_retirar_indicadores_ambientales'),
    ]

    operations = [
        migrations.CreateModel(
            name='ConteoDiario',
            fields=[
                (
                    'id',
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name='ID',
                    ),
                ),
                ('fecha', models.DateField(unique=True)),
                ('personas_entrada', models.IntegerField(default=0)),
                ('personas_salida', models.IntegerField(default=0)),
                ('autos_entrada', models.IntegerField(default=0)),
                ('autos_salida', models.IntegerField(default=0)),
                ('finalizado', models.BooleanField(default=False)),
                ('actualizado_en', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['-fecha'],
            },
        ),
    ]
