"""Leitura central dos limiares pedagógicos definidos pela escola (Definições > Regras Pedagógicas).

Nada de 9,4 / 9,5 / «zero negativas» espalhado pelo código: quem calcula resultados pede aqui os limiares.
Enquanto a escola não definir a regra da classe, aplica-se o padrão oficial do MEC (nota mínima 10, arredondamento
às unidades: 9,5 já é positiva, 9,4 é negativa, nenhuma disciplina negativa).
"""

# Padrão oficial do MEC (usado só quando a escola ainda não definiu a regra da classe).
MEC_NOTA_MINIMA = 10.0
MEC_MAX_NEGATIVAS = 0

_CAMPO_NOTA = {'APROVACAO': 'nota_minima_aprovacao', 'TRANSICAO': 'nota_minima_transicao'}


def limiares_aprovacao(escola, classe, ano_letivo, tipo='APROVACAO'):
    """Devolve {'nota_minima', 'limite_positiva', 'negativa_max', 'max_negativas', 'definida'}.

    - nota_minima: nota mínima de aprovação definida pela escola (padrão MEC 10).
    - limite_positiva: menor valor ainda arredondado para a nota mínima (nota_minima − 0,5 → 9,5).
    - negativa_max: maior valor considerado negativo (limite_positiva − 0,1 → 9,4).
    - max_negativas: máximo de disciplinas negativas admitido (padrão MEC 0).
    """
    cfg = {}
    if escola is not None and classe:
        try:
            from .models import RegraPedagogica
            regra = RegraPedagogica.objects.filter(
                escola=escola, ano_letivo=str(ano_letivo), tipo=tipo, classe=classe).first()
            cfg = (regra.config if regra else None) or {}
        except Exception:
            cfg = {}
    try:
        nota_minima = float(cfg.get(_CAMPO_NOTA.get(tipo, 'nota_minima_aprovacao'), MEC_NOTA_MINIMA))
    except (TypeError, ValueError):
        nota_minima = MEC_NOTA_MINIMA
    try:
        max_neg = int(cfg.get('max_disciplinas_negativas', MEC_MAX_NEGATIVAS))
    except (TypeError, ValueError):
        max_neg = MEC_MAX_NEGATIVAS
    limite_positiva = round(nota_minima - 0.5, 1)
    return {
        'nota_minima': nota_minima,
        'limite_positiva': limite_positiva,
        'negativa_max': round(limite_positiva - 0.1, 1),
        'max_negativas': max_neg,
        'definida': bool(cfg),
    }


def limiares_da_turma(turma, ano_letivo=None):
    """Atalho para pautas: tipo APROVACAO se a classe tem exame, senão TRANSICAO."""
    from apps.pautas.services import turma_tem_exame
    escola = getattr(turma, 'escola', None)
    tipo = 'APROVACAO' if turma_tem_exame(turma) else 'TRANSICAO'
    return limiares_aprovacao(escola, getattr(turma, 'grau_ano', None),
                              ano_letivo or getattr(turma, 'ano_letivo', None), tipo)
