"""Direcção da Escola: ver, editar e adicionar membros (Director, Director Adjunto, Pedagógico, Chefe da Secretaria).

Exclusivo da Direcção. O titular (conta criada com a escola) pode ser editado mas não desactivado; os restantes
membros podem ser editados, desactivados e reactivados. Os nomes oficiais dos documentos (director_nome, dap_nome,
chefe_secretaria_nome) acompanham sempre o titular de cada cargo.
"""
import re
import uuid

from django.db import transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Usuario
from common.utils.tenant import get_tenant_escola

from .secretaria_views import SoDireccaoDaEscola as _SoDireccao


class SoDireccaoOuSuperAdmin(_SoDireccao):
    """A Direcção da escola e o Super Admin (este indica a escola com X-Tenant-ID ou escola_id)."""
    message = 'Este painel é exclusivo da Direcção da Escola e do Super Administrador.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, 'role', '') == 'SUPERADMIN') or super().has_permission(request, view)


class ConsultaDireccaoEscritaDirector(SoDireccaoOuSuperAdmin):
    """Consulta: Direcção e Super Admin. Cadastro e alterações: só o Director da Escola (e o Super Admin)."""
    message = 'Só o Director da Escola cadastra o Director Pedagógico e a Chefe da Secretaria.'

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return True
        return getattr(request.user, 'role', '') in ('SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA')


SoDireccaoDaEscola = ConsultaDireccaoEscritaDirector
# Cargos que o Director cadastra de novo (os restantes só se editam, se já existirem)
CARGOS_CADASTRAVEIS = ('PEDAGOGICO', 'CHEFE_SECRETARIA')

# cargo -> (perfil, descrição)
CARGOS = {
    'DIRECTOR': ('DIRECTOR_ESCOLA', 'Director da Escola'),
    'DIRECTOR_ADJUNTO': ('DIRECTOR_ESCOLA', 'Director Adjunto'),
    'PEDAGOGICO': ('DAP', 'Director Pedagógico'),
    'CHEFE_SECRETARIA': ('CHEFE_SECRETARIA', 'Chefe da Secretaria'),
}
PERFIS_DIRECCAO = ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA')


def _cargo_de(u):
    if u.role == 'ADMIN_ESCOLA':
        return 'DIRECTOR'
    if u.role == 'DAP':
        return 'PEDAGOGICO'
    if u.role == 'CHEFE_SECRETARIA':
        return 'CHEFE_SECRETARIA'
    return 'DIRECTOR_ADJUNTO' if (u.funcao or '').casefold().startswith('director adjunto') else 'DIRECTOR'


def _titulares(escola):
    """Id do titular de cada perfil (a conta activa mais antiga)."""
    res = {}
    for u in Usuario.objects.filter(escola=escola, role__in=PERFIS_DIRECCAO, ativo=True).order_by('date_joined'):
        chave = 'DIRECTOR' if u.role in ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA') and _cargo_de(u) == 'DIRECTOR' else u.role
        res.setdefault(chave, u.id)
    # O administrador criado com a escola é sempre o titular do cargo de Director
    adm = Usuario.objects.filter(escola=escola, role='ADMIN_ESCOLA', ativo=True).order_by('date_joined').first()
    if adm:
        res['DIRECTOR'] = adm.id
    return res


def _dados(u, titulares):
    cargo = _cargo_de(u)
    chave = 'DIRECTOR' if cargo == 'DIRECTOR' else u.role
    return {
        'id': str(u.id), 'nome': u.nome, 'cargo': cargo, 'cargo_nome': CARGOS[cargo][1],
        'funcao': u.funcao or '', 'categoria': u.categoria or '', 'role': u.role, 'email': u.email, 'telefone': u.telefone or '',
        'codigo_acesso': u.codigo_acesso, 'ativo': u.ativo, 'tem_foto': bool(u.foto_base64),
        'titular': titulares.get(chave) == u.id and cargo != 'DIRECTOR_ADJUNTO',
        'ultimo_acesso': u.last_login.isoformat() if u.last_login else None,
    }


