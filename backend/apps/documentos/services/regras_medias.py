"""
Regras centrais de médias dos documentos escolares (Boletim, Declaração, Certificado).

- Média final de uma disciplina (boletim): só existe quando o aluno tem as TRÊS notas
  trimestrais (1º, 2º e 3º trimestres). Com notas em falta mostra-se '-'.
- Média global da classe (declaração / boletim / certificado): só existe quando TODAS as
  disciplinas do aluno têm média final. Com alguma disciplina sem média mostra-se '-'.
"""

VAZIOS = (None, '', '-', '--', '---')

# Limite da nota positiva usado por todos os documentos (cor vermelha, Aprovado/Reprovado, Transita/Não Transita).
# Vem das Regras Pedagógicas da escola para a classe do documento (padrão MEC 9,5 enquanto não for definido).
# Define-se por pedido/geração com definir_limiar_positiva(); contextvars isola pedidos em simultâneo.
import contextvars

_LIMITE_PADRAO = 9.5
_limite_ctx = contextvars.ContextVar('sige_limite_positiva', default=_LIMITE_PADRAO)


def limite_positiva():
    """Menor nota (já arredondada) que conta como positiva no documento em geração."""
    return _limite_ctx.get()


def definir_limiar_positiva(escola, classe, ano_letivo=None):
    """Lê a regra da escola para a classe e fixa o limite para o resto do pedido. Sem regra, volta ao padrão MEC."""
    try:
        from apps.pedagogico.parametros import limiares_aprovacao
        ano = ano_letivo or getattr(escola, 'ano_letivo_ativo', None)
        lim = limiares_aprovacao(escola, classe, ano, 'APROVACAO')
        if not lim['definida']:
            lim = limiares_aprovacao(escola, classe, ano, 'TRANSICAO')
        valor = lim['limite_positiva']
    except Exception:
        valor = _LIMITE_PADRAO
    _limite_ctx.set(valor)
    return valor


def nota_numerica(valor):
    """Converte uma nota (int/float/str '12,5') em float; devolve None se não for nota."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if valor in VAZIOS:
        return None
    try:
        return float(str(valor).strip().replace(',', '.'))
    except (TypeError, ValueError):
        return None


def media_final_trimestral(t1, t2, t3):
    """Média final (inteira, 0–20) só com as 3 notas trimestrais; senão None."""
    notas = [nota_numerica(t) for t in (t1, t2, t3)]
    if any(n is None for n in notas):
        return None
    return int(round(sum(notas) / 3.0 + 1e-9))


def media_final_disciplina(item):
    """Média final de uma disciplina num documento (dict com t1/t2/t3 e media_anual)."""
    return nota_numerica(item.get('media_anual', item.get('mediaFinal', item.get('media_final'))))


def media_global_completa(medias):
    """Média global só quando todas as disciplinas têm média final; senão None."""
    medias = list(medias)
    if not medias or any(nota_numerica(m) is None for m in medias):
        return None
    vals = [nota_numerica(m) for m in medias]
    return round(sum(vals) / len(vals), 1)
