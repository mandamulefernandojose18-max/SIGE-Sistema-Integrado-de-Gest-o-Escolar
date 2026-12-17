"""Senha inicial aleatória: formato, cifra, entrada tolerante, apagamento ao trocar, folha de acessos e conversão."""
import re
import uuid
from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano
from common.utils import senha_inicial as si

FORMATO = re.compile(r'^[A-HJKMNP-Z2-9]{4}-[A-HJKMNP-Z2-9]{4}$')


@pytest.fixture
def escola(db):
    plano, _ = Plano.objects.get_or_create(nome='Profissional', defaults={'max_alunos': 1000, 'preco': 3500})
    return Escola.objects.create(nome='Escola SA', codigo_escola='0101S091', nif_cnpj='100000091',
                                 email='sa@sige.mz', plano=plano, status='ATIVA')


def _conta(escola, role='PROFESSOR', **extra):
    return Usuario.objects.create_user(
        email=f'{role.lower()}.{uuid.uuid4().hex[:8]}@sige.mz', nome=f'Conta {role}', role=role, escola=escola,
        password=extra.pop('password', None) or 'x', codigo_acesso=extra.pop('codigo_acesso', f'0101S091.{uuid.uuid4().int % 10**6}'),
        **extra)


def _com_inicial(escola, role='PROFESSOR', **extra):
    """Conta criada como o sistema cria (senha = código ⇒ senha inicial aleatória)."""
    cod = f'0101S091.{uuid.uuid4().int % 10**6}'
    return Usuario.objects.create_user(
        email=f'{role.lower()}.{uuid.uuid4().hex[:8]}@sige.mz', nome=f'Conta {role}', role=role, escola=escola,
        password=cod, codigo_acesso=cod, senha_redefinida=False, **extra)


def _direccao(escola):
    u = _com_inicial(escola, 'DIRECTOR_ESCOLA')
    u.senha_redefinida = True
    u.save()
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    return c


# ------------------------------------------------------------------ geração e cifra
def test_a_senha_tem_o_formato_e_nao_se_repete():
    senhas = {si.gerar_senha_aleatoria() for _ in range(300)}
    assert len(senhas) == 300
    assert all(FORMATO.match(s) for s in senhas)


def test_cifra_ida_e_volta_e_nao_deixa_o_texto_em_claro():
    token = si.cifrar('ABCD-2345')
    assert 'ABCD' not in token and si.decifrar(token) == 'ABCD-2345'
    assert si.decifrar('lixo') is None


def test_chave_diferente_nao_le_a_cifra(settings):
    token = si.cifrar('ABCD-2345')
    settings.SENHA_INICIAL_CHAVE = 'outra-chave'
    assert si.decifrar(token) is None


# ------------------------------------------------------------------ contas
@pytest.mark.django_db
def test_conta_nova_recebe_senha_aleatoria_guardada_cifrada(escola):
    u = _com_inicial(escola)
    senha = si.senha_inicial_efectiva(u)
    assert FORMATO.match(senha)
    assert u.check_password(senha)
    assert senha not in u.senha_inicial_cifrada and not u.senha_redefinida


@pytest.mark.django_db
def test_nao_depende_do_telefone_nem_da_data_de_nascimento(escola):
    u = _com_inicial(escola, telefone='841234567')
    assert not si.confere_senha_inicial(u, '841234567')
    assert not si.confere_senha_inicial(u, u.codigo_acesso)


@pytest.mark.django_db
def test_entrada_aceita_minusculas_e_sem_hifen(escola):
    from apps.accounts.serializers import _validar_senha_ou_codigo_inicial
    u = _com_inicial(escola)
    s = si.senha_inicial_efectiva(u)
    for escrito in (s, s.lower(), s.replace('-', ''), s.lower().replace('-', ' '), f'  {s} '):
        assert _validar_senha_ou_codigo_inicial(u, escrito), escrito
    assert not _validar_senha_ou_codigo_inicial(u, 'ZZZZ-9999')


