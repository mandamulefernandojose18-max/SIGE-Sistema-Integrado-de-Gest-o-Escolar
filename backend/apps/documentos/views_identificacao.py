"""Documentos de identificação e fotografia (meio corpo) de alunos, professores e funcionários.

Quem pode: a Secretaria e a Direcção vêem, carregam e exportam os de toda a escola; cada professor e funcionário
carrega e consulta os seus (titular «eu»). Nenhum ficheiro tem endereço público.
"""
import io
import uuid
import zipfile

from django.core.files.base import ContentFile
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.professores.models import Professor
from common.permissions.perfis import DIRECCAO, SECRETARIA
from common.utils.ficha_pessoal import ler_ficha
from common.utils.tenant import get_tenant_escola
from common.utils.uploads import (
    FicheiroInvalido, extensao_de, nome_seguro, resposta_ficheiro_segura, tipo_seguro_por_conteudo,
)

from .models import DocumentoIdentificacao

GESTORES = DIRECCAO | SECRETARIA
SEM_DOCUMENTOS_PROPRIOS = ('ALUNO', 'ENCARREGADO')
PESSOAL = GESTORES | {'DAP', 'PROFESSOR', 'FINANCEIRO'}
EXTENSOES = ('pdf', 'jpg', 'jpeg', 'png')
TAMANHO_MAXIMO = 5 * 1024 * 1024
MAXIMO_POR_PESSOA = 10
TIPOS = ['Bilhete de Identidade', 'Passaporte', 'DIRE', 'Cédula Pessoal', 'Certidão de Nascimento',
         'Cartão de Eleitor', 'Carta de Condução', 'NUIT', 'Outro']


def _erro(mensagem, codigo=status.HTTP_400_BAD_REQUEST):
    return Response({'success': False, 'message': mensagem}, status=codigo)


def _nome_de(obj):
    return ' '.join(p for p in (obj.nome, getattr(obj, 'apelido', '')) if p).strip()


def _uuid(valor):
    try:
        return uuid.UUID(str(valor))
    except ValueError:
        return None


def resolver_titular(request, escola, titular, ident):
    """Devolve ({campo: objecto}, objecto) do titular se o utilizador lhe puder aceder; senão (None, None)."""
    u = request.user
    papel = getattr(u, 'role', '')
    if papel in SEM_DOCUMENTOS_PROPRIOS or not escola:
        return None, None
    if titular == 'eu':
        if papel == 'PROFESSOR':
            p = Professor.objects.filter(id=u.professor_id, escola=escola).first() if u.professor_id else None
            return ({'professor': p}, p) if p else (None, None)
        return ({'usuario': u}, u) if u.escola_id == escola.id else (None, None)
    modelo = {'aluno': Aluno, 'professor': Professor, 'funcionario': Usuario}.get(titular)
    if modelo is None or _uuid(ident) is None:
        return None, None
    obj = modelo.objects.filter(id=_uuid(ident), escola=escola).first()
    if not obj:
        return None, None
    if titular == 'funcionario':
        if obj.role in SEM_DOCUMENTOS_PROPRIOS:
            return None, None
        proprio = obj.id == u.id
    else:
        proprio = titular == 'professor' and str(u.professor_id or '') == str(obj.id)
    if not (proprio or papel in GESTORES):
        return None, None
    if titular == 'funcionario' and obj.role == 'PROFESSOR' and obj.professor_id:
        p = Professor.objects.filter(id=obj.professor_id, escola=escola).first()
        if p:
            return {'professor': p}, p
    campo = 'usuario' if titular == 'funcionario' else titular
    return {campo: obj}, obj


def pode_aceder(user, doc):
    papel = getattr(user, 'role', '')
    if papel in SEM_DOCUMENTOS_PROPRIOS:
        return False
    if papel in GESTORES:
        return True
    return doc.usuario_id == user.id or bool(doc.professor_id and doc.professor_id == user.professor_id)


def _dados(d):
    return {'id': str(d.id), 'tipo': d.tipo, 'nome': d.nome_original, 'tamanho': d.tamanho,
            'data': d.created_at.date().isoformat()}


class DocumentosIdentificacaoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        filtro, obj = resolver_titular(request, get_tenant_escola(request),
                                       request.query_params.get('titular'), request.query_params.get('id'))
        if not obj:
            return _erro('Sem acesso aos documentos desta pessoa.', status.HTTP_403_FORBIDDEN)
        qs = DocumentoIdentificacao.objects.filter(escola=obj.escola_id, **filtro)
        return Response({'success': True, 'data': [_dados(d) for d in qs], 'tipos': TIPOS})

    def post(self, request):
        escola = get_tenant_escola(request)
        filtro, obj = resolver_titular(request, escola, request.data.get('titular'), request.data.get('id'))
        if not obj:
            return _erro('Sem acesso aos documentos desta pessoa.', status.HTTP_403_FORBIDDEN)
        ficheiro = request.FILES.get('ficheiro')
        if not ficheiro:
            return _erro('Escolha o ficheiro do documento.')
        if ficheiro.size > TAMANHO_MAXIMO:
            return _erro('O ficheiro não pode ter mais de 5 MB.')
        ext = extensao_de(ficheiro.name)
        dados = ficheiro.read()
        try:
            if ext not in EXTENSOES:
                raise FicheiroInvalido('Formato não permitido.')
            tipo_seguro_por_conteudo(dados, ext)
        except FicheiroInvalido:
            return _erro('Carregue o documento em PDF, JPG ou PNG.')
        if DocumentoIdentificacao.objects.filter(escola=escola, **filtro).count() >= MAXIMO_POR_PESSOA:
            return _erro(f'Cada pessoa pode ter até {MAXIMO_POR_PESSOA} documentos. Apague um antes de carregar outro.')
        tipo = str(request.data.get('tipo') or '').strip()
        doc = DocumentoIdentificacao(
            escola=escola, tipo=tipo if tipo in TIPOS else 'Outro', tamanho=len(dados),
            nome_original=nome_seguro(ficheiro.name.rsplit('.', 1)[0], 'documento') + '.' + ext,
            carregado_por=request.user, **filtro)
        doc.ficheiro.save('documento.' + ext, ContentFile(dados), save=False)
        doc.save()
        return Response({'success': True, 'data': _dados(doc)}, status=status.HTTP_201_CREATED)


