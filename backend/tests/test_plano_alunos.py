"""Plano de Alunos e Turmas: fluxo entre classes, repartição por área, turmas, gravação e permissões."""
import base64
import io

import pytest
from openpyxl import load_workbook
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno, PedidoInscricao
from apps.disciplinas.models import AreaSeccao
from apps.percurso.models import Matricula, PlanoAlunos, ResultadoClasse
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

URL = '/api/v1/percurso/plano-alunos/'


def _logo_png():
    b = io.BytesIO()
    Image.new('RGB', (20, 20), (30, 58, 138)).save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


def _escola(sufixo='P'):
    plano = Plano.objects.create(nome=f'PLANO_EFECTIVOS_{sufixo}', preco=2000, duracao_dias=30)
    return Escola.objects.create(nome=f'Escola {sufixo}', nif_cnpj=f'NIF_PA_{sufixo}', email=f'{sufixo}@sige.mz',
                                 status='ATIVA', plano=plano, ano_letivo_ativo=2026, usar_emblema_nacional=False, logo_base64=_logo_png(),
                                 config_classes_exames={'9ª Classe': False, '10ª Classe': False, '11ª Classe': False})


def _cliente(escola, role='DIRECTOR_ESCOLA'):
    user = Usuario.objects.create_user(email=f'{role.lower()}{escola.nif_cnpj}@sige.mz', password='Senha12345!',
                                       role=role, escola=escola)
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    return cliente


def _turma(escola, classe, area='Geral', nome='1'):
    return Turma.objects.create(escola=escola, nome=nome, grau_ano=classe, ano_letivo='2026', area=area)


def _alunos(turma, n, genero, resultado=None, prefixo='', area=None):
    for i in range(n):
        a = Aluno.objects.create(escola=turma.escola, turma=turma, nome=f'{prefixo}{turma.grau_ano}{genero}{i}',
                                 genero=genero, data_nascimento='2010-01-01', ano_ingresso='2026',
                                 area=area or turma.area)
        if resultado:
            m = Matricula.objects.create(escola=turma.escola, aluno=a, ano_lectivo='2026', classe=turma.grau_ano,
                                         area=a.area, turma=turma)
            ResultadoClasse.objects.create(escola=turma.escola, matricula=m, resultado=resultado)


def _montar():
    escola = _escola()
    for classe in ('10ª Classe', '11ª Classe'):
        for i, nome in enumerate(('Letras', 'Ciências')):
            AreaSeccao.objects.create(escola=escola, classe=classe, nome=nome, ordem=i)
    nona = _turma(escola, '9ª Classe')
    _alunos(nona, 40, 'M', 'TRANSITA')
    _alunos(nona, 20, 'F', 'TRANSITA')
    _alunos(nona, 10, 'F', 'NAO_TRANSITA', prefixo='R')
    _alunos(_turma(escola, '10ª Classe', 'Ciências'), 6, 'M', 'TRANSITA')
    return escola


@pytest.mark.django_db
def test_fluxo_area_genero_e_turmas():
    escola = _montar()
    r = _cliente(escola).get(URL)
    assert r.status_code == 200, r.data
    dados = r.data['data']['previsao']
    assert dados['ano_destino'] == '2027'
    classes = {c['classe']: c for c in dados['classes']}
    # 9ª: repetem os 10 reprovados e entram os 70 da classe de entrada (sem anos anteriores)
    assert (classes['9ª Classe']['m'], classes['9ª Classe']['f']) == (40, 40)
    assert classes['9ª Classe']['repetem'] == 10
    # 10ª: recebe os 60 aprovados da 9ª; sem repartição definida segue a actual (tudo Ciências)
    decima = {g['area']: g for g in classes['10ª Classe']['areas']}
    assert (decima['Ciências']['m'], decima['Ciências']['f']) == (40, 20)
    assert decima['Ciências']['turmas'] == 2 and decima['Letras']['turmas'] == 0
    # 11ª: os 6 da 10ª Ciências continuam na sua área
    onze = {g['area']: g for g in classes['11ª Classe']['areas']}
    assert onze['Ciências']['total'] == 6 and onze['Letras']['total'] == 0
    assert dados['totais']['total'] == 80 + 60 + 6
    assert dados['totais']['turmas'] == sum(c['turmas'] for c in dados['classes'])