@pytest.mark.django_db
def test_ao_trocar_a_senha_a_copia_cifrada_desaparece(escola):
    u = _com_inicial(escola)
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': si.senha_inicial_efectiva(u), 'nova_senha': 'Outra!Senha2026'}, format='json')
    assert r.status_code == 200, r.content
    u.refresh_from_db()
    assert u.senha_redefinida and u.senha_inicial_cifrada == ''
    assert si.senha_inicial_efectiva(u) != 'Outra!Senha2026'


@pytest.mark.django_db
def test_a_nova_senha_nao_pode_ser_a_inicial_mesmo_em_minusculas(escola):
    u = _com_inicial(escola)
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    s = si.senha_inicial_efectiva(u)
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': s, 'nova_senha': s.lower()}, format='json')
    assert r.status_code == 400


@pytest.mark.django_db
def test_chave_perdida_nao_faz_voltar_a_regra_antiga(escola, settings):
    u = _com_inicial(escola, telefone='841234567')
    settings.SENHA_INICIAL_CHAVE = 'chave-nova'
    assert si.senha_inicial_efectiva(u) == ''
    assert not si.confere_senha_inicial(u, '841234567')


@pytest.mark.django_db
def test_conta_antiga_sem_copia_continua_a_regra_antiga_ate_ser_convertida(escola):
    u = _conta(escola, telefone='84 123 4567')
    u.senha_redefinida = False
    u.save()
    assert not si.tem_senha_aleatoria(u)
    assert si.confere_senha_inicial(u, '+258 841234567')


@pytest.mark.django_db
def test_repor_senha_gera_outra_e_devolve_a_nova(escola):
    dir_ = _direccao(escola)
    u = _com_inicial(escola)
    antiga = si.senha_inicial_efectiva(u)
    r = dir_.post(f'/api/v1/auth/usuarios/{u.id}/redefinir-senha/', {'repor_codigo': True}, format='json')
    assert r.status_code == 200, r.content
    u.refresh_from_db()
    nova = r.json()['senha_inicial']
    assert FORMATO.match(nova) and nova != antiga and u.check_password(nova) and not u.senha_redefinida


# ------------------------------------------------------------------ entrega
@pytest.mark.django_db
def test_cofre_da_direccao_mostra_a_senha_inicial_so_a_quem_ainda_nao_a_mudou(escola):
    dir_ = _direccao(escola)
    novo = _com_inicial(escola)
    ja = _com_inicial(escola)
    ja.senha_redefinida = True
    ja.save()
    itens = {i['id']: i for i in dir_.get('/api/v1/escola-admin/usuarios-credenciais').json()['data']}
    assert itens[str(novo.id)]['senha_inicial'] == si.senha_inicial_efectiva(novo)
    assert itens[str(ja.id)]['senha_inicial'] == ''
    assert 'senha_inicial_cifrada' not in itens[str(novo.id)]


@pytest.mark.django_db
def test_secretaria_nao_ve_senhas_iniciais(escola):
    u = _com_inicial(escola, 'SECRETARIA')
    u.senha_redefinida = True
    u.save()
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    assert c.get('/api/v1/escola-admin/usuarios-credenciais').status_code == 403
    assert c.get('/api/v1/escola-admin/folha-acessos/pdf?turma=' + str(uuid.uuid4())).status_code == 403


