from django.db import migrations, models

_TIPO_PARA_CATEGORIA = {'P': 'PRIMARIO', 'B': 'BASICO_1CICLO', 'S': 'SEC_1E2CICLO'}


def categoria_a_partir_do_tipo(apps, schema_editor):
    """Escolas existentes: a categoria deriva da letra do tipo; as classes ficam sem restrição."""
    Escola = apps.get_model('tenants', 'Escola')
    for tipo, cat in _TIPO_PARA_CATEGORIA.items():
        Escola.objects.filter(categoria_escola='', tipo_escola=tipo).update(categoria_escola=cat)
    Escola.objects.filter(categoria_escola='').update(categoria_escola='SEC_1E2CICLO')


class Migration(migrations.Migration):
    dependencies = [('tenants', '0028_escola_portal_exportacao')]
    operations = [
        migrations.AddField(model_name='escola', name='categoria_escola',
                            field=models.CharField(blank=True, default='', max_length=20, choices=[
                                ('PRIMARIO', 'Ensino Primário'),
                                ('BASICO_1CICLO', 'Ensino Básico / 1.º Ciclo do Ensino Secundário'),
                                ('SEC_2CICLO', '2.º Ciclo do Ensino Secundário'),
                                ('SEC_1E2CICLO', '1.º e 2.º Ciclos do Ensino Secundário')])),
        migrations.AddField(model_name='escola', name='classes_autorizadas',
                            field=models.JSONField(blank=True, default=list)),
        migrations.AddField(model_name='escola', name='directores_pedagogicos',
                            field=models.JSONField(blank=True, default=list)),
        migrations.RunPython(categoria_a_partir_do_tipo, migrations.RunPython.noop),
    ]
