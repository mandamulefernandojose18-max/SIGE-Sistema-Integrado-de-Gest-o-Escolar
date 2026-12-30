"""Gera os ícones e a imagem de arranque da aplicação Android a partir do logótipo do SIGEIMA.

Uso (precisa do Pillow, já presente no ambiente do backend):
    python android/gerar_recursos.py
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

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
    emblema = Image.open(pwa.ORIGEM).convert('RGBA').crop(pwa.EMBLEMA)
    for nome, factor in DENSIDADES.items():
        pasta = RES / f'mipmap-{nome}'
        lado = round(48 * factor)
        _gravar(emblema.resize((lado, lado), Image.LANCZOS), pasta / 'ic_launcher.png')
        # Ícone adaptável: tela de 108dp, em que só o centro (66dp) é sempre visível
        _gravar(pwa._opaco(emblema, round(108 * factor), 0.66), pasta / 'ic_launcher_foreground.png')
        arranque = round(128 * factor)
        _gravar(emblema.resize((arranque, arranque), Image.LANCZOS), RES / f'drawable-{nome}' / 'splash.png')

    # Imagens exigidas pela ficha da loja (sem dados de escolas nem de alunos)
    _gravar(pwa._opaco(emblema, 512, 0.84), LOJA / 'icone-512.png')
    # Imagem de destaque: emblema centrado sobre o mesmo degradé
    tela = pwa._fundo(1024, 262, 262, 500)
    mascara = Image.new('L', (500, 500), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((22, 22, 478, 478), radius=80, fill=255)
    tela.paste(emblema.resize((500, 500), Image.LANCZOS), (262, 262),
               mascara.filter(ImageFilter.GaussianBlur(6)))
    _gravar(tela.crop((0, 262, 1024, 762)).convert('RGB'), LOJA / 'imagem-destaque-1024x500.png')

    for ficheiro in sorted(list(RES.rglob('*.png')) + list(LOJA.glob('*.png'))):
        print(f'{ficheiro.relative_to(AQUI)}: {ficheiro.stat().st_size} bytes')


if __name__ == '__main__':
    main()
