#!/usr/bin/env python3
"""Detecta e corrige texto com codificação corrompida (mojibake) no SIGEIMA.

Mojibake = texto UTF-8 lido como Windows-1252/Latin-1 e gravado de novo
(ex.: «AvaliaÃ§Ã£o» em vez de «Avaliação», «â€¦» em vez de «…»).
Pode estar corrompido várias vezes (ex.: «AvaliaÃƒÂ§ÃƒÂ£o»); o script
desfaz todas as camadas.

Uso:
    python scripts/corrigir_mojibake.py            # verifica (sai com 1 se houver)
    python scripts/corrigir_mojibake.py --corrigir  # corrige os ficheiros
"""
import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORAR_DIRS = {'.git', 'venv', '.venv', 'node_modules', 'staticfiles', '__pycache__',
                'media', '.pytest_cache', 'htmlcov', 'dist', 'build'}
EXTENSOES = {'.py', '.js', '.mjs', '.html', '.htm', '.css', '.json', '.md', '.txt',
             '.webmanifest', '.svg', '.xml', '.yml', '.yaml', '.sh', '.ps1', '.cmd',
             '.bat', '.conf', '.ini', '.toml', '.sql', '.csv'}
# Este próprio ficheiro contém exemplos de mojibake na documentação.
IGNORAR_FICHEIROS = {os.path.normcase(os.path.abspath(__file__))}

# Ficheiros que citam «�» de propósito (detecção de conversões falhadas).
PERMITIR_FFFD = {os.path.normcase(p) for p in (
    os.path.join('backend', 'apps', 'escudo', 'services', 'conversao.py'),
    os.path.join('docs', 'DOCUMENTACAO_COMPLETA_DO_SISTEMA.md'),
    os.path.join('scripts', 'corrigir_mojibake.py'),
)}

# Caracteres que aparecem quando bytes UTF-8 são lidos como cp1252/latin-1.
_CP1252_EXTRA = '€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ'
_CLASSE = '[\u0080-ÿ' + _CP1252_EXTRA + ']'
# Sequência que começa num byte inicial UTF-8 (Â-ô) seguido de pelo menos um byte de continuação.
_SUSPEITO = re.compile('[Â-ô]' + _CLASSE + '+')


def _cp1252_bytes(s):
    out = bytearray()
    for ch in s:
        try:
            out += ch.encode('cp1252')
        except UnicodeEncodeError:
            o = ord(ch)
            if o <= 0xff:  # 0x81, 0x8d, 0x8f, 0x90, 0x9d (indefinidos em cp1252)
                out.append(o)
            else:
                raise
    return bytes(out)


def _desfazer(trecho):
    """Tenta desfazer uma camada de mojibake num trecho; devolve None se não for."""
    try:
        return _cp1252_bytes(trecho).decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return None


def corrigir_texto(texto):
    for _ in range(5):  # várias camadas de corrupção
        alterado = False

        def sub(m):
            nonlocal alterado
            t = m.group(0)
            # tenta o trecho maior possível, depois prefixos progressivamente menores
            for fim in range(len(t), 1, -1):
                r = _desfazer(t[:fim])
                if r is not None and r != t[:fim]:
                    alterado = True
                    return r + t[fim:]
            return t

        novo = _SUSPEITO.sub(sub, texto)
        if not alterado:
            return novo
        texto = novo
    return texto


def ficheiros():
    for base, dirs, nomes in os.walk(RAIZ):
        # .claude/worktrees: copias de trabalho de outros ramos, nao fazem parte do que se publica
        dirs[:] = [d for d in dirs if d not in IGNORAR_DIRS
                   and not (d == 'worktrees' and os.path.basename(base) == '.claude')]
        for n in nomes:
            if os.path.splitext(n)[1].lower() in EXTENSOES:
                p = os.path.join(base, n)
                # bibliotecas de terceiros minificadas têm tabelas de bytes legítimas
                if '.min.' in n or n.endswith('.bundle.min.js') or os.sep + 'libs' + os.sep in p:
                    continue
                if os.path.normcase(os.path.abspath(p)) not in IGNORAR_FICHEIROS:
                    yield p


def main():
    corrigir = '--corrigir' in sys.argv
    problemas = 0
    for p in ficheiros():
        with open(p, 'rb') as f:
            dados = f.read()
        try:
            texto = dados.decode('utf-8')
        except UnicodeDecodeError:
            rel = os.path.relpath(p, RAIZ)
            print(f'[NAO-UTF8] {rel}')
            problemas += 1
            if corrigir:
                texto = dados.decode('cp1252', errors='replace')
                with open(p, 'w', encoding='utf-8', newline='') as f:
                    f.write(corrigir_texto(texto))
                print(f'  -> convertido para UTF-8')
            continue
        rel = os.path.relpath(p, RAIZ)
        if '�' in texto and os.path.normcase(rel) not in PERMITIR_FFFD:
            print(f'[CARACTER-PERDIDO] {rel}: contém «�» (acento perdido; corrigir à mão)')
            problemas += 1
        novo = corrigir_texto(texto)
        if novo != texto:
            rel = os.path.relpath(p, RAIZ)
            n = sum(1 for a, b in zip(texto.splitlines(), novo.splitlines()) if a != b)
            print(f'[MOJIBAKE] {rel}: {n} linha(s)')
            problemas += 1
            if corrigir:
                with open(p, 'w', encoding='utf-8', newline='') as f:
                    f.write(novo)
    if problemas and not corrigir:
        print(f'\n{problemas} ficheiro(s) com codificacao corrompida. '
              'Corrigir: python scripts/corrigir_mojibake.py --corrigir')
        return 1
    print('OK: nenhum texto corrompido.' if not problemas else f'{problemas} ficheiro(s) corrigido(s).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
