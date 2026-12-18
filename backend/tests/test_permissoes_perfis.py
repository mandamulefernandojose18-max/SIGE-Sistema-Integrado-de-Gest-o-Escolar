"""Quem pode fazer o quê na API. Usa tokens JWT verdadeiros, para passar pela mesma cadeia que o navegador."""
import datetime
import json
import re
import uuid
from decimal import Decimal

import pytest
from django.apps import apps as registo
from django.db import models, transaction
from django.urls import URLPattern, URLResolver, get_resolver, resolve
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from tests.contas_teste import configurar_formas
from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.tenants.models import Escola, Plano
from common.permissions.portal import portal_pode

PORTAL = ['ALUNO', 'ENCARREGADO']
DIRECCAO = ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA']
TODOS = DIRECCAO + ['DAP', 'CHEFE_SECRETARIA', 'SECRETARIA', 'FINANCEIRO', 'PROFESSOR'] + PORTAL
SEC = ['SECRETARIA', 'CHEFE_SECRETARIA']


# ---------------------------------------------------------------- cenário
class Fabrica:
    """Cria o registo mínimo de um modelo (e dos registos de que depende) na base de testes."""

    def __init__(self, escola, utilizador):
        self.fixos = {Escola: escola, Usuario: utilizador}

    def criar(self, modelo, profundidade=0, **dados):
        campos = {}
        for f in modelo._meta.fields:
            if f.name in dados or f.primary_key or getattr(f, 'auto_now', False) or getattr(f, 'auto_now_add', False):
                continue
            if f.is_relation:
                alvo = f.related_model
                if alvo is Usuario and f.null:
                    continue
                if (f.null and f.name not in ('escola', 'turma', 'aluno', 'disciplina', 'professor')) or profundidade > 4:
                    continue
                if alvo not in self.fixos:
                    self.fixos[alvo] = self.criar(alvo, profundidade + 1)
                campos[f.name] = self.fixos[alvo]
                continue
            if f.has_default() or f.null:
                continue
            marca = uuid.uuid4().hex
            if f.choices:
                valor = f.choices[0][0]
            elif isinstance(f, models.EmailField):
                valor = f'{marca[:10]}@sige.mz'
            elif isinstance(f, models.DateTimeField):
                valor = timezone.now()
            elif isinstance(f, models.DateField):
                valor = datetime.date(2026, 3, 9)
            elif isinstance(f, models.TimeField):
                valor = datetime.time(8, 0)
            elif isinstance(f, models.DecimalField):
                valor = Decimal('10')
            elif isinstance(f, (models.IntegerField, models.FloatField)):
                valor = 1
            elif isinstance(f, models.JSONField):
                valor = {}
            elif isinstance(f, models.BooleanField):
                valor = False
            else:
                valor = ('T' + marca)[:min(f.max_length or 20, 12)]
            campos[f.name] = valor
        return modelo.objects.create(**campos, **dados)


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


@pytest.fixture
def mundo(db):
    class M:
        pass
    m = M()
    m.escola = _escola('0101S009', '100000009')
    configurar_formas(m.escola)
    m.outra = _escola('0101S010', '100000010')
    m.director = _utilizador('DIRECTOR_ESCOLA', m.escola)
    m.f = Fabrica(m.escola, m.director)
    from apps.turmas.models import Turma
    from apps.professores.models import Professor
    m.turma = m.f.fixos[Turma] = m.f.criar(Turma)
    m.meu = m.f.criar(Aluno)
    m.outro = m.f.criar(Aluno)
    m.f.fixos[Aluno] = m.meu
    m.professor = m.f.fixos[Professor] = m.f.criar(Professor)

    def cli(papel, **extra):
        if papel == 'ALUNO':
            extra.setdefault('aluno_id', m.meu.id)
        if papel == 'ENCARREGADO':
            extra.setdefault('aluno_id', m.meu.id)
        if papel == 'PROFESSOR':
            extra.setdefault('professor_id', m.professor.id)
        return _cliente(_utilizador(papel, m.escola, **extra), m.escola)
    m.cli = cli
    return m


def _desfeito(funcao):
    with transaction.atomic():
        resultado = funcao()
        transaction.set_rollback(True)
    return resultado


