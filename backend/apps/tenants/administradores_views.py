"""Administradores das instituições: cadastro, edição e eliminação (exclusivo do Super Admin).

O Administrador (perfil ADMIN_ESCOLA) é o Director titular de uma escola. Uma escola pode ter mais de um;
nunca fica sem nenhum: o último não se elimina nem se desactiva.
"""
import re
import uuid

from django.db import transaction
from django.db.models import ProtectedError, Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.audit import registrar_auditoria
from apps.accounts.models import Usuario
from common.permissions.rbac import IsSuperAdmin

from .direccao_views import _sincronizar_nomes
from .models import Escola

POR_PAGINA = 50


def _dados(u):
    return {
        'id': str(u.id), 'nome': u.nome, 'email': u.email, 'telefone': u.telefone or '',
        'codigo_acesso': u.codigo_acesso, 'ativo': u.ativo, 'senha_redefinida': u.senha_redefinida,
        'escola_id': str(u.escola_id) if u.escola_id else None,
        'escola_nome': u.escola.nome if u.escola_id else '', 'escola_codigo': (u.escola.codigo_escola or '') if u.escola_id else '',
        'ultimo_acesso': u.last_login.isoformat() if u.last_login else None,
    }


def _ip(request):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or '127.0.0.1'


def _validar(request, instancia=None):
    d = request.data
    nome = re.sub(r'\s+', ' ', str(d.get('nome') or '')).strip()
    telefone = str(d.get('telefone') or '').strip()
    email = str(d.get('email') or '').strip().lower()
    if len(nome) < 3:
        return None, 'Indique o nome completo do administrador.'
    if telefone and re.search(r'[A-Za-zÀ-ſ]', telefone):
        return None, 'O telefone não pode ter letras.'
    if email:
        if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
            return None, 'E-mail inválido.'
        clash = Usuario.objects.filter(email__iexact=email)
        if instancia:
            clash = clash.exclude(id=instancia.id)
        if clash.exists():
            return None, 'Este e-mail já está em uso.'
    return {'nome': nome, 'telefone': telefone, 'email': email}, None


def _outros_admins(escola_id, excluir_id):
    return Usuario.objects.filter(escola_id=escola_id, role='ADMIN_ESCOLA', ativo=True).exclude(id=excluir_id)


class AdministradoresView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        qs = Usuario.objects.filter(role='ADMIN_ESCOLA', escola__isnull=False).select_related('escola')
        escola_id = request.query_params.get('escola_id')
        if escola_id:
            qs = qs.filter(escola_id=escola_id)
        estado = request.query_params.get('estado')
        if estado in ('1', '0'):
            qs = qs.filter(ativo=(estado == '1'))
        q = (request.query_params.get('q') or '').strip()
        if q:
            qs = qs.filter(Q(nome__icontains=q) | Q(email__icontains=q) | Q(telefone__icontains=q)
                           | Q(codigo_acesso__icontains=q) | Q(escola__nome__icontains=q))
        qs = qs.order_by('escola__nome', 'date_joined')
        total = qs.count()
        try:
            pagina = max(1, int(request.query_params.get('pagina') or 1))
        except ValueError:
            pagina = 1
        ini = (pagina - 1) * POR_PAGINA
        return Response({'success': True, 'total': total, 'pagina': pagina, 'por_pagina': POR_PAGINA,
                         'data': [_dados(u) for u in qs[ini:ini + POR_PAGINA]]})

    @transaction.atomic
    def post(self, request):
        escola = Escola.objects.filter(id=request.data.get('escola_id')).first() if request.data.get('escola_id') else None
        if not escola:
            return Response({'success': False, 'message': 'Escolha a instituição.'}, status=status.HTTP_400_BAD_REQUEST)
        campos, erro = _validar(request)
        if erro:
            return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
        email = campos['email'] or f"adm.{uuid.uuid4().hex[:10]}@sige.edu.mz"
        u = Usuario.objects.create_user(
            email=email, nome=campos['nome'], role='ADMIN_ESCOLA', escola=escola,
            telefone=campos['telefone'], senha_redefinida=False,
        )
        from common.utils.senha_inicial import definir_senha_inicial
        definir_senha_inicial(u)
        u.save(update_fields=['password'])
        _sincronizar_nomes(escola)
        registrar_auditoria(usuario=request.user, escola=escola, entidade='ADMINISTRADOR', acao='CRIAR', objeto_id=u.id,
                            descricao=f'Administrador «{u.nome}» registado em {escola.nome}.', ip=_ip(request))
        return Response({'success': True, 'message': 'Administrador registado.', 'data': _dados(u)},
                        status=status.HTTP_201_CREATED)


class AdministradorDetalheView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def _obter(self, pk):
        return Usuario.objects.filter(id=pk, role='ADMIN_ESCOLA', escola__isnull=False).select_related('escola').first()

    @transaction.atomic
    def patch(self, request, pk):
        u = self._obter(pk)
        if not u:
            return Response({'success': False, 'message': 'Administrador não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        if set(request.data.keys()) == {'ativo'}:
            ativo = bool(request.data.get('ativo'))
            if not ativo and not _outros_admins(u.escola_id, u.id).exists():
                return Response({'success': False, 'message': 'É o único administrador activo desta instituição. Registe outro antes de o desactivar.'},
                                status=status.HTTP_400_BAD_REQUEST)
            u.ativo = ativo
            u.is_active = ativo
            u.save(update_fields=['ativo', 'is_active'])
            acao = 'ACTIVAR' if ativo else 'DESACTIVAR'
        else:
            campos, erro = _validar(request, instancia=u)
            if erro:
                return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
            u.nome, u.telefone = campos['nome'], campos['telefone']
            if campos['email']:
                u.email = campos['email']
                u.username = campos['email']
            u.save()
            acao = 'EDITAR'
        _sincronizar_nomes(u.escola)
        registrar_auditoria(usuario=request.user, escola=u.escola, entidade='ADMINISTRADOR', acao=acao, objeto_id=u.id,
                            descricao=f'Administrador «{u.nome}» ({acao.lower()}) em {u.escola.nome}.', ip=_ip(request))
        return Response({'success': True, 'message': 'Dados actualizados.', 'data': _dados(u)})

    @transaction.atomic
    def delete(self, request, pk):
        u = self._obter(pk)
        if not u:
            return Response({'success': False, 'message': 'Administrador não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        if u.id == request.user.id:
            return Response({'success': False, 'message': 'Não pode eliminar a sua própria conta.'}, status=status.HTTP_400_BAD_REQUEST)
        if not _outros_admins(u.escola_id, u.id).exists():
            return Response({'success': False, 'message': 'É o único administrador activo desta instituição. Registe outro antes de o eliminar.'},
                            status=status.HTTP_400_BAD_REQUEST)
        escola, nome, uid = u.escola, u.nome, str(u.id)
        try:
            u.delete()
        except ProtectedError:
            return Response({'success': False, 'message': 'Este administrador tem registos associados. Desactive-o em vez de o eliminar.'},
                            status=status.HTTP_409_CONFLICT)
        _sincronizar_nomes(escola)
        registrar_auditoria(usuario=request.user, escola=escola, entidade='ADMINISTRADOR', acao='ELIMINAR', objeto_id=uid,
                            descricao=f'Administrador «{nome}» eliminado de {escola.nome}.', ip=_ip(request))
        return Response({'success': True, 'message': 'Administrador eliminado.'})
