# -*- coding: utf-8 -*-
"""Estado do sistema que a documentação tem de acompanhar (versão, texto, descrições e menus).

O manifesto gravado junto dos PDF/Word é comparado com este estado por
backend/tests/test_documentacao_actualizada.py: se divergirem, o deploy pára.
"""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MANIFESTO = RAIZ / 'backend' / 'material_portais' / 'manifesto.json'
DOC = RAIZ / 'docs' / 'DOCUMENTACAO_COMPLETA_DO_SISTEMA.md'
CONTEUDO = RAIZ / 'docs' / 'manuais' / 'conteudo_portais.py'


def versao():
    return json.loads((RAIZ / 'frontend' / 'version.json').read_text(encoding='utf-8'))['version']


def menus():
    """{painel: [[id, título], ...]} lidos do app.js com o mesmo leitor do teste da Síntese."""
    teste = (RAIZ / 'backend' / 'tests' / 'test_sintese_portais.py').read_text(encoding='utf-8')
    leitor = re.search(r'_LER_MENUS = r"""(.*?)"""', teste, re.S).group(1)
    leitor = leitor.replace('l.map(m => m.id)', 'l.map(m => [m.id, m.titulo])')
    saida = subprocess.run([shutil.which('node'), '-e', leitor, str(RAIZ / 'frontend' / 'js' / 'app.js')],
                           capture_output=True, check=True)
    return json.loads(saida.stdout.decode('utf-8'))


def _sha(caminho):
    return hashlib.sha256(caminho.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def estado():
    return {'versao': versao(), 'documentacao': _sha(DOC), 'descricoes': _sha(CONTEUDO),
            'menus': {p: [i for i, _ in lista] for p, lista in menus().items()}}


def gravar():
    MANIFESTO.write_text(json.dumps(estado(), ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
