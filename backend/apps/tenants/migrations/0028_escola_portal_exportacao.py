from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('tenants', '0027_pacotes_paineis')]
    operations = [
        migrations.AddField(model_name='escola', name='portal_exportacao_pdf',
                            field=models.BooleanField(default=False)),
        migrations.AddField(model_name='escola', name='portal_exportacao_documentos',
                            field=models.JSONField(blank=True, default=list)),
    ]
