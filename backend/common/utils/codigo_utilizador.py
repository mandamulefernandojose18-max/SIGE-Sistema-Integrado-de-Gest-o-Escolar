"""Código oficial de utilizador do SIGE.

Formato único para todos os utilizadores (alunos, professores, encarregados e funcionários):

    <código da escola>.<nº de ordem de cadastramento>
    exemplo:  03029924.1   ou   0101S0001.27

* código da escola ......... o código oficial da escola (ex.: 03029924 ou 0101S0001);
* nº de ordem ............... contínuo por escola e partilhado por todos os perfis: 1 é a primeira pessoa
  cadastrada na escola, 2 a segunda, e assim sucessivamente (sem zeros à esquerda e sem limite).

O código é permanente: não depende da classe, turma, área, cargo nem do ano, por isso não muda quando o aluno
transita ou o funcionário muda de função. A palavra-passe inicial NÃO é o código (ver ``senha_inicial.py``).
"""
import datetime
import re

# Os cargos já não levam prefixo (GD/DP/SECR): mantém-se a função só por compatibilidade com os chamadores.
def prefixo_do_perfil(role) -> str:
    return ''


FORMATO = re.compile(r'^(?P<escola>\d[0-9A-Z]*)\.(?P<seq>[1-9]\d*)$')


def montar_codigo(codigo_escola, ordem, prefixo='') -> str:
    """Junta o código da escola e o nº de ordem: ``montar_codigo('03029924', 1)`` -> ``'03029924.1'``."""
    escola = str(codigo_escola or '').strip().upper()
    return f'{escola}.{int(ordem)}'


def partes_do_codigo(codigo):
    """Devolve o dicionário (escola, seq) ou None se o formato não corresponder."""
    m = FORMATO.match(str(codigo or '').strip().upper())
    return m.groupdict() if m else None


def codigo_valido(codigo, codigo_escola=None, prefixo='') -> bool:
    """True se o código tem o formato ``escola.ordem`` e (se indicado) pertence à escola dada.
    ``prefixo`` é ignorado (já não há prefixos por cargo)."""
    p = partes_do_codigo(codigo)
    if not p:
        return False
    if codigo_escola and p['escola'] != str(codigo_escola).strip().upper():
        return False
    return True


def ano_do_registo(*candidatos) -> str:
    """Primeiro candidato que contenha um ano de 4 dígitos (ex.: '2026', '2026/2027', datas); senão o ano corrente.
    Já não entra no código; serve só para registos que precisam do ano de ingresso."""
    for c in candidatos:
        if c is None:
            continue
        if hasattr(c, 'year'):
            return str(c.year)
        m = re.search(r'(19|20)\d{2}', str(c))
        if m:
            return m.group(0)
    return str(datetime.date.today().year)


def _codigos_da_escola(codigo_escola):
    """Todos os códigos já atribuídos a esta escola (alunos, professores e utilizadores)."""
    from apps.accounts.models import Usuario
    from apps.alunos.models import Aluno
    from apps.professores.models import Professor
    prefixo = f'{codigo_escola}.'
    for modelo, campo in ((Aluno, 'matricula'), (Professor, 'codigo'), (Usuario, 'codigo_acesso')):
        yield from modelo.objects.filter(**{f'{campo}__istartswith': prefixo}).values_list(campo, flat=True)


def proxima_sequencia(codigo_escola) -> int:
    escola = str(codigo_escola or '').strip().upper()
    maior = 0
    for cod in _codigos_da_escola(escola):
        p = partes_do_codigo(cod)
        if p and p['escola'] == escola:
            maior = max(maior, int(p['seq']))
    return maior + 1


def gerar_codigo_utilizador(escola, ano=None, exclude_aluno_id=None, exclude_prof_id=None, exclude_usuario_id=None, prefixo='') -> str:
    """Gera o próximo código livre da escola (``codigo_escola.ordem``). ``ano`` e ``prefixo`` já não contam."""
    from common.utils.geografia_mocambique import codigo_ja_existe_globalmente

    if not getattr(escola, 'codigo_escola', None):
        escola.save()  # Escola.save atribui o código oficial da escola
    cod_escola = escola.codigo_escola.strip().upper()
    seq = proxima_sequencia(cod_escola)
    while True:
        cand = montar_codigo(cod_escola, seq)
        if not codigo_ja_existe_globalmente(
            cand, exclude_aluno_id=exclude_aluno_id, exclude_prof_id=exclude_prof_id,
            exclude_usuario_id=exclude_usuario_id,
        ):
            return cand
        seq += 1
