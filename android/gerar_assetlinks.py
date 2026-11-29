"""Grava frontend/.well-known/assetlinks.json, que prova que a aplicação Android e o site são do mesmo dono.

    backend\\venv\\Scripts\\python.exe android\\gerar_assetlinks.py "AA:BB:...:FF" ["11:22:...:99"]

Indique as impressões digitais SHA-256 mostradas na Play Console (Integridade da aplicação > Assinatura):
a da chave de assinatura da aplicação (obrigatória) e, se quiser testar fora da loja, a da chave de envio.
Depois publique (commit e deploy).
"""
import json
import re
import sys
from pathlib import Path

PACOTE = 'org.duckdns.sigesaas.app'
DESTINO = Path(__file__).resolve().parent.parent / 'frontend' / '.well-known' / 'assetlinks.json'
FORMATO = re.compile(r'^([0-9A-F]{2}:){31}[0-9A-F]{2}$')


def gerar(impressoes):
    limpas = []
    for impressao in impressoes:
        valor = impressao.strip().upper()
        if not FORMATO.match(valor):
            raise ValueError(f'Impressão digital SHA-256 inválida: {impressao!r}')
        if valor not in limpas:
            limpas.append(valor)
    if not limpas:
        raise ValueError('Indique pelo menos uma impressão digital SHA-256.')
    return [{
        'relation': ['delegate_permission/common.handle_all_urls'],
        'target': {'namespace': 'android_app', 'package_name': PACOTE, 'sha256_cert_fingerprints': limpas},
    }]


def main():
    try:
        conteudo = gerar(sys.argv[1:])
    except ValueError as erro:
        sys.exit(f'{erro}\n\n{__doc__}')
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(json.dumps(conteudo, indent=2) + '\n', encoding='utf-8')
    print(f'Gravado: {DESTINO}')


if __name__ == '__main__':
    main()
