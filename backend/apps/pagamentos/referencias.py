"""Referências das cobranças geradas a partir das Matrículas.

Uma só factura por aluno e referência:
  MATRICULA   MATRIC-AAAA          Taxa de matrícula do ano lectivo
  MENSALIDADE AAAA-MM              Propina do mês
  EXAME       EXAME-AAAA-NE        Inscrição de exame (N = época, 1 ou 2)
"""
import re

RE_MENSALIDADE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
RE_MATRICULA = re.compile(r'^MATRIC-\d{4}$')
RE_EXAME = re.compile(r'^EXAME-\d{4}-[12]E$')

TIPOS = {
    'MATRICULA': 'Matrícula',
    'MENSALIDADE': 'Mensalidade',
    'EXAME': 'Inscrição de Exame',
}


def tipo_da_referencia(referencia):
    """MATRICULA, MENSALIDADE, EXAME ou OUTRO (cobranças avulsas com referência livre)."""
    ref = str(referencia or '').strip()
    if RE_MATRICULA.match(ref):
        return 'MATRICULA'
    if RE_EXAME.match(ref):
        return 'EXAME'
    if RE_MENSALIDADE.match(ref):
        return 'MENSALIDADE'
    return 'OUTRO'


def referencia_valida(referencia):
    return tipo_da_referencia(referencia) != 'OUTRO'
