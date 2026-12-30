"""
O Assistente tem de conhecer o sistema tal como ele é: estes testes travam um menu sem conhecimento, um ecrã novo que
passe despercebido, uma resposta sobre páginas de outro painel e a IA opcional ligada sem ordem.
"""
import json
from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.assistente import conhecimento, extractor, ia
from apps.assistente.modulos import MODULOS_POR_PERFIL
from apps.escudo.services import ia_sigeima
from apps.tenants.models import Escola

URL = '/api/v1/assistente/perguntar/'
CHAVES_IA = ('SIGE_ASSISTENTE_IA_CHAVE_CLAUDE', 'SIGE_ASSISTENTE_IA_CHAVE_GEMINI', 'SIGE_ASSISTENTE_IA_LIMITE_DIA',
             'SIGE_IA_PROVEDOR', 'SIGE_IA_CHAVE', 'SIGE_IA_URL', 'GEMINI_API_KEY', 'GROQ_API_KEY', 'OPENROUTER_API_KEY',
             'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')


@pytest.fixture(autouse=True)
def sem_ia(monkeypatch):
    """Nenhum teste pode chamar um serviço externo, mesmo que a máquina tenha chaves."""
    for nome in CHAVES_IA:
        monkeypatch.delenv(nome, raising=False)


# ---------------------------------------------------------------- o conhecimento acompanha o sistema
@pytest.mark.parametrize('role', sorted(MODULOS_POR_PERFIL))
def test_cada_pagina_de_cada_painel_tem_conhecimento(role):
    modulos = MODULOS_POR_PERFIL[role]
    conhecidas = {t.view for t in conhecimento.temas(role, modulos) if t.view}
    assert modulos - conhecidas - {'assistente'} == set()


def _frontend_de_ensaio(raiz):
    (raiz / 'js' / 'modules' / 'painel-escola').mkdir(parents=True)
    (raiz / 'pages' / 'painel-escola').mkdir(parents=True)
    (raiz / 'js' / 'app.js').write_text(
        "const MAPA_PAINEIS = {\n  SECRETARIA: 'painel-secretaria',\n};\n"
        "const MENUS_POR_PAINEL = {\n  'painel-secretaria': [\n"
        "    { id: 'cantina', titulo: 'Cantina Escolar', icone: 'bi-cup', categoria: 'Serviços' },\n  ]\n};\n", encoding='utf-8')
    return raiz / 'pages' / 'painel-escola' / 'cantina.html'


def test_pagina_botao_e_campo_novos_sao_lidos_sozinhos(tmp_path):
    pagina = _frontend_de_ensaio(tmp_path)
    pagina.write_text('<h5>Ementa da semana</h5><label>Prato do dia *</label><button>Publicar ementa</button>', encoding='utf-8')
    (tmp_path / 'js' / 'modules' / 'painel-escola' / 'cantina.js').write_text(
        'el.innerHTML = `<button class="btn">Fechar a cantina</button><th>Preço</th>`;', encoding='utf-8')

    dados = extractor.gerar(tmp_path)

    assert dados['titulos']['cantina']['painel-secretaria'] == ['Cantina Escolar', 'Serviços']
    ecra = dados['ecras']['painel-escola/cantina']
    assert {'Publicar ementa', 'Fechar a cantina'} <= set(ecra['botoes'])
    assert ecra['seccoes'] == ['Ementa da semana']
    assert ecra['campos'] == ['Prato do dia'] and ecra['obrigatorios'] == ['Prato do dia']
    assert ecra['colunas'] == ['Preço']


def test_extractor_nao_guarda_codigo_nem_enderecos(tmp_path):
    pagina = _frontend_de_ensaio(tmp_path)
    endereco = '.'.join(['10', '0', '0', '7'])
    pagina.write_text(f'<button>Ligar a {endereco}</button><button>${{nome}}</button><button>Guardar</button>', encoding='utf-8')

    assert extractor.gerar(tmp_path)['ecras']['painel-escola/cantina']['botoes'] == ['Guardar']


def test_sem_frontend_nao_gera_nada(tmp_path):
    assert extractor.gerar(tmp_path / 'nao-existe') is None
    assert extractor.gravar(tmp_path / 'nao-existe', tmp_path / 'saida.json') is None
    assert not (tmp_path / 'saida.json').exists()


def test_ficheiro_de_producao_e_valido():
    """O contentor de produção não vê o frontend: responde a partir deste ficheiro (refeito em cada deploy)."""
    dados = json.loads(extractor.DESTINO.read_text(encoding='utf-8'))
    assert dados['titulos'] and dados['ecras'] and dados['mapa_paineis']


