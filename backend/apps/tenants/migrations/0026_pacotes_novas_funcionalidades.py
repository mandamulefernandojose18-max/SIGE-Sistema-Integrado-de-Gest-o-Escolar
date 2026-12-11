"""Dá aos pacotes existentes as novas funcionalidades com bloqueio de API, para que nada mude até o SuperAdmin decidir bloquear."""
from django.db import migrations

NOVAS = ['correcao_provas', 'folha_resposta', 'assistente']


def adicionar(apps, schema_editor):
    Pacote = apps.get_model('tenants', 'Pacote')
    for p in Pacote.objects.all():
        atuais = list(p.funcionalidades or [])
        novas = [k for k in NOVAS if k not in atuais]
        if novas:
            p.funcionalidades = atuais + novas
            p.save(update_fields=['funcionalidades'])


class Migration(migrations.Migration):
    dependencies = [('tenants', '0025_escola_lixeira')]
    operations = [migrations.RunPython(adicionar, migrations.RunPython.noop)]
