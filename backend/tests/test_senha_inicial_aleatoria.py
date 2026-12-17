"""Senha inicial por perfil: aleatória só na Direcção (formato, cifra, entrada tolerante, apagamento ao trocar, Cofre,
Folha de acessos e conversão); os restantes perfis entram com a regra de sempre (data de nascimento, telefone, código)."""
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


def _conta(escola, role='DIRECTOR_ESCOLA', **extra):
    return Usuario.objects.create_user(
        email=f'{role.lower()}.{uuid.uuid4().hex[:8]}@sige.mz', nome=f'Conta {role}', role=role, escola=escola,
        password=extra.pop('password', None) or 'x', codigo_acesso=extra.pop('codigo_acesso', f'0101S091.{uuid.uuid4().int % 10**6}'),
        **extra)


def _com_inicial(escola, role='DAP', **extra):
    """Conta criada como o sistema cria (senha = código ⇒ senha inicial do perfil; Direcção: aleatória)."""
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
def test_conta_da_direccao_antiga_sem_copia_continua_a_regra_antiga_ate_ser_convertida(escola):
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
    # linhas: o aluno entra com o código e a data de nascimento; a folha diz como entrar, sem imprimir a senha
    from apps.tenants.folha_acessos import acessos_da_turma
    linhas = acessos_da_turma(turma)
    assert len(linhas) == 1 and linhas[0]['nome'] == 'Maria Silva' and linhas[0]['codigo']
    assert linhas[0]['tipo'] == 'inicial' and 'data de nascimento' in linhas[0]['senha'].lower() and '05.03.2010' not in linhas[0]['senha']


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
def test_chefe_da_secretaria_criado_sem_senha_recebe_senha_aleatoria(escola):
    f = Usuario.objects.create_user(email='semsenha@sige.mz', role='CHEFE_SECRETARIA', escola=escola)
    assert f.codigo_acesso and FORMATO.match(si.senha_inicial_efectiva(f)) and f.check_password(si.senha_inicial_efectiva(f))
    assert not f.check_password(f.codigo_acesso)

# ------------------------------------------------------------------ restantes perfis: a regra de sempre
@pytest.mark.django_db
def test_so_a_direccao_tem_senha_aleatoria(escola):
    for role in ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA'):
        u = _com_inicial(escola, role)
        assert si.e_direccao(u) and si.tem_senha_aleatoria(u) and FORMATO.match(si.senha_inicial_efectiva(u)), role
    for role in ('SECRETARIA', 'PROFESSOR', 'FINANCEIRO'):
        u = _com_inicial(escola, role, telefone='84 123 4567')
        assert not si.e_direccao(u) and not si.tem_senha_aleatoria(u) and u.senha_inicial_cifrada == '', role
        assert si.confere_senha_inicial(u, '841234567') and si.confere_senha_inicial(u, '+258 84 123 4567'), role
        assert u.check_password(si.senha_inicial_efectiva(u)), role
        assert not FORMATO.match(si.senha_inicial_efectiva(u))


@pytest.mark.django_db
def test_sem_telefone_a_senha_inicial_e_o_codigo(escola):
    u = _com_inicial(escola, 'SECRETARIA')
    assert si.confere_senha_inicial(u, u.codigo_acesso) and u.check_password(u.codigo_acesso)
    assert si.regra_senha_inicial(u) == 'o código de acesso'


@pytest.mark.django_db
def test_aluno_entra_com_a_data_de_nascimento(escola):
    import datetime
    from apps.alunos.models import Aluno
    from apps.turmas.models import Turma
    turma = Turma.objects.create(escola=escola, nome='A', grau_ano='10ª Classe', area='Ciências', ano_letivo='2026')
    a = Aluno.objects.create(escola=escola, turma=turma, classe='10ª Classe', nome='Rui', apelido='Cossa',
                             data_nascimento=datetime.date(2010, 3, 5), genero='M', ano_ingresso=2026)
    conta = Usuario.objects.get(aluno_id=a.id)
    assert not si.tem_senha_aleatoria(conta) and conta.check_password('05.03.2010')
    assert si.confere_senha_inicial(conta, '05032010') and not si.confere_senha_inicial(conta, '06.03.2010')
    assert si.regra_senha_inicial(conta) == 'a data de nascimento (dd.mm.aaaa)'


