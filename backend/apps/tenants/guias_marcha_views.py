"""Guias de Marcha: página exclusiva da Secretaria (Chefe e funcionários da Secretaria).

Os funcionários vêm dos registos reais da escola (professores, Secretaria e Direcção). O PDF é pedido por POST (a
lista de escolhidos não tem limite) e, como em todos os documentos, exige `?carimbo=sim|nao`.
"""
import datetime
import hashlib
import json
import re

from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Usuario
from apps.certificados.carimbo import decidir_carimbo, registrar_documento
from apps.documentos.services import guias_marcha_service as guias
from apps.documentos.services.pdf_service import DocumentoSemLogoError
from apps.professores.models import Professor
from common.utils.tenant import get_tenant_escola

PERFIS_SECRETARIA = ('CHEFE_SECRETARIA', 'SECRETARIA')
PERFIS_DIRECCAO = ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP')
GRUPOS = {'DOCENTE': 'Docentes', 'SECRETARIA': 'Secretaria', 'DIRECCAO': 'Direcção'}


class SoSecretaria(BasePermission):
    message = 'As Guias de Marcha são emitidas pela Secretaria.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, 'role', '') in PERFIS_SECRETARIA)


def _funcao_do_usuario(u):
    if u.funcao:
        return u.funcao
    return {'ADMIN_ESCOLA': 'Director da Escola', 'DIRECTOR_ESCOLA': 'Director da Escola',
            'DAP': 'Director Pedagógico', 'CHEFE_SECRETARIA': 'Chefe da Secretaria',
            'SECRETARIA': 'Funcionário da Secretaria'}.get(u.role, '')


def funcionarios_da_escola(escola):
    """Funcionários activos da escola, sem repetir quem tem o mesmo NUIT ou documento em dois registos."""
    lista, vistos = [], set()

    def juntar(item):
        chaves = {(k, item[k].strip().upper()) for k in ('nuit', 'numero_documento') if item[k]}
        if chaves & vistos:
            return
        vistos.update(chaves)
        lista.append(item)

    for u in Usuario.objects.filter(escola=escola, ativo=True, role__in=PERFIS_DIRECCAO + PERFIS_SECRETARIA):
        juntar({
            'id': str(u.id), 'nome': u.nome, 'genero': u.genero or '', 'funcao': _funcao_do_usuario(u),
            'grupo': 'DIRECCAO' if u.role in PERFIS_DIRECCAO else 'SECRETARIA', 'categoria': u.categoria or '',
            'tipo_documento': u.tipo_documento or '', 'numero_documento': u.numero_documento or '', 'nuit': u.nuit or '',
        })
    for p in Professor.objects.filter(escola=escola, ativo=True):
        genero = str(p.genero or '').strip().upper()[:1]
        juntar({
            'id': str(p.id), 'nome': f"{p.nome} {p.apelido or ''}".strip(), 'genero': genero,
            'funcao': {'M': 'Professor', 'F': 'Professora'}.get(genero, 'Docente'), 'grupo': 'DOCENTE',
            'categoria': p.carreira or '', 'tipo_documento': p.tipo_documento or '',
            'numero_documento': p.numero_documento or '', 'nuit': p.nuit or '',
        })
    return sorted(lista, key=lambda f: f['nome'].casefold())


def chefe_da_secretaria(escola):
    """A conta activa de Chefe da Secretaria; sem conta, o nome registado nos dados da escola."""
    u = Usuario.objects.filter(escola=escola, role='CHEFE_SECRETARIA', ativo=True).order_by('date_joined').first()
    if u:
        return {'nome': u.nome, 'genero': u.genero or ''}
    return {'nome': (escola.chefe_secretaria_nome or '').strip(), 'genero': ''}


class GuiasMarchaView(APIView):
    permission_classes = [IsAuthenticated, SoSecretaria]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            'success': True,
            'funcionarios': [{k: f[k] for k in ('id', 'nome', 'funcao', 'grupo')} for f in funcionarios_da_escola(escola)],
            'grupos': [{'chave': k, 'nome': v} for k, v in GRUPOS.items()],
            'tipos': [{'chave': k, 'nome': n, 'finalidade': f, 'rotulo_fim': r} for k, (n, f, r) in guias.TIPOS.items()],
            'por_pagina': sorted(guias.DISPOSICOES),
            'chefe_nome': chefe_da_secretaria(escola)['nome'],
            'local': escola.distrito or '',
        })