class DocumentoIdentificacaoView(APIView):
    permission_classes = [IsAuthenticated]

    def _obter(self, request, pk):
        escola = get_tenant_escola(request)
        doc = DocumentoIdentificacao.objects.filter(id=pk, escola=escola).first() if escola else None
        return doc if doc and pode_aceder(request.user, doc) else None

    def get(self, request, pk):
        doc = self._obter(request, pk)
        if not doc:
            return _erro('Documento não encontrado.', status.HTTP_404_NOT_FOUND)
        try:
            with doc.ficheiro.open('rb') as f:
                dados = f.read()
        except OSError:
            return _erro('O ficheiro já não existe no servidor.', status.HTTP_404_NOT_FOUND)
        return resposta_ficheiro_segura(dados, doc.nome_original)

    def delete(self, request, pk):
        doc = self._obter(request, pk)
        if not doc:
            return _erro('Documento não encontrado.', status.HTTP_404_NOT_FOUND)
        doc.ficheiro.delete(save=False)
        doc.delete()
        return Response({'success': True, 'message': 'Documento apagado.'})


class ExportarIdentificacaoView(APIView):
    """ZIP com os documentos: de uma pessoa (titular + id) ou de todo o pessoal (titular=pessoal, só gestores)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        escola = get_tenant_escola(request)
        titular = request.query_params.get('titular')
        if titular == 'pessoal':
            if getattr(request.user, 'role', '') not in GESTORES or not escola:
                return _erro('Só a Secretaria e a Direcção exportam os documentos do pessoal.', status.HTTP_403_FORBIDDEN)
            qs = DocumentoIdentificacao.objects.filter(escola=escola, aluno__isnull=True)
            rotulo = 'Pessoal'
        else:
            filtro, obj = resolver_titular(request, escola, titular, request.query_params.get('id'))
            if not obj:
                return _erro('Sem acesso aos documentos desta pessoa.', status.HTTP_403_FORBIDDEN)
            qs = DocumentoIdentificacao.objects.filter(escola=escola, **filtro)
            rotulo = nome_seguro(_nome_de(obj), 'pessoa')
        saida = io.BytesIO()
        total = 0
        with zipfile.ZipFile(saida, 'w', zipfile.ZIP_DEFLATED) as z:
            for d in qs.select_related('aluno', 'professor', 'usuario'):
                dono = d.aluno or d.professor or d.usuario
                try:
                    with d.ficheiro.open('rb') as f:
                        conteudo = f.read()
                except OSError:
                    continue
                total += 1
                pasta = f'{nome_seguro(_nome_de(dono), "pessoa")} {str(dono.id)[:4]}'
                z.writestr(f'{pasta}/{total:02d} {nome_seguro(d.tipo, "documento")}.{extensao_de(d.nome_original)}', conteudo)
        if not total:
            return _erro('Não há documentos carregados para exportar.', status.HTTP_404_NOT_FOUND)
        resp = HttpResponse(saida.getvalue(), content_type='application/zip')
        resp['Content-Disposition'] = f'attachment; filename="Identificacao_{rotulo.replace(" ", "_")}.zip"'
        resp['Cache-Control'] = 'private, no-store'
        return resp


class ValidarFotoView(APIView):
    """Verifica a fotografia mal é escolhida (nada é gravado)."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _, erro = ler_ficha({'foto_base64': request.data.get('foto_base64')})
        return _erro(erro) if erro else Response({'success': True})


class MinhaFotoView(APIView):
    """Fotografia do próprio professor ou funcionário."""
    permission_classes = [IsAuthenticated]

    def _dono(self, request):
        _, obj = resolver_titular(request, get_tenant_escola(request), 'eu', None)
        return obj

    def get(self, request):
        obj = self._dono(request)
        return Response({'success': True, 'data': {'foto_base64': obj.foto_base64 if obj else ''}, 'disponivel': bool(obj)})

    def put(self, request):
        obj = self._dono(request)
        if not obj:
            return _erro('A sua conta não tem ficha nesta escola.', status.HTTP_403_FORBIDDEN)
        campos, erro = ler_ficha({'foto_base64': request.data.get('foto_base64')})
        if erro:
            return _erro(erro)
        type(obj).objects.filter(pk=obj.pk).update(foto_base64=campos['foto_base64'])
        return Response({'success': True, 'message': 'Fotografia guardada.' if campos['foto_base64'] else 'Fotografia removida.'})