# ---------------------------------------------------------------- o portal em todas as rotas
def _rotas():
    def percorrer(padroes, prefixo=''):
        for p in padroes:
            if isinstance(p, URLResolver):
                yield from percorrer(p.url_patterns, prefixo + str(p.pattern))
            elif isinstance(p, URLPattern):
                yield prefixo + str(p.pattern)
    vistas = set()
    for caminho in percorrer(get_resolver().url_patterns):
        if 'format>' in caminho:
            continue
        caminho = caminho.replace('(?:/)?', '').replace('/?', '/').replace('^', '').replace('$', '').replace('\\.', '.')
        valor = lambda nome: '1' if nome in ('n', 'serial', 'ano') else str(uuid.uuid4())
        caminho = re.sub(r'\(\?P<(\w+)>(?:[^()]|\([^()]*\))*\)', lambda x: valor(x.group(1)), caminho)
        caminho = re.sub(r'<(?:\w+:)?(\w+)>', lambda x: valor(x.group(1)), caminho)
        caminho = '/' + re.sub('/+', '/', caminho)
        if caminho.startswith(('/api/v1/', '/ferramentas/')) and not re.search(r'[()<>?\\]', caminho):
            vistas.add(caminho)
    return sorted(vistas)


@pytest.mark.parametrize('papel', PORTAL)
def test_portal_so_chega_as_rotas_declaradas(mundo, papel):
    """Em TODAS as rotas da API: o que não está na lista do portal responde 403 (rota nova nasce fechada)."""
    user = _utilizador(papel, mundo.escola, aluno_id=mundo.meu.id)
    c = _cliente(user, mundo.escola)
    rotas = _rotas()
    assert len(rotas) > 300
    abertas = []
    for rota in rotas:
        for metodo in ('get', 'post', 'put', 'patch', 'delete'):
            if portal_pode(user, metodo.upper(), rota):
                continue
            estado = _desfeito(lambda: getattr(c, metodo)(rota).status_code)
            if estado != 403:
                abertas.append((metodo, rota, estado))
    assert not abertas, abertas[:20]


@pytest.mark.parametrize('metodo,caminho', [
    ('GET', '/api/v1/pagamentos/folha-salarios/'), ('GET', '/api/v1/pagamentos/transacoes/'),
    ('GET', '/api/v1/ferramentas/provas-anti-ia/lista/'), ('GET', '/ferramentas/provas-anti-ia/lista/'),
    ('GET', '/api/v1/notas/'), ('GET', '/api/v1/certificados/'),
    ('POST', '/api/v1/pagamentos/'), ('POST', '/api/v1/alunos/'), ('DELETE', f'/api/v1/alunos/{uuid.uuid4()}/'),
    ('POST', '/api/v1/notas/prazos-trimestres/'), ('POST', '/api/v1/turmas/renumerar-turmas/'),
    ('POST', f'/api/v1/auth/usuarios/{uuid.uuid4()}/redefinir-senha/'), ('GET', '/api/v1alunosx/'),
])
def test_exemplos_fechados_ao_portal(mundo, metodo, caminho):
    user = _utilizador('ALUNO', mundo.escola, aluno_id=mundo.meu.id)
    assert not portal_pode(user, metodo, caminho)


@pytest.mark.parametrize('via', ['cookie', 'query'])
def test_token_em_cookie_ou_na_url_ja_nao_autentica(mundo, via):
    """O token só vale no cabeçalho Authorization (na URL ficaria nos registos; em cookie as vistas csrf_exempt ficariam expostas)."""
    token = str(RefreshToken.for_user(_utilizador('DIRECTOR_ESCOLA', mundo.escola)).access_token)
    c = APIClient()
    url = '/api/v1/ferramentas/provas-anti-ia/lista/'
    if via == 'cookie':
        c.cookies['sige_token'] = token
    else:
        url += f'?token={token}'
    assert c.get(url).status_code == 401
    # o mesmo token, no cabeçalho, continua a funcionar
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    assert c.get('/api/v1/ferramentas/provas-anti-ia/lista/').status_code == 200


