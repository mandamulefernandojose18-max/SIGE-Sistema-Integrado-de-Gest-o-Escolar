"""Código oficial de utilizador do SIGE.

Formato único para todos os utilizadores (alunos, professores e funcionários):

    <código da escola>-<ano do primeiro registo>-<nº sequencial>-<dígito de controlo>
    exemplo:  0101S0001-2026-00001-7

Só três cargos levam um prefixo: Director da Escola ``GD``, Director Pedagógico ``DP`` e Secretaria ``SECR``
(ex.: ``GD0101S0001-2026-00001-7``). O prefixo é só um rótulo: não entra no cálculo do dígito de controlo.
Director de Turma, de Classe e Delegado de Disciplina NÃO têm código próprio: são cargos de um professor, que
entra sempre com o seu código e vê o cargo no seu painel.

* código da escola ......... o código oficial da escola (ex.: 0101S0001);
* ano do primeiro registo .. 4 dígitos; o ano em que a pessoa foi registada pela primeira vez (nunca muda);
* nº sequencial ............ contínuo por escola e partilhado por todos os perfis (5 dígitos, cresce se for preciso);
* dígito de controlo ....... algoritmo de Luhn (mod 10) calculado sobre «escola + ano + sequencial».
  As letras do código da escola entram como na norma ISIN (A=10 … Z=35), para o Luhn continuar numérico.

O código é permanente: não depende da classe, turma ou área, por isso não muda quando o aluno transita.
"""
import datetime
import re

PREFIXOS_POR_PERFIL = {
    'ADMIN_ESCOLA': 'GD', 'DIRECTOR_ESCOLA': 'GD', 'DAP': 'DP', 'CHEFE_SECRETARIA': 'SECR', 'SECRETARIA': 'SECR',
}


def prefixo_do_perfil(role) -> str:
    return PREFIXOS_POR_PERFIL.get(role, '')


FORMATO = re.compile(r'^(?P<prefixo>GD|DP|SECR)?(?P<escola>\d[0-9A-Z]*)-(?P<ano>\d{4})-(?P<seq>\d{5,})-(?P<dv>\d)$')


def _para_digitos(texto) -> str:
    """Converte o texto em dígitos: números ficam como estão; letras viram 10..35 (A..Z)."""
    saida = []
    for ch in str(texto or '').upper():
        if ch.isdigit():
            saida.append(ch)
        elif 'A' <= ch <= 'Z':
            saida.append(str(ord(ch) - 55))
    return ''.join(saida)


def digito_luhn(corpo) -> str:
    """Dígito de controlo de Luhn para o corpo dado (letras permitidas, ver módulo)."""
    digitos = _para_digitos(corpo)
    total = 0
    # O dígito de controlo ainda não existe: o último dígito do corpo é o 1.º a ser duplicado.
    for i, d in enumerate(reversed(digitos)):
        n = int(d)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return str((10 - total % 10) % 10)


def montar_codigo(codigo_escola, ano, sequencia, prefixo='') -> str:
    escola = str(codigo_escola or '').strip().upper()
    ano = str(ano).strip()
    seq = f'{int(sequencia):05d}'
    return f'{prefixo}{escola}-{ano}-{seq}-{digito_luhn(escola + ano + seq)}'


def partes_do_codigo(codigo):
    """Devolve o dicionário (escola, ano, seq, dv) ou None se o formato não corresponder."""
    m = FORMATO.match(str(codigo or '').strip().upper())
    return m.groupdict() if m else None


def codigo_valido(codigo, codigo_escola=None, prefixo='') -> bool:
    """True se o código tem o formato novo, o dígito de Luhn certo e (se indicado) pertence à escola dada.
    ``prefixo`` ('' = sem prefixo, 'GD'/'DP'/'SECR', ou None = qualquer um) tem de coincidir."""
    p = partes_do_codigo(codigo)
    if not p:
        return False
    if prefixo is not None and (p['prefixo'] or '') != prefixo:
        return False
    if codigo_escola and p['escola'] != str(codigo_escola).strip().upper():
        return False
    return digito_luhn(p['escola'] + p['ano'] + p['seq']) == p['dv']


def ano_do_registo(*candidatos) -> str:
    """Primeiro candidato que contenha um ano de 4 dígitos (ex.: '2026', '2026/2027', datas); senão o ano corrente."""
    for c in candidatos:
        if c is None:
            continue
        if hasattr(c, 'year'):
            return str(c.year)
        m = re.search(r'(19|20)\d{2}', str(c))
        if m:
            return m.group(0)
    return str(datetime.date.today().year)


def _codigos_da_escola(prefixo):
    """Todos os códigos já atribuídos com este prefixo (alunos, professores e utilizadores)."""
    from apps.accounts.models import Usuario
    from apps.alunos.models import Aluno
    from apps.professores.models import Professor
    for modelo, campo in ((Aluno, 'matricula'), (Professor, 'codigo'), (Usuario, 'codigo_acesso')):
        yield from modelo.objects.filter(**{f'{campo}__icontains': prefixo}).values_list(campo, flat=True)


def proxima_sequencia(codigo_escola) -> int:
    escola = str(codigo_escola or '').strip().upper()
    maior = 0
    for cod in _codigos_da_escola(f'{escola}-'):
        p = partes_do_codigo(cod)
        if p and p['escola'] == escola:
            maior = max(maior, int(p['seq']))
    return maior + 1


def gerar_codigo_utilizador(escola, ano=None, exclude_aluno_id=None, exclude_prof_id=None, exclude_usuario_id=None, prefixo='') -> str:
    """Gera o próximo código livre da escola. ``ano`` = ano do primeiro registo (por omissão, o corrente)."""
    from common.utils.geografia_mocambique import codigo_ja_existe_globalmente

    if not getattr(escola, 'codigo_escola', None):
        escola.save()  # Escola.save atribui o código oficial da escola
    cod_escola = escola.codigo_escola.strip().upper()
    ano = ano_do_registo(ano)
    seq = proxima_sequencia(cod_escola)
    while True:
        cand = montar_codigo(cod_escola, ano, seq, prefixo)
        if not codigo_ja_existe_globalmente(
            cand, exclude_aluno_id=exclude_aluno_id, exclude_prof_id=exclude_prof_id,
            exclude_usuario_id=exclude_usuario_id,
        ):
            return cand
        seq += 1
