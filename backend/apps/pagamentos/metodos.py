"""Forma de pagamento: só a que alguém escolheu ou a que a mensagem prova. Nunca se inventa uma."""
import unicodedata

PEDIDO_SEM_METODO = 'Seleccione a forma de pagamento (M-Pesa, e-Mola, POS, transferência bancária ou numerário).'


def metodo_oficial(valor):
    """Código gravado (MPESA, EMOLA, POS, TRANSFERENCIA, NUMERARIO) ou None se vazio, ambíguo ou desconhecido."""
    texto = unicodedata.normalize('NFKD', str(valor or '')).encode('ascii', 'ignore').decode().upper()
    texto = texto.replace(' ', '').replace('-', '').replace('_', '')
    pistas = (('MPESA', ('MPESA',)), ('EMOLA', ('EMOLA',)), ('POS', ('POS', 'CARTAO', 'TPA')),
              ('TRANSFERENCIA', ('TRANSFERENCIA', 'BANCO', 'DEPOSITO')), ('NUMERARIO', ('NUMERARIO', 'DINHEIRO')))
    achados = [codigo for codigo, chaves in pistas if any(c in texto for c in chaves)]
    # «DEPOSITO» contém «POS»: a transferência/depósito prevalece
    if 'TRANSFERENCIA' in achados and 'DEPOSITO' in texto:
        achados = [c for c in achados if c != 'POS']
    return achados[0] if len(achados) == 1 else None


def carteira_movel(*textos):
    """Para os SMS: MPESA ou EMOLA, pelo primeiro texto que nomeie uma só das duas; senão None."""
    for bruto in textos:
        texto = str(bruto or '').upper().replace(' ', '').replace('-', '')
        mpesa, emola = 'MPESA' in texto, 'EMOLA' in texto
        if mpesa != emola:
            return 'MPESA' if mpesa else 'EMOLA'
    return None