@pytest.mark.parametrize('papel', PORTAL)
def test_portal_ve_apenas_o_seu(mundo, papel):
    from apps.pagamentos.models import Pagamento
    minha = mundo.f.criar(Pagamento)
    alheia = mundo.f.criar(Pagamento, aluno=mundo.outro)
    c = mundo.cli(papel)
    r = c.get('/api/v1/alunos/')
    itens = r.data.get('results', r.data.get('data'))
    assert r.status_code == 200 and [str(i['id']) for i in itens] == [str(mundo.meu.id)]
    assert c.get(f'/api/v1/alunos/{mundo.outro.id}/').status_code == 404
    p = c.get('/api/v1/professores/')
    assert p.status_code == 200 and not p.data.get('results', p.data.get('data'))
    assert c.get('/api/v1/turmas/').status_code == 200
    assert c.get('/api/v1/turmas/horarios/').status_code == 200
    for documento in ('boletim', 'declaracao', 'certificado', 'ficha', 'recibo'):
        assert c.get(f'/api/v1/impressao/{documento}/{mundo.outro.id}/pdf/').status_code == 403, documento
    assert c.get(f'/api/v1/impressao/recibo/{alheia.id}/pdf/').status_code == 403
    # O próprio recibo só sai em PDF depois de a Direcção Pedagógica autorizar.
    assert c.get(f'/api/v1/impressao/recibo/{minha.id}/pdf/').status_code == 403
    mundo.escola.portal_exportacao_pdf = True
    mundo.escola.portal_exportacao_documentos = ['RECIBOS']
    mundo.escola.save()
    assert c.get(f'/api/v1/impressao/recibo/{minha.id}/pdf/').status_code != 403


# ---------------------------------------------------------------- equipa: editar e apagar por recurso
RECURSOS = [
    ('alunos.Aluno', '/api/v1/alunos/', DIRECCAO + SEC),
    ('disciplinas.Disciplina', '/api/v1/disciplinas/', DIRECCAO + ['DAP']),
    ('turmas.Turma', '/api/v1/turmas/', DIRECCAO + ['DAP']),
    ('turmas.HorarioEscolar', '/api/v1/turmas/horarios/', DIRECCAO + ['DAP']),
    ('professores.Professor', '/api/v1/professores/', DIRECCAO + ['DAP'] + SEC),
    ('tenants.AnoLectivo', '/api/v1/anos-letivos/', DIRECCAO),
    ('certificados.Certificado', '/api/v1/certificados/', DIRECCAO + SEC),
    ('documentos.ComunicadoEscolar', '/api/v1/documentos/comunicados/', DIRECCAO),
    ('material_escolar.MaterialEscolar', '/api/v1/material-escolar/', DIRECCAO + ['DAP', 'PROFESSOR']),
    ('notas.PlanoAulaSumario', '/api/v1/notas/planos-sumarios/', DIRECCAO + ['PROFESSOR']),
    ('notas.OcorrenciaDisciplinar', '/api/v1/notas/ocorrencias/', DIRECCAO),
    ('pagamentos.PlanoPagamentoEscola', '/api/v1/pagamentos/planos-escola/', DIRECCAO + ['FINANCEIRO', 'CHEFE_SECRETARIA']),
    ('pagamentos.Pagamento', '/api/v1/pagamentos/', DIRECCAO + ['FINANCEIRO']),
    ('pagamentos.TransacaoFinanceira', '/api/v1/pagamentos/transacoes/', DIRECCAO + ['FINANCEIRO']),
    ('pagamentos.FolhaSalario', '/api/v1/pagamentos/folha-salarios/', DIRECCAO + ['FINANCEIRO']),
    ('pagamentos.ItemPatrimonio', '/api/v1/pagamentos/patrimonio/', DIRECCAO + ['FINANCEIRO']),
]


@pytest.mark.parametrize('rotulo,base,escrevem', RECURSOS, ids=[r[0] for r in RECURSOS])
def test_quem_edita_e_apaga(mundo, rotulo, base, escrevem):
    modelo = registo.get_model(rotulo)
    obj = mundo.f.criar(modelo)
    url = f'{base}{obj.pk}/'
    for papel in TODOS:
        c = mundo.cli(papel)
        editar = _desfeito(lambda: c.patch(url, {}, format='json').status_code)
        apagar = _desfeito(lambda: c.delete(url).status_code)
        if papel in escrevem:
            assert editar == 200 and apagar in (200, 204), (papel, editar, apagar)
        else:
            assert editar in (403, 404) and apagar in (403, 404), (papel, editar, apagar)
        assert modelo.objects.filter(pk=obj.pk).exists()


