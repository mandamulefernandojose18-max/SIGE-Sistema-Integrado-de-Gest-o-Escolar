"""Quem assina as declarações e os certificados: só nomes e categorias registados.

Quando não há registo, o campo vai vazio e o documento deixa o espaço em branco; nunca se imprime um nome
ou uma categoria de reserva."""
from apps.accounts.models import Usuario


def _conta(escola, role):
    return Usuario.objects.filter(escola=escola, role=role, ativo=True).order_by('date_joined').first()


def assinantes_da_escola(escola):
    """{'director_nome', 'director_carreira', 'chefe_nome', 'chefe_carreira', 'chefe_genero'} a partir das contas da escola."""
    from apps.tenants.guias_marcha_views import chefe_da_secretaria

    conta = _conta(escola, 'DIRECTOR_ESCOLA')
    nome = (escola.director_nome or (conta.nome if conta else '') or '').strip()
    carreira = ''
    if conta and (conta.nome or '').strip() == nome:          # a categoria só vale para a mesma pessoa
        carreira = (conta.categoria or '').strip()
    chefe = chefe_da_secretaria(escola)
    return {
        'director_nome': nome,
        'director_carreira': carreira or (escola.director_carreira or '').strip(),
        'chefe_nome': (chefe['nome'] or '').strip(),
        'chefe_carreira': chefe['categoria'],
        'chefe_genero': chefe['genero'],
    }
