"""Pedidos de saída seguros (anti-SSRF).

O servidor nunca deve contactar endereços internos (rede Docker, *loopback*, metadados da nuvem, redes privadas)
a pedido de um URL que veio de um utilizador (ex.: o gateway de SMS configurado por uma escola).

- `validar_url_publica(url)`: aceita só `https://` e só nomes que resolvem **exclusivamente** para endereços públicos;
  recusa credenciais no URL.
- `enviar_json_publico(url, dados, ...)`: faz o POST depois de validar, **sem seguir redirecções** (uma redirecção
  poderia levar a um endereço interno) e com limite de leitura da resposta.

Limite conhecido: entre a validação e a ligação o DNS pode mudar (*DNS rebinding*). O risco é reduzido por não se
seguirem redirecções e por o corpo enviado ser fixo; para eliminá-lo seria preciso ligar ao IP validado.
"""
import ipaddress
import json
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

MAX_URL = 2048
MAX_RESPOSTA = 64 * 1024


class UrlInsegura(ValueError):
    """O URL não é aceitável para um pedido de saída."""


def _ip_publico(ip) -> bool:
    if getattr(ip, 'ipv4_mapped', None):
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not ip.is_multicast


def validar_url_publica(url, esquemas=('https',), resolver=None) -> str:
    """Devolve o URL (sem espaços) se for seguro; senão levanta `UrlInsegura` com a razão."""
    if not isinstance(url, str) or not url.strip():
        raise UrlInsegura('Indique um endereço.')
    url = url.strip()
    if len(url) > MAX_URL:
        raise UrlInsegura('Endereço demasiado longo.')
    partes = urlparse(url)
    if partes.scheme.lower() not in esquemas:
        raise UrlInsegura('O endereço tem de começar por https://.')
    if not partes.hostname:
        raise UrlInsegura('Endereço sem nome de servidor.')
    if partes.username or partes.password:
        raise UrlInsegura('O endereço não pode conter utilizador nem palavra-passe.')
    try:
        porta = partes.port or 443
    except ValueError:
        raise UrlInsegura('Porta inválida.')
    resolver = resolver or socket.getaddrinfo
    try:
        infos = resolver(partes.hostname, porta, type=socket.SOCK_STREAM)
    except OSError:
        raise UrlInsegura('Não foi possível resolver o nome do servidor.')
    if not infos:
        raise UrlInsegura('Não foi possível resolver o nome do servidor.')
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]).split('%')[0])
        except ValueError:
            raise UrlInsegura('Endereço de rede inválido.')
        if not _ip_publico(ip):
            raise UrlInsegura('O endereço aponta para uma rede interna ou reservada; só são aceites servidores públicos.')
    return url


class SemRedireccao(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def enviar_json_publico(url, dados, headers=None, timeout=2.0, resolver=None, abrir=None):
    """POST JSON a um URL público. Devolve (estado_http, corpo_texto). Levanta `UrlInsegura` ou erros de rede.

    `abrir` (opcional) substitui o abridor, para testes."""
    url = validar_url_publica(url, resolver=resolver)
    pedido = urllib.request.Request(
        url, data=json.dumps(dados).encode('utf-8'),
        headers={'Content-Type': 'application/json', **(headers or {})}, method='POST')
    abridor = abrir or urllib.request.build_opener(SemRedireccao).open
    try:
        with abridor(pedido, timeout=timeout) as resp:
            return resp.status, resp.read(MAX_RESPOSTA).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''