@pytest.mark.parametrize('rotulo,base,escrevem', RECURSOS, ids=[r[0] for r in RECURSOS])
def test_ninguem_muda_a_escola(mundo, rotulo, base, escrevem):
    modelo = registo.get_model(rotulo)
    if not any(f.name == 'escola' for f in modelo._meta.fields):
        pytest.skip('sem campo escola')
    obj = mundo.f.criar(modelo)
    c = _cliente(mundo.director, mundo.escola)
    _desfeito(lambda: c.patch(f'{base}{obj.pk}/', {'escola': str(mundo.outra.id)}, format='json'))
    r = c.patch(f'{base}{obj.pk}/', {'escola': str(mundo.outra.id)}, format='json')
    obj.refresh_from_db()
    assert obj.escola_id == mundo.escola.id, r.status_code


@pytest.mark.parametrize('rotulo,base,leem', [
    ('pagamentos.FolhaSalario', '/api/v1/pagamentos/folha-salarios/', DIRECCAO + ['FINANCEIRO', 'DAP'] + SEC),
    ('pagamentos.TransacaoFinanceira', '/api/v1/pagamentos/transacoes/', DIRECCAO + ['FINANCEIRO']),
    ('pagamentos.ItemPatrimonio', '/api/v1/pagamentos/patrimonio/', DIRECCAO + ['FINANCEIRO']),
    ('pagamentos.Pagamento', '/api/v1/pagamentos/', DIRECCAO + ['FINANCEIRO'] + SEC + PORTAL),
])
def test_quem_le_as_financas(mundo, rotulo, base, leem):
    mundo.f.criar(registo.get_model(rotulo))
    for papel in TODOS:
        estado = mundo.cli(papel).get(base).status_code
        assert estado == (200 if papel in leem else 403), (papel, estado)


@pytest.mark.parametrize('rotulo,base,campo,aprovado', [
    ('pagamentos.TransacaoFinanceira', '/api/v1/pagamentos/transacoes/', 'status_aprovacao', 'APROVADO_DIRECTOR'),
    ('pagamentos.FolhaSalario', '/api/v1/pagamentos/folha-salarios/', 'status', 'APROVADO_DIRECTOR'),
    ('pagamentos.ItemPatrimonio', '/api/v1/pagamentos/patrimonio/', 'status_validacao', 'HOMOLOGADO_DIRECTOR'),
])
def test_financas_nao_aprova_nem_altera_o_aprovado(mundo, rotulo, base, campo, aprovado):
    modelo = registo.get_model(rotulo)
    obj = mundo.f.criar(modelo)
    c = mundo.cli('FINANCEIRO')
    c.patch(f'{base}{obj.pk}/', {campo: aprovado}, format='json')
    obj.refresh_from_db()
    assert getattr(obj, campo) != aprovado
    modelo.objects.filter(pk=obj.pk).update(**{campo: aprovado})
    assert c.patch(f'{base}{obj.pk}/', {}, format='json').status_code == 403
    assert c.delete(f'{base}{obj.pk}/').status_code == 403


def test_professor_so_altera_o_seu_sumario(mundo):
    from apps.notas.models import PlanoAulaSumario
    from apps.professores.models import Professor
    colega = mundo.f.criar(Professor)
    alheio = mundo.f.criar(PlanoAulaSumario, professor=colega)
    c = mundo.cli('PROFESSOR')
    assert c.delete(f'/api/v1/notas/planos-sumarios/{alheio.pk}/').status_code in (403, 404)
    assert PlanoAulaSumario.objects.filter(pk=alheio.pk).exists()


@pytest.mark.parametrize('caminho,metodo,podem', [
    ('/api/v1/notas/prazos-trimestres/', 'post', DIRECCAO + ['DAP']),
    ('/api/v1/escola-admin/classes-exames/', 'post', DIRECCAO + ['DAP']),
    ('/api/v1/escola-admin/toggle-notas/', 'post', DIRECCAO + ['DAP']),
    ('/api/v1/escola-admin/info/', 'put', DIRECCAO),
    ('/api/v1/turmas/renumerar-turmas/', 'post', DIRECCAO + ['DAP']),
    ('/api/v1/professores/alocar/', 'post', DIRECCAO + ['DAP']),
    ('/api/v1/notas/autorizacoes/', 'post', DIRECCAO + ['DAP']),
])
def test_configuracao_da_escola(mundo, caminho, metodo, podem):
    for papel in TODOS:
        c = mundo.cli(papel)
        estado = _desfeito(lambda: getattr(c, metodo)(caminho, {}, format='json').status_code)
        if papel in podem:
            assert estado != 403, papel
        else:
            assert estado == 403, (papel, estado)


