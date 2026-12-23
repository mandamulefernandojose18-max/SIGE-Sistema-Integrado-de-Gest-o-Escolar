from django.db import migrations

# Os códigos dos planos não levam o nome do sistema (para que mudar o nome não deixe dados desactualizados).
# O nome da marca mostrado no cartão vem de window.SIGE_CONFIG.NOME_SISTEMA (frontend/js/config.js).
RENOMEAR = {'softgenial-escolar': 'escolar', 'softgenial-centros': 'centros'}


def renomear(apps, schema_editor):
    Pacote = apps.get_model('tenants', 'Pacote')
    for antigo, novo in RENOMEAR.items():
        p = Pacote.objects.filter(codigo=antigo).first()
        if p and not Pacote.objects.filter(codigo=novo).exists():
            p.codigo = novo
            p.save(update_fields=['codigo'])


class Migration(migrations.Migration):

    dependencies = [
        ('tenants', '0038_planos_por_escaloes_iniciais'),
    ]

    operations = [
        migrations.RunPython(renomear, migrations.RunPython.noop),
    ]
