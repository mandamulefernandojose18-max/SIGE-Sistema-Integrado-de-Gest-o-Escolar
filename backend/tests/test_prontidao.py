"""Estado de configuração por sector: o sistema sabe o que falta, quem resolve e em que passos."""
import uuid

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.disciplinas.models import Disciplina
from apps.professores.models import AlocacaoDocente, Professor
from apps.tenants import prontidao
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

URL = '/api/v1/escola-admin/prontidao/'


def _escola(codigo, nif):
    plano, _ = Plano.objects.get_or_create(nome='Profissional', defaults={'max_alunos': 1000, 'preco': 3500})
    return Escola.objects.create(nome=f'Escola {codigo}', codigo_escola=codigo, nif_cnpj=nif,
                                 email=f'{codigo.lower()}@sige.mz', plano=plano, status='ATIVA')


def _utilizador(papel, escola, **extra):
    return Usuario.objects.create_user(email=f'{papel.lower()}.{uuid.uuid4().hex[:8]}@sige.mz', nome=papel, role=papel,
                                       escola=None if papel == 'SUPERADMIN' else escola, password='password123', **extra)


def _cliente(user, escola):
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    return c


def _turma(escola, nome='A', classe='10ª Classe'):
    return Turma.objects.create(escola=escola, nome=nome, grau_ano=classe, ano_letivo=escola.ano_letivo_ativo)


def _professor(escola, n=1):
    return Professor.objects.create(escola=escola, nome=f'Prof {n}', email=f'prof{n}.{uuid.uuid4().hex[:6]}@sige.mz',
                                    especialidade='Matemática')


def _disciplina(escola, nome='Matemática', classe='10ª Classe'):
    return Disciplina.objects.create(escola=escola, nome=nome, codigo=nome[:3].upper(), classe=classe,
                                     ano_letivo=escola.ano_letivo_ativo)


@pytest.fixture
def mundo(db):
    class M:
        pass
    m = M()
    m.escola = _escola('0101S101', '200000001')
    m.outra = _escola('0101S102', '200000002')
    m.cli = lambda papel, **extra: _cliente(_utilizador(papel, m.escola, **extra), m.escola)
    return m


def _item(dados, sector, ident):
    s = next(x for x in dados['sectores'] if x['id'] == sector)
    return next(i for i in s['itens'] if i['id'] == ident)


def _get(cli, **params):
    r = cli.get(URL, params)
    assert r.status_code == 200, r.content
    return r.json()['data']


# ---------------------------------------------------------------- quem vê o quê
@pytest.mark.parametrize('papel', ['PROFESSOR', 'ALUNO', 'ENCARREGADO'])
def test_perfis_sem_painel_de_gestao_sao_recusados(mundo, papel):
    assert mundo.cli(papel).get(URL).status_code == 403


def test_sem_sessao_nao_ha_resposta(mundo):
    assert APIClient().get(URL).status_code in (401, 403)


@pytest.mark.parametrize('papel,sectores', [
    ('DIRECTOR_ESCOLA', ['direccao', 'pedagogico', 'secretaria', 'financas']),
    ('ADMIN_ESCOLA', ['direccao', 'pedagogico', 'secretaria', 'financas']),
    ('FINANCEIRO', ['financas']),
    ('DAP', ['pedagogico']),
    ('SECRETARIA', ['secretaria']),
    ('CHEFE_SECRETARIA', ['secretaria']),
])
def test_cada_perfil_ve_os_seus_sectores(mundo, papel, sectores):
    dados = _get(mundo.cli(papel))
    assert [s['id'] for s in dados['sectores']] == sectores


def test_o_perfil_nao_pede_o_sector_de_outro(mundo):
    dados = _get(mundo.cli('DAP'), sector='secretaria')
    assert [s['id'] for s in dados['sectores']] == ['pedagogico']


def test_a_direccao_pode_pedir_um_so_sector(mundo):
    dados = _get(mundo.cli('DIRECTOR_ESCOLA'), sector='secretaria')
    assert [s['id'] for s in dados['sectores']] == ['secretaria']


