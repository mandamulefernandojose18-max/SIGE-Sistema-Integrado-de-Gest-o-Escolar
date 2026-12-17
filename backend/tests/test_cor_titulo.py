"""Definições: a escola escolhe a cor da barra de título de cada documento."""
import io

import pytest
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.documentos.services import folha_resposta_service as fr
from apps.documentos.services import pdf_service as ps
from apps.tenants import identidade_visual as iv
from apps.tenants.models import Escola, Plano

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

URL = '/api/v1/escola-admin/identidade-visual'
COR_TITULO = URL + '/cor-titulo/'
VERMELHO_ESCURO = '#8B1A1A'


def _cliente(email):
    cliente = APIClient()
    token = cliente.post('/api/v1/auth/login/', {'email': email, 'password': 'PassX123!'}, format='json').data['token']
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return cliente


@pytest.fixture
def escolas(db):
    plano = Plano.objects.create(nome='PLANO_COR', preco=2000, duracao_dias=30)
    saida = []
    for n, letra in ((1, 'a'), (2, 'b')):
        e = Escola.objects.create(nome=f'Escola {letra}', nif_cnpj=f'31000000{n}', email=f'c{letra}@sige.mz',
                                  status='ATIVA', plano=plano)
        Usuario.objects.create_user(email=f'dir.c{letra}@sige.mz', password='PassX123!', role='ADMIN_ESCOLA', escola=e)
        saida.append(e)
    return (_cliente('dir.ca@sige.mz'), saida[0]), (_cliente('dir.cb@sige.mz'), saida[1])


def _escolher(cliente, **documentos):
    return cliente.put(COR_TITULO, {'documentos': documentos}, format='json')


def _hex(rgb):
    return '#%02X%02X%02X' % rgb


def _pixeis(pdf, dpi=60):
    pagina = fitz.open(stream=pdf, filetype='pdf')[0]
    pix = pagina.get_pixmap(dpi=dpi, alpha=False)
    return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)


def _cores_dominantes(pdf, minimo=300):
    img = _pixeis(pdf)
    return {_hex(c) for n, c in img.getcolors(maxcolors=100000) if n >= minimo}


def _tem(cores, alvo, tolerancia=6):
    """A cor aparece (a tolerância cobre o arredondamento da imagem)."""
    a = tuple(int(alvo[i:i + 2], 16) for i in (1, 3, 5))
    return any(all(abs(int(c[i:i + 2], 16) - x) <= tolerancia for i, x in zip((1, 3, 5), a)) for c in cores)


def _pdf(resultado):
    return resultado.getvalue() if isinstance(resultado, io.BytesIO) else resultado


# ------------------------------------------------------------------ estado e API
def test_por_omissao_cada_documento_tem_a_cor_de_origem(escolas):
    (cliente, _), _ = escolas
    dados = cliente.get(URL).data['data']
    cores = dados['efectivo']['cor_titulo']
    assert set(cores) == set(iv.CHAVES)
    assert cores['pauta'] == '#1E3A8A' and cores['folha_resposta'] == '#0A1F40'
    assert all(d['cor_padrao'] == cores[d['chave']] for d in dados['documentos'])


def test_escolhe_a_cor_de_um_documento_e_repoe_a_de_origem(escolas):
    (cliente, escola), _ = escolas
    res = _escolher(cliente, folha_resposta=VERMELHO_ESCURO, pauta='#0b5d1e')
    assert res.status_code == 200, res.data
    cores = res.data['data']['efectivo']['cor_titulo']
    assert cores['folha_resposta'] == VERMELHO_ESCURO and cores['pauta'] == '#0B5D1E' and cores['acta'] == '#1E3A8A'
    escola.refresh_from_db()
    assert escola.identidade_visual['cor_titulo'] == {'folha_resposta': VERMELHO_ESCURO, 'pauta': '#0B5D1E'}
    # null repõe; a cor igual à de origem também não fica guardada
    res = _escolher(cliente, folha_resposta=None, pauta='#1e3a8a')
    assert res.status_code == 200
    escola.refresh_from_db()
    assert escola.identidade_visual['cor_titulo'] == {}
    assert res.data['data']['efectivo']['cor_titulo']['folha_resposta'] == '#0A1F40'


def test_escolher_a_cor_nao_mexe_na_moldura_nem_nos_logotipos(escolas):
    (cliente, escola), _ = escolas
    cliente.put(URL + '/moldura/', {'documentos': {'pauta': True}}, format='json')
    antes = cliente.get(URL).data['data']['efectivo']
    assert _escolher(cliente, pauta=VERMELHO_ESCURO).status_code == 200
    depois = cliente.get(URL).data['data']['efectivo']
    for chave in ('cabecalho', 'marca_dagua', 'moldura', 'sistema'):
        assert depois[chave] == antes[chave]


@pytest.mark.parametrize('cor', ['#FFFF00', '#EEEEEE', '#FFFFFF', '#F4A460'])
def test_cor_clara_demais_e_recusada(escolas, cor):
    (cliente, escola), _ = escolas
    res = _escolher(cliente, pauta=cor)
    assert res.status_code == 400 and 'clara' in res.data['message']
    escola.refresh_from_db()
    assert not (escola.identidade_visual or {}).get('cor_titulo')


@pytest.mark.parametrize('cor', ['vermelho', '#12345', '#GGGGGG', 'rgb(0,0,0)', 12345, ''])
def test_cor_invalida_e_recusada(escolas, cor):
    (cliente, _), _ = escolas
    assert _escolher(cliente, pauta=cor).status_code == 400


