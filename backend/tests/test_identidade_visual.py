"""Várias imagens por instituição, cada uma com os documentos onde sai (cabeçalho e marca de água)."""
import base64
import io

import pytest
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.documentos.services import pdf_service as pdf
from apps.tenants import identidade_visual as iv
from apps.tenants.models import Escola, Plano

URL = '/api/v1/escola-admin/identidade-visual'


def _png(cor, lado=120):
    b = io.BytesIO()
    Image.new('RGB', (lado, lado), cor).save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


def _cor(dados_bytes):
    return Image.open(io.BytesIO(dados_bytes)).convert('RGB').getpixel((0, 0))


def _cliente(email):
    cliente = APIClient()
    token = cliente.post('/api/v1/auth/login/', {'email': email, 'password': 'PassX123!'}, format='json').data['token']
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return cliente


@pytest.fixture
def escolas(db):
    plano = Plano.objects.create(nome='PLANO_IDENTIDADE', preco=2000, duracao_dias=30)
    saida = []
    for n, letra in ((1, 'a'), (2, 'b')):
        e = Escola.objects.create(nome=f'Escola {letra}', nif_cnpj=f'20000000{n}', email=f'{letra}@sige.mz',
                                  status='ATIVA', plano=plano)
        Usuario.objects.create_user(email=f'dir.{letra}@sige.mz', password='PassX123!', role='ADMIN_ESCOLA', escola=e)
        saida.append(e)
    return (_cliente('dir.a@sige.mz'), saida[0]), (_cliente('dir.b@sige.mz'), saida[1])


def _importar(cliente, nome, cor):
    res = cliente.post(URL, {'nome': nome, 'dados': _png(cor)}, format='json')
    assert res.status_code == 201, res.data
    return next(i['id'] for i in res.data['data']['imagens'] if i['nome'] == nome)


def _no_documento(escola, tipo, papel='cabecalho'):
    @iv.documento(tipo)
    def gerar(escola):
        if papel == 'cabecalho':
            return _cor(pdf.resolver_logo_documento_escola(escola)[0])
        leitor = pdf.resolver_marca_dagua_escola(escola)
        return leitor and leitor.getRGBData()[:3]
    escola.refresh_from_db()
    return gerar(escola)


def test_cada_documento_recebe_a_sua_imagem(escolas):
    (cliente, a), _ = escolas
    azul, verde = _importar(cliente, 'Azul', (0, 0, 255)), _importar(cliente, 'Verde', (0, 255, 0))
    assert cliente.put(f'{URL}/{azul}', {'cabecalho': 'todos'}, format='json').status_code == 200
    assert cliente.put(f'{URL}/{verde}', {'cabecalho': ['certificado'], 'marca_dagua': ['boletim']},
                       format='json').status_code == 200
    assert _no_documento(a, 'certificado') == (0, 255, 0)
    assert _no_documento(a, 'pauta') == (0, 0, 255)
    assert bytes(_no_documento(a, 'boletim', 'marca_dagua')) == bytes((0, 255, 0))


def test_so_documentos_especificos_nao_muda_os_restantes(escolas):
    (cliente, a), _ = escolas
    azul = _importar(cliente, 'Azul', (0, 0, 255))
    cliente.put(f'{URL}/{azul}', {'cabecalho': ['declaracao']}, format='json')
    a.refresh_from_db()
    assert a.usar_emblema_nacional is True and not a.logo_base64
    assert _no_documento(a, 'declaracao') == (0, 0, 255)


def test_so_marca_de_agua_mantem_o_cabecalho(escolas):
    (cliente, a), _ = escolas
    azul = _importar(cliente, 'Azul', (0, 0, 255))
    cliente.put(f'{URL}/{azul}', {'marca_dagua': 'todos'}, format='json')
    a.refresh_from_db()
    assert a.usar_emblema_nacional is True and a.marca_dagua_modo == 'ESPECIFICA'
    cliente.put(f'{URL}/nenhum', {'marca_dagua': ['certificado']}, format='json')
    assert _no_documento(a, 'certificado', 'marca_dagua') is None


def test_uma_instituicao_nao_ve_nem_usa_imagens_de_outra(escolas):
    (cliente_a, a), (cliente_b, b) = escolas
    azul = _importar(cliente_a, 'Azul', (0, 0, 255))
    cliente_a.put(f'{URL}/{azul}', {'cabecalho': 'todos'}, format='json')
    assert cliente_b.get(URL).data['data']['imagens'] == []
    assert cliente_b.put(f'{URL}/{azul}', {'cabecalho': 'todos'}, format='json').status_code == 400
    assert cliente_b.delete(f'{URL}/{azul}').status_code == 400
    assert cliente_b.get(URL, HTTP_X_TENANT_ID=str(a.id)).data['data']['imagens'] == []
    b.refresh_from_db()
    assert b.logo_base64 is None and b.identidade_visual in ({}, None)