@pytest.mark.django_db
def test_repor_senha_de_quem_nao_e_da_direccao_volta_a_regra_de_sempre(escola):
    dir_ = _direccao(escola)
    u = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    u.set_password('OutraSenha2026!')
    u.senha_redefinida = True
    u.save()
    r = dir_.post(f'/api/v1/auth/usuarios/{u.id}/redefinir-senha/', {'repor_codigo': True}, format='json')
    assert r.status_code == 200, r.content
    assert 'senha_inicial' not in r.json() and 'telefone' in r.json()['message']
    u.refresh_from_db()
    assert u.check_password('841234567') and not u.senha_redefinida and u.senha_inicial_cifrada == ''


@pytest.mark.django_db
def test_cofre_nao_mostra_senha_a_quem_nao_e_da_direccao_mas_diz_como_entra(escola):
    dir_ = _direccao(escola)
    func = _com_inicial(escola, 'SECRETARIA', telefone='841234567')
    chefe = _com_inicial(escola, 'CHEFE_SECRETARIA')
    itens = {i['id']: i for i in dir_.get('/api/v1/escola-admin/usuarios-credenciais').json()['data']}
    assert itens[str(func.id)]['senha_inicial'] == '' and 'telefone' in itens[str(func.id)]['regra_senha_inicial']
    assert FORMATO.match(itens[str(chefe.id)]['senha_inicial'])


@pytest.mark.django_db
def test_comando_devolve_a_regra_de_sempre_a_quem_nao_e_da_direccao(escola):
    prof = _conta(escola, 'PROFESSOR', telefone='841234567')
    prof.senha_redefinida = False
    prof.senha_inicial_cifrada = si.cifrar('ABCD-2345')          # ficou convertido por engano
    prof.set_password('ABCD-2345')
    prof.save()
    antiga_dir = _conta(escola, 'DAP', telefone='842222222')
    antiga_dir.senha_redefinida = False
    antiga_dir.save()

    saida = StringIO()
    call_command('gerar_senhas_iniciais_aleatorias', stdout=saida)          # ensaio: nada muda
    assert 'Ensaio' in saida.getvalue() and Usuario.objects.get(pk=prof.pk).senha_inicial_cifrada
    call_command('gerar_senhas_iniciais_aleatorias', '--aplicar', '--repor-regra-antiga', stdout=StringIO())
    prof.refresh_from_db()
    antiga_dir.refresh_from_db()
    assert prof.senha_inicial_cifrada == '' and prof.check_password('841234567') and not prof.check_password('ABCD-2345')
    assert si.tem_senha_aleatoria(antiga_dir) and not si.confere_senha_inicial(antiga_dir, '842222222')

@pytest.mark.django_db
def test_super_admin_ve_a_senha_inicial_de_todos_os_perfis_e_escolas(escola):
    sa = Usuario.objects.create_superuser(email='sa.cofre@sige.mz', password='SenhaDoDono-2026!')
    prof = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    dir_ = _com_inicial(escola, 'DIRECTOR_ESCOLA')
    ja = _com_inicial(escola, 'DAP')
    ja.senha_redefinida = True
    ja.save()
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(sa).access_token}')
    itens = {i['id']: i for i in c.get(f'/api/v1/escola-admin/usuarios-credenciais?tamanho=100&escola={escola.id}').json()['data']}
    assert itens[str(prof.id)]['senha_inicial'] == '841234567'              # regra de sempre, visível ao Super Admin
    assert FORMATO.match(itens[str(dir_.id)]['senha_inicial'])             # aleatória da Direcção
    assert itens[str(ja.id)]['senha_inicial'] == ''                        # já escolheu a sua: repõe-se com «Gerir Senha»
    # Com uma escola escolhida, o Super Admin continua a ver todos os perfis dessa escola.
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(sa).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    itens = {i['id']: i for i in c.get('/api/v1/escola-admin/usuarios-credenciais').json()['data']}
    assert itens[str(prof.id)]['senha_inicial'] == '841234567'


@pytest.mark.django_db
def test_super_admin_repoe_a_senha_de_qualquer_utilizador(escola):
    sa = Usuario.objects.create_superuser(email='sa.repor@sige.mz', password='SenhaDoDono-2026!')
    alvo = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    alvo.set_password('EscolhidaPelaPessoa1!')
    alvo.senha_redefinida = True
    alvo.save()
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(sa).access_token}')
    r = c.post(f'/api/v1/auth/usuarios/{alvo.id}/redefinir-senha/', {'repor_codigo': True}, format='json')
    assert r.status_code == 200, r.content
    alvo.refresh_from_db()
    assert alvo.check_password('841234567') and not alvo.senha_redefinida
    alvo2 = _com_inicial(escola, 'DAP')
    alvo2.set_password('EscolhidaPelaPessoa1!')
    alvo2.senha_redefinida = True
    alvo2.save()
    r = c.post(f'/api/v1/auth/usuarios/{alvo2.id}/redefinir-senha/', {'repor_codigo': True}, format='json')
    nova = r.json()['senha_inicial']
    alvo2.refresh_from_db()
    assert FORMATO.match(nova) and alvo2.check_password(nova)

