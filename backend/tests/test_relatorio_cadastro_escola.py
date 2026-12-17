"""Relatório de cadastro da escola: PDF confidencial com os dados e o acesso (código e senha) de cada conta da direcção."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import LogAuditoria, Usuario
from apps.tenants.models import Escola, Plano
from common.utils.senha_inicial import senha_inicial_efectiva

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

SENHA_DIRECTOR = 'Dir#Senha2026'


def _texto(resposta):
    doc = fitz.open(stream=resposta.content, filetype='pdf')
    return ' '.join(' '.join(p.get_text() for p in doc).split()), doc


@pytest.fixture
def cenario(db):
    Plano.objects.create(nome='MENSAL', preco=1500, duracao_dias=30)
    sa = Usuario.objects.create_user(email='sa.rel@sige.mz', password='SchoolPass2026!', role='SUPERADMIN', nome='Super Rel')
    super_c = APIClient()
    super_c.force_authenticate(sa)
    r = super_c.post('/api/v1/saas-admin/escolas', {
        'nome': 'Escola Relatório Cadastro', 'nif_cnpj': '500111222', 'email': 'rel@sige.edu.mz',
        'telefone': '+258 21 000 111', 'provincia': 'Gaza', 'distrito': 'Chibuto',
        'director_nome': 'Maria Chissano', 'chefe_secretaria_nome': 'José Macamo',
        'adminTelefone': '841111111', 'secretariaTelefone': '842222222', 'adminSenha': SENHA_DIRECTOR,
    }, format='json')
    assert r.status_code == 201, r.content
    escola = Escola.objects.get(nif_cnpj='500111222')
    outro = Usuario.objects.create_user(email='adm.rel@sige.mz', password='SchoolPass2026!', role='ADMIN_ESCOLA',
                                        nome='Admin Rel', escola=escola)
    admin_c = APIClient()
    admin_c.force_authenticate(outro)
    return {'super': super_c, 'admin': admin_c, 'escola': escola, 'url': f'/api/v1/saas-admin/escolas/{escola.id}/relatorio-cadastro'}


def _corpo_escola(**extra):
    return {'nome': 'Escola Senhas Fracas', 'nif_cnpj': '500333444', 'email': 'fraca@sige.edu.mz', 'telefone': '+258 21 000 222',
            'provincia': 'Gaza', 'distrito': 'Chibuto', **extra}


@pytest.mark.django_db
class TestSenhasDoCadastroNaoSaoFracas:
    """Nunca há senha por omissão (123456): o que for escrito tem de ser forte, e vazio deixa o 1.º acesso."""

    @pytest.mark.parametrize('senha', ['123456', '12345678', 'Password', 'abc', 'aaaaaaaaaa', '00000000', '  1234567  '])
    def test_cadastro_recusa_senha_fraca_e_nao_cria_nada(self, cenario, senha):
        r = cenario['super'].post('/api/v1/saas-admin/escolas', _corpo_escola(adminSenha=senha), format='json')
        assert r.status_code == 400, senha
        assert 'senha' in r.data['message'].lower()
        assert not Escola.objects.filter(nif_cnpj='500333444').exists()

    @pytest.mark.parametrize('campo', ['dapSenha', 'secretariaSenha'])
    def test_recusa_tambem_as_senhas_do_dap_e_da_secretaria(self, cenario, campo):
        r = cenario['super'].post('/api/v1/saas-admin/escolas', _corpo_escola(**{campo: '123456'}), format='json')
        assert r.status_code == 400 and not Escola.objects.filter(nif_cnpj='500333444').exists()

    def test_edicao_da_escola_tambem_recusa(self, cenario):
        r = cenario['super'].patch(f"/api/v1/saas-admin/escolas/{cenario['escola'].id}/", {'adminSenha': '123456'}, format='json')
        assert r.status_code == 400
        assert not Usuario.objects.get(escola=cenario['escola'], role='ADMIN_ESCOLA', codigo_acesso__endswith='.1').check_password('123456')

    def test_senha_forte_e_senha_vazia_sao_aceites(self, cenario):
        forte = cenario['super'].post('/api/v1/saas-admin/escolas', _corpo_escola(adminSenha='Kx7#mQ2vTz9p'), format='json')
        assert forte.status_code == 201, forte.content
        vazia = cenario['super'].post('/api/v1/saas-admin/escolas', _corpo_escola(
            nome='Escola Sem Senha', nif_cnpj='500333555', email='semsenha@sige.edu.mz'), format='json')
        assert vazia.status_code == 201, vazia.content
        director = Usuario.objects.get(escola__nif_cnpj='500333555', role='ADMIN_ESCOLA')
        assert director.senha_redefinida is False and not director.check_password('123456')


@pytest.mark.django_db
class TestRelatorioCadastro:
    def test_so_o_super_admin_descarrega(self, cenario):
        assert cenario['admin'].get(cenario['url']).status_code == 403
        assert cenario['admin'].post(cenario['url'], {}, format='json').status_code == 403
        assert APIClient().get(cenario['url']).status_code == 401
        assert cenario['super'].get(cenario['url']).status_code == 200

    def test_devolve_pdf_sem_cache_e_fica_na_auditoria(self, cenario):
        r = cenario['super'].get(cenario['url'])
        assert r['Content-Type'] == 'application/pdf'
        assert r.content.startswith(b'%PDF')
        assert 'attachment' in r['Content-Disposition'] and cenario['escola'].codigo_escola in r['Content-Disposition']
        assert 'no-store' in r['Cache-Control']
        log = LogAuditoria.objects.get(acao='RELATORIO_CADASTRO')
        assert log.escola_id == cenario['escola'].id and 'Super Rel' in log.descricao

    def test_traz_dados_da_escola_e_o_codigo_de_cada_conta(self, cenario):
        texto, _ = _texto(cenario['super'].get(cenario['url']))
        e = cenario['escola']
        for esperado in (e.nome, e.codigo_escola, '500111222', 'rel@sige.edu.mz', 'Gaza', 'Chibuto', 'Maria Chissano',
                         'José Macamo', 'Director da Escola', 'Director Pedagógico', 'Chefe da Secretaria',
                         'https://sigesaas.duckdns.org/'):
            assert esperado in texto, esperado
        for u in Usuario.objects.filter(escola=e, role__in=('ADMIN_ESCOLA', 'DAP', 'CHEFE_SECRETARIA')):
            assert u.codigo_acesso in texto

    def test_senha_inicial_aparece_e_a_definida_no_cadastro_so_com_prova(self, cenario):
        e = cenario['escola']
        chefe = Usuario.objects.get(escola=e, role='CHEFE_SECRETARIA')
        dap = Usuario.objects.get(escola=e, role='DAP')
        # Contas no 1.º acesso: a senha inicial (telefone ou código) imprime-se
        texto, _ = _texto(cenario['super'].get(cenario['url']))
        assert senha_inicial_efectiva(chefe) in texto and senha_inicial_efectiva(dap) in texto
        # A senha que o Super Admin escolheu para o Director só existe cifrada: o GET não a conhece
        assert SENHA_DIRECTOR not in texto and 'não recuperável' in texto
        # O POST com a senha do cadastro mostra-a, porque confere com o hash gravado
        texto, _ = _texto(cenario['super'].post(cenario['url'], {'adminSenha': SENHA_DIRECTOR}, format='json'))
        assert SENHA_DIRECTOR in texto
        # Uma senha que não confere nunca é impressa
        texto, _ = _texto(cenario['super'].post(cenario['url'], {'adminSenha': 'OutraSenha#99'}, format='json'))
        assert 'OutraSenha#99' not in texto and SENHA_DIRECTOR not in texto

    def test_senha_mudada_pelo_utilizador_nunca_se_mostra(self, cenario):
        chefe = Usuario.objects.get(escola=cenario['escola'], role='CHEFE_SECRETARIA')
        inicial = senha_inicial_efectiva(chefe)
        chefe.set_password('MinhaNova#2026')
        chefe.senha_redefinida = True
        chefe.save()
        texto, _ = _texto(cenario['super'].post(cenario['url'], {'secretariaSenha': 'Errada#1'}, format='json'))
        assert inicial not in texto and 'MinhaNova#2026' not in texto

    def test_nada_e_gravado_pelo_relatorio(self, cenario):
        antes = list(Usuario.objects.filter(escola=cenario['escola']).values_list('id', 'password', 'senha_redefinida'))
        cenario['super'].post(cenario['url'], {'adminSenha': SENHA_DIRECTOR}, format='json')
        assert list(Usuario.objects.filter(escola=cenario['escola']).values_list('id', 'password', 'senha_redefinida')) == antes

    def test_regras_de_pdf_times_a4_horizontal_e_sem_palavras_cortadas(self, cenario):
        _, doc = _texto(cenario['super'].post(cenario['url'], {'adminSenha': SENHA_DIRECTOR}, format='json'))
        pagina = doc[0]
        assert pagina.rect.width > pagina.rect.height                      # A4 horizontal
        # fontes dos textos realmente escritos (o ReportLab declara Helvetica em todo o PDF sem a usar)
        fontes = {s['font'] for p in doc for b in p.get_text('dict')['blocks'] if b.get('type') == 0
                  for ln in b['lines'] for s in ln['spans'] if s['text'].strip()}
        assert fontes and all('Times' in f for f in fontes), fontes       # só Times New Roman
        # cada código e e-mail cabe inteiro numa só linha (nenhuma palavra partida a meio)
        linhas = [ln.strip() for p in doc for ln in p.get_text().splitlines()]
        for u in Usuario.objects.filter(escola=cenario['escola'], role__in=('ADMIN_ESCOLA', 'DAP', 'CHEFE_SECRETARIA')):
            assert u.codigo_acesso in linhas and u.email in linhas

    def test_varias_contas_repetem_o_cabecalho_da_tabela(self, cenario):
        e = cenario['escola']
        for i in range(14):
            Usuario.objects.create_user(email=f'sec{i}@sige.mz', password='SchoolPass2026!', role='SECRETARIA',
                                        nome=f'Funcionário da Secretaria Número {i}', escola=e, codigo_acesso=f'SECR-{i:03d}')
        _, doc = _texto(cenario['super'].get(cenario['url']))
        assert len(doc) >= 2
        paginas = [' '.join(p.get_text().split()) for p in doc]
        com_contas = [t for t in paginas if 'SECR-' in t]
        assert len(com_contas) >= 2 and all('Código de utilizador' in t for t in com_contas)
