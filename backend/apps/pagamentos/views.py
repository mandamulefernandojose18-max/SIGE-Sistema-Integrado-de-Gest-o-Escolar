from apps.pagamentos.metodos import PEDIDO_SEM_METODO, metodo_oficial
from apps.lixeira.services import enviar_para_lixeira
from apps.lixeira.services import LixeiraDestroyMixin
from rest_framework import permissions
import uuid
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
import logging
from django.utils import timezone
from django.db import transaction
from django.db.models import Sum, Count
from django.shortcuts import get_object_or_404

from apps.accounts.audit import registrar_auditoria
from .referencias import TIPOS, tipo_da_referencia
from .numeracao import proximo_numero, reservar_numeros, garantir_guia
from .models import Pagamento, PlanoPagamentoEscola
from .serializers import (
    PagamentoSerializer,
    LiquidarPagamentoSerializer,
    GerarPagamentosTurmaSerializer,
    PlanoPagamentoEscolaSerializer
)
from .resumo import filtrar_por_ano, historico_por_mes, resumo_propinas
from apps.alunos.models import Aluno
from apps.turmas.models import Turma
from common.permissions.rbac import IsEscolaAdmin
from common.permissions.perfis import EQUIPA, FINANCAS, PEDAGOGICA, SECRETARIA, PorPerfil

logger = logging.getLogger(__name__)


def _primeira_mensagem(erros):
    """A primeira mensagem de um dicionário de erros do DRF, em texto corrido."""
    if isinstance(erros, dict):
        erros = list(erros.values())
    if isinstance(erros, (list, tuple)):
        return next((m for m in (_primeira_mensagem(e) for e in erros) if m), "")
    return str(erros)


class PlanoPagamentoEscolaViewSet(viewsets.ModelViewSet):
    """
    Gestão de Planos de Pagamento e Tabelas de Propinas Próprias de cada Escola.
    Garante isolamento absoluto:
    - Cada escola cria, altera e aplica os seus próprios planos aos seus alunos.
    - O plano do Super Admin é estritamente B2B (Super Admin -> Instituição) e não reflete para os usuários da escola.
    - Nada do que uma escola configura reflecte ou compromete outra escola.
    """
    serializer_class = PlanoPagamentoEscolaSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(self.request)
        if not escola:
            return PlanoPagamentoEscola.objects.none()
        if getattr(self.request.user, 'role', '') in ('PROFESSOR', 'DAP'):  # tabelas de propinas: sem acesso (matriz)
            return PlanoPagamentoEscola.objects.none()
        qs = PlanoPagamentoEscola.objects.filter(escola=escola)

        ativo = self.request.query_params.get('ativo')
        if ativo is not None:
            qs = qs.filter(ativo=str(ativo).lower() in ['true', '1'])

        periodicidade = self.request.query_params.get('periodicidade')
        if periodicidade:
            qs = qs.filter(periodicidade=periodicidade)

        busca = self.request.query_params.get('busca') or self.request.query_params.get('q')
        if busca:
            qs = qs.filter(nome__icontains=busca)

        return qs.order_by('nome')

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        serializer = self.get_serializer(qs, many=True)
        return Response({'success': True, 'data': serializer.data})

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response({'success': True, 'data': serializer.data}, status=status.HTTP_201_CREATED)

    def _verificar_permissao_gestao(self, request):
        from rest_framework.exceptions import PermissionDenied
        role = getattr(request.user, 'role', '')
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'CHEFE_SECRETARIA', 'FINANCEIRO']:
            raise PermissionDenied('Apenas a direcção e gestão financeira da instituição podem gerir os planos de pagamento da escola.')

    def perform_create(self, serializer):
        from common.utils.tenant import get_tenant_escola
        from rest_framework import serializers as drf_serializers
        self._verificar_permissao_gestao(self.request)
        escola = get_tenant_escola(self.request)
        if not escola:
            raise drf_serializers.ValidationError({'escola': 'Nenhuma escola identificada para registar o plano.'})
        serializer.save(escola=escola)

    def perform_update(self, serializer):
        self._verificar_permissao_gestao(self.request)
        serializer.save()

    def perform_destroy(self, instance):
        self._verificar_permissao_gestao(self.request)
        if instance.pagamentos.exists():
            instance.ativo = False
            instance.save()
        else:
            enviar_para_lixeira(instance, self.request)


class PagamentoViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    serializer_class = PagamentoSerializer
    permission_classes = [IsAuthenticated, PorPerfil]
    perfis_escrita = FINANCAS
    # o portal chega à acção só para receber 404/403 sobre o registo; quem confirma é a escola
    perfis_por_accao = {'liquidar': FINANCAS | SECRETARIA | {'ALUNO', 'ENCARREGADO'},
                        'contas_escola': FINANCAS}   # além da Direcção
    perfis_leitura = FINANCAS | SECRETARIA | {'ALUNO', 'ENCARREGADO'}

    def get_queryset(self):
        from common.utils.tenant import get_tenant_escola
        escola = get_tenant_escola(self.request)
        if escola:
            qs = Pagamento.objects.filter(escola=escola)
            if getattr(self.request.user, 'role', '') in ('ALUNO', 'ENCARREGADO'):
                # Aluno: só as suas propinas; encarregado: só as dos seus educandos (nunca as da escola toda)
                from apps.alunos.educando import educandos_ids
                ids = educandos_ids(self.request.user)
                qs = qs.filter(aluno_id__in=ids) if ids else qs.none()
        else:
            qs = Pagamento.objects.none()

        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)

        mes = self.request.query_params.get('mes') or self.request.query_params.get('mes_referencia')
        if mes:
            qs = qs.filter(mes_referencia=mes)

        aluno_id = self.request.query_params.get('aluno_id') or self.request.query_params.get('alunoId')
        if aluno_id:
            qs = qs.filter(aluno_id=aluno_id)

        ano_param = self.request.query_params.get('ano_letivo') or self.request.query_params.get('ano')
        if ano_param and str(ano_param).upper() != 'TODOS':
            from django.db.models import Q
            try:
                ano_int = int(ano_param)
                qs = qs.filter(Q(aluno__turma__ano_letivo=ano_param) | Q(aluno__ano_ingresso=ano_param) | Q(data_vencimento__year=ano_int))
            except ValueError:
                qs = qs.filter(Q(aluno__turma__ano_letivo=ano_param) | Q(aluno__ano_ingresso=ano_param))

        return qs.select_related('aluno', 'aluno__turma', 'escola').order_by('-data_vencimento')

    def perform_create(self, serializer):
        from common.utils.tenant import get_tenant_escola
        from rest_framework import serializers as drf_serializers
        aluno = serializer.validated_data.get('aluno')
        mes_referencia = serializer.validated_data.get('mes_referencia')
        escola = get_tenant_escola(self.request) or (getattr(aluno, 'escola', None) if aluno else None)
        if not escola:
            raise drf_serializers.ValidationError({'escola': 'Nenhuma escola identificada para registar o pagamento.'})
        if aluno and aluno.escola_id != escola.id:
            raise drf_serializers.ValidationError({'aluno': 'O aluno selecionado pertence a outra instituição de ensino.'})

        plano = serializer.validated_data.get('plano_pagamento')
        if plano and plano.escola_id != escola.id:
            raise drf_serializers.ValidationError({'plano_pagamento': 'O plano de pagamento pertence a outra instituição de ensino.'})

        # Evita duplicação de faturas do mesmo mês
        if aluno and mes_referencia:
            ja_existe = Pagamento.objects.filter(
                escola=escola,
                aluno=aluno,
                mes_referencia=mes_referencia
            ).exclude(status='CANCELADO').exists()
            if ja_existe:
                raise drf_serializers.ValidationError({'mes_referencia': 'A factura já foi gerada no sistema.'})

        pagamento = serializer.save(escola=escola)
        if pagamento.status != 'PAGO':
            garantir_guia(pagamento)   # cobrança nova: nasce com a sua guia (GC-AAAA-NNNNN)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            erros = serializer.errors
            msg = 'Erro ao processar factura.'
            if any('já foi gerada' in str(v).lower() for v in erros.values()):
                msg = 'A factura já foi gerada no sistema.'
            elif isinstance(erros, dict):
                first_val = next(iter(erros.values()))
                if isinstance(first_val, list) and first_val:
                    msg = str(first_val[0])
                elif isinstance(first_val, str):
                    msg = first_val
            return Response({'success': False, 'message': msg, 'errors': erros}, status=status.HTTP_400_BAD_REQUEST)

        try:
            self.perform_create(serializer)
        except Exception as e:
            msg = str(e)
            if 'já foi gerada' in msg.lower():
                msg = 'A factura já foi gerada no sistema.'
            return Response({'success': False, 'message': msg}, status=status.HTTP_400_BAD_REQUEST)

        return Response({'success': True, 'data': serializer.data}, status=status.HTTP_201_CREATED)

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        return Response({'success': True, 'data': PagamentoSerializer(qs, many=True).data})

    @action(detail=False, methods=['get', 'put'], url_path='contas-escola')
    def contas_escola(self, request):
        """Contas de pagamento da escola (M-Pesa, e-Mola, bancos). O portal recebe-as em /alunos/me/pagamentos."""
        from common.utils.tenant import get_tenant_escola
        from .contas import ContasPagamentoSerializer, contas_da_escola, formas_da_escola
        from .models import ContasPagamentoEscola
        if getattr(request.user, 'role', '') in ('ALUNO', 'ENCARREGADO'):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('As contas da sua escola aparecem em As Minhas Propinas.')
        escola = get_tenant_escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Seleccione a escola.'}, status=status.HTTP_400_BAD_REQUEST)

        if request.method == 'PUT':
            serializer = ContasPagamentoSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'success': False, 'message': _primeira_mensagem(serializer.errors),
                                 'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            registo, _ = ContasPagamentoEscola.objects.update_or_create(escola=escola, defaults=dict(serializer.validated_data))
            registrar_auditoria(request.user, escola, 'PAGAMENTO', 'ATUALIZACAO', registo.id,
                                'Contas de pagamento da escola actualizadas')

        dados = contas_da_escola(escola)
        return Response({'success': True, 'data': {**dados, 'formas': formas_da_escola(dados)}})

    @action(detail=True, methods=['post'], url_path='liquidar')
    def liquidar(self, request, pk=None):
        pagamento = self.get_object()

        # Só a escola confirma pagamentos: o aluno e o encarregado comunicam-nos em /alunos/me/pagamentos/
        if getattr(request.user, 'role', '') in ('ALUNO', 'ENCARREGADO'):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('A escola confirma o pagamento. Comunique-o no portal, com a referência da transacção.')

        serializer = LiquidarPagamentoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        valor_pago = serializer.validated_data.get('valor_pago') or pagamento.valor
        codigo = metodo_oficial(serializer.validated_data['metodo_pagamento'])
        if not codigo:
            return Response({'success': False, 'message': PEDIDO_SEM_METODO}, status=status.HTTP_400_BAD_REQUEST)
        from .contas import recusa_forma
        recusa = recusa_forma(pagamento.escola, codigo)
        if recusa:
            return Response({'success': False, 'message': recusa}, status=status.HTTP_400_BAD_REQUEST)
        telefone = serializer.validated_data.get('telefone', '').strip()
        referencia = serializer.validated_data.get('referencia', '').strip()

        nome_metodo = {'MPESA': 'M-Pesa (Vodacom)', 'EMOLA': 'e-Mola (Movitel)', 'POS': 'POS / Cartão Bancário',
                       'TRANSFERENCIA': 'Transferência Bancária', 'NUMERARIO': 'Numerário'}[codigo]

        # Tudo ou nada: o número do recibo (REC-AAAA-NNNNN, por escola e ano) só se consome se o pagamento ficar gravado
        with transaction.atomic():
            pagamento.valor_pago = valor_pago
            pagamento.status = 'PAGO'
            pagamento.data_pagamento = timezone.now().date()
            pagamento.metodo_pagamento = codigo
            if not pagamento.recibo_numero:
                pagamento.recibo_numero = proximo_numero(pagamento.escola, 'REC')
            pagamento.save()

        msg_detalhes = f"Pagamento de saldo liquidado com sucesso via {nome_metodo}."
        if referencia:
            msg_detalhes += f" Ref: {referencia}."

        return Response({
            'success': True,
            'message': f"{msg_detalhes} Recibo Oficial: {pagamento.recibo_numero}",
            'data': PagamentoSerializer(pagamento).data,
            'recibo_numero': pagamento.recibo_numero,
            'metodo_pagamento': codigo,
            'metodo_nome': nome_metodo,
            'telefone': telefone,
            'referencia': referencia
        })

    @action(detail=False, methods=['post'], url_path='gerar-turma')
    def gerar_turma(self, request):
        serializer = GerarPagamentosTurmaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        escola = getattr(request, 'tenant', None) or getattr(request.user, 'escola', None)
        is_super = getattr(request.user, 'role', '') == 'SUPERADMIN'
        turma_id = data.get('turma_id')
        classe = (data.get('classe') or '').strip()
        if turma_id:
            if not escola and not is_super:
                return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_403_FORBIDDEN)
            if escola and not is_super:
                turma = get_object_or_404(Turma, id=turma_id, escola=escola)
            else:
                turma = get_object_or_404(Turma, id=turma_id)
                escola = turma.escola or escola
            alunos = Aluno.objects.filter(turma=turma, status='ATIVO')
            alvo = f"da turma {turma.nome}"
        else:
            # Escola inteira (ano lectivo activo) ou só uma classe: exige a escola do tenant
            if not escola:
                return Response({'success': False, 'message': 'Indique a turma.'}, status=status.HTTP_400_BAD_REQUEST)
            turmas = Turma.objects.filter(escola=escola, ano_letivo=escola.ano_letivo_ativo)
            classes = [c.strip() for c in (data.get('classes') or []) if c and c.strip()]
            if classe:
                turmas = turmas.filter(grau_ano=classe)
            elif classes:
                turmas = turmas.filter(grau_ano__in=classes)
            alunos = Aluno.objects.filter(escola=escola, turma__in=turmas, status='ATIVO')
            alvo = f"da {classe}" if classe else "da escola"
        plano_id = data.get('plano_id')
        plano = None
        if plano_id:
            plano = get_object_or_404(PlanoPagamentoEscola, id=plano_id, escola=escola)

        referencia = data['mes_referencia']
        tipo = tipo_da_referencia(referencia)
        alvo_info = {
            'tipo': tipo,
            'referencia': referencia,
            'anoLetivo': str(getattr(escola, 'ano_letivo_ativo', '') or ''),
            'turmaId': str(turma_id) if turma_id else None,
            'classe': classe or None,
        }

        # Alunos activos do âmbito escolhido (só os que têm turma); os activos sem turma não são cobrados e são avisados
        alunos_alvo = alunos.count()
        sem_turma = 0
        if not turma_id and not classe and not (data.get('classes') or []):
            sem_turma = Aluno.objects.filter(escola=escola, status='ATIVO', turma__isnull=True).count()
        alvo_info.update({'totalAlunos': alunos_alvo, 'semTurma': sem_turma})

        if alunos_alvo == 0:
            return Response({
                'success': False, 'message': f'Não há alunos activos {alvo}.',
                'totalGerados': 0, 'totalExistentes': 0, **alvo_info
            }, status=status.HTTP_400_BAD_REQUEST)

        # Impede duplicação: uma só factura por aluno e referência (mês, matrícula ou exame)
        ja_facturados = set(Pagamento.objects.filter(
            escola=escola, aluno__in=alunos, mes_referencia=referencia
        ).exclude(status='CANCELADO').values_list('aluno_id', flat=True))

        novos = [
            Pagamento(
                escola=escola,
                aluno_id=aluno_id,
                plano_pagamento=plano,
                descricao=data['descricao'],
                mes_referencia=referencia,
                valor=data['valor'],
                data_vencimento=data['data_vencimento'],
                status='PENDENTE'
            )
            for aluno_id in alunos.values_list('id', flat=True) if aluno_id not in ja_facturados
        ]
        ja_existentes = len(ja_facturados)

        criados = 0
        if novos:
            inicio = timezone.now()
            try:
                # Tudo ou nada; a restrição única (escola, aluno, referência) trava pedidos simultâneos sem erro 500
                with transaction.atomic():
                    # Cada cobrança nasce com a sua guia (GC-AAAA-NNNNN), em números seguidos
                    for novo, guia in zip(novos, reservar_numeros(escola, 'GC', len(novos))):
                        novo.guia_numero = guia
                    Pagamento.objects.bulk_create(novos, batch_size=500, ignore_conflicts=True)
            except Exception:
                logger.exception('Falha ao gerar cobranças em lote (escola %s, referência %s)', getattr(escola, 'id', None), referencia)
                return Response({
                    'success': False,
                    'message': 'Não foi possível guardar as cobranças. Nada foi gerado; tente de novo.',
                    'totalGerados': 0, 'totalExistentes': ja_existentes, **alvo_info
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            criados = Pagamento.objects.filter(
                escola=escola, aluno__in=alunos, mes_referencia=referencia, created_at__gte=inicio
            ).exclude(status='CANCELADO').count()
            ja_existentes = max(alunos_alvo - criados, 0)

        if criados == 0:
            return Response({
                'success': False,
                'message': 'A factura já foi gerada no sistema.' if ja_existentes else f'Não há alunos activos {alvo}.',
                'totalGerados': 0,
                'totalExistentes': ja_existentes,
                **alvo_info
            }, status=status.HTTP_400_BAD_REQUEST)

        valor_total = data['valor'] * criados
        registrar_auditoria(
            request.user, escola, 'PAGAMENTO', 'GERACAO_LOTE', referencia,
            f"Geradas {criados} cobranças ({TIPOS.get(tipo, 'Cobrança')} {referencia}) {alvo}, de {data['valor']} MZN cada "
            f"(total {valor_total} MZN); {ja_existentes} já existiam.",
            depois={'referencia': referencia, 'tipo': tipo, 'criados': criados, 'existentes': ja_existentes,
                    'valor': str(data['valor']), 'classe': classe, 'turma_id': str(turma_id) if turma_id else None}
        )

        msg = f"Gerados {criados} pagamentos para os alunos {alvo}."
        if ja_existentes > 0:
            msg += f" ({ja_existentes} já haviam sido gerados anteriormente)."
        if sem_turma:
            msg += f" Atenção: {sem_turma} aluno(s) activo(s) sem turma não foram cobrados."

        return Response({
            'success': True,
            'message': msg,
            'totalGerados': criados,
            'totalExistentes': ja_existentes,
            'valorTotal': float(valor_total),
            **alvo_info
        })

class PagamentoStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Totais de propinas: Direcção, Secretaria e Finanças (matriz: propinas_pagamentos). O professor e o DAP não os vêem.
        if getattr(request.user, 'role', '') in ('PROFESSOR', 'DAP'):
            return Response({'success': False, 'message': 'O seu perfil não tem acesso aos totais financeiros.'}, status=403)
        escola = getattr(request, 'tenant', None) or getattr(request.user, 'escola', None)
        if not escola and getattr(request.user, 'role', '') == 'SUPERADMIN':
            qs = Pagamento.objects.all()
        elif escola:
            qs = Pagamento.objects.filter(escola=escola)
        else:
            qs = Pagamento.objects.none()

        # O ano lectivo escolhido no painel também se aplica aos totais (antes era ignorado)
        qs = filtrar_por_ano(qs, request.query_params.get('ano_letivo') or request.query_params.get('ano'))
        r = resumo_propinas(qs)

        return Response({
            'success': True,
            'data': {
                # Chaves antigas (mantidas): o atraso passa a ser calculado pela data de vencimento
                'totalFaturado': float(r['total_pago'] + r['total_em_aberto']),
                'totalRecebido': float(r['total_pago']),
                'totalPendente': float(r['total_pendente']),
                'totalAtrasado': float(r['total_em_atraso']),
                'taxaAdimplencia': r['taxa_cobranca'],
                'percentualAdimplentes': r['taxa_cobranca'],
                'taxaInadimplencia': r['taxa_inadimplencia'],
                # Novas: totais pago / pendente / em atraso, com contagens
                'totalPago': float(r['total_pago']),
                'totalEmAtraso': float(r['total_em_atraso']),
                'totalEmAberto': float(r['total_em_aberto']),
                'qtdPagas': r['qtd_pagas'],
                'qtdPendentes': r['qtd_pendentes'],
                'qtdEmAtraso': r['qtd_em_atraso'],
                'alunosEmAtraso': r['alunos_em_atraso'],
                'historicoMeses': historico_por_mes(qs),
            }
        })




from .models import TransacaoFinanceira, FolhaSalario, ItemPatrimonio
from .serializers import TransacaoFinanceiraSerializer, FolhaSalarioSerializer, ItemPatrimonioSerializer
from apps.accounts.audit import registrar_auditoria

class TransacaoFinanceiraViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    queryset = TransacaoFinanceira.objects.all()
    serializer_class = TransacaoFinanceiraSerializer
    permission_classes = [permissions.IsAuthenticated, PorPerfil]
    perfis_escrita = FINANCAS
    perfis_por_accao = {'aprovar': EQUIPA}  # a própria acção só aceita a Direcção
    perfis_leitura = FINANCAS
    bloqueado_quando = ('status_aprovacao', 'APROVADO_DIRECTOR')

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, 'role', '')
        escola = getattr(self.request, 'tenant', None) or getattr(user, 'escola', None)
        qs = TransacaoFinanceira.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif role != 'SUPERADMIN' and user.escola:
            qs = qs.filter(escola=user.escola)
        elif role != 'SUPERADMIN':
            return TransacaoFinanceira.objects.none()

        tipo = self.request.query_params.get('tipo')
        if tipo:
            qs = qs.filter(tipo=tipo)
        categoria = self.request.query_params.get('categoria')
        if categoria:
            qs = qs.filter(categoria__icontains=categoria)
        status_aprov = self.request.query_params.get('status_aprovacao')
        if status_aprov:
            qs = qs.filter(status_aprovacao=status_aprov)
        return qs.select_related('registado_por', 'aprovado_por').order_by('-data', '-created_at')

    def perform_create(self, serializer):
        escola = getattr(self.request, 'tenant', None) or getattr(self.request.user, 'escola', None)
        obj = serializer.save(escola=escola, registado_por=self.request.user)
        registrar_auditoria(self.request.user, escola, 'DESPESA', 'CRIACAO', obj.id, f'Registo de {obj.tipo} no valor de {obj.valor} MZN ({obj.descricao})')

    @action(detail=True, methods=['post'], url_path='aprovar')
    def aprovar(self, request, pk=None):
        role = getattr(request.user, 'role', '')
        if role == 'FINANCEIRO':
            return Response({
                'success': False,
                'message': 'Regra mandatória de separação de funções: quem regista no Finanças NÃO pode aprovar a despesa. A aprovação é exclusiva da Direcção da Escola.'
            }, status=403)
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'] and not getattr(request.user, 'is_superuser', False):
            return Response({'success': False, 'message': 'Competência exclusiva do Director da Escola.'}, status=403)
        obj = self.get_object()
        obj.status_aprovacao = 'APROVADO_DIRECTOR'
        obj.aprovado_por = request.user
        obj.data_aprovacao = timezone.now()
        obj.save()
        registrar_auditoria(request.user, obj.escola, 'DESPESA', 'APROVACAO', obj.id, f'Aprovação de {obj.tipo} de {obj.valor} MZN pelo Director')
        from apps.pedagogico import homologacao as hom
        hom.registar_transacao(obj, request.user)   # resposta às Finanças
        return Response({'success': True, 'message': 'Transacção aprovada oficialmente com sucesso!', 'data': self.get_serializer(obj).data})

class FolhaSalarioViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    queryset = FolhaSalario.objects.all()
    serializer_class = FolhaSalarioSerializer
    permission_classes = [permissions.IsAuthenticated, PorPerfil]
    perfis_escrita = FINANCAS
    perfis_por_accao = {'aprovar': EQUIPA}
    perfis_leitura = FINANCAS | SECRETARIA | PEDAGOGICA
    bloqueado_quando = ('status', 'APROVADO_DIRECTOR')

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, 'role', '')
        escola = getattr(self.request, 'tenant', None) or getattr(user, 'escola', None)
        qs = FolhaSalario.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif role != 'SUPERADMIN' and user.escola:
            qs = qs.filter(escola=user.escola)
        elif role != 'SUPERADMIN':
            return FolhaSalario.objects.none()

        mes = self.request.query_params.get('mes')
        if mes:
            qs = qs.filter(mes=mes)
        ano = self.request.query_params.get('ano')
        if ano:
            qs = qs.filter(ano=ano)
        status_folha = self.request.query_params.get('status')
        if status_folha:
            qs = qs.filter(status=status_folha)
        return qs.select_related('processado_por', 'aprovado_por').order_by('-ano', '-mes', 'funcionario_nome')

    def perform_create(self, serializer):
        escola = getattr(self.request, 'tenant', None) or getattr(self.request.user, 'escola', None)
        obj = serializer.save(escola=escola, processado_por=self.request.user)
        registrar_auditoria(self.request.user, escola, 'PAGAMENTO', 'CRIACAO', obj.id, f'Processamento de vencimento para {obj.funcionario_nome} ({obj.salario_liquido} MZN)')

    @action(detail=True, methods=['post'], url_path='aprovar')
    def aprovar(self, request, pk=None):
        role = getattr(request.user, 'role', '')
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'] and not getattr(request.user, 'is_superuser', False):
            return Response({'success': False, 'message': 'Competência exclusiva do Director da Escola.'}, status=403)
        obj = self.get_object()
        obj.status = 'APROVADO_DIRECTOR'
        obj.aprovado_por = request.user
        obj.save()
        registrar_auditoria(request.user, obj.escola, 'PAGAMENTO', 'APROVACAO', obj.id, f'Aprovação de vencimento de {obj.funcionario_nome} pelo Director')
        from apps.pedagogico import homologacao as hom
        hom.registar_folha(obj, request.user)   # resposta às Finanças
        return Response({'success': True, 'message': 'Folha salarial aprovada com sucesso!', 'data': self.get_serializer(obj).data})