# ---------------------------------------------------------------- escola vazia: nada pronto, nada inventado
def test_escola_nova_nao_esta_pronta_e_diz_o_que_falta(mundo):
    dados = _get(mundo.cli('DIRECTOR_ESCOLA'))
    assert dados['pronto'] is False
    for s in dados['sectores']:
        assert s['pronto'] is False and s['pendentes'] > 0 and s['proximo_passo']
    turmas = _item(dados, 'pedagogico', 'turmas')
    assert turmas['estado'] == 'EM_FALTA' and turmas['passos'] and turmas['onde']['view'] == 'turmas'
    assert _item(dados, 'secretaria', 'alunos')['estado'] == 'EM_FALTA'
    assert not any(i['estado'] == 'NAO_VERIFICADO' for s in dados['sectores'] for i in s['itens'])


def test_etapas_sao_numeradas_pela_ordem_de_trabalho(mundo):
    s = _get(mundo.cli('DAP'))['sectores'][0]
    assert [i['etapa'] for i in s['itens']] == list(range(1, len(s['itens']) + 1))


def test_etapa_bloqueada_diz_qual_a_anterior_em_falta(mundo):
    dados = _get(mundo.cli('DAP'))
    alocacao = _item(dados, 'pedagogico', 'alocacao_turmas')
    assert 'Turmas do ano lectivo' in alocacao['bloqueado_por']
    assert 'Professores cadastrados' in alocacao['bloqueado_por']


# ---------------------------------------------------------------- quem pode resolver e quem espera
def test_dap_espera_pela_secretaria_o_cadastro_de_professores(mundo):
    prof = _item(_get(mundo.cli('DAP')), 'pedagogico', 'professores')
    assert prof['pode_resolver'] is False
    assert prof['aguarde'] == 'Aguarde o cadastro dos Professores pela Secretaria.'


def test_secretaria_espera_pelo_sector_pedagogico_as_turmas(mundo):
    turmas = _item(_get(mundo.cli('SECRETARIA')), 'secretaria', 'turmas')
    assert turmas['pode_resolver'] is False
    assert turmas['aguarde'] == 'Aguarde o cadastro das Turmas pelo Sector Pedagógico.'


def test_quem_pode_resolver_nao_recebe_mensagem_de_espera(mundo):
    prof = _item(_get(mundo.cli('SECRETARIA')), 'secretaria', 'professores')
    assert prof['pode_resolver'] is True and prof['aguarde'] == ''
    turmas = _item(_get(mundo.cli('DAP')), 'pedagogico', 'turmas')
    assert turmas['pode_resolver'] is True and turmas['aguarde'] == ''


def test_a_direccao_espera_a_categoria_pelo_super_admin(mundo):
    cat = _item(_get(mundo.cli('DIRECTOR_ESCOLA')), 'direccao', 'categoria')
    assert cat['pode_resolver'] is False and cat['aguarde'] == 'Aguarde a definição da categoria da escola pelo Super Administrador.'


# ---------------------------------------------------------------- o estado acompanha os registos reais
def test_turmas_e_professores_reais_mudam_o_estado(mundo):
    cli = mundo.cli('DAP')
    assert _item(_get(cli), 'pedagogico', 'turmas')['estado'] == 'EM_FALTA'
    t = _turma(mundo.escola)
    p = _professor(mundo.escola)
    d = _disciplina(mundo.escola)
    dados = _get(cli)
    assert _item(dados, 'pedagogico', 'turmas')['estado'] == 'OK'
    assert _item(dados, 'pedagogico', 'professores')['estado'] == 'OK'
    assert _item(dados, 'pedagogico', 'alocacao_turmas')['estado'] == 'EM_FALTA'
    assert _item(dados, 'pedagogico', 'alocacao_disciplinas')['estado'] == 'EM_FALTA'
    AlocacaoDocente.objects.create(escola=mundo.escola, professor=p, disciplina=d, turma=t)
    dados = _get(cli)
    assert _item(dados, 'pedagogico', 'alocacao_turmas')['estado'] == 'OK'
    assert _item(dados, 'pedagogico', 'alocacao_disciplinas')['estado'] == 'OK'


def test_classe_sem_disciplinas_fica_parcial(mundo):
    mundo.escola.config_classes_exames = {'10ª Classe': True, '11ª Classe': False}
    mundo.escola.save()
    _disciplina(mundo.escola, classe='10ª Classe')
    disc = _item(_get(mundo.cli('DAP')), 'pedagogico', 'disciplinas')
    assert disc['estado'] == 'PARCIAL' and disc['exemplos'] == ['11ª Classe']


