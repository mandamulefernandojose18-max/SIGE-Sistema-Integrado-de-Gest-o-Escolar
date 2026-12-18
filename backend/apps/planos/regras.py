"""Regras dos planos de aula: nome completo, momentos de Libâneo, matemática sempre vertical e atribuição."""
import re
import unicodedata
from types import SimpleNamespace

from apps.disciplinas.plano import achar_no_catalogo, mesma_classe

# Funções didácticas obrigatórias e minutos numa aula de 90'. O professor só pode acrescentar outras.
MOMENTOS = [
    ('Introdução e Motivação', 10),
    ('Mediação e Assimilação', 45),
    ('Domínio e Consolidação', 25),
    ('Controle e Avaliação', 10),
]
MAX_MOMENTOS = 8
DURACOES = (45, 90)
OBJECTIVOS_ESPECIFICOS = 3
# (mínimo, máximo), pelos planos-modelo: 4 exemplos resolvidos e 4 exercícios; o professor acrescenta os que quiser
EXEMPLOS = (4, 10)
QUOTIDIANOS = 1                 # exemplos resolvidos que têm de ser problemas do quotidiano
EXERCICIOS = (4, 15)
PROBLEMAS = (1, 8)
MAX_PAGINAS = 30
COLUNAS_MOMENTO = [('objectivos', 'Objectivos específicos'), ('metodo', 'Método'), ('professor', 'Actividades do professor'),
                   ('aluno', 'Actividades do aluno'), ('competencias', 'Competências')]
SECCOES = [('resumo', 'Resumo Teórico e Dedução Científica'), ('exemplos', 'Exemplos Resolvidos no Quadro'),
           ('pratica', 'Prática Autónoma'), ('desafio', 'Desafio contextualizado'), ('bilhete', 'Bilhete de Saída (10 minutos)'),
           ('tpc', 'Trabalho para Casa (TPC)'), ('gabarito', 'Gabarito do Professor Completo'),
           ('nota_metodologica', 'Nota Metodológica ao Docente')]
LIMITE_TEXTO = 20000
_PARTICULAS = {'de', 'da', 'do', 'dos', 'das', 'e'}


class Erro(Exception):
    def __init__(self, codigo, mensagem, estado=422, detalhes=None):
        super().__init__(mensagem)
        self.codigo, self.mensagem, self.estado, self.detalhes = codigo, mensagem, estado, detalhes


def normalizar_nome(nome):
    return ' '.join(unicodedata.normalize('NFC', str(nome or '')).split())


def nome_completo_valido(usuario):
    """O nome completo da conta, ou Erro PERFIL_NOME_INCOMPLETO. Nunca se usa e-mail nem código como substituto."""
    nome = normalizar_nome(getattr(usuario, 'nome', ''))
    email = str(getattr(usuario, 'email', '') or '').lower()
    proibidos = {email, email.split('@')[0], str(getattr(usuario, 'codigo_acesso', '') or '').lower()}
    palavras = [p for p in nome.split(' ') if p.lower() not in _PARTICULAS]
    inteiras = [p for p in palavras if len([c for c in p if c.isalpha()]) >= 2 and '.' not in p]
    if len(inteiras) < 2 or any(c.isdigit() for c in nome) or nome.lower() in proibidos - {''} or '@' in nome:
        raise Erro('PERFIL_NOME_INCOMPLETO', 'O seu nome completo não está registado no perfil. '
                   'Regularize os dados do perfil ou contacte a administração da escola.')
    return nome


