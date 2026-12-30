"""Gera os ícones PWA do SIGEIMA a partir de img/logo-sigeima-emblema.png (o emblema, sem texto).

Uso (precisa do Pillow, já presente no ambiente do backend):
    python frontend/scripts/gerar_icones_pwa.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
ORIGEM = RAIZ / 'img' / 'logo-sigeima-emblema.png'
DESTINO = RAIZ / 'icons'
FUNDO = (255, 255, 255)


def emblema():
    return Image.open(ORIGEM).convert('RGB')


def _opaco(desenho, lado, proporcao):
    """Ícone sem transparência: o desenho centrado em fundo branco, com `proporcao` da largura."""
    largura = round(lado * proporcao)
    altura = round(largura * desenho.height / desenho.width)
    tela = Image.new('RGB', (lado, lado), FUNDO)
    tela.paste(desenho.resize((largura, altura), Image.LANCZOS), ((lado - largura) // 2, (lado - altura) // 2))
    return tela


def _redondo(desenho, lado):
    """Ícone com os cantos transparentes."""
    mascara = Image.new('L', (lado * 4, lado * 4), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, lado * 4 - 1, lado * 4 - 1), radius=lado * 4 // 6, fill=255)
    icone = _opaco(desenho, lado, 0.84).convert('RGBA')
    icone.putalpha(mascara.resize((lado, lado), Image.LANCZOS))
    return icone


def main():
    DESTINO.mkdir(exist_ok=True)
    desenho = emblema()
    for lado in (192, 512):
        _redondo(desenho, lado).save(DESTINO / f'icon-{lado}.png', optimize=True)
        # "maskable": Android recorta em círculo/gota; o desenho fica dentro da zona segura (raio 40%)
        _opaco(desenho, lado, 0.66).save(DESTINO / f'icon-maskable-{lado}.png', optimize=True)
    # iPhone/iPad: 180x180 sem transparência (o iOS arredonda os cantos)
    _opaco(desenho, 180, 0.84).save(DESTINO / 'apple-touch-icon.png', optimize=True)
    for ficheiro in sorted(DESTINO.glob('*.png')):
        print(f'{ficheiro.name}: {ficheiro.stat().st_size} bytes')


if __name__ == '__main__':
    main()
