# -*- coding: utf-8 -*-
"""Um só comando que actualiza TODO o material: ecrãs, roteiros, cartazes, documentação PDF/Word e manifesto.

Uso:  backend\\venv\\Scripts\\python.exe docs\\manuais\\actualizar_documentacao.py
      ... --so-documentacao   (só o texto mudou: não repete os ecrãs nem os roteiros)
"""
import json
import subprocess
import sys
from pathlib import Path

import manifesto

AQUI = Path(__file__).resolve().parent


def correr(*comando):
    print('>', Path(comando[-1]).name)
    subprocess.run(comando, check=True, cwd=manifesto.RAIZ)


if __name__ == '__main__':
    if '--so-documentacao' in sys.argv:
        antes = json.loads(manifesto.MANIFESTO.read_text(encoding='utf-8')) if manifesto.MANIFESTO.exists() else {}
        agora = manifesto.estado()
        if any(antes.get(c) != agora[c] for c in ('versao', 'descricoes', 'menus')):
            sys.exit('A versão, os menus ou as descrições mudaram: corra sem --so-documentacao.')
    else:
        correr('node', str(AQUI / 'capturar_ecras.js'))
        correr(sys.executable, str(AQUI / 'gerar_material.py'))
    correr(sys.executable, str(AQUI / 'gerar_documentacao.py'))
    manifesto.gravar()
    print('Manifesto gravado. Comitar: docs/ e backend/material_portais/')
