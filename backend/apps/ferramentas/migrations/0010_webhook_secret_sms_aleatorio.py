import secrets

from django.db import migrations, models

import apps.ferramentas.models

# Valor que estava no código (público no repositório) e foi gravado em todas as configurações existentes.
SEGREDO_ANTIGO = 'sige-secret-webhook-sms-2026'


def substituir_segredo_conhecido(apps, schema_editor):
    """Cada configuração que ainda tem o segredo público passa a ter um segredo aleatório próprio."""
    Config = apps.get_model('ferramentas', 'ConfiguracaoGateway')
    for cfg in Config.objects.filter(webhook_secret_sms=SEGREDO_ANTIGO):
        cfg.webhook_secret_sms = secrets.token_urlsafe(32)
        cfg.save(update_fields=['webhook_secret_sms'])


class Migration(migrations.Migration):

    dependencies = [
        ('ferramentas', '0009_copiaprovablindada'),
    ]

    operations = [
        migrations.AlterField(
            model_name='configuracaogateway',
            name='webhook_secret_sms',
            field=models.CharField(blank=True, default=apps.ferramentas.models.novo_segredo_webhook, max_length=100),
        ),
        migrations.RunPython(substituir_segredo_conhecido, migrations.RunPython.noop),
    ]