def test_sem_o_frontend_como_em_producao(monkeypatch, tmp_path):
    monkeypatch.setattr(extractor, 'FRONTEND', tmp_path / 'sem-frontend')
    monkeypatch.setattr(conhecimento, '_CACHE', {})
    modulos = MODULOS_POR_PERFIL['SECRETARIA']
    assert conhecimento.dados()['versao'][0] == 'ficheiro'
    assert conhecimento.responder('para que serve a central de impressão?', 'SECRETARIA', modulos)['destino'] == 'impressao'


# ---------------------------------------------------------------- perguntas livres
def test_responde_sobre_a_pagina_com_o_que_ela_tem():
    modulos = MODULOS_POR_PERFIL['SECRETARIA']
    titulo = conhecimento._sem_parenteses(next(t.titulo for t in conhecimento.temas('SECRETARIA', modulos) if t.view == 'alunos'))
    r = conhecimento.responder(f'o que faz a página {titulo}?', 'SECRETARIA', modulos)
    assert r['destino'] == 'alunos' and titulo in r['texto']


def test_sinonimos_dao_a_mesma_forma():
    assert conhecimento.palavras('apagar o estudante') == conhecimento.palavras('eliminar um aluno')
    assert conhecimento.palavras('mudar a palavra passe')[:2] == ['editar', 'senha']


def test_fora_do_sistema_nao_inventa():
    for role, modulos in MODULOS_POR_PERFIL.items():
        assert conhecimento.responder('qual é a receita de bolo de chocolate?', role, modulos) is None, role


@pytest.mark.parametrize('role', sorted(MODULOS_POR_PERFIL))
def test_nunca_leva_a_paginas_de_outro_painel(role):
    modulos = MODULOS_POR_PERFIL[role]
    for pergunta in ('como lanço as notas?', 'como aprovo uma despesa?', 'como suspendo uma escola?', 'como matriculo um aluno?',
                     'onde vejo os salários?', 'como emito um recibo?', 'como redefino a senha de um utilizador?'):
        r = conhecimento.responder(pergunta, role, modulos)
        assert r is None or r['destino'] is None or r['destino'] in modulos, (pergunta, r)


# ---------------------------------------------------------------- pela API
@pytest.mark.django_db
class TestConversa:
    def setup_method(self):
        self.escola = Escola.objects.create(nome='Escola Con', nif_cnpj='NIF_CON1', email='con1@sige.mz', status='ATIVA')

    def _cliente(self, role):
        u = Usuario.objects.create_user(email=f'{role.lower()}.con@sige.mz', password='PassTeste123!', role=role, escola=self.escola)
        c = APIClient()
        c.force_authenticate(u)
        return c

    def _r(self, cli, pergunta, **extra):
        r = cli.post(URL, {'pergunta': pergunta, **extra}, format='json')
        assert r.status_code == 200, r.data
        return r.data

    def test_cumprimento_e_agradecimento(self):
        c = self._cliente('SECRETARIA')
        assert self._r(c, 'Olá!')['intencao'] == 'conversa'
        assert self._r(c, 'obrigado')['intencao'] == 'conversa'

    def test_esta_pagina(self):
        r = self._r(self._cliente('SECRETARIA'), 'o que faz esta página?', pagina='alunos')
        assert r['intencao'] == 'sistema' and r['acao']['destino'] == 'alunos'

    def test_o_que_posso_perguntar_lista_o_menu_real(self):
        r = self._r(self._cliente('SECRETARIA'), 'o que posso perguntar?')
        titulos = [t for v in conhecimento.paginas_por_categoria('SECRETARIA', MODULOS_POR_PERFIL['SECRETARIA']).values() for t in v]
        assert titulos[0] in r['resposta']

    def test_fora_do_sistema_diz_que_nao_sabe(self):
        r = self._r(self._cliente('SECRETARIA'), 'quem ganhou o mundial?')
        assert r['intencao'] == 'desconhecida'

    def test_palavra_parecida_com_outro_painel_nao_causa_recusa(self):
        """"apago" não é "pago": a Secretaria pergunta pelos alunos do seu próprio painel."""
        r = self._r(self._cliente('SECRETARIA'), 'como apago um aluno?')
        assert r['intencao'] == 'sistema' and r['acao']['destino'] in MODULOS_POR_PERFIL['SECRETARIA']

    def test_para_que_serve_uma_pagina_nao_devolve_a_ajuda_geral(self):
        r = self._r(self._cliente('SECRETARIA'), 'para que serve a central de impressão?')
        assert r['acao']['destino'] == 'impressao' and r['intencao'] == 'sistema'

    def test_como_configurar_nao_e_uma_contagem(self):
        r = self._r(self._cliente('DAP'), 'como defino o número de disciplinas negativas?')
        assert r['intencao'] == 'sistema' and r['acao']['destino'] in MODULOS_POR_PERFIL['DAP']

    def test_lista_de_paginas_do_painel(self):
        r = self._r(self._cliente('SECRETARIA'), 'que páginas tem este painel?')
        for paginas in conhecimento.paginas_por_categoria('SECRETARIA', MODULOS_POR_PERFIL['SECRETARIA']).values():
            assert paginas[0] in r['resposta']

    def test_outro_painel_continua_recusado(self):
        assert self._r(self._cliente('ALUNO'), 'como aprovo uma despesa?')['intencao'] == 'fora_do_painel'


