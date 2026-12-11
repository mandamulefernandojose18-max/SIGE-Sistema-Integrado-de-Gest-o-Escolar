"""Data/hora de emissão dos documentos oficiais (fuso de Maputo, com segundos)."""
from django.utils import timezone

FORMATO_EMISSAO = '%d/%m/%Y %H:%M:%S'


def agora_emissao():
    """Instante actual no fuso da escola (Africa/Maputo)."""
    return timezone.localtime(timezone.now())


def texto_emissao(prefixo='Emitido em: '):
    """«Emitido em: dd/mm/aaaa hh:mm:ss» — sempre com os segundos."""
    return f"{prefixo}{agora_emissao().strftime(FORMATO_EMISSAO)}"


def texto_documento_processado():
    """Rodapé oficial: «Documento processado por computador em dd/mm/aaaa hh:mm:ss»."""
    return f"Documento processado por computador em {agora_emissao().strftime(FORMATO_EMISSAO)}"