@pytest.mark.parametrize('papel', TODOS)
def test_so_a_direccao_redefine_palavras_passe(mundo, papel):
    alvo = _utilizador('ADMIN_ESCOLA', mundo.escola)
    antes = alvo.password
    r = mundo.cli(papel).post(f'/api/v1/auth/usuarios/{alvo.id}/redefinir-senha/', {'novaSenha': 'OutraSenhaForte2026!'}, format='json')
    alvo.refresh_from_db()
    assert (r.status_code == 200, alvo.password != antes) == ((True, True) if papel in DIRECCAO else (False, False)), r.status_code


@pytest.mark.parametrize('papel', ['SECRETARIA', 'CHEFE_SECRETARIA', 'FINANCEIRO', 'PROFESSOR', 'DAP', 'DIRECTOR_ESCOLA'])
def test_provas_por_libertar(mundo, papel):
    from apps.ferramentas.models import ProvaBlindada
    prova = ProvaBlindada.objects.create(escola=mundo.escola, codigo_autenticidade='TESTE123', titulo='P', disciplina='X',
                                         classe='10ª', data_bloqueio_ia=timezone.now() + datetime.timedelta(days=5))
    estado = mundo.cli(papel).get(f'/api/v1/ferramentas/provas-anti-ia/{prova.id}/detalhe/').status_code
    assert estado == (200 if papel in ('DAP', 'DIRECTOR_ESCOLA', 'PROFESSOR') else 403)


@pytest.mark.parametrize('papel,estado', [('SECRETARIA', 200), ('FINANCEIRO', 200), ('PROFESSOR', 403), ('DAP', 403)])
def test_quem_confirma_pagamentos(mundo, papel, estado):
    from apps.pagamentos.models import Pagamento
    p = mundo.f.criar(Pagamento)
    r = mundo.cli(papel).post(f'/api/v1/pagamentos/{p.pk}/liquidar/', {'metodo_pagamento': 'NUMERARIO'}, format='json')
    p.refresh_from_db()
    assert r.status_code == estado and (p.status == 'PAGO') == (estado == 200)


def test_nao_se_liga_um_registo_a_outra_escola(mundo):
    from apps.turmas.models import Turma
    alheia = Fabrica(mundo.outra, mundo.director).criar(Turma)
    c = _cliente(mundo.director, mundo.escola)
    r = c.patch(f'/api/v1/alunos/{mundo.meu.id}/', {'turma': str(alheia.id)}, format='json')
    mundo.meu.refresh_from_db()
    assert r.status_code == 400 and mundo.meu.turma_id != alheia.id


@pytest.mark.parametrize('papel', PORTAL)
def test_assinatura_saas_recusada_ao_portal(mundo, papel):
    r = mundo.cli(papel).get('/api/v1/saas/minha-assinatura/')
    assert r.status_code == 403 and 'não reflectem' in r.data['message']


@pytest.mark.parametrize('papel,rotulo,base', [
    ('DAP', 'disciplinas.Disciplina', '/api/v1/disciplinas/'),
    ('DAP', 'turmas.Turma', '/api/v1/turmas/'),
    ('PROFESSOR', 'documentos.ComunicadoEscolar', '/api/v1/documentos/comunicados/'),
    ('PROFESSOR', 'notas.PlanoAulaSumario', '/api/v1/notas/planos-sumarios/'),
    ('PROFESSOR', 'notas.OcorrenciaDisciplinar', '/api/v1/notas/ocorrencias/'),
    ('FINANCEIRO', 'pagamentos.TransacaoFinanceira', '/api/v1/pagamentos/transacoes/'),
    ('FINANCEIRO', 'pagamentos.FolhaSalario', '/api/v1/pagamentos/folha-salarios/'),
    ('FINANCEIRO', 'pagamentos.ItemPatrimonio', '/api/v1/pagamentos/patrimonio/'),
    ('DIRECTOR_ESCOLA', 'pagamentos.FolhaSalario', '/api/v1/pagamentos/folha-salarios/'),
])
def test_quem_pode_continua_a_criar_e_a_editar_o_que_e_seu(mundo, papel, rotulo, base):
    modelo = registo.get_model(rotulo)
    obj = mundo.f.criar(modelo)
    serializador = resolve(base).func.cls.serializer_class
    campos = serializador().fields
    dados = {k: v for k, v in serializador(obj).data.items() if v is not None and k in campos and not campos[k].read_only}
    modelo.objects.filter(pk=obj.pk).delete()
    c = mundo.cli(papel)
    existentes = set(modelo.objects.values_list('pk', flat=True))
    r = c.post(base, json.loads(json.dumps(dados, default=str)), format='json')
    assert r.status_code == 201, (r.status_code, getattr(r, 'data', None))
    novo = modelo.objects.exclude(pk__in=existentes).get()
    assert novo.escola_id == mundo.escola.id
    assert c.patch(f'{base}{novo.pk}/', {}, format='json').status_code == 200


