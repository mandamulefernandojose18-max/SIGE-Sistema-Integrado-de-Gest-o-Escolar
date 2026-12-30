"""Gera os ícones e a imagem de arranque da aplicação Android a partir do logótipo do SIGEIMA.

Uso (precisa do Pillow, já presente no ambiente do backend):
    python android/gerar_recursos.py
"""
import sys
from pathlib import Path

from PIL import Image

AQUI = Path(__file__).resolve().parent
FRONTEND = AQUI.parent / 'frontend'
sys.path.insert(0, str(FRONTEND / 'scripts'))

import gerar_icones_pwa as pwa  # noqa: E402

RES = AQUI / 'app' / 'src' / 'main' / 'res'
LOJA = AQUI / 'loja'
# Densidade -> factor sobre mdpi
DENSIDADES = {'mdpi': 1, 'hdpi': 1.5, 'xhdpi': 2, 'xxhdpi': 3, 'xxxhdpi': 4}


def _gravar(imagem, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    imagem.save(destino, optimize=True)


def main():
    desenho = pwa.emblema()
    for nome, factor in DENSIDADES.items():
        pasta = RES / f'mipmap-{nome}'
        _gravar(pwa._redondo(desenho, round(48 * factor)), pasta / 'ic_launcher.png')
        # Ícone adaptável: tela de 108dp, em que só o centro (66dp) é sempre visível
        _gravar(pwa._opaco(desenho, round(108 * factor), 0.58), pasta / 'ic_launcher_foreground.png')
        _gravar(pwa._redondo(desenho, round(128 * factor)), RES / f'drawable-{nome}' / 'splash.png')

    # Imagens exigidas pela ficha da loja (sem dados de escolas nem de alunos)
    _gravar(pwa._opaco(desenho, 512, 0.82), LOJA / 'icone-512.png')
    destaque = Image.new('RGB', (1024, 500), pwa.FUNDO)
    largura = 820
    altura = round(largura * desenho.height / desenho.width)
    destaque.paste(desenho.resize((largura, altura), Image.LANCZOS), ((1024 - largura) // 2, (500 - altura) // 2))
    _gravar(destaque, LOJA / 'imagem-destaque-1024x500.png')

    for ficheiro in sorted(list(RES.rglob('*.png')) + list(LOJA.glob('*.png'))):
        print(f'{ficheiro.relative_to(AQUI)}: {ficheiro.stat().st_size} bytes')


if __name__ == '__main__':
    main()
