"""Fotografia «meio corpo»: detecta o rosto e recusa a foto de corpo inteiro (rosto muito pequeno na imagem).

A análise é feita só em memória: uma fotografia recusada nunca é gravada.
"""
import base64
import binascii

# Altura do rosto detectado / altura da imagem. Corpo inteiro (cabeça aos pés) fica em ~0,12; meio corpo acima de 0,20.
RAZAO_MINIMA_ROSTO = 0.17

MSG_CORPO_INTEIRO = 'Fotografia recusada: é de corpo inteiro. Envie uma fotografia de meio corpo.'
MSG_SEM_ROSTO = 'Fotografia recusada: não se vê o rosto. Envie uma fotografia de meio corpo, de frente.'
MSG_INVALIDA = 'Fotografia recusada: imagem inválida.'

_detector = None


def avaliar_rostos(altura_imagem, rostos):
    """rostos = [(x, y, largura, altura)]. Devolve None (aceite) ou a mensagem de recusa."""
    if not len(rostos):
        return MSG_SEM_ROSTO
    maior = max(rostos, key=lambda r: r[2] * r[3])
    if maior[3] / float(altura_imagem) < RAZAO_MINIMA_ROSTO:
        return MSG_CORPO_INTEIRO
    return None


def detectar_rostos(cinzento):
    import cv2

    global _detector
    if _detector is None:
        _detector = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    lado = max(20, cinzento.shape[0] // 30)
    return _detector.detectMultiScale(cv2.equalizeHist(cinzento), scaleFactor=1.05, minNeighbors=5, minSize=(lado, lado))


def verificar_foto(data_url):
    """Devolve None se a fotografia (data URL) é aceite; caso contrário a mensagem de recusa."""
    import cv2
    import numpy as np

    try:
        bruto = base64.b64decode(str(data_url).split(',', 1)[1], validate=True)
    except (IndexError, ValueError, binascii.Error):
        return MSG_INVALIDA
    imagem = cv2.imdecode(np.frombuffer(bruto, np.uint8), cv2.IMREAD_GRAYSCALE) if bruto else None
    if imagem is None:
        return MSG_INVALIDA
    return avaliar_rostos(imagem.shape[0], detectar_rostos(imagem))