def tempos(duracao, quantos=len(MOMENTOS)):
    """Minutos por momento; a soma é sempre a duração."""
    if quantos == len(MOMENTOS):
        valores = [round(duracao * peso / 90) for _, peso in MOMENTOS]
        valores[1] += duracao - sum(valores)
    else:
        valores = [duracao // quantos] * quantos
        valores[-1] += duracao - sum(valores)
    return valores


def _exemplo_vazio(quotidiano=False):
    return {'titulo': '', 'dados': '', 'resolucao': '', 'quotidiano': quotidiano}


def conteudo_vazio(duracao):
    return {
        'max_paginas': 0,       # 0 = sem limite
        'objectivos_especificos': [''] * OBJECTIVOS_ESPECIFICOS,
        'momentos': [{'funcao': nome, 'tempo': t, **{c: '' for c, _ in COLUNAS_MOMENTO}}
                     for (nome, _), t in zip(MOMENTOS, tempos(duracao))],
        'resumo': '', 'exemplos': [_exemplo_vazio(i >= EXEMPLOS[0] - QUOTIDIANOS) for i in range(EXEMPLOS[0])],
        'pratica': [''] * EXERCICIOS[0], 'problemas': [''] * PROBLEMAS[0], 'desafio': '', 'bilhete': ['', '', ''],
        'tpc': '', 'gabarito': '', 'nota_metodologica': '',
    }


_HTML = re.compile(r'</?(?:script|style|iframe|object|embed|img|svg|a|b|i|u|p|br|div|span|html|head|body|meta|link|form|input)'
                   r'(?:\s+[^<>$]{0,200})?\s*/?>', re.I)


def limpar_texto(valor, limite):
    """Texto livre é dado, nunca instrução: sem caracteres de controlo nem marcação HTML."""
    texto = ''.join(c for c in str(valor or '') if c in '\n\t' or unicodedata.category(c)[0] != 'C')
    texto = _HTML.sub('', texto)      # só etiquetas conhecidas: «$0<x$ e $x>1$» é matemática, não HTML
    return texto.strip()[:limite]


def _com_os_obrigatorios(momentos, duracao):
    """Os 4 momentos obrigatórios existem sempre, com o nome oficial e pela ordem didáctica; os restantes
    ficam onde o professor os pôs (a seguir ao obrigatório que os antecede)."""
    posicao = {nome.lower(): k for k, (nome, _) in enumerate(MOMENTOS)}
    obrigatorios, extras, ultimo = {}, {k: [] for k in range(-1, len(MOMENTOS))}, -1
    for m in momentos:
        k = posicao.get(m['funcao'].lower())
        if k is not None and k not in obrigatorios:
            obrigatorios[k] = m
            ultimo = max(ultimo, k)
        else:
            extras[ultimo].append(m)
    saida = extras[-1][:]
    for k, ((nome, _), tempo) in enumerate(zip(MOMENTOS, tempos(duracao))):
        m = obrigatorios.get(k) or {'tempo': tempo, **{c: '' for c, _ in COLUNAS_MOMENTO}}
        saida += [{**m, 'funcao': nome}] + extras[k]
    return saida


def sanear_conteudo(dados, duracao):
    """Só as chaves conhecidas, com os tipos certos."""
    dados = dados if isinstance(dados, dict) else {}
    base = conteudo_vazio(duracao)
    momentos = dados.get('momentos')
    momentos = [m for m in momentos if isinstance(m, dict)][:MAX_MOMENTOS] if isinstance(momentos, list) else []
    if momentos:
        lidos = []
        for i, (m, padrao) in enumerate(zip(momentos, tempos(duracao, len(momentos)))):
            try:
                tempo = max(0, min(int(m.get('tempo', padrao)), duracao))
            except (TypeError, ValueError):
                tempo = 0       # campo apagado: a emissão pede os minutos
            funcao = limpar_texto(m['funcao'] if 'funcao' in m else (MOMENTOS[i][0] if i < len(MOMENTOS) else ''), 120)
            lidos.append({'funcao': funcao, 'tempo': tempo,
                          **{c: limpar_texto(m.get(c), 2000) for c, _ in COLUNAS_MOMENTO}})
        extras = [m for m in lidos if m['funcao'].lower() not in {n.lower() for n, _ in MOMENTOS}]
        sobra = len(extras) - (MAX_MOMENTOS - len(MOMENTOS))       # nunca passar do máximo
        for m in reversed(extras):
            if sobra <= 0:
                break
            lidos.remove(m)
            sobra -= 1
        base['momentos'] = _com_os_obrigatorios(lidos, duracao)
    objectivos = dados.get('objectivos_especificos')
    if isinstance(objectivos, str):
        objectivos = [l for l in objectivos.split('\n') if l.strip()]
    objectivos = objectivos if isinstance(objectivos, list) else []
    base['objectivos_especificos'] = [limpar_texto(objectivos[i] if i < len(objectivos) else '', 500)
                                      for i in range(OBJECTIVOS_ESPECIFICOS)]
    try:
        base['max_paginas'] = max(0, min(int(dados.get('max_paginas') or 0), MAX_PAGINAS))
    except (TypeError, ValueError):
        base['max_paginas'] = 0
    for c in ('resumo', 'desafio', 'tpc', 'gabarito', 'nota_metodologica'):
        base[c] = limpar_texto(dados.get(c), LIMITE_TEXTO)
    exemplos = dados.get('exemplos')
    if isinstance(exemplos, list) and exemplos:
        lidos = [e if isinstance(e, dict) else {} for e in exemplos[:EXEMPLOS[1]]]
        base['exemplos'] = [{**{k: limpar_texto(e.get(k), 4000) for k in ('titulo', 'dados', 'resolucao')},
                             'quotidiano': bool(e.get('quotidiano'))} for e in lidos]
        base['exemplos'] += [_exemplo_vazio() for _ in range(EXEMPLOS[0] - len(lidos))]
    for c, (minimo, maximo) in (('pratica', EXERCICIOS), ('problemas', PROBLEMAS), ('bilhete', (3, 3))):
        lista = dados.get(c) if isinstance(dados.get(c), list) else []
        base[c] = [limpar_texto(lista[i] if i < len(lista) else '', 2000)
                   for i in range(max(minimo, min(len(lista), maximo)))]
    return base


_MAT = re.compile(r'\$\$.+?\$\$|\$[^$]+\$', re.S)
_LINEAR = [
    (re.compile(r'\\[a-zA-Z]{2,}'), 'código LaTeX fora de uma equação'),
    (re.compile(r'(?<![\w/.,])\d+(?:,\d+)?\s*/\s*\d+(?![\w/])'), 'fracção em linha'),
    (re.compile(r'\)\s*/\s*[\w(]|[\w)]\s*/\s*\(|(?<![\w/])[a-zA-Z]\s*/\s*[a-zA-Z0-9](?![\w/])'), 'fracção em linha'),
    (re.compile(r'(?<![\w])(?:m|km|cm|g|kg|mol)\s*/\s*(?:s|h|L|kg|m|cm3)(?![\w])'), 'unidade em linha'),
    (re.compile(r'\d[a-zA-Z]\s*/\s*\d|(?<![\w/])d[a-zA-Z]\s*/\s*d[a-zA-Z](?![\w/])|(?<![\w/])[A-Z]{2}\s*/\s*[A-Z]{2}(?![\w/])'), 'fracção em linha'),
    (re.compile(r'\^'), 'potência em linha'),
    (re.compile(r'√|\bsqrt\b|\braiz\s*\('), 'raiz em linha'),
]


def matematica_linear(texto):
    """Lista de (motivo, excerto) de matemática que não ficaria vertical no documento."""
    texto = str(texto or '')
    achados = []
    for m in _MAT.finditer(texto):
        interior = re.sub(r'\\(text|mathrm|unit)\{[^{}]*\}', '', m.group(0))
        if '/' in interior:
            achados.append(('fracção com barra dentro da equação (use \\frac)', m.group(0)[:60]))
    fora = _MAT.sub(' ', texto)
    if '$' in fora:
        achados.append(('equação por fechar ($ sem par)', fora[max(0, fora.index('$') - 20):fora.index('$') + 30]))
    for padrao, motivo in _LINEAR:
        for m in padrao.finditer(fora):
            achados.append((motivo, fora[max(0, m.start() - 15):m.end() + 15].strip()))
    return achados


def _textos(conteudo):
    for i, m in enumerate(conteudo['momentos'], 1):
        yield f'Momento {i}: Função didáctica', m['funcao']
        for c, rotulo in COLUNAS_MOMENTO:
            yield f'Momento {i}: {rotulo}', m[c]
    for i, e in enumerate(conteudo['exemplos'], 1):
        for k in ('titulo', 'dados', 'resolucao'):
            yield f'Exemplo {i}: {k}', e[k]
    for i, v in enumerate(conteudo['objectivos_especificos'], 1):
        yield f'Objectivo específico {i}', v
    for c in ('resumo', 'desafio', 'tpc', 'gabarito', 'nota_metodologica'):
        yield c.replace('_', ' ').capitalize(), conteudo[c]
    for c, rotulo in (('pratica', 'Exercício'), ('problemas', 'Problema do quotidiano'), ('bilhete', 'Bilhete')):
        for i, v in enumerate(conteudo[c], 1):
            yield f'{rotulo} {i}', v


def verificar_para_emissao(plano):
    """Erros que impedem a emissão (lista completa, para o professor corrigir de uma vez)."""
    c = sanear_conteudo(plano.conteudo, plano.duracao)
    erros = []
    erros += [f'Momento {i}: indique os minutos.' for i, m in enumerate(c['momentos'], 1) if m['tempo'] < 1]
    soma = sum(m['tempo'] for m in c['momentos'])
    if soma != plano.duracao:
        erros.append(f'Os tempos dos momentos somam {soma} minutos e a aula tem {plano.duracao}.')
    if sum(e['quotidiano'] for e in c['exemplos']) < QUOTIDIANOS:
        erros.append(f'Marque pelo menos {QUOTIDIANOS} exemplos resolvidos como problema do quotidiano.')
    for onde, texto in _textos(c):
        if not texto.strip():
            erros.append(f'Falta preencher: {onde}.')
        erros += [f'{onde}: {motivo} em «{excerto}».' for motivo, excerto in matematica_linear(texto)]
    for onde, texto in (('Tema', plano.tema), ('Objectivo geral', plano.objectivos_gerais), ('Unidade temática', plano.unidade_tematica),
                        ('Tipo de aula', plano.tipo_aula), ('Meios', plano.meios), ('Pré-requisitos', plano.pre_requisitos)):
        erros += [f'{onde}: {motivo} em «{excerto}».' for motivo, excerto in matematica_linear(texto)]
    if erros:
        raise Erro('PLANO_INCOMPLETO', 'O plano ainda não pode ser emitido.', detalhes=erros[:40])
    return c


def catalogo_de(escola, disciplina):
    return disciplina.catalogo or achar_no_catalogo(escola, disciplina.nome)


_DE_CALCULO = re.compile(r'matem|fisic|quimic|estatist|contabil|econom|geometr|desenho')


def atributos(escola, disciplina):
    """Atributos de plano de aula da disciplina. O que a Direcção definiu no catálogo manda; o que falta
    deduz-se do nome, para qualquer disciplina poder ter plano."""
    item = catalogo_de(escola, disciplina)
    nome = item.nome if item else disciplina.nome
    sem_acentos = ''.join(c for c in unicodedata.normalize('NFKD', nome.lower()) if not unicodedata.combining(c))
    calculo = bool(_DE_CALCULO.search(sem_acentos))
    tipo = item.tipo_plano if item and item.tipo_plano in ('A', 'B') else ('A' if calculo else 'B')
    return SimpleNamespace(nome=nome, tipo_plano=tipo, activa=item.activa if item else True,
                           classes=item.classes if item else [], figuras=item.figuras if item else '',
                           usa_matematica=item.usa_matematica if item and item.tipo_plano else ('SIM' if calculo else 'OCASIONAL'))


def validar_atribuicao(escola, professor, disciplina, turma):
    """Por esta ordem: disciplina activa -> lecciona-se na classe -> o professor lecciona-a nessa turma e ano."""
    from apps.professores.models import AlocacaoDocente

    def recusar(mensagem):
        raise Erro('ATRIBUICAO_RECUSADA', mensagem, 403)

    if disciplina.escola_id != escola.id or turma.escola_id != escola.id:
        recusar('A disciplina ou a turma não pertence a esta escola.')
    item = atributos(escola, disciplina)
    if not item.activa:
        recusar('A disciplina está inactiva no catálogo da escola.')
    if item.classes and not any(mesma_classe(c, turma.grau_ano) for c in item.classes):
        recusar(f'{item.nome} não se lecciona na {turma.grau_ano}.')
    if not mesma_classe(disciplina.classe, turma.grau_ano):
        recusar(f'A disciplina escolhida não é da {turma.grau_ano}.')
    if str(turma.ano_letivo) != str(escola.ano_letivo_ativo):
        recusar('A turma não é do ano lectivo em curso.')
    if not AlocacaoDocente.objects.filter(escola=escola, professor=professor, disciplina=disciplina, turma=turma).exists():
        recusar('Não lecciona esta disciplina nesta turma.')
    return item


def nome_ficheiro(tema, quando, extensao):
    base = ''.join(c for c in unicodedata.normalize('NFC', tema) if c.isalnum() or c in ' ._-').strip()[:80] or 'Plano'
    return f"{base}_-_{quando.strftime('%Y-%m-%d_%Hh%M')}.{extensao}"
