"""O Assistente conhece as funcionalidades pedagógicas novas (regras, coordenadores, estatística, encarregado) e respeita o painel de cada perfil."""
import pytest

from apps.assistente.engine import classificar
from apps.assistente.guias import GUIAS
from apps.assistente.modulos import modulos_do_perfil

CASOS = [
    ('DAP', 'como defino as regras pedagogicas', 'guia_regras_pedagogicas_guia'),
    ('DIRECTOR_ESCOLA', 'como defino a formacao de juri por area', 'guia_regras_pedagogicas_guia'),
    ('DAP', 'como faco a nomeacao do director de turma', 'guia_coordenadores_guia'),
    ('ADMIN_ESCOLA', 'como nomear o delegado de disciplina', 'guia_coordenadores_guia'),
    ('PROFESSOR', 'como vejo o meu aproveitamento pedagogico das minhas disciplinas', 'guia_estatistica_pedagogica_guia'),
    ('PROFESSOR', 'como descarrego o mapa do delegado', 'guia_estatistica_pedagogica_guia'),
    ('SECRETARIA', 'qual o codigo do encarregado', 'guia_encarregado_guia'),
    ('DIRECTOR_ESCOLA', 'quem homologa as nomeacoes', 'guia_homologacao_guia'),
]


@pytest.mark.parametrize('role,pergunta,esperado', CASOS, ids=[f'{r}:{p}' for r, p, _ in CASOS])
def test_guias_pedagogicas(role, pergunta, esperado):
    assert classificar(pergunta, role=role)[0] == esperado


def test_todo_guia_com_destino_aponta_para_um_modulo_de_algum_painel():
    todos = set().union(*[modulos_do_perfil(r) for r in ('ADMIN_ESCOLA', 'DAP', 'PROFESSOR', 'SECRETARIA', 'ALUNO', 'FINANCEIRO', 'SUPERADMIN')])
    for g in GUIAS:
        assert g['destino'] is None or g['destino'] in todos, g['id']


def test_perfis_sem_o_modulo_nao_recebem_o_guia_do_painel_alheio():
    # o professor não tem o módulo das regras; o aluno não tem o dos coordenadores
    assert 'regras-pedagogicas' not in modulos_do_perfil('PROFESSOR')
    assert 'coordenadores-pedagogicos' not in modulos_do_perfil('ALUNO')
    assert 'estatistica-pedagogica' in modulos_do_perfil('PROFESSOR')
    assert 'estatistica-pedagogica' not in modulos_do_perfil('DAP')
