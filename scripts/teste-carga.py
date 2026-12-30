#!/usr/bin/env python3
"""
Teste de carga do SIGEIMA (só leitura, sem dependências externas).

Simula N utilizadores simultâneos a navegar (GET com tempo de reflexão) e mede, por degrau de
carga, pedidos/s, latência (p50/p95/p99), taxa de erro e códigos HTTP.

Regras do projecto respeitadas:
  * NÃO cria dados nem utilizadores fictícios: só faz GET com uma conta REAL já existente.
  * Credenciais só por variáveis de ambiente (nunca por argumento, nunca impressas):
        SIGE_TOKEN                      token JWT de acesso já obtido, OU
        SIGE_USUARIO e SIGE_SENHA       a conta inicia sessão UMA vez e o token é partilhado.
  * Não usa endereços IP: o alvo por omissão é http://localhost:8000.

Como medir a aplicação e não o limitador do Nginx
  O Nginx limita a 20 pedidos/s por IP (um só gerador de carga recebe 429 logo no início), por isso o
  teste realista é contra o Django directamente, dentro da VM ou por túnel SSH para a porta local
  8000 do contentor (o compose só a publica em localhost). Aí cada utilizador simulado pesa como um
  utilizador real; o limite por IP é uma questão à parte (ver o relatório).

Exemplos (PowerShell):
    $env:SIGE_USUARIO = '...'; $env:SIGE_SENHA = '...'
    python scripts/teste-carga.py --degraus 25,50,100,200,300,400 --duracao 60

Contra o domínio público é preciso confirmar de forma explícita (e fazê-lo fora do horário de aulas):
    python scripts/teste-carga.py --alvo https://sigeima.duckdns.org --confirmo-producao
"""
import argparse
import http.client
import json
import os
import random
import ssl
import statistics
import sys
import threading
import time
from collections import Counter
from urllib.parse import urlparse

# Mistura de navegação típica: (caminho, peso). Só leitura.
ROTAS_PADRAO = [
    ('/api/v1/auth/me/', 5),
    ('/health/', 2),
    ('/api/v1/atribuicoes/meus-cargos/', 1),
]


def _ligacao(url, tempo_limite):
    p = urlparse(url)
    if p.scheme == 'https':
        return http.client.HTTPSConnection(p.hostname, p.port or 443, timeout=tempo_limite,
                                           context=ssl.create_default_context())
    return http.client.HTTPConnection(p.hostname, p.port or 80, timeout=tempo_limite)


def obter_token(alvo, tempo_limite):
    token = os.environ.get('SIGE_TOKEN', '').strip()
    if token:
        return token
    usuario, senha = os.environ.get('SIGE_USUARIO', ''), os.environ.get('SIGE_SENHA', '')
    if not (usuario and senha):
        sys.exit('Defina SIGE_TOKEN, ou SIGE_USUARIO e SIGE_SENHA, nas variáveis de ambiente.')
    c = _ligacao(alvo, tempo_limite)
    c.request('POST', '/api/v1/auth/login/', json.dumps({'usuario': usuario, 'senha': senha}),
              {'Content-Type': 'application/json'})
    r = c.getresponse()
    corpo = r.read()
    c.close()
    if r.status != 200:
        sys.exit(f'Falha no início de sessão (HTTP {r.status}).')
    d = json.loads(corpo)
    d = d.get('data', d)
    tok = d.get('access') or d.get('token') or (d.get('tokens') or {}).get('access')
    if not tok:
        sys.exit('A resposta de início de sessão não trouxe token de acesso.')
    return tok


class Medidas:
    def __init__(self):
        self.lock = threading.Lock()
        self.latencias = []
        self.codigos = Counter()
        self.erros = 0

    def registar(self, ms, codigo):
        with self.lock:
            self.latencias.append(ms)
            self.codigos[codigo] += 1

    def falha(self, tipo):
        with self.lock:
            self.erros += 1
            self.codigos[tipo] += 1


