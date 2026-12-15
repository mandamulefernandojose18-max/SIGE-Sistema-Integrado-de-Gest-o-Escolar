"""Parâmetros gerais da escola (Definições da escola): valores que antes estavam fixos no código.

Cada parâmetro tem um padrão, um intervalo válido e um rótulo. A escola só guarda o que alterou;
quem precisa do valor chama valor(escola, chave) e recebe o da escola ou o padrão.
As explicações de cada parâmetro dá-as o Assistente Virtual, não o formulário.
"""

# chave -> (padrão, mínimo, máximo, rótulo, unidade)
CATALOGO = {
    'transferencia_prazo_alerta_dias': (7, 1, 90, 'Prazo para alertar transferências pendentes', 'dias'),
    'transferencia_anexo_max_mb': (5, 1, 20, 'Tamanho máximo de cada anexo de transferência', 'MB'),
    'transferencia_anexos_max': (5, 1, 20, 'Máximo de anexos por processo de transferência', 'anexos'),
    'estatistica_idade_min': (11, 3, 30, 'Idade mínima nas estatísticas (abaixo agrupa em «≤ idade»)', 'anos'),
    'estatistica_idade_max': (25, 10, 60, 'Idade máxima nas estatísticas (acima agrupa em «≥ idade»)', 'anos'),
}


class ParametroInvalido(ValueError):
    pass


def valor(escola, chave):
    """Valor definido pela escola para o parâmetro, ou o padrão se não definiu (ou se o guardado for inválido)."""
    padrao, minimo, maximo, _, _ = CATALOGO[chave]
    cfg = getattr(escola, 'parametros_gerais', None) or {}
    try:
        v = int(cfg.get(chave, padrao))
    except (TypeError, ValueError):
        return padrao
    return v if minimo <= v <= maximo else padrao


def todos(escola):
    return [{'chave': c, 'valor': valor(escola, c), 'padrao': p, 'minimo': mn, 'maximo': mx, 'rotulo': r, 'unidade': u,
             'definido': c in (getattr(escola, 'parametros_gerais', None) or {})}
            for c, (p, mn, mx, r, u) in CATALOGO.items()]


def validar(dados):
    """Devolve {chave: inteiro} só com os parâmetros conhecidos e preenchidos. Valor vazio = voltar ao padrão (não entra)."""
    if not isinstance(dados, dict):
        raise ParametroInvalido('Parâmetros inválidos.')
    limpo = {}
    for chave, (_, mn, mx, rotulo, _u) in CATALOGO.items():
        if chave not in dados or dados[chave] in (None, ''):
            continue
        try:
            v = int(str(dados[chave]).strip())
        except ValueError:
            raise ParametroInvalido(f'{rotulo}: indique um número inteiro.')
        if not mn <= v <= mx:
            raise ParametroInvalido(f'{rotulo}: o valor tem de estar entre {mn} e {mx}.')
        limpo[chave] = v
    imin = limpo.get('estatistica_idade_min', CATALOGO['estatistica_idade_min'][0])
    imax = limpo.get('estatistica_idade_max', CATALOGO['estatistica_idade_max'][0])
    if imin >= imax:
        raise ParametroInvalido('A idade mínima das estatísticas tem de ser menor do que a idade máxima.')
    return limpo
