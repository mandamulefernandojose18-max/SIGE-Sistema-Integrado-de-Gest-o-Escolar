"""Catálogo e validação das regras pedagógicas (o que cada sub-menu de «Definições de regras pedagógicas» guarda).

Não há valores pré-definidos nem dados fictícios: a escola define as suas regras; enquanto não o fizer,
a regra aparece como «não definida».
"""

# Fonte única dos ciclos do ESG (a mesma da Estatística de Início do Ano e das pautas de exame por área).
CICLO_CLASSES = {'1_CICLO': (7, 9), '2_CICLO': (10, 12)}
CICLOS = {'1_CICLO': '1.º Ciclo (7.ª a 9.ª classe)', '2_CICLO': '2.º Ciclo (10.ª a 12.ª classe)'}


def ciclo_da_classe(classe):
    """'1_CICLO' (7.ª–9.ª), '2_CICLO' (10.ª–12.ª) ou None se a classe não for do ensino secundário."""
    import re
    m = re.search(r'\d+', str(classe or ''))
    n = int(m.group(0)) if m else 0
    for chave, (a, b) in CICLO_CLASSES.items():
        if a <= n <= b:
            return chave
    return None

# campo -> (tipo, rótulo, ajuda). Tipos: nota (0–20), inteiro, lista (nomes), texto, opcao:<A|B|C>, bool
CAMPOS = {
    'APROVACAO': {
        'nota_minima_aprovacao': ('nota', 'Nota mínima de aprovação (0–20)', 'Média final mínima para ser aprovado.'),
        'nota_minima_exame': ('nota', 'Nota mínima no exame (0–20)', 'Nota mínima que o aluno tem de obter no exame.'),
        'peso_frequencia': ('inteiro', 'Peso da média de frequência (%)', 'Parte da média de frequência na nota final.'),
        'peso_exame': ('inteiro', 'Peso do exame (%)', 'Parte da nota do exame na nota final.'),
        'max_disciplinas_negativas': ('inteiro', 'Máximo de disciplinas com nota negativa', 'Acima disto o aluno reprova.'),
        'disciplinas_decisivas': ('lista', 'Disciplinas decisivas', 'Uma nota negativa nestas disciplinas reprova o aluno.'),
        'observacoes': ('texto', 'Observações', ''),
    },
    'TRANSICAO': {
        'nota_minima_transicao': ('nota', 'Nota mínima de transição (0–20)', 'Média final mínima para transitar de classe.'),
        'max_disciplinas_negativas': ('inteiro', 'Máximo de disciplinas com nota negativa', 'Acima disto o aluno não transita.'),
        'disciplinas_influentes': ('influentes', 'Disciplinas que influenciam a transição',
                                   'Disciplina, nota mínima e efeito quando a nota fica abaixo do mínimo.'),
        'observacoes': ('texto', 'Observações', ''),
    },
    'ADMISSAO_EXAME': {
        'nota_minima_frequencia': ('nota', 'Média mínima de frequência para admissão (0–20)', ''),
        'max_disciplinas_negativas': ('inteiro', 'Máximo de disciplinas negativas para ser admitido', ''),
        'max_faltas_injustificadas': ('inteiro', 'Máximo de faltas injustificadas', ''),
        'disciplinas_obrigatorias': ('lista', 'Disciplinas com nota positiva obrigatória', ''),
        'observacoes': ('texto', 'Observações', ''),
    },
    'JURI': {
        'base_formacao': ('opcao:AREA|TURMA|CLASSE', 'Formar os júris com base em', 'Área/Secção, Turma ou Disciplina (todos os alunos da classe juntos). No 1.º ciclo a base por omissão é a área/secção.'),
        'alunos_por_juri': ('inteiro', 'Alunos por júri (máximo)', ''),
        'vogais_por_juri': ('inteiro', 'Vogais por júri', ''),
        'excluir_professor_da_turma': ('bool', 'Excluir da vigilância o professor que lecciona a turma', ''),
        'observacoes': ('texto', 'Observações', ''),
    },
}