@pytest.mark.django_db
def test_folha_de_acessos_pdf_da_turma(escola):
    from apps.alunos.models import Aluno
    from apps.turmas.models import Turma
    turma = Turma.objects.create(escola=escola, nome='A', grau_ano='10ª Classe', area='Ciências', ano_letivo='2026')
    outra = Turma.objects.create(escola=escola, nome='B', grau_ano='10ª Classe', area='Ciências', ano_letivo='2026')
    import datetime
    a = Aluno.objects.create(escola=escola, turma=turma, classe='10ª Classe', nome='Maria', apelido='Silva',
                             data_nascimento=datetime.date(2010, 3, 5), genero='F', ano_ingresso=2026)
    dir_ = _direccao(escola)
    ops = dir_.get('/api/v1/escola-admin/folha-acessos/turmas?ano=2026').json()['data']
    assert {o['nome'] for o in ops} == {'A', 'B'} and ops[0]['classe'] == '10ª Classe'
    r = dir_.get(f'/api/v1/escola-admin/folha-acessos/pdf?turma={turma.id}')
    assert r.status_code == 200 and r.content[:4] == b'%PDF'
    assert 'no-store' in r['Cache-Control']
    assert dir_.get(f'/api/v1/escola-admin/folha-acessos/pdf?turma={outra.id}').status_code == 200   # turma vazia também sai
    assert dir_.get('/api/v1/escola-admin/folha-acessos/pdf?turma=lixo').status_code == 400
    # linhas: a conta do aluno existe com senha aleatória
    from apps.tenants.folha_acessos import acessos_da_turma
    linhas = acessos_da_turma(turma)
    assert len(linhas) == 1 and FORMATO.match(linhas[0]['senha']) and linhas[0]['aleatoria'] and linhas[0]['nome'] == 'Maria Silva'


@pytest.mark.django_db
def test_folha_de_acessos_nao_deixa_ver_turma_de_outra_escola(escola):
    from apps.turmas.models import Turma
    plano = Plano.objects.first()
    outra = Escola.objects.create(nome='Outra', codigo_escola='0101S092', nif_cnpj='100000092', email='o@sige.mz',
                                  plano=plano, status='ATIVA')
    alheia = Turma.objects.create(escola=outra, nome='X', grau_ano='9ª Classe', ano_letivo='2026')
    assert _direccao(escola).get(f'/api/v1/escola-admin/folha-acessos/pdf?turma={alheia.id}').status_code == 404


# ------------------------------------------------------------------ conversão das contas antigas
@pytest.mark.django_db
def test_comando_converte_so_quem_ainda_nao_mudou_e_nao_imprime_senhas(escola):
    antiga = _conta(escola, telefone='841234567')
    antiga.senha_redefinida = False
    antiga.save()
    mudou = _conta(escola)
    mudou.senha_redefinida = True
    mudou.save()
    hash_mudou = Usuario.objects.get(pk=mudou.pk).password

    saida = StringIO()
    call_command('gerar_senhas_iniciais_aleatorias', stdout=saida)          # ensaio
    assert 'Ensaio' in saida.getvalue()
    assert not si.tem_senha_aleatoria(Usuario.objects.get(pk=antiga.pk))

    saida = StringIO()
    call_command('gerar_senhas_iniciais_aleatorias', '--aplicar', stdout=saida)
    antiga.refresh_from_db()
    assert si.tem_senha_aleatoria(antiga) and not si.confere_senha_inicial(antiga, '841234567')
    assert antiga.check_password(si.senha_inicial_efectiva(antiga))
    assert Usuario.objects.get(pk=mudou.pk).password == hash_mudou
    assert si.senha_inicial_efectiva(antiga) not in saida.getvalue()


@pytest.mark.django_db
def test_mudar_o_codigo_da_conta_nao_muda_a_senha_ja_entregue(escola):
    from common.utils.senha_inicial import garantir_senha_inicial
    u = _com_inicial(escola)
    entregue = si.senha_inicial_efectiva(u)
    u.codigo_acesso = '0101S091.999'
    garantir_senha_inicial(u)
    u.save()
    u.refresh_from_db()
    assert si.senha_inicial_efectiva(u) == entregue and u.check_password(entregue)


@pytest.mark.django_db
def test_funcionario_criado_sem_senha_recebe_senha_aleatoria(escola):
    f = Usuario.objects.create_user(email='semsenha@sige.mz', role='SECRETARIA', escola=escola)
    assert f.codigo_acesso and FORMATO.match(si.senha_inicial_efectiva(f)) and f.check_password(si.senha_inicial_efectiva(f))
    assert not f.check_password(f.codigo_acesso)