def _sincronizar_nomes(escola):
    t = _titulares(escola)
    campos = []
    for chave, attr in (('DIRECTOR', 'director_nome'), ('DAP', 'dap_nome'), ('CHEFE_SECRETARIA', 'chefe_secretaria_nome')):
        uid = t.get(chave)
        if not uid:
            continue
        nome = Usuario.objects.filter(id=uid).values_list('nome', flat=True).first()
        if nome and getattr(escola, attr) != nome:
            setattr(escola, attr, nome)
            campos.append(attr)
    # Directores Pedagógicos configurados pelo Super Admin: mantém o nome na configuração
    daps = [dict(d) for d in (escola.directores_pedagogicos or []) if isinstance(d, dict)]
    mudou = False
    for d in daps:
        nome = Usuario.objects.filter(id=d.get('usuario_id'), escola=escola).values_list('nome', flat=True).first() \
            if d.get('usuario_id') else None
        if nome and d.get('nome') != nome:
            d['nome'] = nome
            mudou = True
    if mudou:
        escola.directores_pedagogicos = daps
        campos.append('directores_pedagogicos')
    if campos:
        escola.save(update_fields=campos + ['updated_at'])


def _validar(request, escola, instancia=None):
    d = request.data
    nome = re.sub(r'\s+', ' ', str(d.get('nome') or '')).strip()
    telefone = str(d.get('telefone') or '').strip()
    email = str(d.get('email') or '').strip().lower()
    cargo = str(d.get('cargo') or (_cargo_de(instancia) if instancia else '')).strip().upper()
    if len(nome) < 3:
        return None, 'Indique o nome completo.'
    if cargo not in CARGOS:
        return None, 'Escolha o cargo.'
    if telefone and re.search(r'[A-Za-zÀ-ſ]', telefone):
        return None, 'O telefone não pode ter letras.'
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return None, 'E-mail inválido.'
    if email:
        clash = Usuario.objects.filter(email__iexact=email)
        if instancia:
            clash = clash.exclude(id=instancia.id)
        if clash.exists():
            return None, 'Este e-mail já está em uso.'
    role = CARGOS[cargo][0]
    if instancia and instancia.role == 'ADMIN_ESCOLA':
        role = 'ADMIN_ESCOLA'  # o titular mantém o perfil de administração
        cargo = 'DIRECTOR'
    elif cargo == 'DIRECTOR' and not instancia:
        return None, 'O Director da Escola já existe.'
    elif not instancia and cargo not in CARGOS_CADASTRAVEIS:
        return None, 'O Director da Escola só cadastra o Director Pedagógico e a Chefe da Secretaria.'
    if role == 'CHEFE_SECRETARIA':
        outros = Usuario.objects.filter(escola=escola, role='CHEFE_SECRETARIA', ativo=True)
        if instancia:
            outros = outros.exclude(id=instancia.id)
        if outros.exists():
            return None, 'Já existe um Chefe da Secretaria activo. Desactive o actual primeiro.'
    funcao = {'DIRECTOR_ADJUNTO': 'Director Adjunto', 'PEDAGOGICO': 'Director Pedagógico',
              'CHEFE_SECRETARIA': 'Chefe da Secretaria', 'DIRECTOR': ''}[cargo]
    campos = {'nome': nome, 'telefone': telefone, 'email': email, 'role': role, 'funcao': funcao}
    # Categoria profissional (ex.: Técnico): sai por baixo do nome nas Guias de Marcha. Só muda quando é enviada.
    if 'categoria' in d:
        campos['categoria'] = re.sub(r'\s+', ' ', str(d.get('categoria') or '')).strip()[:100]
    # Fotografia meio corpo (opcional): mesma verificação das outras fichas; só muda quando é enviada
    if 'foto_base64' in d:
        from common.utils.ficha_pessoal import ler_ficha
        ficha, erro = ler_ficha({'foto_base64': d.get('foto_base64')})
        if erro:
            return None, erro
        campos['foto_base64'] = ficha['foto_base64']
    return campos, None


