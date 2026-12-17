from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0011_ficha_documento_catalogos'),
    ]

    operations = [
        migrations.AddField(
            model_name='usuario',
            name='senha_inicial_cifrada',
            field=models.TextField(blank=True, default=''),
        ),
    ]