# ------------------------------------------------------------------ senha actual visível ao Super Admin (v2.9.219)
def _cliente_sa(escola=None):
    sa = Usuario.objects.filter(role='SUPERADMIN', email='sa.visivel@sige.mz').first() or \
        Usuario.objects.create_superuser(email='sa.visivel@sige.mz', password='SenhaDoDono-2026!')
    c = APIClient(raise_request_exception=False)
    extra = {'HTTP_X_TENANT_ID': str(escola.id)} if escola else {}
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(sa).access_token}', **extra)
    return c


@pytest.mark.django_db
def test_senha_escolhida_fica_cifrada_e_o_super_admin_le_a(escola):
    u = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(u).access_token}', HTTP_X_TENANT_ID=str(escola.id))
    r = c.post('/api/v1/auth/minha-senha', {'senha_atual': '841234567', 'nova_senha': 'MinhaEscolha#2026'}, format='json')
    assert r.status_code == 200, r.content
    u.refresh_from_db()
    assert u.senha_redefinida and u.senha_visivel_cifrada and 'MinhaEscolha' not in u.senha_visivel_cifrada
    assert si.decifrar_visivel(u.senha_visivel_cifrada) == 'MinhaEscolha#2026'

    sa = _cliente_sa()
    itens = {i['id']: i for i in sa.get(f'/api/v1/escola-admin/usuarios-credenciais?tamanho=100&escola={escola.id}').json()['data']}
    assert itens[str(u.id)]['senha_actual'] == 'MinhaEscolha#2026' and itens[str(u.id)]['senha_inicial'] == ''
    assert 'senha_visivel_cifrada' not in itens[str(u.id)]
    # com uma escola escolhida o Super Admin vê o mesmo
    itens = {i['id']: i for i in _cliente_sa(escola).get('/api/v1/escola-admin/usuarios-credenciais').json()['data']}
    assert itens[str(u.id)]['senha_actual'] == 'MinhaEscolha#2026'


@pytest.mark.django_db
def test_a_direccao_nao_ve_a_senha_escolhida_pelos_outros(escola):
    dir_ = _direccao(escola)
    u = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    u.set_password('MinhaEscolha#2026')
    u.senha_redefinida = True
    u.save()
    dados = dir_.get('/api/v1/escola-admin/usuarios-credenciais').json()['data']
    assert all('senha_actual' not in i for i in dados)
    assert 'MinhaEscolha#2026' not in str(dados)


@pytest.mark.django_db
def test_super_admin_repondo_a_senha_ve_a_nova_e_nunca_se_guarda_a_do_proprio_super_admin(escola):
    sa_user = Usuario.objects.create_superuser(email='sa.proprio@sige.mz', password='SenhaDoDono-2026!')
    assert sa_user.senha_visivel_cifrada == ''
    u = _com_inicial(escola, 'DAP')
    u.set_password('Outra#Senha2026')
    u.save()
    assert si.decifrar_visivel(Usuario.objects.get(pk=u.pk).senha_visivel_cifrada) == 'Outra#Senha2026'
    u.set_unusable_password()
    assert u.senha_visivel_cifrada == ''


@pytest.mark.django_db
def test_a_consulta_do_super_admin_fica_na_auditoria(escola):
    from apps.accounts.models import LogAuditoria
    _com_inicial(escola, 'DAP')
    assert _cliente_sa().get(f'/api/v1/escola-admin/usuarios-credenciais?tamanho=100&escola={escola.id}').status_code == 200
    assert LogAuditoria.objects.filter(acao='CONSULTA_SENHAS', entidade='COFRE').exists()

# ------------------------------------------------------------------ Cofre do Super Admin: Escola → Sector/Portal → exportar
def _xlsx_folha(conteudo):
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(conteudo))
    return wb.active


@pytest.mark.django_db
def test_cofre_do_super_admin_exige_escola_ou_pesquisa(escola):
    _com_inicial(escola, 'DAP')
    r = _cliente_sa().get('/api/v1/escola-admin/usuarios-credenciais?tamanho=100')
    assert r.status_code == 200 and r.json()['data'] == [] and r.json()['exige_filtro'] is True
    assert _cliente_sa().get('/api/v1/escola-admin/usuarios-credenciais?sector=pedagogico').json()['data'] == []


