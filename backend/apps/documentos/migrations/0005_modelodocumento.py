import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('documentos', '0004_calendarioescolar_documento_base64_and_more'),
        ('tenants', '0033_escola_identidade_visual'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ModeloDocumento',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('tipo', models.CharField(max_length=20)),
                ('nome_ficheiro', models.CharField(max_length=255)),
                ('formato', models.CharField(max_length=4)),
                ('conteudo_base64', models.TextField()),
                ('campos_detectados', models.JSONField(blank=True, default=list)),
                ('activo', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('criado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='modelos_documento', to=settings.AUTH_USER_MODEL)),
                ('escola', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='modelos_documento', to='tenants.escola')),
            ],
            options={
                'db_table': 'sige_modelos_documento',
                'constraints': [models.UniqueConstraint(fields=('escola', 'tipo'), name='uniq_modelo_documento_escola_tipo')],
            },
        ),
    ]