@pytest.mark.parametrize('metodo,caminho', [
    ('get', 'notas/autorizacoes/{id}/'), ('post', 'notas/autorizacoes/{id}/'),
    ('delete', 'notas/provas-fisicas/gabaritos-guardados/'), ('get', 'notas/provas-fisicas/gabaritos-guardados/{id}/'),
    ('post', 'notas/provas-fisicas/gabaritos-guardados/{id}/'), ('delete', 'notas/provas-fisicas/{id}/leitura-omr/upload/'),
    ('post', 'notas/provas-fisicas/{id}/leitura-omr/upload/{id}/'), ('get', 'notas/provas-fisicas/{id}/corrigir-lote/'),
    ('post', 'notas/provas-fisicas/{id}/corrigir-lote/{id}/'), ('delete', 'notas/provas-fisicas/{id}/folhas-pendentes/'),
])
def test_metodo_na_variante_errada_do_endereco_responde_405(mundo, metodo, caminho):
    c = _cliente(mundo.director, mundo.escola)
    url = '/api/v1/' + caminho.replace('{id}', str(uuid.uuid4()))
    assert getattr(c, metodo)(url).status_code == 405


@pytest.mark.parametrize('papel', ['SUPERADMIN', 'DIRECTOR_ESCOLA', 'PROFESSOR'])  # os outros perfis têm os testes acima
def test_nenhuma_rota_rebenta(mundo, papel):
    """Identificadores inexistentes ou pedidos vazios dão uma resposta de erro, nunca uma excepção (500)."""
    c = mundo.cli(papel)
    c.raise_request_exception = True
    for rota in _rotas():
        for metodo in ('get', 'post', 'put', 'patch', 'delete'):
            dados = {} if metodo == 'get' else {'data': {}, 'format': 'json'}
            estado = _desfeito(lambda: getattr(c, metodo)(rota, **dados).status_code)
            assert estado < 500, (metodo, rota, estado)


def test_horarios_voltam_a_responder(mundo):
    from apps.turmas.models import HorarioEscolar
    mundo.f.criar(HorarioEscolar)
    assert _cliente(mundo.director, mundo.escola).get('/api/v1/turmas/horarios/').status_code == 200


# ---------------------------------------------------------------- portal: exportação só PDF e autorizada
def test_portal_exportacao_estado_visivel_ao_aluno(mundo):
    mundo.escola.portal_exportacao_pdf = True
    mundo.escola.portal_exportacao_documentos = ['FALTAS']
    mundo.escola.save()
    c = mundo.cli('ALUNO')
    r = c.get('/api/v1/alunos/me/exportacao/')
    assert r.status_code == 200 and r.data['data']['documentos'] == ['FALTAS']


def test_aluno_nunca_recebe_excel(mundo):
    mundo.escola.portal_exportacao_pdf = True
    mundo.escola.portal_exportacao_documentos = ['BOLETIM', 'FALTAS', 'EXAMES']
    mundo.escola.save()
    c = mundo.cli('ALUNO')
    assert c.get('/api/v1/alunos/me/faltas/xlsx/?ano=2026').status_code == 403
    assert c.get(f'/api/v1/impressao/boletim/{mundo.meu.id}/xlsx/').status_code == 403
    assert c.get(f'/api/v1/impressao/boletim/{mundo.meu.id}/docx/').status_code == 403
    assert c.get('/api/v1/alunos/me/calendario-exames/pdf/?formato=xlsx').status_code == 403


def test_pdf_do_boletim_exige_autorizacao(mundo):
    c = mundo.cli('ALUNO')
    assert c.get(f'/api/v1/impressao/boletim/{mundo.meu.id}/pdf/').status_code == 403
    assert c.get('/api/v1/alunos/me/faltas/pdf/?ano=2026').status_code == 403