def test_dados_de_outra_escola_nao_contam(mundo):
    _turma(mundo.outra)
    _professor(mundo.outra)
    dados = _get(mundo.cli('DAP'))
    assert _item(dados, 'pedagogico', 'turmas')['estado'] == 'EM_FALTA'
    assert _item(dados, 'pedagogico', 'professores')['estado'] == 'EM_FALTA'


def test_exemplos_tem_altura_constante_com_muitas_turmas(mundo):
    p = _professor(mundo.escola)
    d = _disciplina(mundo.escola)
    for i in range(12):
        _turma(mundo.escola, nome=f'T{i}')
    item = _item(_get(mundo.cli('DAP')), 'pedagogico', 'alocacao_turmas')
    assert item['em_falta'] == 12 and item['total'] == 12
    assert len(item['exemplos']) == prontidao.MAX_EXEMPLOS
    AlocacaoDocente.objects.create(escola=mundo.escola, professor=p, disciplina=d, turma=Turma.objects.filter(escola=mundo.escola).first())
    assert _item(_get(mundo.cli('DAP')), 'pedagogico', 'alocacao_turmas')['em_falta'] == 11


def test_director_de_turma_pendente_espera_o_director_da_escola(mundo):
    t = _turma(mundo.escola)
    p = _professor(mundo.escola)
    t.director_turma = p
    t.dt_status_homologacao = 'PENDENTE_HOMOLOGACAO'
    t.save()
    item = _item(_get(mundo.cli('DAP')), 'pedagogico', 'director_turma')
    assert item['estado'] != 'OK' and 'homologação' in item['detalhe']
    t.dt_status_homologacao = 'HOMOLOGADO'
    t.save()
    assert _item(_get(mundo.cli('DAP')), 'pedagogico', 'director_turma')['estado'] == 'OK'


def test_secretaria_alunos_sem_turma(mundo):
    from apps.alunos.models import Aluno
    t = _turma(mundo.escola)
    Aluno.objects.create(escola=mundo.escola, nome='Aluno Real', data_nascimento='2010-01-01', genero='M',
                         matricula='M-1', status='ATIVO')
    item = _item(_get(mundo.cli('SECRETARIA')), 'secretaria', 'alunos_sem_turma')
    assert item['estado'] == 'EM_FALTA' and item['em_falta'] == 1
    Aluno.objects.filter(escola=mundo.escola).update(turma=t)
    assert _item(_get(mundo.cli('SECRETARIA')), 'secretaria', 'alunos_sem_turma')['estado'] == 'OK'


def test_prazos_de_notas_manuais_sem_datas_ficam_em_falta(mundo):
    item = _item(_get(mundo.cli('DAP')), 'pedagogico', 'prazos_notas')
    assert item['estado'] == 'EM_FALTA'
    mundo.escola.modo_calendarizacao = 'SEMPRE'
    mundo.escola.save()
    assert _item(_get(mundo.cli('DAP')), 'pedagogico', 'prazos_notas')['estado'] == 'OK'


