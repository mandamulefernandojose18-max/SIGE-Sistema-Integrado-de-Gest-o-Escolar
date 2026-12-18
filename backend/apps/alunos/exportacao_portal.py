"""Autorização da Direcção Pedagógica para o aluno/encarregado exportar documentos (só PDF).

Regras:
- No portal só existe PDF: Word e Excel nunca são servidos a ALUNO/ENCARREGADO.
- Com «Não» (por omissão) nenhum PDF é servido e o botão fica oculto.
- Com «Sim» só os documentos marcados na lista (`portal_exportacao_documentos`).
"""
from rest_framework.exceptions import PermissionDenied

PAPEIS_PORTAL = ('ALUNO', 'ENCARREGADO')

DOCUMENTOS = [
    {'id': 'BOLETIM', 'nome': 'Boletim de Notas'},
    {'id': 'MATRICULA', 'nome': 'Boletim de Matrícula'},
    {'id': 'FALTAS', 'nome': 'Mapa de Faltas'},
    {'id': 'EXAMES', 'nome': 'Calendário dos Meus Exames'},
    {'id': 'CALENDARIO', 'nome': 'Calendário Escolar Oficial'},
    {'id': 'RECIBOS', 'nome': 'Recibos de Propinas'},
    {'id': 'EXTRATO', 'nome': 'Extrato de Propinas'},
]
IDS_DOCUMENTOS = {d['id'] for d in DOCUMENTOS}


def e_portal(user):
    return str(getattr(user, 'role', '') or '').upper() in PAPEIS_PORTAL


def estado_exportacao(escola):
    """(autorizado, [ids]) tal como a Direcção Pedagógica definiu."""
    if not escola or not getattr(escola, 'portal_exportacao_pdf', False):
        return False, []
    escolhidos = [d for d in (escola.portal_exportacao_documentos or []) if d in IDS_DOCUMENTOS]
    return True, escolhidos


def pdf_autorizado(escola, documento):
    autorizado, ids = estado_exportacao(escola)
    return autorizado and documento in ids


def exigir_pdf_portal(request, escola, documento):
    """Levanta 403 se o utilizador do portal não puder exportar este documento em PDF."""
    if not e_portal(request.user):
        return
    if not pdf_autorizado(escola, documento):
        raise PermissionDenied('A exportação deste documento não foi autorizada pela Direcção Pedagógica da escola.')


def bloquear_formato_portal(request, formato):
    """Word/Excel/ZIP nunca para o portal; só PDF."""
    if e_portal(request.user) and str(formato or '').lower() not in ('pdf', ''):
        raise PermissionDenied('No portal do aluno só é possível exportar em PDF.')
