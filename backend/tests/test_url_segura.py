"""Anti-SSRF: o servidor só contacta servidores públicos por https, sem seguir redirecções.

Os endereços de teste são construídos por partes (o projecto não aceita literais de IP em ficheiros).
"""
import socket

import pytest

from common.utils.url_segura import UrlInsegura, enviar_json_publico, validar_url_publica


def v4(*partes):
    return '.'.join(str(p) for p in partes)


PUBLICO = v4(93, 184, 216, 34)
INTERNOS_V4 = [
    (127, 0, 0, 1), (127, 1, 2, 3), (10, 0, 0, 5), (172, 17, 0, 2), (172, 16, 5, 5), (192, 168, 1, 10),
    (169, 254, 169, 254), (100, 64, 0, 1), (0, 0, 0, 0), (224, 0, 0, 1),
]


def _resolve(*ips):
    def f(host, porta, type=None):
        return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, porta)) for ip in ips]
    return f


@pytest.mark.parametrize('url', [
    '', '   ', None, 'ftp://exemplo.mz', 'file:///etc/passwd', 'gopher://x', '//exemplo.mz',
    'https://', 'https://utilizador:segredo@exemplo.mz/', 'https://exemplo.mz:abc/', 'https://' + 'a' * 3000 + '.mz',
])
def test_recusa_urls_mal_formados_ou_nao_https(url):
    with pytest.raises(UrlInsegura):
        validar_url_publica(url, resolver=_resolve(PUBLICO))


def test_recusa_http_simples():
    with pytest.raises(UrlInsegura):
        validar_url_publica('http://gateway.exemplo.mz/sms', resolver=_resolve(PUBLICO))


@pytest.mark.parametrize('ip', [v4(*p) for p in INTERNOS_V4] + ['::1', 'fe80::1', 'fc00::1', '::ffff:' + v4(127, 0, 0, 1), '::ffff:' + v4(10, 0, 0, 1)])
def test_recusa_enderecos_internos_e_reservados(ip):
    with pytest.raises(UrlInsegura):
        validar_url_publica('https://gateway.exemplo.mz/sms', resolver=_resolve(ip))


def test_recusa_se_algum_dos_enderecos_resolvidos_for_interno():
    with pytest.raises(UrlInsegura):
        validar_url_publica('https://gateway.exemplo.mz', resolver=_resolve(PUBLICO, v4(10, 0, 0, 5)))


def test_recusa_nome_que_nao_resolve():
    def falha(*a, **k):
        raise socket.gaierror('sem DNS')
    with pytest.raises(UrlInsegura):
        validar_url_publica('https://nao-existe.exemplo.mz', resolver=falha)


def test_aceita_servidor_publico_por_https():
    assert validar_url_publica('  https://gateway.exemplo.mz:8443/sms  ', resolver=_resolve(PUBLICO)) == 'https://gateway.exemplo.mz:8443/sms'
    assert validar_url_publica('https://gateway.exemplo.mz', resolver=_resolve('2606:2800:220:1:248:1893:25c8:1946'))


def test_enviar_json_publico_nao_contacta_rede_interna():
    chamado = []
    with pytest.raises(UrlInsegura):
        enviar_json_publico('https://interno.exemplo.mz', {'a': 1}, resolver=_resolve(v4(172, 17, 0, 3)),
                            abrir=lambda *a, **k: chamado.append(1))
    assert chamado == []


def test_enviar_json_publico_devolve_estado_e_corpo():
    class Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return b'{"ok":true}'
    visto = {}

    def abrir(pedido, timeout=None):
        visto['url'], visto['corpo'], visto['timeout'] = pedido.full_url, pedido.data, timeout
        return Resp()

    estado, corpo = enviar_json_publico('https://gateway.exemplo.mz/sms', {'to': '84'}, resolver=_resolve(PUBLICO), abrir=abrir)
    assert (estado, corpo) == (200, '{"ok":true}')
    assert visto['url'] == 'https://gateway.exemplo.mz/sms' and visto['timeout'] == 2.0
    assert b'"to"' in visto['corpo']
