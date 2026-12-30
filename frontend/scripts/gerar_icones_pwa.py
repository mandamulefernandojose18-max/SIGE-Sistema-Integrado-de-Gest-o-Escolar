"""Gera os ícones PWA do SIGEIMA a partir de img/logo-sigeima.png (só o emblema, sem a legenda).

Uso (precisa do Pillow, já presente no ambiente do backend):
    python frontend/scripts/gerar_icones_pwa.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

RAIZ = Path(__file__).resolve().parent.parent
ORIGEM = RAIZ / 'img' / 'logo-sigeima.png'
DESTINO = RAIZ / 'icons'

# Quadrado do emblema dentro do logótipo (a legenda por baixo fica de fora)
EMBLEMA = (14, 6, 506, 498)
# Degradé diagonal do fundo do emblema: cor a 10% e a 90% da diagonal
COR_10 = (15, 73, 123)
COR_90 = (7, 41, 69)
# Centro vertical do desenho dentro do emblema (o desenho está ligeiramente abaixo do meio)
CENTRO_Y_DESENHO = 0.53


def _fundo(lado, origem_x, origem_y, escala):
    """Fundo a toda a largura, com o mesmo degradé do emblema (para a união não se notar)."""
    base = 128
    img = Image.new('RGB', (base, base))
    pixeis = img.load()
    for j in range(base):
        for i in range(base):
            x = ((i + 0.5) * lado / base - origem_x) / escala
            y = ((j + 0.5) * lado / base - origem_y) / escala
            f = min(1.15, max(-0.15, ((x + y) / 2 - 0.1) / 0.8))
            pixeis[i, j] = tuple(
                max(0, min(255, round(a + (b - a) * f))) for a, b in zip(COR_10, COR_90)
            )
    return img.resize((lado, lado), Image.BICUBIC).convert('RGBA')


def _opaco(emblema, lado, proporcao):
    """Ícone sem transparência: o desenho centrado, a ocupar `proporcao` do lado."""
    escala = round(lado * proporcao)
    x = (lado - escala) // 2
    y = round(lado / 2 - CENTRO_Y_DESENHO * escala)
    tela = _fundo(lado, x, y, escala)
    reduzido = emblema.resize((escala, escala), Image.LANCZOS)
    # Máscara esbatida: aproveita o desenho e deixa as margens para o degradé novo
    mascara = Image.new('L', (escala, escala), 0)
    margem = round(escala * 0.045)
    ImageDraw.Draw(mascara).rounded_rectangle(
        (margem, margem, escala - margem, escala - margem), radius=round(escala * 0.16), fill=255
    )
    mascara = mascara.filter(ImageFilter.GaussianBlur(max(1, escala * 0.012)))
    tela.paste(reduzido, (x, y), mascara)
    return tela.convert('RGB')


def main():
    DESTINO.mkdir(exist_ok=True)
    emblema = Image.open(ORIGEM).convert('RGBA').crop(EMBLEMA)
    for lado in (192, 512):
        # "any": o emblema tal como é, com os cantos transparentes
        emblema.resize((lado, lado), Image.LANCZOS).save(DESTINO / f'icon-{lado}.png', optimize=True)
        # "maskable": Android recorta em círculo/gota; o desenho fica dentro da zona segura (raio 40%)
        _opaco(emblema, lado, 0.84).save(DESTINO / f'icon-maskable-{lado}.png', optimize=True)
    # iPhone/iPad: 180x180 sem transparência (o iOS arredonda os cantos)
    _opaco(emblema, 180, 0.96).save(DESTINO / 'apple-touch-icon.png', optimize=True)
    for ficheiro in sorted(DESTINO.glob('*.png')):
        print(f'{ficheiro.name}: {ficheiro.stat().st_size} bytes')


if __name__ == '__main__':
    main()
