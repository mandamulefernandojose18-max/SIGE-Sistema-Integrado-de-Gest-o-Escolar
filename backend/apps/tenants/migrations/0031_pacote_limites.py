from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tenants', '0030_escola_parametros_gerais'),
    ]

    operations = [
        migrations.AddField(
            model_name='pacote',
            name='limites',
            field=models.JSONField(blank=True, default=list),
        ),
    ]