def test_eliminar_repoe_o_emblema_e_o_formulario_geral_nao_a_apaga(escolas):
    (cliente, a), _ = escolas
    azul = _importar(cliente, 'Azul', (0, 0, 255))
    cliente.put(f'{URL}/{azul}', {'cabecalho': 'todos', 'marca_dagua': ['boletim']}, format='json')
    cliente.put('/api/v1/escola-admin/info', {'nome': 'Escola a', 'identidade_visual': {}}, format='json')
    a.refresh_from_db()
    assert a.identidade_visual['imagens']
    assert cliente.delete(f'{URL}/{azul}').status_code == 200
    a.refresh_from_db()
    assert a.usar_emblema_nacional and not a.logo_base64 and a.identidade_visual['marca_dagua'] == {}


def test_recusa_ficheiros_que_nao_servem(escolas):
    (cliente, _), __ = escolas
    for dados in ('http://exemplo.invalid/logo.png', 'data:image/png;base64,QUJD', _png((1, 1, 1), lado=20)):
        assert cliente.post(URL, {'nome': 'x', 'dados': dados}, format='json').status_code == 400


def test_marca_de_agua_chega_a_pdfs_que_nao_a_desenhavam(escolas):
    (cliente, a), _ = escolas
    azul = _importar(cliente, 'Azul', (0, 0, 255))
    cliente.put(f'{URL}/{azul}', {'marca_dagua': ['lista']}, format='json')
    a.refresh_from_db()

    def simples(escola):
        from reportlab.pdfgen import canvas
        b = io.BytesIO()
        c = canvas.Canvas(b)
        c.drawString(100, 700, 'lista')
        c.save()
        return b.getvalue()

    from pypdf import PdfReader
    imagens = lambda conteudo: len(PdfReader(io.BytesIO(conteudo)).pages[0].images)
    assert imagens(iv.documento('lista')(simples)(a)) == 1
    assert imagens(iv.documento('pauta')(simples)(a)) == 0


def test_documento_sem_escola_nunca_usa_o_logotipo_de_outra(escolas):
    (cliente, _), __ = escolas
    azul = _importar(cliente, 'Azul', (0, 0, 255))
    cliente.put(f'{URL}/{azul}', {'cabecalho': 'todos'}, format='json')
    assert pdf.resolver_logo_documento_escola(None)[3] == 'Emblema Nacional'


def test_mudar_um_documento_na_tabela_nao_toca_nos_outros(escolas):
    (cliente, a), _ = escolas
    azul = _importar(cliente, 'Azul', (0, 0, 255))
    res = cliente.put(URL, {'documento': 'ficha', 'papel': 'marca_dagua', 'imagem': 'emblema'}, format='json')
    ef = res.data['data']['efectivo']['marca_dagua']
    assert ef['ficha'] == 'emblema' and ef['lista'] == 'nenhum' and ef['certificado'] == 'emblema'
    res = cliente.put(URL, {'documento': 'certificado', 'papel': 'cabecalho', 'imagem': azul}, format='json')
    ef = res.data['data']['efectivo']['cabecalho']
    assert ef['certificado'] == azul and ef['pauta'] == 'emblema'
    assert cliente.put(URL, {'documento': 'pauta', 'papel': 'cabecalho', 'imagem': 'nenhum'},
                       format='json').status_code == 400


def test_imagem_grande_fica_reduzida(escolas):
    (cliente, a), _ = escolas
    res = cliente.post(URL, {'nome': 'Grande', 'dados': _png((9, 9, 9), lado=2000)}, format='json')
    dados = res.data['data']['imagens'][0]['dados']
    assert max(Image.open(io.BytesIO(base64.b64decode(dados.split(',', 1)[1]))).size) == 800


def _pdf(cliente, documento):
    from pypdf import PdfReader
    res = cliente.get(f'{URL}/previa/', {'documento': documento})
    assert res.status_code == 200 and res['Content-Type'] == 'application/pdf'
    pagina = PdfReader(io.BytesIO(res.content)).pages[0]
    return ' '.join(pagina.extract_text().split()), [_cor(i.data) for i in pagina.images]


def test_amostra_mostra_o_que_cada_documento_recebe(escolas):
    (cliente, a), (cliente_b, _) = escolas
    azul, verde = _importar(cliente, 'Azul', (0, 0, 255)), _importar(cliente, 'Verde', (0, 255, 0))
    cliente.put(f'{URL}/{azul}', {'cabecalho': 'todos'}, format='json')
    cliente.put(f'{URL}/{verde}', {'marca_dagua': ['certificado', 'lista']}, format='json')
    for documento in ('certificado', 'lista'):
        texto, cores = _pdf(cliente, documento)
        assert 'AMOSTRA' in texto and 'ESCOLA A' in texto
        assert (0, 0, 255) in cores and (0, 255, 0) in cores
    assert _pdf(cliente, 'pauta')[1] == [(0, 0, 255)]
    # a outra escola nunca vê as imagens desta
    texto, cores = _pdf(cliente_b, 'certificado')
    assert 'ESCOLA B' in texto and (0, 0, 255) not in cores and (0, 255, 0) not in cores
    assert cliente.get(f'{URL}/previa/', {'documento': 'inventado'}).status_code == 400