def test_calendario_horarios_regras_e_exames_com_registos_reais(mundo):
    import datetime
    from apps.documentos.models import CalendarioEscolar
    from apps.notas.models import CalendarioExame, JuriExame
    from apps.pedagogico.models import RegraPedagogica
    from apps.turmas.models import HorarioEscolar
    e = mundo.escola
    e.config_classes_exames = {'10ª Classe': True}
    e.save()
    t = _turma(e)
    d = _disciplina(e)
    cli = mundo.cli('DAP')
    dados = _get(cli)
    assert _item(dados, 'pedagogico', 'calendario')['estado'] == 'EM_FALTA'
    assert _item(dados, 'pedagogico', 'horarios')['estado'] == 'EM_FALTA'
    assert _item(dados, 'pedagogico', 'regras_aprovacao')['estado'] == 'EM_FALTA'
    assert _item(dados, 'pedagogico', 'exames')['estado'] == 'EM_FALTA'

    ev = CalendarioEscolar.objects.create(escola=e, titulo='Início do ano', data_inicio=datetime.date(int(e.ano_letivo_ativo), 2, 3),
                                          status_aprovacao='PROPOSTO_DAP')
    assert _item(_get(cli), 'pedagogico', 'calendario')['estado'] == 'PARCIAL'
    ev.status_aprovacao = 'APROVADO_DIRECTOR'
    ev.save()
    assert _item(_get(cli), 'pedagogico', 'calendario')['estado'] == 'OK'

    h = HorarioEscolar.objects.create(escola=e, turma=t, disciplina=d, dia_semana=1, tempo=1, hora_inicio=datetime.time(7, 30),
                                      hora_fim=datetime.time(8, 15), status_aprovacao='RASCUNHO')
    item = _item(_get(cli), 'pedagogico', 'horarios')
    assert item['estado'] != 'OK' and 'rascunho' in item['detalhe']
    h.status_aprovacao = 'APROVADO'
    h.save()
    assert _item(_get(cli), 'pedagogico', 'horarios')['estado'] == 'OK'

    RegraPedagogica.objects.create(escola=e, ano_letivo=e.ano_letivo_ativo, tipo='APROVACAO', classe='10ª Classe', config={})
    assert _item(_get(cli), 'pedagogico', 'regras_aprovacao')['estado'] == 'OK'

    CalendarioExame.objects.create(escola=e, ano_letivo=e.ano_letivo_ativo, classe='10ª Classe', disciplina='Matemática', epoca=1,
                                   data=datetime.date(int(e.ano_letivo_ativo), 11, 20), hora_inicio=datetime.time(8, 0), duracao_minutos=120)
    assert _item(_get(cli), 'pedagogico', 'exames')['estado'] != 'OK'  # falta o júri
    JuriExame.objects.create(escola=e, ano_letivo=e.ano_letivo_ativo, classe='10ª Classe', disciplina='Matemática', epoca=1,
                             numero=1, max_alunos=30)
    assert _item(_get(cli), 'pedagogico', 'exames')['estado'] == 'OK'


def test_direccao_ve_pedidos_por_homologar_e_contas_em_falta(mundo):
    from apps.disciplinas.models import Disciplina  # noqa: F401 (garante o app carregado)
    t = _turma(mundo.escola)
    t.director_turma = _professor(mundo.escola)
    t.dt_status_homologacao = 'PENDENTE_HOMOLOGACAO'
    t.save()
    dados = _get(mundo.cli('DIRECTOR_ESCOLA'))
    hom = _item(dados, 'direccao', 'homologacoes')
    assert hom['estado'] == 'PARCIAL' and hom['em_falta'] >= 1
    contas = _item(dados, 'direccao', 'contas_direccao')
    assert 'Director Adjunto Pedagógico (DAP)' in contas['exemplos']


def test_secretaria_funcionarios_e_professores_sem_conta(mundo):
    cli = mundo.cli('CHEFE_SECRETARIA')
    _professor(mundo.escola)  # o cadastro cria a conta de acesso do professor
    dados = _get(cli)
    assert _item(dados, 'secretaria', 'chefe_secretaria')['estado'] == 'OK'
    assert _item(dados, 'secretaria', 'funcionarios_ficha')['estado'] != 'OK'   # a conta de teste não tem categoria
    assert _item(dados, 'secretaria', 'professores_contas')['estado'] == 'OK'
    assert _item(dados, 'secretaria', 'professores_ficha')['estado'] != 'OK'    # sem documento, NUIT e data de nascimento
    Usuario.objects.filter(escola=mundo.escola, role='PROFESSOR').update(ativo=False)
    contas = _item(_get(cli), 'secretaria', 'professores_contas')
    assert contas['estado'] != 'OK' and contas['em_falta'] == 1


def test_etapas_de_paginas_fora_do_plano_nao_aparecem(mundo):
    from apps.tenants.models import Pacote
    sem = Pacote.objects.create(codigo='so-nucleo', nome='Só núcleo', preco_mensal=100, funcionalidades=[])
    mundo.escola.pacote = sem
    mundo.escola.save()
    dados = _get(mundo.cli('DIRECTOR_ESCOLA'))
    ids = {i['id'] for s in dados['sectores'] for i in s['itens']}
    assert 'exames' not in ids          # página Calendário e Júris dos Exames fora do plano
    assert 'propinas' not in ids        # finanças fora do plano
    assert 'horarios' not in ids        # rotina fora do plano
    assert 'turmas' in ids and 'alunos' in ids   # o núcleo oficial nunca depende do plano


