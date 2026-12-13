"""Catálogos da ficha pessoal (categorias e deficiências), mantidos pela Direcção de cada escola.

As escolas começam com o catálogo oficial de arranque (CategoriaFuncional.PADRAO e TipoDeficiencia.PADRAO);
a Direcção acrescenta, activa e desactiva. Nunca se apaga: o que já foi usado numa ficha continua a existir.
"""
from django.db import transaction

# Códigos usados na primeira versão da ficha, convertidos para o nome do catálogo
DEFICIENCIA_LEGADO = {
    'DV': 'Deficiência visual', 'DAU': 'Deficiência auditiva', 'DFM': 'Deficiência física/motora',
    'DI': 'Deficiência intelectual', 'OUTRA': 'Outra deficiência',
}


def garantir_catalogos(escola):
    from apps.accounts.models import CategoriaFuncional, TipoDeficiencia
    with transaction.atomic():
        if not CategoriaFuncional.objects.filter(escola=escola).exists():
            CategoriaFuncional.objects.bulk_create([
                CategoriaFuncional(escola=escola, nome=n, aplica_a=a, ordem=i) for i, (n, a) in enumerate(CategoriaFuncional.PADRAO)])
        if not TipoDeficiencia.objects.filter(escola=escola).exists():
            TipoDeficiencia.objects.bulk_create([
                TipoDeficiencia(escola=escola, nome=n, ordem=i) for i, n in enumerate(TipoDeficiencia.PADRAO)])


def categorias_activas(escola, publico):
    """Nomes das categorias activas para 'SECRETARIA' ou 'PROFESSOR'."""
    from apps.accounts.models import CategoriaFuncional
    garantir_catalogos(escola)
    return list(CategoriaFuncional.objects.filter(escola=escola, ativo=True, aplica_a__in=[publico, 'AMBOS']).values_list('nome', flat=True))


def deficiencias_activas(escola):
    from apps.accounts.models import TipoDeficiencia
    garantir_catalogos(escola)
    return list(TipoDeficiencia.objects.filter(escola=escola, ativo=True).values_list('nome', flat=True))