@pytest.mark.django_db
def test_ajustes_gravar_aprovar_e_exportar():
    escola = _montar()
    cliente = _cliente(escola)
    ajustes = {'lotacao': 40, 'classes': {'10ª Classe': {'areas': {'Letras': 50, 'Ciências': 50}},
                                          '9ª Classe': {'novos_m': 10, 'novos_f': 5, 'aprovacao': 999}}}
    r = cliente.post(URL + 'calcular/', {'parametros': ajustes}, format='json')
    assert r.status_code == 200, r.data
    classes = {c['classe']: c for c in r.data['data']['previsao']['classes']}
    assert [g['total'] for g in classes['10ª Classe']['areas']] == [30, 30]
    assert classes['9ª Classe']['total'] == 25 and classes['9ª Classe']['turmas'] == 1
    assert not PlanoAlunos.objects.exists()

    assert cliente.post(URL + 'aprovar/', {}, format='json').status_code == 400
    r = cliente.put(URL, {'parametros': ajustes}, format='json')
    assert r.status_code == 200, r.data
    assert r.data['data']['parametros']['classes']['9ª Classe']['aprovacao'] == 100      # limitado
    assert cliente.post(URL + 'aprovar/', {}, format='json').data['data']['plano']['estado'] == 'APROVADO'

    pdf = cliente.get(URL + 'exportar/?formato=pdf&carimbo=nao')
    assert pdf.status_code == 200 and pdf.content[:4] == b'%PDF'
    xlsx = cliente.get(URL + 'exportar/?formato=xlsx&carimbo=nao')
    assert xlsx.status_code == 200
    texto = [c.value for linha in load_workbook(io.BytesIO(xlsx.content)).active.iter_rows() for c in linha]
    assert 'TOTAL' in texto and 'Letras' in texto


def _pedido(escola, n, classe, genero, area='', ano='2027', estado='PENDENTE', documento=None):
    for i in range(n):
        ref = f'{PedidoInscricao.objects.count():010d}'
        PedidoInscricao.objects.create(
            escola=escola, referencia=ref, ano_letivo=ano, classe=classe, area=area, nome='Candidato', apelido=ref,
            genero=genero, data_nascimento='2011-01-01', tipo_documento='Cédula Pessoal',
            numero_documento=documento or f'DOC-{ref}', nome_responsavel='Responsável',
            contato_responsavel='+258840000000', estado=estado)


@pytest.mark.django_db
def test_inscricoes_online_sao_o_minimo_de_novos():
    escola = _montar()
    _pedido(escola, 90, '9ª Classe', 'M')                                   # acima da estimativa (40)
    _pedido(escola, 5, '9ª Classe', 'F')                                    # abaixo: não se somam
    _pedido(escola, 8, '10ª Classe', 'F', area='Letras')
    _pedido(escola, 3, '10ª Classe', 'F', estado='REJEITADO')
    _pedido(escola, 3, '10ª Classe', 'F', ano='2026')
    antigo = Aluno.objects.filter(escola=escola, turma__grau_ano='9ª Classe').first()
    antigo.numero_documento = 'JA-MATRICULADO'
    antigo.save(update_fields=['numero_documento'])
    _pedido(escola, 1, '10ª Classe', 'F', documento='JA-MATRICULADO')
    dados = _cliente(escola).get(URL).data['data']['previsao']
    classes = {c['classe']: c for c in dados['classes']}
    assert classes['9ª Classe']['novos_m'] == 90 and classes['9ª Classe']['inscritos'] == 95
    assert classes['9ª Classe']['novos_f'] == 30
    decima = {g['area']: g for g in classes['10ª Classe']['areas']}
    assert decima['Letras']['f'] == 8 and classes['10ª Classe']['inscritos'] == 8
    assert dados['totais']['inscritos'] == 103

    # o valor definido pela Direcção prevalece sobre os pedidos
    r = _cliente(escola, 'ADMIN_ESCOLA').post(
        URL + 'calcular/', {'parametros': {'classes': {'10ª Classe': {'novos_f': 2}}}}, format='json')
    decima = {c['classe']: c for c in r.data['data']['previsao']['classes']}['10ª Classe']
    assert decima['novos_f'] == 2 and {g['area']: g for g in decima['areas']}['Letras']['f'] == 2


@pytest.mark.django_db
def test_so_a_direccao_e_so_a_sua_escola():
    escola = _montar()
    for role in ('SECRETARIA', 'DAP', 'PROFESSOR', 'FINANCEIRO'):
        assert _cliente(escola, role).get(URL).status_code == 403, role
    outra = _escola('Q')
    dados = _cliente(outra).get(URL).data['data']['previsao']
    assert dados['totais']['total'] == 0 and dados['classes'] == []


def test_zero_aparece_nos_documentos():
    from apps.percurso.plano_export import _esc
    assert _esc(0) == '0' and _esc(None) == ''