@pytest.mark.django_db
def test_cofre_filtra_por_sector_ou_portal_dentro_da_escola(escola):
    dap = _com_inicial(escola, 'DAP')
    prof = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    chefe = _com_inicial(escola, 'CHEFE_SECRETARIA')
    sec = _com_inicial(escola, 'SECRETARIA')

    def ids(sector=''):
        url = f'/api/v1/escola-admin/usuarios-credenciais?tamanho=100&escola={escola.id}' + (f'&sector={sector}' if sector else '')
        return {i['id'] for i in _cliente_sa().get(url).json()['data']}

    assert {str(dap.id), str(prof.id), str(chefe.id), str(sec.id)} <= ids()
    assert ids('pedagogico') == {str(dap.id)}
    assert ids('professores') == {str(prof.id)}
    assert ids('secretaria') == {str(chefe.id), str(sec.id)}
    assert ids('alunos') == set()


@pytest.mark.django_db
def test_exportar_cofre_em_pdf_e_excel_com_as_senhas_do_sector(escola):
    from apps.accounts.models import LogAuditoria
    prof = _com_inicial(escola, 'PROFESSOR', telefone='841234567')
    prof.nome = 'Professor Com Nome Muito Comprido Para Testar'
    prof.save()
    dap = _com_inicial(escola, 'DAP')
    c = _cliente_sa()
    base = f'/api/v1/escola-admin/usuarios-credenciais/exportar?escola={escola.id}'

    r = c.get(base + '&sector=professores&formato=pdf')
    assert r.status_code == 200 and r.content[:4] == b'%PDF' and 'no-store' in r['Cache-Control']

    r = c.get(base + '&sector=professores&formato=xlsx')
    assert r.status_code == 200 and r.content[:2] == b'PK'
    ws = _xlsx_folha(r.content)
    celulas = [str(cel.value) for linha in ws.iter_rows() for cel in linha if cel.value is not None]
    assert '841234567' in celulas and 'Professor Com Nome Muito Comprido Para Testar' in celulas
    assert si.senha_inicial_efectiva(dap) not in celulas                   # só o sector escolhido

    r = c.get(base + '&formato=xlsx')                                       # todos os sectores
    celulas = [str(cel.value) for linha in _xlsx_folha(r.content).iter_rows() for cel in linha if cel.value is not None]
    assert si.senha_inicial_efectiva(dap) in celulas and '841234567' in celulas
    assert LogAuditoria.objects.filter(acao='EXPORTAR_SENHAS', entidade='COFRE').count() == 3


@pytest.mark.django_db
def test_exportar_cofre_regras_de_acesso_e_validacao(escola):
    base = '/api/v1/escola-admin/usuarios-credenciais/exportar'
    c = _cliente_sa()
    assert c.get(base + '?formato=pdf').status_code == 400                   # sem escola
    assert c.get(base + f'?escola={escola.id}&formato=docx').status_code == 400
    assert c.get(base + f'?escola={escola.id}&sector=inventado').status_code == 400
    assert c.get(base + '?escola=lixo&formato=pdf').status_code == 400
    # a Direcção e outros perfis nunca exportam
    dir_ = _direccao(escola)
    assert dir_.get(base + f'?escola={escola.id}&formato=pdf').status_code == 403
    # escola sem utilizadores no sector: documento vazio, não erro
    assert c.get(base + f'?escola={escola.id}&sector=alunos&formato=pdf').status_code == 200


@pytest.mark.django_db
def test_senhas_em_lote_evita_uma_consulta_por_utilizador(escola, django_assert_max_num_queries):
    import datetime
    from apps.alunos.models import Aluno
    from apps.turmas.models import Turma
    turma = Turma.objects.create(escola=escola, nome='A', grau_ano='10ª Classe', area='Ciências', ano_letivo='2026')
    for n in range(6):
        Aluno.objects.create(escola=escola, turma=turma, classe='10ª Classe', nome=f'Aluno{n}', apelido='Cossa',
                             data_nascimento=datetime.date(2010, 3, 5), genero='M', ano_ingresso=2026)
    contas = list(Usuario.objects.filter(role='ALUNO', escola=escola))
    assert len(contas) == 6
    with django_assert_max_num_queries(3):
        res = si.senhas_em_lote(contas)
    assert {v for v, _ in res.values()} == {'05.03.2010'}