class DireccaoEscolaView(APIView):
    permission_classes = [IsAuthenticated, SoDireccaoDaEscola]

    def get(self, request):
        escola = get_tenant_escola(request)
        cargos = [{'id': k, 'nome': v[1]} for k, v in CARGOS.items() if k in CARGOS_CADASTRAVEIS]
        if not escola:
            return Response({'success': True, 'data': [], 'cargos': cargos})
        t = _titulares(escola)
        qs = Usuario.objects.filter(escola=escola, role__in=PERFIS_DIRECCAO).order_by('-ativo', 'date_joined')
        return Response({'success': True, 'data': [_dados(u, t) for u in qs], 'cargos': cargos})

    @transaction.atomic
    def post(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escola não identificada.'}, status=status.HTTP_400_BAD_REQUEST)
        campos, erro = _validar(request, escola)
        if erro:
            return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
        email = campos['email'] or f"dir.{uuid.uuid4().hex[:10]}@sige.edu.mz"
        u = Usuario.objects.create_user(
            email=email, nome=campos['nome'], role=campos['role'], escola=escola,
            telefone=campos['telefone'], funcao=campos['funcao'], senha_redefinida=False,
            categoria=campos.get('categoria', ''), foto_base64=campos.get('foto_base64', ''),
        )
        from common.utils.senha_inicial import definir_senha_inicial
        definir_senha_inicial(u)
        u.save(update_fields=['password'])
        _sincronizar_nomes(escola)
        return Response({'success': True, 'message': 'Membro da Direcção registado.',
                         'data': _dados(u, _titulares(escola))}, status=status.HTTP_201_CREATED)


class DireccaoEscolaDetalheView(APIView):
    permission_classes = [IsAuthenticated, SoDireccaoDaEscola]

    def _obter(self, request, pk):
        escola = get_tenant_escola(request)
        if not escola:
            return None, None
        return escola, Usuario.objects.filter(id=pk, escola=escola, role__in=PERFIS_DIRECCAO).first()

    def get(self, request, pk):
        escola, u = self._obter(request, pk)
        if not u:
            return Response({'success': False, 'message': 'Membro não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'data': {**_dados(u, _titulares(escola)), 'foto_base64': u.foto_base64}})

    @transaction.atomic
    def patch(self, request, pk):
        escola, u = self._obter(request, pk)
        if not u:
            return Response({'success': False, 'message': 'Membro não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        if set(request.data.keys()) == {'ativo'}:
            ativo = bool(request.data.get('ativo'))
            if not ativo:
                if u.id == request.user.id:
                    return Response({'success': False, 'message': 'Não pode desactivar a sua própria conta.'},
                                    status=status.HTTP_400_BAD_REQUEST)
                if u.role == 'ADMIN_ESCOLA' and not Usuario.objects.filter(
                        escola=escola, role='ADMIN_ESCOLA', ativo=True).exclude(id=u.id).exists():
                    return Response({'success': False, 'message': 'O Director titular não pode ser desactivado.'},
                                    status=status.HTTP_400_BAD_REQUEST)
            elif u.role == 'CHEFE_SECRETARIA' and Usuario.objects.filter(
                    escola=escola, role='CHEFE_SECRETARIA', ativo=True).exclude(id=u.id).exists():
                return Response({'success': False, 'message': 'Já existe um Chefe da Secretaria activo.'},
                                status=status.HTTP_400_BAD_REQUEST)
            u.ativo = ativo
            u.is_active = ativo
            u.save(update_fields=['ativo', 'is_active'])
        else:
            campos, erro = _validar(request, escola, instancia=u)
            if erro:
                return Response({'success': False, 'message': erro}, status=status.HTTP_400_BAD_REQUEST)
            if campos['role'] != u.role and u.id == request.user.id:
                return Response({'success': False, 'message': 'Não pode alterar o cargo da sua própria conta.'},
                                status=status.HTTP_400_BAD_REQUEST)
            u.nome, u.telefone, u.funcao, u.role = campos['nome'], campos['telefone'], campos['funcao'], campos['role']
            u.categoria = campos.get('categoria', u.categoria)
            u.foto_base64 = campos.get('foto_base64', u.foto_base64)
            if campos['email']:
                u.email = campos['email']
                u.username = campos['email']
            u.save()
        _sincronizar_nomes(escola)
        return Response({'success': True, 'message': 'Dados actualizados.', 'data': _dados(u, _titulares(escola))})