class ItemPatrimonioViewSet(LixeiraDestroyMixin, viewsets.ModelViewSet):
    queryset = ItemPatrimonio.objects.all()
    serializer_class = ItemPatrimonioSerializer
    permission_classes = [permissions.IsAuthenticated, PorPerfil]
    perfis_escrita = FINANCAS
    perfis_por_accao = {'homologar': EQUIPA}
    perfis_leitura = FINANCAS
    bloqueado_quando = ('status_validacao', 'HOMOLOGADO_DIRECTOR')

    def get_queryset(self):
        user = self.request.user
        role = getattr(user, 'role', '')
        escola = getattr(self.request, 'tenant', None) or getattr(user, 'escola', None)
        qs = ItemPatrimonio.objects.all()
        if escola:
            qs = qs.filter(escola=escola)
        elif role != 'SUPERADMIN' and user.escola:
            qs = qs.filter(escola=user.escola)
        elif role != 'SUPERADMIN':
            return ItemPatrimonio.objects.none()

        categoria = self.request.query_params.get('categoria')
        if categoria:
            qs = qs.filter(categoria=categoria)
        estado = self.request.query_params.get('estado')
        if estado:
            qs = qs.filter(estado_conservacao=estado)
        return qs.select_related('registado_por', 'homologado_por').order_by('codigo')

    def perform_create(self, serializer):
        escola = getattr(self.request, 'tenant', None) or getattr(self.request.user, 'escola', None)
        obj = serializer.save(escola=escola, registado_por=self.request.user)
        registrar_auditoria(self.request.user, escola, 'PATRIMONIO', 'CRIACAO', obj.id, f'Registo de bem patrimonial {obj.codigo} - {obj.nome}')

    @action(detail=True, methods=['post'], url_path='homologar')
    def homologar(self, request, pk=None):
        role = getattr(request.user, 'role', '')
        if role not in ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'] and not getattr(request.user, 'is_superuser', False):
            return Response({'success': False, 'message': 'Competência exclusiva do Director da Escola.'}, status=403)
        obj = self.get_object()
        obj.status_validacao = 'HOMOLOGADO_DIRECTOR'
        obj.homologado_por = request.user
        obj.save()
        registrar_auditoria(request.user, obj.escola, 'PATRIMONIO', 'HOMOLOGACAO', obj.id, f'Homologação de bem {obj.codigo} pelo Director')
        from apps.pedagogico import homologacao as hom
        hom.registar_patrimonio(obj, request.user)   # resposta às Finanças
        return Response({'success': True, 'message': 'Bem patrimonial homologado com sucesso!', 'data': self.get_serializer(obj).data})
