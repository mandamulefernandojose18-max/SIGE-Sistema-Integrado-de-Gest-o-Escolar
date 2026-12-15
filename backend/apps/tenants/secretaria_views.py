"""Funcionários da Secretaria: cadastro e funções, exclusivo da Direcção da Escola.

A secretaria pode ter um ou mais funcionários. O «Chefe da Secretaria» entra com o perfil CHEFE_SECRETARIA;
todos os outros (Administrativo, Escriturário, Arquivista, ...) entram com o perfil SECRETARIA.
O código de acesso (SECR-...) é gerado pelo sistema; a senha inicial é o próprio código.
"""
import re
import uuid

from django.db import transaction
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Usuario
from common.utils.ficha_pessoal import CAMPOS, OBRIGATORIOS, ler_ficha
from common.utils.tenant import get_tenant_escola

_DATAS = ('data_nascimento', 'documento_validade', 'data_admissao')
PERFIS_SECRETARIA = ('CHEFE_SECRETARIA', 'SECRETARIA')
FUNCAO_CHEFE = 'Chefe da Secretaria'
FUNCOES_SUGERIDAS = [
    FUNCAO_CHEFE, 'Chefe Adjunto da Secretaria', 'Administrativo', 'Escriturário', 'Arquivista',
    'Atendimento ao Público', 'Auxiliar Administrativo',
]
DIRECCAO_ESCOLA = ('DIRECTOR_ESCOLA', 'DAP', 'ADMIN_ESCOLA')


class SoDireccaoDaEscola(BasePermission):
    """Director da Escola e Director Pedagógico (e o Gabinete do Director): ninguém mais, nem para consultar."""
    message = 'Este painel é exclusivo da Direcção da Escola.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, 'role', '') in DIRECCAO_ESCOLA)


def _dados(u):
    return {
        'id': str(u.id), 'nome': u.nome, 'funcao': u.funcao or ('Chefe da Secretaria' if u.role == 'CHEFE_SECRETARIA' else ''),
        'role': u.role, 'codigo_acesso': u.codigo_acesso, 'email': u.email, 'telefone': u.telefone or '',
        **{k: (getattr(u, k).isoformat() if getattr(u, k) else '') if k in _DATAS else getattr(u, k) for k in CAMPOS + ('categoria',)},
        'tem_foto': bool(u.foto_base64),
        'ativo': u.ativo, 'senha_redefinida': u.senha_redefinida,
        'ultimo_acesso': u.last_login.isoformat() if u.last_login else None,
    }

def _sincronizar_chefe(escola):
    """O nome do Chefe da Secretaria nos documentos oficiais acompanha o funcionário activo com essa função."""
    chefe = Usuario.objects.filter(escola=escola, role='CHEFE_SECRETARIA', ativo=True).order_by('date_joined').first()
    if chefe and escola.chefe_secretaria_nome != chefe.nome:
        escola.chefe_secretaria_nome = chefe.nome
        escola.save(update_fields=['chefe_secretaria_nome'])


def _validar(request, escola, instancia=None):
    """Devolve (campos, erro)."""
    d = request.data
    nome = re.sub(r'\s+', ' ', str(d.get('nome') or '')).strip()
    funcao = re.sub(r'\s+', ' ', str(d.get('funcao') or '')).strip()
    telefone = str(d.get('telefone') or '').strip()
    email = str(d.get('email') or '').strip().lower()
    if len(nome) < 3:
        return None, 'Indique o nome completo do funcionário.'
    if not funcao:
        return None, 'Indique a função do funcionário na Secretaria.'
    if len(funcao) > 80:
        return None, 'A função pode ter no máximo 80 caracteres.'
    if telefone and re.search(r'[A-Za-zÀ-ſ]', telefone):
        return None, 'O telefone não pode ter letras.'
    ficha, erro = ler_ficha({k: d.get(k) for k in CAMPOS + ('categoria', 'foto_base64') if k in d}, escola=escola, publico='SECRETARIA')
    if erro:
        return None, erro
    for k, r in OBRIGATORIOS.items():
        if not ficha.get(k):
            return None, f'Indique {r}.'
    ficha.setdefault('deficiencia', '')
    role = 'CHEFE_SECRETARIA' if funcao.casefold() == FUNCAO_CHEFE.casefold() else 'SECRETARIA'
    if role == 'CHEFE_SECRETARIA':
        outros = Usuario.objects.filter(escola=escola, role='CHEFE_SECRETARIA', ativo=True)
        if instancia:
            outros = outros.exclude(id=instancia.id)
        if outros.exists():
            return None, 'Já existe um Chefe da Secretaria activo. Mude primeiro a função ou desactive o actual.'
    if email:
        clash = Usuario.objects.filter(email__iexact=email)
        if instancia:
            clash = clash.exclude(id=instancia.id)
        if clash.exists():
            return None, 'Este e-mail já está em uso.'
    return {'nome': nome, 'funcao': funcao, 'telefone': telefone, 'email': email, 'role': role, **ficha}, None


_CAMPOS_FICHA = CAMPOS + ('categoria',)


def _aplicar_ficha(u, campos):
    for k in _CAMPOS_FICHA:
        if k in campos:
            setattr(u, k, campos[k])
    # A fotografia é opcional: só muda quando o pedido a traz (vazio = remover)
    if 'foto_base64' in campos:
        u.foto_base64 = campos['foto_base64']