def _texto(d, chave, maximo):
    return re.sub(r'\s+', ' ', str(d.get(chave) or '')).strip()[:maximo]


def _validar(d):
    """Devolve (dados, erro)."""
    tipo = str(d.get('tipo') or '').upper()
    if tipo not in guias.TIPOS:
        return None, 'Seleccione o tipo de guia.'
    datas = {}
    for chave, rotulo in (('data_partida', 'A data de partida'), ('data_regresso', 'A data de regresso'),
                          ('data_emissao', 'A data de emissão')):
        valor = str(d.get(chave) or '').strip()
        try:
            datas[chave] = datetime.date.fromisoformat(valor) if valor else None
        except ValueError:
            return None, f'{rotulo} não é válida.'
    if datas['data_partida'] and datas['data_regresso'] and datas['data_regresso'] < datas['data_partida']:
        return None, 'A segunda data não pode ser anterior à data de partida.'
    finalidade = _texto(d, 'finalidade', 300)
    if tipo == 'OUTRO' and not finalidade:
        return None, 'Indique a finalidade da guia.'
    numero = str(d.get('numero_inicial') or '').strip()
    if numero and (not numero.isdigit() or not 0 < int(numero) < 1_000_000):
        return None, 'O número da guia tem de ser um número inteiro positivo.'
    return {
        'tipo': tipo, 'finalidade': finalidade or guias.TIPOS[tipo][1], 'destino': _texto(d, 'destino', 200),
        'transporte': _texto(d, 'transporte', 80), 'observacoes': _texto(d, 'observacoes', 300),
        'local': _texto(d, 'local', 80), 'numero_inicial': int(numero) if numero else None, **datas,
    }, None


class GuiasMarchaPDFView(APIView):
    permission_classes = [IsAuthenticated, SoSecretaria]

    def post(self, request):
        def erro(msg, codigo=status.HTTP_400_BAD_REQUEST):
            return Response({'success': False, 'message': msg, 'detail': msg}, status=codigo)

        escola = get_tenant_escola(request)
        if not escola:
            return erro('Escola não identificada.')
        dados, msg = _validar(request.data)
        if msg:
            return erro(msg)
        try:
            por_pagina = int(request.data.get('por_pagina') or 1)
        except (TypeError, ValueError):
            por_pagina = 0
        if por_pagina not in guias.DISPOSICOES:
            return erro('Guias por página: escolha 1, 2, 3, 4 ou 6.')

        lista = funcionarios_da_escola(escola)
        grupo = str(request.data.get('grupo') or '').upper()
        if grupo:
            if grupo not in GRUPOS:
                return erro('Grupo de funcionários inválido.')
            lista = [f for f in lista if f['grupo'] == grupo]
        if not request.data.get('todos'):
            ids = request.data.get('funcionarios')
            if not isinstance(ids, list) or not ids:
                return erro('Escolha pelo menos um funcionário.')
            ids = {str(i) for i in ids}
            lista = [f for f in lista if f['id'] in ids]
        if not lista:
            return erro('Não há funcionários activos registados para esta selecção.')

        com_carimbo = decidir_carimbo(request)      # 409 se o pedido não disser sim ou não
        chefe = chefe_da_secretaria(escola)
        carimbo = None
        if com_carimbo:
            nivel = escola.carimbo_nivel or 'SELO'
            doc = None
            if nivel in ('SELO', 'ASSINATURA'):
                # O mesmo conteúdo (guias, funcionários e dados) mantém o mesmo código de selo
                conteudo = json.dumps([dados, por_pagina, [f['id'] for f in lista]], default=str, sort_keys=True)
                referencia = 'guias-marcha:' + hashlib.sha1(conteudo.encode('utf-8')).hexdigest()
                nome_tipo = guias.TIPOS[dados['tipo']][0]
                doc = registrar_documento(
                    escola, 'GUIA_MARCHA', referencia, f'Guia de Marcha ({nome_tipo}) — {len(lista)} funcionário(s)',
                    request.user.nome, nivel)
                nivel = doc.nivel
            carimbo = {'escola': escola, 'nivel': nivel, 'doc': doc}

        try:
            pdf = guias.gerar_guias_marcha_pdf(escola, lista, dados, chefe, por_pagina, carimbo)
        except DocumentoSemLogoError as e:
            return erro(str(e), status.HTTP_409_CONFLICT)
        resp = HttpResponse(pdf, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="Guias_de_Marcha_{dados["tipo"].title()}.pdf"'
        return resp
