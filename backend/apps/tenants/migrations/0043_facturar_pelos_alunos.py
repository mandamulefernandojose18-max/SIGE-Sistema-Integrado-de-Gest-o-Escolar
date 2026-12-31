from django.db import migrations


def facturar_pelos_alunos(apps, schema_editor):
    """Decisão do Super Admin: nos planos por escalões o preço depende dos alunos (acabam os contratos fixos)."""
    Pacote = apps.get_model('tenants', 'Pacote')
    Escola = apps.get_model('tenants', 'Escola')
    com_escaloes = [p.id for p in Pacote.objects.all() if p.escaloes]
    Escola._default_manager.filter(pacote_id__in=com_escaloes).update(facturar_por_pacote=True)


class Migration(migrations.Migration):

    dependencies = [
        ('tenants', '0042_preco_alunos_activos'),
    ]

    operations = [
        migrations.RunPython(facturar_pelos_alunos, migrations.RunPython.noop),
    ]