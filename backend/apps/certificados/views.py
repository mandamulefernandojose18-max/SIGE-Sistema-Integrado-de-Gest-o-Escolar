from apps.lixeira.services import LixeiraDestroyMixin
import base64
import io
import os
import uuid
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from rest_framework import serializers as drf_serializers, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from common.permissions.rbac import IsDirectorEscola
from common.permissions.perfis import PEDAGOGICA, SECRETARIA, PorPerfil
from .models import Certificado, DocumentoCarimbado
from .serializers import CertificadoSerializer
from .carimbo import NIVEIS, gerar_previa_base64, nome_abreviado, verificar_assinatura

class CertificadoViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    serializer_class = CertificadoSerializer
    permission_classes = [IsAuthenticated, PorPerfil]
    perfis_escrita = SECRETARIA
    perfis_leitura = SECRETARIA | PEDAGOGICA

    def get_queryset(self):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(self.request)
        if escola:
            qs = Certificado.objects.filter(escola=escola)
        else:
            qs = Certificado.objects.none()
        return qs.select_related('aluno', 'escola').order_by('-emitido_em')

    def create(self, request, *args, **kwargs):
        from apps.documentos.views import preparar_certificado
        from common.utils.tenant import get_tenant_escola
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        aluno = serializer.validated_data.get('aluno')
        if not aluno:
            raise drf_serializers.ValidationError({'aluno': 'Indique o aluno.'})
        escola = get_tenant_escola(request) or aluno.escola
        if aluno.escola_id != escola.id:
            raise drf_serializers.ValidationError({'aluno': 'O aluno selecionado pertence a uma escola diferente da ativa.'})
        try:
            cert = preparar_certificado(request, aluno, escola)['certificado']
        except (PermissionDenied, DjangoPermissionDenied) as e:
            raise drf_serializers.ValidationError({'aluno': str(getattr(e, 'detail', e))})
        return Response({'success': True, 'data': self.get_serializer(cert).data}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def anular(self, request, pk=None):
        from . import emissao
        cert = self.get_object()
        motivo = str(request.data.get('motivo') or '').strip()
        if len(motivo) < 5:
            raise drf_serializers.ValidationError({'motivo': 'Indique o motivo da anulação.'})
        if cert.anulado:
            raise drf_serializers.ValidationError({'motivo': 'Este certificado já está anulado.'})
        emissao.anular(cert, request.user, motivo)
        return Response({'success': True, 'data': self.get_serializer(cert).data})

    @action(detail=False, methods=['get'], url_path=r'aptidao/(?P<aluno_id>[0-9a-f-]{36})',
            permission_classes=[IsAuthenticated])
    def aptidao(self, request, aluno_id=None):
        """Disponível ou Bloqueado, com a lista do que falta. Calculado no momento do pedido."""
        from apps.documentos.views import classe_permite_certificado, _obter_aluno_e_escola
        from apps.percurso import aptidao
        from . import emissao
        aluno, escola = _obter_aluno_e_escola(request, aluno_id)
        if getattr(request.user, 'role', '') in ('ALUNO', 'ENCARREGADO'):
            from apps.alunos.educando import educandos_ids
            if aluno.id not in set(educandos_ids(request.user)):
                raise PermissionDenied('Só pode consultar o seu educando.')
        from apps.documentos.services.ano_documento import colocar_na_classe_do_certificado
        colocar_na_classe_do_certificado(request, aluno, escola)
        dados = aptidao.avaliar(aluno, escola)
        cert = emissao.emitido_vigente(escola, aluno)
        dados['classe_emite'] = classe_permite_certificado(escola, dados['classe'])
        dados['pode_emitir'] = emissao.pode_emitir(request.user)
        dados['emitido'] = None if not cert else {
            'id': str(cert.id), 'numero': cert.numero, 'ano_emissao': cert.ano_emissao, 'ciclo': cert.ciclo,
            'ano_conclusao': cert.ano_conclusao, 'emitido_por': cert.emitido_por,
            'codigo': cert.codigo_autenticidade}
        return Response({'success': True, 'data': dados})
    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        return Response({'success': True, 'data': CertificadoSerializer(qs, many=True).data})




_nome_abreviado = nome_abreviado  # primeiro nome por extenso e iniciais dos restantes


def _matricula_mascarada(matricula):
    m = (matricula or '').strip()
    return ('••••' + m[-3:]) if len(m) > 3 else '••••'


class VerificarCertificadoView(APIView):
    """Verificação pública (QR do certificado).

    Só aceita um código EXISTENTE em `Certificado` (correspondência exacta) e devolve dados mínimos:
    escola, tipo, data, nome abreviado e matrícula mascarada. Nunca devolve BI/documento nem notas,
    nunca "adivinha" o aluno a partir do código e nunca inventa valores em falta.
    """
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'verificacao'

    @staticmethod
    def _responder_selo(selo):
        """Documento emitido com carimbo de nível B/C: só dados mínimos, nunca notas nem identificação completa."""
        escola = selo.escola
        valida = verificar_assinatura(selo)
        payload = {
            'autentico': valida is not False,
            'selo': True,
            'codigo': selo.codigo,
            'tipo': selo.tipo,
            'descricao': selo.descricao,
            'nivel': selo.nivel,
            'emitido_em': selo.emitido_em,
            'emitido_por': selo.emitido_por,
            'assinatura_digital': {
                'presente': valida is not None,
                'valida': valida,
                'impressao_digital_chave': (selo.impressao_digital_chave or '')[:16].upper(),
            },
            'escola': {
                'nome': escola.nome,
                'nif_cnpj': escola.nif_cnpj or '',
                'provincia': escola.provincia or '',
                'distrito': escola.distrito or '',
            },
        }
        if valida is False:
            return Response({'success': False, 'autentico': False, 'data': {
                **payload, 'mensagem': 'A assinatura digital deste documento não confere com o registo.'},
                'message': 'Assinatura digital inválida.'}, status=status.HTTP_409_CONFLICT)
        return Response({'success': True, 'autentico': True, 'data': {**payload, 'certificado': payload}})

    def get(self, request, codigo):
        codigo_limpo = (codigo or '').strip()
        cert = None
        if codigo_limpo:
            cert = (Certificado.objects.filter(codigo_autenticidade__iexact=codigo_limpo)
                    .select_related('aluno', 'aluno__turma', 'escola').first())

        if not cert and codigo_limpo:
            selo = DocumentoCarimbado.objects.filter(codigo__iexact=codigo_limpo).select_related('escola').first()
            if selo:
                return self._responder_selo(selo)

        if not cert or not cert.aluno:
            return Response({
                'success': False,
                'autentico': False,
                'data': {
                    'autentico': False,
                    'mensagem': 'O código informado não corresponde a nenhum certificado emitido no sistema.'
                },
                'message': 'Documento não encontrado ou código de autenticidade inválido.'
            }, status=status.HTTP_404_NOT_FOUND)

        aluno, escola = cert.aluno, cert.escola
        turma = getattr(aluno, 'turma', None)
        grau_ano = (turma.grau_ano if turma and turma.grau_ano else getattr(aluno, 'classe', None)) or ''
        area = (turma.area if turma and turma.area else getattr(aluno, 'area', None)) or ''
        if cert.anulado:
            return Response({'success': False, 'autentico': False, 'data': {
                'autentico': False, 'mensagem': 'Este certificado foi anulado pela escola.'},
                'message': 'Certificado anulado.'}, status=status.HTTP_410_GONE)
        if cert.instantaneo:
            grau_ano = cert.instantaneo.get('classe') or grau_ano
            area = cert.instantaneo.get('area') or area
        payload = {
            'autentico': True,
            'numero': f'{cert.numero}/{cert.ano_emissao}' if cert.numero else '',
            'ano_conclusao': cert.ano_conclusao,
            'codigo': cert.codigo_autenticidade,
            'tipo': cert.tipo,
            'emitido_em': cert.emitido_em,
            'emitido_por': cert.emitido_por or '',
            'grau_ano': grau_ano,
            'area': area,
            'aluno': {
                'nome': _nome_abreviado(aluno),
                'matricula': _matricula_mascarada(aluno.matricula),
                'classe': grau_ano,
                'area': area,
            },
            'escola': {
                'nome': escola.nome if escola else '',
                'nif_cnpj': (getattr(escola, 'nuit', None) or getattr(escola, 'nif_cnpj', None) or '') if escola else '',
                'provincia': (getattr(escola, 'provincia', '') or '') if escola else '',
                'distrito': (getattr(escola, 'distrito', '') or '') if escola else '',
            },
        }
        return Response({'success': True, 'autentico': True, 'data': {**payload, 'certificado': payload}})


class CarimboConfigView(APIView):
    """Configuração do carimbo da escola (só administração da escola)."""
    permission_classes = [IsAuthenticated, IsDirectorEscola]
    TAMANHO_MAX_IMAGEM = 1_500_000  # bytes

    @staticmethod
    def _escola(request):
        from common.utils.tenant import get_tenant_escola
        return get_tenant_escola(request)

    @staticmethod
    def _estado(escola):
        return {
            'nivel': escola.carimbo_nivel,
            'origem': escola.carimbo_origem,
            'tem_imagem': bool(escola.carimbo_imagem_base64),
            'niveis': [{'codigo': c, 'rotulo': r} for c, r in escola._meta.get_field('carimbo_nivel').choices],
        }

    def get(self, request):
        escola = self._escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)
        dados = self._estado(escola)
        if request.query_params.get('previa'):
            nivel = request.query_params.get('nivel') or escola.carimbo_nivel
            if nivel not in NIVEIS:
                return Response({'success': False, 'message': 'Nível de carimbo inválido.'}, status=status.HTTP_400_BAD_REQUEST)
            dados['previa'] = gerar_previa_base64(escola, nivel)
        return Response({'success': True, 'data': dados})

    def put(self, request):
        escola = self._escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_404_NOT_FOUND)
        d = request.data
        nivel = d.get('nivel', escola.carimbo_nivel)
        origem = d.get('origem', escola.carimbo_origem)
        if nivel not in NIVEIS:
            return Response({'success': False, 'message': 'Nível de carimbo inválido.'}, status=status.HTTP_400_BAD_REQUEST)
        if origem not in ('GERADO', 'CARREGADO'):
            return Response({'success': False, 'message': 'Origem do carimbo inválida.'}, status=status.HTTP_400_BAD_REQUEST)

        imagem = d.get('imagem_base64')
        if d.get('remover_imagem'):
            escola.carimbo_imagem_base64 = None
        elif imagem:
            if not isinstance(imagem, str) or not imagem.startswith('data:image/') or ',' not in imagem:
                return Response({'success': False, 'message': 'Envie a imagem do carimbo em PNG ou JPEG.'}, status=status.HTTP_400_BAD_REQUEST)
            try:
                bruto = base64.b64decode(imagem.split(',', 1)[1], validate=False)
                from PIL import Image
                im = Image.open(io.BytesIO(bruto))
                formato = (im.format or '').upper()
                im.verify()
            except Exception:
                return Response({'success': False, 'message': 'A imagem do carimbo não é válida.'}, status=status.HTTP_400_BAD_REQUEST)
            if formato not in ('PNG', 'JPEG'):
                return Response({'success': False, 'message': 'A imagem do carimbo tem de ser PNG ou JPEG.'}, status=status.HTTP_400_BAD_REQUEST)
            if len(bruto) > self.TAMANHO_MAX_IMAGEM:
                return Response({'success': False, 'message': 'A imagem do carimbo excede 1,5 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            escola.carimbo_imagem_base64 = imagem
        if origem == 'CARREGADO' and not escola.carimbo_imagem_base64:
            return Response({'success': False, 'message': 'Carregue a imagem do carimbo antes de escolher «Imagem carregada pela escola».'}, status=status.HTTP_400_BAD_REQUEST)

        escola.carimbo_nivel = nivel
        escola.carimbo_origem = origem
        escola.save(update_fields=['carimbo_nivel', 'carimbo_origem', 'carimbo_imagem_base64', 'updated_at'])
        return Response({'success': True, 'data': self._estado(escola)})



class CarimbarFicheiroView(APIView):
    """Carimba um ficheiro PDF/Excel/Word gerado no navegador (listas e relatórios exportados no painel).
    Recebe o ficheiro, devolve-o carimbado com o carimbo da escola do utilizador. Aluno/encarregado não carimbam."""
    permission_classes = [IsAuthenticated]
    TAMANHO_MAX = 15 * 1024 * 1024
    TIPOS = {
        'pdf': 'application/pdf',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    }

    def post(self, request):
        import hashlib
        from django.http import HttpResponse
        from common.utils.tenant import get_tenant_escola
        from .carimbo import carimbar_documento
        if str(getattr(request.user, 'role', '') or '').upper() in ('ALUNO', 'ENCARREGADO'):
            return Response({'success': False, 'message': 'Este perfil não emite documentos carimbados.'}, status=status.HTTP_403_FORBIDDEN)
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Nenhuma escola associada.'}, status=status.HTTP_400_BAD_REQUEST)
        f = request.FILES.get('ficheiro')
        if not f:
            return Response({'success': False, 'message': 'Envie o ficheiro a carimbar.'}, status=status.HTTP_400_BAD_REQUEST)
        if f.size > self.TAMANHO_MAX:
            return Response({'success': False, 'message': 'O ficheiro excede 15 MB.'}, status=status.HTTP_400_BAD_REQUEST)
        formato = (f.name.rsplit('.', 1)[-1] if '.' in f.name else '').lower()
        if formato not in self.TIPOS:
            return Response({'success': False, 'message': 'Só se carimbam ficheiros PDF, Excel (xlsx) e Word (docx).'}, status=status.HTTP_400_BAD_REQUEST)
        dados = f.read()
        magia = {'pdf': b'%PDF', 'xlsx': b'PK', 'docx': b'PK'}[formato]
        if not dados.startswith(magia):
            return Response({'success': False, 'message': 'O ficheiro não é válido.'}, status=status.HTTP_400_BAD_REQUEST)
        rotulo = (request.data.get('tipo') or 'Documento').strip()[:40] or 'Documento'
        referencia = 'ficheiro:' + hashlib.sha256(dados).hexdigest()   # o mesmo ficheiro mantém o mesmo código
        try:
            saida = carimbar_documento(True, dados, formato, escola, 'EXPORTACAO', referencia, rotulo,
                                       getattr(request.user, 'nome', None) or 'Secretaria')
        except Exception:
            return Response({'success': False, 'message': 'Não foi possível aplicar o carimbo ao documento.'}, status=500)
        resposta = HttpResponse(saida, content_type=self.TIPOS[formato])
        resposta['Content-Disposition'] = 'attachment; filename="carimbado.' + formato + '"'
        return resposta