# ---------------------------------------------------------------- IA opcional
def _ligar(monkeypatch, *ias, resposta='Resposta de ensaio.'):
    """Põe chaves de ensaio e substitui o fornecedor: devolve a lista de pedidos feitos (ia, texto)."""
    pedidos = []
    for i in ias:
        monkeypatch.setenv(ia.IAS[i]['chave'], f'chave-de-teste-{i}')
    monkeypatch.setattr(ia, 'chamar', lambda i, pedido: pedidos.append((i, pedido)) or resposta)
    return pedidos


def _perguntar(role='SECRETARIA', escola=None, pergunta='uma pergunta livre', pedida=''):
    return ia.responder(pergunta, role, MODULOS_POR_PERFIL[role], escola, pedida=pedida)


def test_sem_chave_do_assistente_nao_ha_ia(monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'chave-das-provas')
    monkeypatch.setenv('GEMINI_API_KEY', 'chave-das-provas')
    assert ia.com_chave() == []
    assert _perguntar() is None and _perguntar('SUPERADMIN') is None


@pytest.mark.django_db
def test_chaves_do_assistente_nao_ligam_a_ia_das_provas(monkeypatch):
    """Os guiões de provas usam um modelo muito mais caro: não podem ligar por causa do assistente."""
    _ligar(monkeypatch, 'claude', 'gemini')
    assert not ia_sigeima.disponivel()


def test_cada_ia_usa_a_sua_chave_e_o_seu_modelo(monkeypatch):
    import types

    import anthropic

    visto = {}

    class Falso:
        def __init__(self, **kw):
            visto.update(kw)
            self.messages = self

        def create(self, **kw):
            visto.update(kw)
            return types.SimpleNamespace(stop_reason='end_turn', content=[types.SimpleNamespace(type='text', text='ok')])

    class RespostaHttp(StringIO):
        def read(self):
            return json.dumps({'choices': [{'message': {'content': 'ok'}}]}).encode()

    def abrir(pedido, timeout=None):
        visto['autorizacao'] = pedido.get_header('Authorization')
        visto['corpo'] = json.loads(pedido.data)
        return RespostaHttp()

    monkeypatch.setattr(anthropic, 'Anthropic', Falso)
    monkeypatch.setattr(ia.urllib.request, 'urlopen', abrir)
    monkeypatch.setenv('SIGE_ASSISTENTE_IA_CHAVE_CLAUDE', 'so-claude')
    monkeypatch.setenv('SIGE_ASSISTENTE_IA_CHAVE_GEMINI', 'so-gemini')

    saida = StringIO()
    call_command('testar_ia_assistente', stdout=saida)

    assert saida.getvalue().count('ACTIVA') == 2
    assert visto['api_key'] == 'so-claude' and visto['model'] == 'claude-haiku-5-5'
    assert visto['autorizacao'] == 'Bearer so-gemini' and visto['corpo']['model'] == ia.modelo('gemini')


@pytest.mark.django_db
def test_ia_nao_envia_nomes_numeros_nem_emails(monkeypatch):
    escola = Escola.objects.create(nome='Escola IA', nif_cnpj='NIF_IA1', email='ia1@sige.mz', status='ATIVA')
    Aluno.objects.create(escola=escola, matricula='IA_001', nome='Zulmira', apelido='Cossa', data_nascimento='2012-01-01', genero='F')
    pedidos = _ligar(monkeypatch, 'claude')

    texto = _perguntar(escola=escola, pergunta='a zulmira cossa (tel 841234567, z@exemplo.mz) quer saber algo')

    assert 'gerada por IA, Claude Haiku' in texto
    pergunta = pedidos[0][1].rsplit('Pergunta: ', 1)[1].lower()
    for proibido in ('zulmira', 'cossa', '841234567', 'z@exemplo.mz'):
        assert proibido not in pergunta


