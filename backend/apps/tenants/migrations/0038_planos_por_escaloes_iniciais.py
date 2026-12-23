from decimal import Decimal

from django.db import migrations

# Tabela de preços oficial indicada pelo Super Admin (por pessoa activa por mês; mensalidade = maior entre tarifa x activos e mínimo).
ESCOLAR = [
    {'de': 1, 'ate': 199, 'preco_unidade': 25, 'minimo_mensal': 2500},
    {'de': 200, 'ate': 499, 'preco_unidade': 22, 'minimo_mensal': 5000},
    {'de': 500, 'ate': 999, 'preco_unidade': 18, 'minimo_mensal': 11000},
    {'de': 1000, 'ate': 1499, 'preco_unidade': 15, 'minimo_mensal': 18000},
    {'de': 1500, 'ate': None, 'preco_unidade': 10, 'minimo_mensal': 22500},
]
CENTROS = [
    {'de': 1, 'ate': 99, 'preco_unidade': 15, 'minimo_mensal': 750},
    {'de': 100, 'ate': 249, 'preco_unidade': 13, 'minimo_mensal': 1500},
    {'de': 250, 'ate': 499, 'preco_unidade': 11, 'minimo_mensal': 3250},
    {'de': 500, 'ate': 999, 'preco_unidade': 9, 'minimo_mensal': 5500},
    {'de': 1000, 'ate': None, 'preco_unidade': 7, 'minimo_mensal': 9000},
]


def criar_planos(apps, schema_editor):
    """Cria (só se ainda não existirem) os dois planos por escalões. Não toca nos pacotes existentes."""
    from apps.tenants.pacotes import CHAVES_FUNCIONALIDADES, FUNCIONALIDADES_OCULTAS
    Pacote = apps.get_model('tenants', 'Pacote')
    funcs = [c for c in CHAVES_FUNCIONALIDADES if c not in FUNCIONALIDADES_OCULTAS]
    planos = [
        ('softgenial-escolar', 'Escolas, colégios e liceus', 'Preço por aluno activo, por escala de volume.', 'aluno', ESCOLAR),
        ('softgenial-centros', 'Centros de formação', 'Preço por formando activo, por escala de volume.', 'formando', CENTROS),
    ]
    for ordem, (codigo, nome, descricao, unidade, escaloes) in enumerate(planos):
        Pacote.objects.get_or_create(codigo=codigo, defaults={
            'nome': nome, 'descricao': descricao, 'unidade_escalao': unidade, 'escaloes': escaloes,
            'preco_mensal': Decimal(str(escaloes[0]['minimo_mensal'])), 'limite_alunos': 100000, 'limite_professores': 10000,
            'funcionalidades': funcs, 'limites': [], 'descontos': {'mensal': 0, 'trimestral': 0, 'semestral': 0, 'anual': 0},
            'recomendado': False, 'ativo': True, 'ordem': ordem,
        })


class Migration(migrations.Migration):

    dependencies = [
        ('tenants', '0037_pacote_escaloes'),
    ]

    operations = [
        migrations.RunPython(criar_planos, migrations.RunPython.noop),
    ]
