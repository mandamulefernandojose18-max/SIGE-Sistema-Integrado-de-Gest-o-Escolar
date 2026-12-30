"""Garante que nenhum ficheiro do SIGEIMA tem acentos corrompidos (mojibake: UTF-8 lido como ANSI)."""
import importlib.util
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(RAIZ, 'scripts', 'corrigir_mojibake.py')


def _modulo():
    spec = importlib.util.spec_from_file_location('corrigir_mojibake', SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _estragar(s, vezes=1):
    """Simula a corrupção: UTF-8 lido como Windows-1252 (exemplos gerados, não escritos no ficheiro)."""
    for _ in range(vezes):
        s = ''.join(bytes([b]).decode('cp1252', errors='ignore') or chr(b) for b in s.encode('utf-8'))
    return s


def test_corrige_camadas_de_mojibake():
    m = _modulo()
    for original in ('Avaliação', 'Âmbito da exportação', 'A carregar…', 'Secção / Área', 'Nº 5 · ±2'):
        assert m.corrigir_texto(_estragar(original)) == original
        assert m.corrigir_texto(_estragar(original, 2)) == original
    # texto correcto não é alterado
    for ok in ('Avaliação', 'NÃO', 'AVALIAÇÃO', 'Secção / Área', 'Nº', 'Âmbito'):
        assert m.corrigir_texto(ok) == ok


def test_nenhum_ficheiro_com_texto_corrompido():
    if not os.path.exists(SCRIPT):  # imagem Docker só com o backend
        return
    m = _modulo()
    corrompidos = []
    for p in m.ficheiros():
        with open(p, 'rb') as f:
            dados = f.read()
        try:
            texto = dados.decode('utf-8')
        except UnicodeDecodeError:
            corrompidos.append(p)
            continue
        if m.corrigir_texto(texto) != texto:
            corrompidos.append(p)
    assert not corrompidos, 'Ficheiros com acentos corrompidos: ' + ', '.join(
        os.path.relpath(p, RAIZ) for p in corrompidos)
