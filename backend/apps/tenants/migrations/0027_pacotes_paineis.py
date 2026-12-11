"""Dá aos pacotes existentes as permissões dos painéis (Secretaria, Pedagógico, Professor), para nada mudar até o SuperAdmin bloquear."""
from django.db import migrations

NOVAS = ['painel_secretaria', 'painel_pedagogico', 'painel_professor']


def adicionar(apps, schema_editor):
    Pacote = apps.get_model('tenants', 'Pacote')
    for p in Pacote.objects.all():
        atuais = list(p.funcionalidades or [])
        novas = [k for k in NOVAS if k not in atuais]
        if novas:
            p.funcionalidades = atuais + novas
            p.save(update_fields=['funcionalidades'])


class Migration(migrations.Migration):
    dependencies = [('tenants', '0026_pacotes_novas_funcionalidades')]
    operations = [migrations.RunPython(adicionar, migrations.RunPython.noop)]