class FuncionariosSecretariaView(APIView):
    permission_classes = [IsAuthenticated, SoDireccaoDaEscola]

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': True, 'data': [], 'funcoes': FUNCOES_SUGERIDAS})
        qs = Usuario.objects.filter(escola=escola, role__in=PERFIS_SECRETARIA).order_by('-ativo', 'role', 'nome')
        return Response({'success': True, 'data': [_dados(u) for u in qs], 'funcoes': FUNCOES_SUGERIDAS})

    @transaction.atomic
    def post(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        campos, erro = _validar(request, escola)
        if erro:
            return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
        email = campos['email'] or f"secr.{uuid.uuid4().hex[:10]}@sige.edu.mz"
        u = Usuario.objects.create_user(
            email=email, nome=campos['nome'], role=campos['role'], escola=escola,
            telefone=campos['telefone'], funcao=campos['funcao'], senha_redefinida=False,
            **{k: campos[k] for k in _CAMPOS_FICHA + ('foto_base64',) if k in campos},
        )
        # A senha inicial é o telefone do funcionário (ou, sem telefone, o código de acesso gerado no registo).
        from common.utils.senha_inicial import definir_senha_inicial
        definir_senha_inicial(u)
        u.save(update_fields=['password'])
        _sincronizar_chefe(escola)
        return Response({'success': True, 'data': _dados(u), 'message': 'Funcionário registado.'}, status=status.HTTP_201_CREATED)


class FuncionariosSecretariaExportarView(APIView):
    """Lista de funcionários em PDF ou Excel (só a Direcção). Aceita os mesmos filtros do ecrã: funcao, estado (1/0), q."""
    permission_classes = [IsAuthenticated, SoDireccaoDaEscola]

    def get(self, request):
        from django.http import HttpResponse
        from apps.documentos.services import funcionarios_docs as docs
        from apps.documentos.services.pdf_service import DocumentoSemLogoError

        formato = str(request.query_params.get('formato') or 'pdf').lower()
        if formato not in ('pdf', 'xlsx'):
            return Response({'success': False, 'message': 'Formato inválido: use pdf ou xlsx.'}, status=status.HTTP_400_BAD_REQUEST)
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        qs = Usuario.objects.filter(escola=escola, role__in=PERFIS_SECRETARIA).order_by('-ativo', 'role', 'nome')
        funcao = str(request.query_params.get('funcao') or '').strip()
        estado = str(request.query_params.get('estado') or '').strip()
        q = str(request.query_params.get('q') or '').strip()
        partes = []
        if funcao:
            qs = qs.filter(funcao=funcao)
            partes.append(f'função {funcao}')
        if estado in ('0', '1'):
            qs = qs.filter(ativo=estado == '1')
            partes.append('activos' if estado == '1' else 'inactivos')
        if q:
            qs = qs.filter(nome__icontains=q)
            partes.append(f'nome «{q}»')
        lista = [_dados(u) for u in qs]
        try:
            if formato == 'pdf':
                conteudo = docs.gerar_funcionarios_pdf(escola, lista, ', '.join(partes))
                tipo = 'application/pdf'
            else:
                conteudo = docs.gerar_funcionarios_xlsx(escola, lista, ', '.join(partes))
                tipo = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        except DocumentoSemLogoError as e:
            return Response({'success': False, 'detail': str(e), 'message': str(e)}, status=status.HTTP_409_CONFLICT)
        resp = HttpResponse(conteudo, content_type=tipo)
        resp['Content-Disposition'] = f'attachment; filename="Funcionarios_da_Secretaria.{formato}"'
        return resp


class FuncionarioSecretariaDetalheView(APIView):
    permission_classes = [IsAuthenticated, SoDireccaoDaEscola]

    def _obter(self, request, pk):
        escola = get_tenant_escola(request)
        if not escola:
            return None, None
        return escola, Usuario.objects.filter(id=pk, escola=escola, role__in=PERFIS_SECRETARIA).first()

    def get(self, request, pk):
        """Ficha completa, com a fotografia (a lista só indica se existe)."""
        _, u = self._obter(request, pk)
        if not u:
            return Response({'success': False, 'message': 'Funcionário não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'data': {**_dados(u), 'foto_base64': u.foto_base64}})

    @transaction.atomic
    def patch(self, request, pk):
        escola, u = self._obter(request, pk)
        if not u:
            return Response({'success': False, 'message': 'Funcionário não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        if 'ativo' in request.data and len(request.data) == 1:
            ativo = bool(request.data.get('ativo'))
            if ativo and u.role == 'CHEFE_SECRETARIA' and Usuario.objects.filter(
                    escola=escola, role='CHEFE_SECRETARIA', ativo=True).exclude(id=u.id).exists():
                return Response({'success': False, 'message': 'Já existe um Chefe da Secretaria activo.'}, status=status.HTTP_400_BAD_REQUEST)
            u.ativo = ativo
            u.save(update_fields=['ativo'])
        else:
            campos, erro = _validar(request, escola, instancia=u)
            if erro:
                return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
            u.nome, u.funcao, u.telefone, u.role = campos['nome'], campos['funcao'], campos['telefone'], campos['role']
            _aplicar_ficha(u, campos)
            if campos['email']:
                u.email = campos['email']
                u.username = campos['email']
            u.save()
        _sincronizar_chefe(escola)
        return Response({'success': True, 'data': _dados(u)})