@pytest.mark.django_db
def test_ia_respeita_o_limite_diario(monkeypatch):
    pedidos = _ligar(monkeypatch, 'claude')
    monkeypatch.setenv('SIGE_ASSISTENTE_IA_LIMITE_DIA', '0')
    assert _perguntar() is None and pedidos == []


@pytest.mark.django_db
def test_falha_da_ia_nao_parte_o_assistente(monkeypatch):
    _ligar(monkeypatch, 'claude')

    def falha(i, pedido):
        raise TimeoutError

    monkeypatch.setattr(ia, 'chamar', falha)
    assert _perguntar() is None


@pytest.mark.django_db
class TestEscolhaDoSuperAdmin:
    URL_IA = '/api/v1/assistente/ia/'

    def setup_method(self):
        self.escola = Escola.objects.create(nome='Escola Esc', nif_cnpj='NIF_ESC1', email='esc1@sige.mz', status='ATIVA')

    def _cliente(self, role):
        u = Usuario.objects.create_user(email=f'{role.lower()}.esc@sige.mz', password='PassTeste123!', role=role,
                                        escola=None if role == 'SUPERADMIN' else self.escola)
        c = APIClient()
        c.force_authenticate(u)
        return c

    def _gravar(self, cli, minha='claude', claude=True, gemini=True):
        return cli.post(self.URL_IA, {'minha': minha, 'para_claude': claude, 'para_gemini': gemini}, format='json')

    def test_so_o_super_admin_grava_e_ve_a_configuracao(self, monkeypatch):
        _ligar(monkeypatch, 'claude')
        director = self._cliente('DIRECTOR_ESCOLA')
        assert self._gravar(director).status_code == 403
        dados = director.get(self.URL_IA).data
        assert set(dados) == {'opcoes'}
        r = self._gravar(self._cliente('SUPERADMIN'), minha='gemini', claude=False, gemini=False)
        assert r.status_code == 200, r.data
        assert r.data['config'] == {'minha': 'gemini', 'para_claude': False, 'para_gemini': False}
        assert {i['id']: i['com_chave'] for i in r.data['ias']} == {'claude': True, 'gemini': False}
        assert 'chave-de-teste' not in str(r.data)

    def test_valores_invalidos_sao_recusados(self):
        sa = self._cliente('SUPERADMIN')
        assert self._gravar(sa, minha='outra').status_code == 400
        assert self._gravar(sa, claude='sim').status_code == 400

    def test_utilizadores_so_recebem_o_que_foi_disponibilizado(self, monkeypatch):
        pedidos = _ligar(monkeypatch, 'claude', 'gemini')
        sa = self._cliente('SUPERADMIN')
        assert ia.opcoes('SECRETARIA') == ['claude']   # o Gemini so chega aos utilizadores quando o Super Admin o liga

        self._gravar(sa, minha='claude', claude=False, gemini=True)
        assert ia.opcoes('SECRETARIA') == ['gemini']
        _perguntar(pedida='claude')                    # pedir a que não foi disponibilizada não serve
        assert pedidos[-1][0] == 'gemini'
        assert ia.opcoes('SUPERADMIN') == ['claude']   # o Super Admin usa a sua

        self._gravar(sa, minha='', claude=False, gemini=False)
        assert ia.opcoes('SECRETARIA') == [] and ia.opcoes('SUPERADMIN') == []
        assert _perguntar() is None

    def test_o_utilizador_escolhe_entre_as_duas_no_ecra(self, monkeypatch):
        pedidos = _ligar(monkeypatch, 'claude', 'gemini')
        assert self._gravar(self._cliente('SUPERADMIN')).status_code == 200
        c = self._cliente('SECRETARIA')
        assert [o['id'] for o in c.get(self.URL_IA).data['opcoes']] == ['claude', 'gemini']
        r = c.post(URL, {'pergunta': 'quem ganhou o mundial?', 'ia': 'gemini'}, format='json')
        assert r.data['intencao'] == ia.INTENCAO and 'Gemini' in r.data['resposta']
        assert pedidos[-1][0] == 'gemini'