def _info(cliente):
    res = cliente.get('/api/v1/escola-admin/info')
    assert res.status_code == 200, res.data
    return res.data['data']


def test_marca_de_agua_no_sistema_e_so_da_propria_instituicao(escolas):
    (ca, a), (cb, b) = escolas
    azul, verde = _importar(ca, 'Azul', (0, 0, 255)), _importar(ca, 'Verde', (0, 255, 0))
    assert _info(ca)['marca_sistema'] is None                       # sem escolha: vale o fundo do cartão «Fundo do Sistema»
    # «Marca de água no sistema»: só no sistema (sai dos documentos) e liga o fundo se estava desligado
    Escola.objects.filter(pk=a.pk).update(imagem_fundo_modo='nenhum')
    res = ca.put(f'{URL}/{azul}', {'cabecalho': None, 'marca_dagua': None, 'sistema': True}, format='json')
    assert res.status_code == 200, res.data
    assert res.data['data']['efectivo']['sistema'] == azul
    assert _info(ca)['marca_sistema'] == next(i['dados'] for i in res.data['data']['imagens'] if i['id'] == azul)
    a.refresh_from_db()
    assert a.imagem_fundo_modo == 'marca_dagua'
    # a outra instituição não vê nem herda nada
    assert _info(cb)['marca_sistema'] is None
    assert cb.get(URL + '/').data['data']['efectivo']['sistema'] == 'predefinido'
    # «Marca de água no sistema e nos documentos seleccionados»: há só uma imagem de cada vez no sistema
    res = ca.put(f'{URL}/{verde}', {'cabecalho': None, 'marca_dagua': ['boletim'], 'sistema': True}, format='json')
    assert res.status_code == 200, res.data
    assert res.data['data']['efectivo']['sistema'] == verde
    assert res.data['data']['efectivo']['marca_dagua']['boletim'] == verde
    assert bytes(_no_documento(a, 'boletim', 'marca_dagua')) == bytes((0, 255, 0))
    # linha «Sistema» da tabela
    res = ca.put(URL + '/', {'documento': 'sistema', 'papel': 'marca_dagua', 'imagem': 'nenhum'}, format='json')
    assert res.status_code == 200 and _info(ca)['marca_sistema'] == 'nenhum'
    res = ca.put(URL + '/', {'documento': 'sistema', 'papel': 'marca_dagua', 'imagem': 'emblema'}, format='json')
    assert _info(ca)['marca_sistema'] == 'img/emblema-mocambique.png'
    res = ca.put(URL + '/', {'documento': 'sistema', 'papel': 'marca_dagua', 'imagem': 'predefinido'}, format='json')
    assert res.status_code == 200 and _info(ca)['marca_sistema'] is None
    # retirar só tira do sistema se for esta a imagem em uso
    ca.put(f'{URL}/{azul}', {'sistema': True}, format='json')
    ca.put(f'{URL}/{verde}', {'sistema': False}, format='json')
    assert _info(ca)['marca_sistema'] is not None
    ca.put(f'{URL}/{azul}', {'sistema': False}, format='json')
    assert _info(ca)['marca_sistema'] is None
    # eliminar a imagem do sistema devolve-o ao Emblema Nacional
    ca.put(f'{URL}/{azul}', {'sistema': True}, format='json')
    assert ca.delete(f'{URL}/{azul}').status_code == 200
    assert _info(ca)['marca_sistema'] == 'img/emblema-mocambique.png'


def test_marca_de_agua_no_sistema_recusa_o_que_nao_e_da_instituicao(escolas):
    (ca, _), (cb, _) = escolas
    azul = _importar(ca, 'Azul', (0, 0, 255))
    assert cb.put(f'{URL}/{azul}', {'sistema': True}, format='json').status_code == 400
    assert ca.put(f'{URL}/{azul}', {'sistema': 'sim'}, format='json').status_code == 400
    assert ca.put(URL + '/', {'documento': 'sistema', 'papel': 'cabecalho', 'imagem': azul}, format='json').status_code == 400
    assert _info(cb)['marca_sistema'] is None


def test_mudar_o_fundo_no_cartao_do_sistema_deixa_de_usar_a_imagem_escolhida_nos_logotipos(escolas):
    from apps.tenants.serializers import EscolaSerializer
    (ca, a), _ = escolas
    azul = _importar(ca, 'Azul', (0, 0, 255))
    ca.put(f'{URL}/{azul}', {'sistema': True}, format='json')
    a.refresh_from_db()
    mesmo = EscolaSerializer(a, data={'imagem_fundo_url': ''}, partial=True)   # o formulário reenvia o fundo que já tinha
    assert mesmo.is_valid(), mesmo.errors
    mesmo.save()
    assert _info(ca)['marca_sistema'] is not None
    novo = EscolaSerializer(a, data={'imagem_fundo_url': _png((255, 0, 0))}, partial=True)
    assert novo.is_valid(), novo.errors
    novo.save()
    assert _info(ca)['marca_sistema'] is None
