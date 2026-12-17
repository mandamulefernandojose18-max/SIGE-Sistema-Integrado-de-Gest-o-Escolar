from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0012_usuario_senha_inicial_cifrada'),
    ]

    operations = [
        migrations.AddField(
            model_name='usuario',
            name='senha_visivel_cifrada',
            field=models.TextField(blank=True, default=''),
        ),
    ]