def utilizador(alvo, token, rotas, reflexao, fim, medidas, tempo_limite):
    """Um utilizador virtual: ligação persistente (keep-alive) e pausa entre pedidos."""
    caminhos = [c for c, p in rotas for _ in range(p)]
    cab = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}
    conn = None
    time.sleep(random.uniform(0, reflexao))          # evita arranque sincronizado
    while time.time() < fim:
        caminho = random.choice(caminhos)
        t0 = time.perf_counter()
        try:
            if conn is None:
                conn = _ligacao(alvo, tempo_limite)
            conn.request('GET', caminho, headers=cab)
            r = conn.getresponse()
            r.read()
            medidas.registar((time.perf_counter() - t0) * 1000, r.status)
        except Exception as exc:
            medidas.falha(type(exc).__name__)
            try:
                conn and conn.close()
            except Exception:
                pass
            conn = None
        time.sleep(random.uniform(0.5 * reflexao, 1.5 * reflexao))


def percentil(valores, p):
    if not valores:
        return 0.0
    v = sorted(valores)
    return v[min(len(v) - 1, int(len(v) * p / 100))]


def correr_degrau(alvo, token, rotas, n, duracao, reflexao, tempo_limite):
    medidas = Medidas()
    fim = time.time() + duracao
    fios = [threading.Thread(target=utilizador, args=(alvo, token, rotas, reflexao, fim, medidas, tempo_limite),
                             daemon=True) for _ in range(n)]
    t0 = time.time()
    for f in fios:
        f.start()
    for f in fios:
        f.join(duracao + tempo_limite + 5)
    dec = time.time() - t0
    total = len(medidas.latencias) + medidas.erros
    ok = sum(c for k, c in medidas.codigos.items() if isinstance(k, int) and 200 <= k < 400)
    return {
        'utilizadores': n,
        'pedidos': total,
        'req_s': round(total / dec, 1),
        'p50_ms': round(percentil(medidas.latencias, 50)),
        'p95_ms': round(percentil(medidas.latencias, 95)),
        'p99_ms': round(percentil(medidas.latencias, 99)),
        'max_ms': round(max(medidas.latencias, default=0)),
        'sucesso_%': round(100 * ok / total, 1) if total else 0.0,
        'codigos': dict(medidas.codigos),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--alvo', default='http://localhost:8000')
    ap.add_argument('--degraus', default='25,50,100,200,300,400', help='utilizadores simultâneos por degrau')
    ap.add_argument('--duracao', type=int, default=60, help='segundos por degrau')
    ap.add_argument('--reflexao', type=float, default=3.0, help='segundos médios entre pedidos de um utilizador')
    ap.add_argument('--tempo-limite', type=float, default=30.0)
    ap.add_argument('--rota', action='append', help='caminho GET adicional (repetível); só leitura')
    ap.add_argument('--confirmo-producao', action='store_true')
    a = ap.parse_args()

    host = urlparse(a.alvo).hostname or ''
    if host not in ('localhost', '127.0.0.1', '::1') and not a.confirmo_producao:
        sys.exit('Alvo remoto: acrescente --confirmo-producao (e faça-o fora do horário de aulas).')

    rotas = list(ROTAS_PADRAO) + [(r, 2) for r in (a.rota or [])]
    for c, _ in rotas:
        if not c.startswith('/'):
            sys.exit(f'Rota inválida: {c}')
    token = obter_token(a.alvo, a.tempo_limite)

    print(f'Alvo: {a.alvo} | duração por degrau: {a.duracao}s | reflexão: ~{a.reflexao}s | rotas: {[c for c, _ in rotas]}')
    cab = f"{'users':>6} {'pedidos':>8} {'req/s':>7} {'p50':>6} {'p95':>6} {'p99':>6} {'max':>7} {'ok%':>6}  códigos"
    print(cab)
    print('-' * len(cab))
    for n in [int(x) for x in a.degraus.split(',') if x.strip()]:
        r = correr_degrau(a.alvo, token, rotas, n, a.duracao, a.reflexao, a.tempo_limite)
        print(f"{r['utilizadores']:>6} {r['pedidos']:>8} {r['req_s']:>7} {r['p50_ms']:>6} {r['p95_ms']:>6} "
              f"{r['p99_ms']:>6} {r['max_ms']:>7} {r['sucesso_%']:>6}  {r['codigos']}", flush=True)
        if r['sucesso_%'] < 50:
            print('Menos de 50% de sucesso: a parar (o sistema já está saturado).')
            break
        time.sleep(5)   # deixa a fila escoar entre degraus


if __name__ == '__main__':
    main()