def test_documento_desconhecido_ou_pedido_vazio(escolas):
    (cliente, _), _ = escolas
    assert _escolher(cliente, passaporte=VERMELHO_ESCURO).status_code == 400
    assert cliente.put(COR_TITULO, {'documentos': {}}, format='json').status_code == 400
    assert cliente.put(COR_TITULO, {}, format='json').status_code == 400


def test_uma_escolha_invalida_nao_grava_nenhuma(escolas):
    (cliente, escola), _ = escolas
    assert _escolher(cliente, pauta=VERMELHO_ESCURO, acta='#FFFF00').status_code == 400
    escola.refresh_from_db()
    assert not (escola.identidade_visual or {}).get('cor_titulo')


def test_cada_escola_so_ve_e_muda_as_suas_cores(escolas):
    (cliente_a, escola_a), (cliente_b, escola_b) = escolas
    _escolher(cliente_a, pauta=VERMELHO_ESCURO)
    assert cliente_b.get(URL).data['data']['efectivo']['cor_titulo']['pauta'] == '#1E3A8A'
    escola_b.refresh_from_db()
    assert not (escola_b.identidade_visual or {}).get('cor_titulo')


def test_sem_sessao_ou_sem_ser_direccao_nao_se_muda_a_cor(escolas):
    assert APIClient().put(COR_TITULO, {'documentos': {'pauta': VERMELHO_ESCURO}}, format='json').status_code in (401, 403)


# ------------------------------------------------------------------ nos documentos
def test_gerador_recebe_a_cor_da_escola_so_no_seu_documento(escolas):
    (cliente, escola), _ = escolas
    _escolher(cliente, lista=VERMELHO_ESCURO)
    lido = {}

    @iv.documento('lista')
    def gerar_lista(escola):
        lido['lista'] = iv.cor_titulo('#1E3A8A')
        return b''

    @iv.documento('pauta')
    def gerar_pauta(escola):
        lido['pauta'] = iv.cor_titulo('#1E3A8A')
        return b''

    escola.refresh_from_db()
    gerar_lista(escola)
    gerar_pauta(escola)
    assert lido == {'lista': VERMELHO_ESCURO, 'pauta': '#1E3A8A'}
    assert iv.cor_titulo('#1E3A8A') == '#1E3A8A'          # fora de um documento: a de origem


def test_cor_com_texto_ou_cor_do_reportlab_segue_o_tipo_do_padrao(escolas):
    from reportlab.lib import colors
    (cliente, escola), _ = escolas
    _escolher(cliente, lista=VERMELHO_ESCURO)
    escola.refresh_from_db()
    visto = {}

    @iv.documento('lista')
    def gerar(escola):
        visto['cor'] = iv.cor_titulo(colors.HexColor('#1E3A8A'))
        return b''

    gerar(escola)
    assert visto['cor'].hexval().upper() == '0X8B1A1A'


def test_cor_gravada_ilegivel_ou_adulterada_e_ignorada(escolas):
    (_, escola), _ = escolas
    escola.identidade_visual = {'cor_titulo': {'lista': '#FFFF00', 'pauta': 'zzz', 'acta': VERMELHO_ESCURO}}
    escola.save()
    lido = {}

    @iv.documento('lista')
    def gerar(escola):
        lido['lista'] = iv.cor_titulo('#1E3A8A')
        return b''

    gerar(escola)
    assert lido['lista'] == '#1E3A8A'                        # demasiado clara: não se usa mesmo que esteja gravada
    assert iv.carregar(escola)['cor_titulo'] == {'acta': VERMELHO_ESCURO}


def test_amostra_em_pdf_mostra_a_cor_escolhida(escolas):
    (cliente, escola), _ = escolas
    antes = _cores_dominantes(ps.gerar_amostra_identidade_pdf(escola, 'lista', 'Listas'))
    assert _tem(antes, '#1E3A8A') and not _tem(antes, VERMELHO_ESCURO)
    _escolher(cliente, lista=VERMELHO_ESCURO)
    escola.refresh_from_db()
    depois = _cores_dominantes(ps.gerar_amostra_identidade_pdf(escola, 'lista', 'Listas'))
    assert _tem(depois, VERMELHO_ESCURO) and not _tem(depois, '#1E3A8A')
    # outro documento da mesma escola continua com a cor de origem
    assert _tem(_cores_dominantes(ps.gerar_amostra_identidade_pdf(escola, 'pauta', 'Pautas')), '#1E3A8A')


def test_folha_de_resposta_usa_a_cor_nas_barras_do_titulo_e_da_grelha(escolas):
    (cliente, escola), _ = escolas
    esc = fr.montar_dados_escola(escola)
    cfg = fr.normalizar_config({'disciplina': 'Matemática', 'n_perguntas': 20, 'n_alternativas': 4}, esc)
    origem = _cores_dominantes(_pdf(fr.gerar_folhas_pdf(esc, [None], cfg)[0]), 150)
    assert _tem(origem, '#0A1F40')
    _escolher(cliente, folha_resposta=VERMELHO_ESCURO)
    escola.refresh_from_db()
    esc = fr.montar_dados_escola(escola)
    cfg = fr.normalizar_config({'disciplina': 'Matemática', 'n_perguntas': 20, 'n_alternativas': 4}, esc)
    nova = _cores_dominantes(_pdf(fr.gerar_folhas_pdf(esc, [None], cfg)[0]), 150)
    assert _tem(nova, VERMELHO_ESCURO)
    assert not _tem(nova, '#0A1F40')
