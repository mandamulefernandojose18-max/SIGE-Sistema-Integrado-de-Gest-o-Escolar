from apps.pedagogico.parametros import limiares_aprovacao
from apps.pautas.services import areas_reprovadas


def test_padrao_mec_sem_regra_da_escola():
    lim = limiares_aprovacao(None, '10.ª Classe', '2027')
    assert lim['nota_minima'] == 10.0
    assert lim['limite_positiva'] == 9.5
    assert lim['negativa_max'] == 9.4
    assert lim['max_negativas'] == 0
    assert lim['definida'] is False


def test_areas_reprovadas_aceita_limite_da_escola():
    notas = {'CCS': [9.9], 'MCN': [12]}
    assert areas_reprovadas(notas) == []
    assert areas_reprovadas(notas, negativa_max=9.9) == ['CCS']