TIPOS = set(CAMPOS)
EFEITOS = {'NAO_TRANSITA': 'Não transita', 'TRANSITA_CONDICIONAL': 'Transita condicionalmente'}


class RegraInvalida(ValueError):
    pass


def _nota(v, rotulo):
    try:
        n = float(str(v).replace(',', '.'))
    except (TypeError, ValueError):
        raise RegraInvalida(f'{rotulo}: indique um número.')
    if not 0 <= n <= 20:
        raise RegraInvalida(f'{rotulo}: a nota tem de estar entre 0 e 20.')
    return round(n, 1)


def _inteiro(v, rotulo):
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        raise RegraInvalida(f'{rotulo}: indique um número inteiro.')
    if n < 0 or n > 100000:
        raise RegraInvalida(f'{rotulo}: valor fora do intervalo permitido.')
    return n


def _lista(v):
    if isinstance(v, str):
        v = [x for x in v.replace(';', ',').split(',')]
    if not isinstance(v, list):
        raise RegraInvalida('Indique uma lista de nomes.')
    vistos, out = set(), []
    for x in v:
        s = str(x).strip()[:150]
        if s and s.lower() not in vistos:
            vistos.add(s.lower())
            out.append(s)
    return out[:60]


def validar_config(tipo, config):
    """Devolve a configuração limpa (só campos conhecidos, sem valores vazios) ou levanta RegraInvalida."""
    if tipo not in TIPOS:
        raise RegraInvalida('Tipo de regra inválido.')
    if not isinstance(config, dict):
        raise RegraInvalida('Configuração inválida.')
    limpa = {}
    for campo, (kind, rotulo, _) in CAMPOS[tipo].items():
        if campo not in config:
            continue
        v = config[campo]
        if v is None or v == '' or v == []:
            continue
        if kind == 'nota':
            limpa[campo] = _nota(v, rotulo)
        elif kind == 'inteiro':
            limpa[campo] = _inteiro(v, rotulo)
        elif kind == 'lista':
            limpa[campo] = _lista(v)
        elif kind == 'texto':
            limpa[campo] = str(v).strip()[:1000]
        elif kind == 'bool':
            limpa[campo] = bool(v) and str(v).lower() not in ('false', '0', 'nao', 'não')
        elif kind.startswith('opcao:'):
            if str(v) not in kind[6:].split('|'):
                raise RegraInvalida(f'{rotulo}: opção inválida.')
            limpa[campo] = str(v)
        elif kind == 'influentes':
            if not isinstance(v, list):
                raise RegraInvalida(f'{rotulo}: lista inválida.')
            itens, vistas = [], set()
            for it in v[:40]:
                nome = str((it or {}).get('disciplina') or '').strip()[:150]
                if not nome or nome.lower() in vistas:
                    continue
                vistas.add(nome.lower())
                efeito = (it or {}).get('efeito')
                if efeito not in EFEITOS:
                    raise RegraInvalida(f'{rotulo}: efeito inválido em «{nome}».')
                itens.append({'disciplina': nome, 'nota_minima': _nota((it or {}).get('nota_minima'), f'Nota mínima de {nome}'),
                              'efeito': efeito})
            if itens:
                limpa[campo] = itens
    if tipo == 'APROVACAO' and 'peso_frequencia' in limpa and 'peso_exame' in limpa \
            and limpa['peso_frequencia'] + limpa['peso_exame'] != 100:
        raise RegraInvalida('O peso da frequência e o peso do exame têm de somar 100%.')
    return limpa


def esquema():
    """Descrição dos campos para o ecrã construir os formulários."""
    return {t: [{'campo': c, 'tipo': k, 'rotulo': r, 'ajuda': a} for c, (k, r, a) in campos.items()]
            for t, campos in CAMPOS.items()}