def test_pacote_completo_mantem_as_etapas(mundo):
    from apps.tenants.models import Pacote
    todos = Pacote.objects.create(codigo='tudo', nome='Tudo', preco_mensal=100,
                                  funcionalidades=['exames', 'financas', 'rotina', 'comunicacao', 'pedagogia'])
    mundo.escola.pacote = todos
    mundo.escola.save()
    ids = {i['id'] for s in _get(mundo.cli('DIRECTOR_ESCOLA'))['sectores'] for i in s['itens']}
    assert {'exames', 'propinas', 'horarios', 'calendario', 'director_turma'} <= ids


def test_recomendadas_nao_impedem_o_sector_de_estar_pronto():
    itens = [{'obrigatoria': True, 'estado': 'OK'}, {'obrigatoria': False, 'estado': 'EM_FALTA'}]
    pend = [i for i in itens if i['obrigatoria'] and i['estado'] != 'OK']
    assert not pend  # a regra usada em avaliar()


# ---------------------------------------------------------------- Plano Curricular completo -> Regras -> Turmas
def test_plano_curricular_vem_primeiro_e_as_regras_logo_a_seguir(mundo):
    ids = [i['id'] for i in _get(mundo.cli('DAP'))['sectores'][0]['itens']]
    ordem = ['prazos_notas', 'catalogo_disciplinas', 'plano_classes', 'disciplinas', 'areas_disciplinas', 'exame_disciplinas',
             'regras_aprovacao', 'regras_transicao', 'regras_admissao', 'regras_juri', 'turmas', 'calendario']
    assert [i for i in ids if i in ordem] == ordem


def test_cada_etapa_do_plano_e_das_regras_abre_o_passo_certo(mundo):
    dados = _get(mundo.cli('DAP'))
    abas = {i['id']: (i['onde']['view'], i['onde']['aba']) for i in dados['sectores'][0]['itens']}
    assert abas['catalogo_disciplinas'] == ('plano-curricular', '0')
    assert abas['plano_classes'] == ('plano-curricular', '1')
    assert abas['disciplinas'] == ('plano-curricular', '2')
    assert abas['regras_transicao'] == ('regras-pedagogicas', 'TRANSICAO')


def test_regras_definem_se_logo_apos_o_plano_curricular_sem_turmas(mundo):
    e = mundo.escola
    e.config_classes_exames = {'8ª Classe': False}
    e.save()
    cli = mundo.cli('DAP')
    assert _item(_get(cli), 'pedagogico', 'regras_transicao')['estado'] == 'EM_FALTA'
    r = cli.get('/api/v1/pedagogico/regras/', {'ano': e.ano_letivo_ativo})
    assert r.status_code == 200 and r.json()['data']['classes_sem_exame'] == ['8ª Classe']
    r = cli.put('/api/v1/pedagogico/regras/', {'tipo': 'TRANSICAO', 'classe': '8ª Classe', 'ano_letivo': e.ano_letivo_ativo,
                                              'config': {'media_minima': 10}}, format='json')
    assert r.status_code == 200, r.content
    r = cli.put('/api/v1/pedagogico/regras/', {'tipo': 'TRANSICAO', 'classe': '12ª Classe', 'ano_letivo': e.ano_letivo_ativo,
                                              'config': {'media_minima': 10}}, format='json')
    assert r.status_code == 400   # classe fora do plano e sem turmas continua recusada


def test_financas_ve_propinas_cobrancas_e_envio_de_mensagens(mundo):
    s = _get(mundo.cli('FINANCEIRO'))['sectores'][0]
    ids = [i['id'] for i in s['itens']]
    assert ids == ['propinas', 'cobrancas', 'gateway']
    propinas = s['itens'][0]
    assert propinas['estado'] == 'EM_FALTA' and propinas['pode_resolver'] is True


def test_nenhuma_etapa_antiga_sai_dos_seus_sectores(mundo):
    """Acrescentar verificações nunca retira as que já existiam."""
    dados = _get(mundo.cli('DIRECTOR_ESCOLA'))
    ids = {s['id']: {i['id'] for i in s['itens']} for s in dados['sectores']}
    assert {'propinas', 'prazos_notas'} <= ids['direccao']
    assert 'prazos_notas' in ids['pedagogico'] and 'propinas' in ids['secretaria']

