import pytest

from apps.tenants.parametros_gerais import CATALOGO, ParametroInvalido, todos, valor, validar


class _Escola:
    def __init__(self, cfg=None):
        self.parametros_gerais = cfg or {}


def test_padrao_quando_a_escola_nao_definiu():
    assert valor(None, 'transferencia_prazo_alerta_dias') == 7
    assert valor(_Escola(), 'transferencia_anexo_max_mb') == 5


def test_valor_da_escola_e_valor_invalido_guardado():
    assert valor(_Escola({'transferencia_prazo_alerta_dias': 15}), 'transferencia_prazo_alerta_dias') == 15
    assert valor(_Escola({'transferencia_prazo_alerta_dias': 9999}), 'transferencia_prazo_alerta_dias') == 7
    assert valor(_Escola({'transferencia_prazo_alerta_dias': 'x'}), 'transferencia_prazo_alerta_dias') == 7


def test_validar_ignora_vazios_e_desconhecidos():
    assert validar({'transferencia_prazo_alerta_dias': '10', 'transferencia_anexos_max': '', 'outro': 3}) == \
        {'transferencia_prazo_alerta_dias': 10}


@pytest.mark.parametrize('dados', [{'transferencia_prazo_alerta_dias': 0}, {'transferencia_anexo_max_mb': 99},
                                   {'transferencia_anexos_max': 'abc'}])
def test_validar_rejeita_fora_do_intervalo(dados):
    with pytest.raises(ParametroInvalido):
        validar(dados)


def test_faixa_de_idades_padrao_e_da_escola():
    from apps.alunos.estatistica_inicio_ano import _faixa_idades, _rotulo_idade
    assert _faixa_idades(None) == (11, 25)
    faixa = _faixa_idades(_Escola({'estatistica_idade_min': 12, 'estatistica_idade_max': 22}))
    assert faixa == (12, 22)
    assert _rotulo_idade(12, faixa) == '≤12' and _rotulo_idade(22, faixa) == '≥22' and _rotulo_idade(15, faixa) == '15'


def test_idade_minima_tem_de_ser_menor_que_a_maxima():
    with pytest.raises(ParametroInvalido):
        validar({'estatistica_idade_min': 20, 'estatistica_idade_max': 15})
    with pytest.raises(ParametroInvalido):
        validar({'estatistica_idade_min': 28})  # com a máxima por omissão (25)


def test_todos_lista_o_catalogo():
    lista = todos(_Escola({'transferencia_anexos_max': 8}))
    assert {p['chave'] for p in lista} == set(CATALOGO)
    assert next(p for p in lista if p['chave'] == 'transferencia_anexos_max')['definido'] is True
