import os
import re
import uuid
from django.core.exceptions import ValidationError as DjangoValidationError
from decimal import Decimal
from datetime import date, timedelta
from django.utils import timezone
from django.db import connection, transaction
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from .models import Escola, SaasPlano, SaasAssinatura, SaasFatura, SaasPagamento, SaasLogAssinatura, SaasCoordenadasPagamento
from .saas_serializers import (
    SaasPlanoSerializer,
    SaasAssinaturaSerializer,
    SaasFaturaSerializer,
    SaasPagamentoSerializer,
    SaasLogAssinaturaSerializer,
    SaasCoordenadasPagamentoSerializer
)
from .saas_middleware import limpar_cache_assinatura
from .saas_pagamentos import confirmar_pagamento_saas


# Pessoal da escola que pode submeter comprovativos (a confirmação continua a ser só do SuperAdmin).
# Ficam de fora ALUNO, PROFESSOR e ENCARREGADO: não gerem a assinatura da instituição.
PERFIS_PAGAMENTO_ESCOLA = ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA', 'FINANCEIRO')
METODOS_PAGAMENTO_VALIDOS = {c[0] for c in SaasPagamento._meta.get_field('metodo').choices}
VALOR_MAXIMO_PAGAMENTO = Decimal('99999999.99')
TAMANHO_MAXIMO_COMPROVATIVO = 5 * 1024 * 1024
ASSINATURAS_FICHEIRO = {
    '.pdf': (b'%PDF',),
    '.png': (b'\x89PNG',),
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
}
DATA_URL_COMPROVATIVO = re.compile(r'^data:(image/(png|jpeg)|application/pdf);base64,[A-Za-z0-9+/=\s]+$')


def is_postgresql():
    return connection.vendor == 'postgresql'


def is_superadmin_user(user):
    return getattr(user, 'role', '') == 'SUPERADMIN' or getattr(user, 'is_superuser', False)


# =====================================================================
# 👑 VISÃO SUPER ADMIN (DONO DA PLATAFORMA)
# =====================================================================

class SaasResumoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso exclusivo ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        # 1. Total de Instituições por Estado
        estados_contagem = {
            'activa': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='activa').count(),
            'fatura_pendente': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='fatura_pendente').count(),
            'em_atraso': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='em_atraso').count(),
            'restrita': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='restrita').count(),
            'suspensa': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='suspensa').count(),
            'cancelada': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='cancelada').count(),
            'teste': SaasAssinatura.objects.filter(instituicao__eliminada_em__isnull=True, estado='teste').count(),
        }
        total_instituicoes = Escola.objects.count()

        # 2. Valor total em dívida (faturas abertas ou em atraso)
        faturas_devedoras = SaasFatura.objects.filter(instituicao__eliminada_em__isnull=True, estado__in=['aberta', 'em_atraso', 'paga_parcial'])
        valor_em_divida = sum(float(f.valor + f.multa_aplicada - f.valor_pago) for f in faturas_devedoras)

        # 3. Pagamentos aguardando validação
        pagamentos_pendentes = SaasPagamento.objects.filter(instituicao__eliminada_em__isnull=True, estado='enviado').count()

        # 4. Receita do mês corrente
        hoje = timezone.localdate()
        mes_inicio = hoje.replace(day=1)
        pagamentos_mes = SaasPagamento.objects.filter(instituicao__eliminada_em__isnull=True, estado='confirmado', confirmado_em__date__gte=mes_inicio)
        receita_mes = sum(float(p.valor) for p in pagamentos_mes)

        # 5. Total liquidado (todos os pagamentos confirmados), em atraso (faturas vencidas) e pendente (por vencer)
        total_pago = sum(float(p.valor) for p in SaasPagamento.objects.filter(instituicao__eliminada_em__isnull=True, estado='confirmado'))
        valor_em_atraso = 0.0
        qtd_em_atraso = 0
        for f in faturas_devedoras:
            em_aberto = float(f.valor + f.multa_aplicada - f.valor_pago)
            if f.estado == 'em_atraso' or f.data_limite_manual and f.data_limite_manual < hoje or (not f.data_limite_manual and f.data_limite < hoje):
                valor_em_atraso += em_aberto
                qtd_em_atraso += 1
        valor_pendente = max(valor_em_divida - valor_em_atraso, 0.0)

        return Response({
            'success': True,
            'data': {
                'total_instituicoes': total_instituicoes,
                'estados': estados_contagem,
                'valor_em_divida_mzn': round(valor_em_divida, 2),
                'valor_em_atraso_mzn': round(valor_em_atraso, 2),
                'valor_pendente_mzn': round(valor_pendente, 2),
                'faturas_em_atraso': qtd_em_atraso,
                'total_pago_mzn': round(total_pago, 2),
                'pagamentos_pendentes_validacao': pagamentos_pendentes,
                'receita_mes_mzn': round(receita_mes, 2),
            }
        })


class SaasAdiarSuspensaoView(APIView):
    """Excepção negociada: 'não suspender automaticamente até <data>' (máx. 90 dias, motivo obrigatório)."""
    permission_classes = [IsAuthenticated]
    MAX_DIAS = 90

    def post(self, request, pk):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        ass = SaasAssinatura.objects.select_related('instituicao').filter(instituicao_id=pk).order_by('-created_at').first()
        if not ass:
            return Response({'success': False, 'message': 'Assinatura SaaS não encontrada para a instituição.'}, status=status.HTTP_404_NOT_FOUND)

        utilizador = request.user.nome or request.user.email
        ate_raw = request.data.get('ate')
        motivo = str(request.data.get('motivo') or '').strip()
        hoje = timezone.localdate()

        if not ate_raw:  # remover a excepção
            anterior = ass.suspensao_adiada_ate
            ass.suspensao_adiada_ate = None
            ass.suspensao_adiada_motivo = ''
            ass.save(update_fields=['suspensao_adiada_ate', 'suspensao_adiada_motivo', 'updated_at'])
            SaasLogAssinatura.objects.create(
                instituicao=ass.instituicao, assinatura=ass, accao='ADIAMENTO_SUSPENSAO_REMOVIDO',
                estado_anterior=ass.estado, estado_novo=ass.estado, feito_por=utilizador,
                motivo=f'Excepção removida (era até {anterior}).' if anterior else 'Sem excepção activa.')
            limpar_cache_assinatura(ass.instituicao_id)
            return Response({'success': True, 'message': 'Excepção de suspensão removida.'})

        try:
            ate = date.fromisoformat(str(ate_raw)[:10])
        except ValueError:
            return Response({'success': False, 'message': 'Data inválida (use AAAA-MM-DD).'}, status=status.HTTP_400_BAD_REQUEST)
        if ate < hoje or (ate - hoje).days > self.MAX_DIAS:
            return Response({'success': False, 'message': f'A data deve estar entre hoje e {self.MAX_DIAS} dias.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(motivo) < 5:
            return Response({'success': False, 'message': 'O motivo é obrigatório (mínimo 5 caracteres).'}, status=status.HTTP_400_BAD_REQUEST)

        ass.suspensao_adiada_ate = ate
        ass.suspensao_adiada_motivo = motivo[:500]
        ass.save(update_fields=['suspensao_adiada_ate', 'suspensao_adiada_motivo', 'updated_at'])
        SaasLogAssinatura.objects.create(
            instituicao=ass.instituicao, assinatura=ass, accao='SUSPENSAO_ADIADA',
            estado_anterior=ass.estado, estado_novo=ass.estado, feito_por=utilizador,
            motivo=f'Não suspender automaticamente até {ate}. Motivo: {motivo[:500]}')

        # Se já estava suspensa por falta de pagamento, reavalia (passa a modo restrito durante a excepção)
        if ass.estado == 'suspensa' and not ass.instituicao.bloqueada_manualmente:
            from .saas_services import avaliar_regras_automaticas_instituicao
            avaliar_regras_automaticas_instituicao(ass.instituicao_id, 'auto_avaliar', feito_por=utilizador,
                                                   motivo_personalizado=f'Excepção de suspensão até {ate}.')
        limpar_cache_assinatura(ass.instituicao_id)
        return Response({'success': True, 'message': f'A escola não será suspensa automaticamente até {ate.strftime("%d/%m/%Y")}.'})


class SaasAlarmesView(APIView):
    """Alarmes de supervisão de pagamentos (comprovativos, vencimentos, atrasos, suspensões, anomalias, rotina)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso exclusivo ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)
        from .saas_alarmes import calcular_alarmes
        from .preco_alunos import reconciliar
        reconciliar()   # o monitor do Super Admin mantém os preços em dia
        return Response({'success': True, 'data': calcular_alarmes()})


class SaasAssinaturasListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso exclusivo ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        # Garante que todas as escolas tenham um registo de SaasAssinatura ativo
        plano_padrao = SaasPlano.objects.filter(activo=True).first()
        if not plano_padrao:
            plano_padrao = SaasPlano.objects.create(
                nome='Plano Básico',
                preco_mensal=Decimal('2500.00'),
                limite_alunos=500,
                limite_professores=50
            )

        hoje = timezone.localdate()
        for escola in Escola.objects.all():
            if not SaasAssinatura.objects.filter(instituicao=escola).exists():
                proxima = hoje + timedelta(days=30)
                SaasAssinatura.objects.create(
                    instituicao=escola,
                    plano=plano_padrao,
                    periodicidade='mensal',
                    modo_data_limite='automatico',
                    dias_tolerancia=5,
                    dias_ate_suspensao=15,
                    estado='activa' if escola.status == 'ATIVA' else 'suspensa',
                    proxima_fatura_em=proxima
                )

        qs = SaasAssinatura.objects.select_related('instituicao', 'plano').filter(instituicao__eliminada_em__isnull=True).order_by('-created_at')

        # Filtros
        estado_filtro = request.GET.get('estado')
        if estado_filtro:
            qs = qs.filter(estado=estado_filtro)

        periodicidade_filtro = request.GET.get('periodicidade')
        if periodicidade_filtro:
            qs = qs.filter(periodicidade=periodicidade_filtro)

        busca = request.GET.get('busca')
        if busca:
            qs = qs.filter(instituicao__nome__icontains=busca) | qs.filter(instituicao__codigo_escola__icontains=busca) | qs.filter(instituicao__nif_cnpj__icontains=busca)

        serializer = SaasAssinaturaSerializer(qs, many=True)
        return Response({'success': True, 'data': serializer.data})


class SaasAssinaturaDetalheView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso exclusivo ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        ass = SaasAssinatura.objects.select_related('instituicao', 'plano').filter(id=pk).first()
        if not ass:
            return Response({'success': False, 'message': 'Assinatura não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        faturas = SaasFatura.objects.filter(assinatura=ass).order_by('-periodo_inicio')
        pagamentos = SaasPagamento.objects.filter(instituicao=ass.instituicao).order_by('-criado_em')
        logs = SaasLogAssinatura.objects.filter(instituicao=ass.instituicao).order_by('-criado_em')[:50]

        return Response({
            'success': True,
            'data': {
                'assinatura': SaasAssinaturaSerializer(ass).data,
                'faturas': SaasFaturaSerializer(faturas, many=True).data,
                'pagamentos': SaasPagamentoSerializer(pagamentos, many=True).data,
                'auditoria': SaasLogAssinaturaSerializer(logs, many=True).data
            }
        })

    def patch(self, request, pk):
        """Configuração avançada dos parâmetros da assinatura pelo Super Admin"""
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso exclusivo ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        ass = SaasAssinatura.objects.filter(id=pk).first()
        if not ass:
            return Response({'success': False, 'message': 'Assinatura não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        data = request.data
        if 'plano_id' in data and data['plano_id']:
            plano = SaasPlano.objects.filter(id=data['plano_id']).first()
            if plano:
                ass.plano = plano
        if 'proxima_fatura_em' in data and data['proxima_fatura_em']:
            try:
                ass.proxima_fatura_em = date.fromisoformat(str(data['proxima_fatura_em']))
            except Exception:
                pass
        if 'periodicidade' in data:
            ass.periodicidade = data['periodicidade']
        if 'modo_data_limite' in data:
            ass.modo_data_limite = data['modo_data_limite']
        if 'dia_limite' in data:
            ass.dia_limite = int(data['dia_limite']) if data['dia_limite'] else None
        if 'dias_tolerancia' in data:
            ass.dias_tolerancia = int(data['dias_tolerancia'])
        if 'dias_ate_suspensao' in data:
            ass.dias_ate_suspensao = int(data['dias_ate_suspensao'])
        if 'data_bloqueio_manual' in data:
            ass.data_bloqueio_manual = data['data_bloqueio_manual'] or None
        if 'multa_tipo' in data:
            ass.multa_tipo = data['multa_tipo']
        if 'multa_valor' in data:
            ass.multa_valor = Decimal(str(data['multa_valor']))

        ass.save()
        limpar_cache_assinatura(ass.instituicao_id)

        SaasLogAssinatura.objects.create(
            instituicao=ass.instituicao,
            assinatura=ass,
            accao='CONFIGURACAO_ASSINATURA',
            feito_por=request.user.nome or request.user.email,
            motivo='Actualização dos parâmetros e datas da assinatura pelo Super Admin.'
        )

        return Response({
            'success': True,
            'message': 'Parâmetros da assinatura actualizados com sucesso.',
            'data': SaasAssinaturaSerializer(ass).data
        })


class SaasPagamentosPendentesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        qs = SaasPagamento.objects.select_related('instituicao', 'fatura').filter(instituicao__eliminada_em__isnull=True, estado='enviado').order_by('-criado_em')
        serializer = SaasPagamentoSerializer(qs, many=True)
        return Response({'success': True, 'data': serializer.data})


class SaasConfirmarPagamentoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        utilizador = request.user.nome or request.user.email

        from .saas_pagamentos import confirmar_pagamento_saas

        with transaction.atomic():
            # Bloqueio de linha + verificação de estado: um pagamento só pode ser confirmado uma vez
            # (evita duplo clique, reenvio ou confirmação de um pagamento já rejeitado).
            pag = SaasPagamento.objects.select_for_update().filter(id=pk).first()
            if not pag:
                return Response({'success': False, 'message': 'Pagamento não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
            if pag.estado != 'enviado':
                return Response({
                    'success': False,
                    'message': f'Este pagamento já foi processado (estado: {pag.estado}). Não pode ser confirmado novamente.'
                }, status=status.HTTP_409_CONFLICT)

            resultado = confirmar_pagamento_saas(pag, utilizador[:150])

        limpar_cache_assinatura(pag.instituicao_id)
        return Response({'success': True, 'data': resultado})


class SaasRejeitarPagamentoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        motivo = request.data.get('motivo', '').strip()
        if not motivo:
            return Response({'success': False, 'message': 'O motivo de rejeição é estritamente obrigatório.'}, status=status.HTTP_400_BAD_REQUEST)

        utilizador = request.user.nome or request.user.email

        with transaction.atomic():
            pag = SaasPagamento.objects.select_for_update().filter(id=pk).first()
            if not pag:
                return Response({'success': False, 'message': 'Pagamento não encontrado.'}, status=status.HTTP_404_NOT_FOUND)
            if pag.estado != 'enviado':
                return Response({
                    'success': False,
                    'message': f'Este pagamento já foi processado (estado: {pag.estado}). Não pode ser rejeitado.'
                }, status=status.HTTP_409_CONFLICT)
            resultado = self._rejeitar(pag, pk, motivo, utilizador)

        return Response({'success': True, 'data': resultado})

    @staticmethod
    def _rejeitar(pag, pk, motivo, utilizador):
        if is_postgresql():
            with connection.cursor() as cursor:
                cursor.execute("SELECT public.rejeitar_pagamento(%s, %s, %s)", [str(pk), motivo, utilizador])
                return cursor.fetchone()[0]
        else:
            pag.estado = 'rejeitado'
            pag.motivo_rejeicao = motivo
            pag.confirmado_por = utilizador
            pag.confirmado_em = timezone.now()
            pag.save()

            SaasLogAssinatura.objects.create(
                instituicao=pag.instituicao,
                fatura=pag.fatura,
                accao='PAGAMENTO_REJEITADO',
                estado_anterior='enviado',
                estado_novo='rejeitado',
                feito_por=utilizador,
                motivo=motivo
            )
            return {'sucesso': True, 'mensagem': 'Pagamento rejeitado com sucesso.'}


class SaasProrrogarDataLimiteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        nova_data_str = request.data.get('nova_data')
        motivo = request.data.get('motivo', '').strip()

        if not nova_data_str or not motivo:
            return Response({'success': False, 'message': 'A nova data e a justificação são estritamente obrigatórias.'}, status=status.HTTP_400_BAD_REQUEST)

        fat = SaasFatura.objects.filter(id=pk).first()
        if not fat:
            return Response({'success': False, 'message': 'Fatura não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        utilizador = request.user.nome or request.user.email

        if is_postgresql():
            with connection.cursor() as cursor:
                cursor.execute("SELECT public.prorrogar_data_limite(%s, %s, %s, %s)", [str(pk), nova_data_str, motivo, utilizador])
                resultado = cursor.fetchone()[0]
        else:
            nova_data = date.fromisoformat(nova_data_str)
            fat.data_limite_manual = nova_data
            if nova_data >= timezone.localdate() and fat.estado == 'em_atraso':
                fat.estado = 'aberta'
            fat.save()

            ass = fat.assinatura
            if nova_data >= timezone.localdate() and ass.estado in ('em_atraso', 'restrita', 'suspensa'):
                ass.estado = 'fatura_pendente'
                ass.save()
                Escola.objects.filter(id=fat.instituicao_id).update(status='ATIVA')

            SaasLogAssinatura.objects.create(
                instituicao=fat.instituicao,
                assinatura=ass,
                fatura=fat,
                accao='PRORROGAR_DATA_LIMITE',
                feito_por=utilizador,
                motivo=f'Prorrogação para {nova_data}. Justificação: {motivo}'
            )
            resultado = {'sucesso': True, 'mensagem': 'Prazo prorrogado com sucesso.', 'nova_data': nova_data_str}

        limpar_cache_assinatura(fat.instituicao_id)
        return Response({'success': True, 'data': resultado})


class SaasSuspenderReactivarManualView(APIView):
    """
    Gestão de Suspensão e Reactivação de Instituições:
    - Modo Manual: 'suspender' e 'reactivar' (exigem justificação do Super Admin)
    - Modo Automático: 'auto_suspender', 'auto_reactivar', 'auto_avaliar' (avaliam regras de faturação, tolerância e corte)
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        acao = request.data.get('acao')  # 'suspender', 'reactivar', 'auto_suspender', 'auto_reactivar', 'auto_avaliar'
        motivo = request.data.get('motivo', '').strip()

        escola = Escola.objects.filter(id=pk).first()
        if not escola:
            return Response({'success': False, 'message': 'Instituição não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        utilizador = request.user.nome or request.user.email

        # 1. Operações Manuais (Exigem Justificação Obrigatória)
        if acao == 'suspender':
            if not motivo:
                return Response({'success': False, 'message': 'A justificação é estritamente obrigatória para a suspensão manual.'}, status=status.HTTP_400_BAD_REQUEST)

            if is_postgresql():
                with connection.cursor() as cursor:
                    cursor.execute("SELECT public.suspender_manual(%s, %s, %s)", [str(pk), motivo, utilizador])
                    res = cursor.fetchone()[0]
            else:
                SaasAssinatura.objects.filter(instituicao=escola).update(estado='suspensa')
                Escola.objects.filter(id=pk).update(status='SUSPENSA', bloqueada_manualmente=True)
                SaasLogAssinatura.objects.create(
                    instituicao=escola,
                    accao='SUSPENSAO_MANUAL',
                    estado_novo='suspensa',
                    feito_por=utilizador,
                    motivo=motivo
                )
                res = {'sucesso': True, 'mensagem': 'Instituição suspensa manualmente.'}

        elif acao == 'reactivar':
            if not motivo:
                return Response({'success': False, 'message': 'A justificação é estritamente obrigatória para a reactivação manual.'}, status=status.HTTP_400_BAD_REQUEST)

            if is_postgresql():
                with connection.cursor() as cursor:
                    cursor.execute("SELECT public.reactivar_manual(%s, %s, %s)", [str(pk), motivo, utilizador])
                    res = cursor.fetchone()[0]
            else:
                SaasAssinatura.objects.filter(instituicao=escola).update(estado='activa')
                Escola.objects.filter(id=pk).update(status='ATIVA', bloqueada_manualmente=False)
                SaasLogAssinatura.objects.create(
                    instituicao=escola,
                    accao='REACTIVACAO_MANUAL',
                    estado_novo='activa',
                    feito_por=utilizador,
                    motivo=motivo
                )
                res = {'sucesso': True, 'mensagem': 'Instituição reactivada com sucesso.'}

        # 2. Operações Automáticas (Avaliação Estrita das Regras do Sistema)
        elif acao in ['auto_suspender', 'auto_reactivar', 'auto_avaliar']:
            from .saas_services import avaliar_regras_automaticas_instituicao
            resultado = avaliar_regras_automaticas_instituicao(
                instituicao_id=pk,
                acao_desejada=acao,
                feito_por=f"{utilizador} (Super Admin)",
                motivo_personalizado=motivo if motivo else None
            )
            limpar_cache_assinatura(pk)
            if not resultado.get('sucesso'):
                return Response({
                    'success': False,
                    'message': resultado.get('mensagem'),
                    'tipo': resultado.get('tipo'),
                    'detalhes': resultado.get('detalhes')
                }, status=status.HTTP_400_BAD_REQUEST)

            return Response({
                'success': True,
                'message': resultado.get('mensagem'),
                'data': resultado
            })

        else:
            return Response({'success': False, 'message': 'Ação inválida.'}, status=status.HTTP_400_BAD_REQUEST)

        limpar_cache_assinatura(pk)
        return Response({'success': True, 'data': res})


class SaasRotinaDiariaManualView(APIView):
    """Execução da rotina diária de verificação e faturação SaaS"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        if is_postgresql():
            with connection.cursor() as cursor:
                cursor.execute("SELECT public.gerar_faturas_do_dia()")
                faturas_geradas = cursor.fetchone()[0]
                cursor.execute("SELECT public.actualizar_estados_assinaturas()")
                estados_res = cursor.fetchone()[0]
            resultado = {
                'faturas_geradas': faturas_geradas,
                'estados_res': estados_res,
                'executado_em': str(timezone.now())
            }
        else:
            # Fallback Python para SQLite
            from .saas_services import executar_rotina_diaria_saas_python
            resultado = executar_rotina_diaria_saas_python()

        limpar_cache_assinatura()
        return Response({'success': True, 'data': resultado})


# =====================================================================
# 🏫 VISÃO ADMIN DA INSTITUIÇÃO (CLIENTE SAAS)
# =====================================================================

class MinhaAssinaturaView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if getattr(user, 'role', '') in ['ALUNO', 'ENCARREGADO', 'PROFESSOR']:
            return Response(
                {
                    'success': False,
                    'message': 'Acesso restrito. Os planos de subscrição do Super Admin aplicam-se apenas à gestão da instituição e não reflectem para os usuários escolares.'
                },
                status=status.HTTP_403_FORBIDDEN
            )
        escola = getattr(user, 'escola', None)
        if not escola and is_superadmin_user(user):
            tenant_id = request.headers.get('X-Tenant-ID') or request.GET.get('tenant_id')
            if tenant_id:
                escola = Escola.objects.filter(id=tenant_id).first()

        if not escola:
            return Response({'success': False, 'message': 'Utilizador não associado a uma instituição.'}, status=status.HTTP_400_BAD_REQUEST)

        ass = SaasAssinatura.objects.select_related('plano').filter(instituicao=escola).order_by('-created_at').first()
        if not ass:
            plano = SaasPlano.objects.filter(activo=True).first()
            if not plano:
                plano = SaasPlano.objects.create(nome='Plano Básico', preco_mensal=Decimal('2500.00'))
            ass = SaasAssinatura.objects.create(
                instituicao=escola,
                plano=plano,
                proxima_fatura_em=timezone.localdate() + timedelta(days=30),
                estado='activa'
            )

        faturas = SaasFatura.objects.filter(instituicao=escola).order_by('-periodo_inicio')
        fatura_aberta = faturas.filter(estado__in=['aberta', 'em_atraso', 'paga_parcial']).first()

        # Alerta amigável
        alerta = None
        if ass.estado == 'em_atraso':
            alerta = {
                'tipo': 'warning',
                'titulo': 'Assinatura em Atraso',
                'mensagem': 'A sua subscrição ultrapassou a data limite. Encontra-se dentro do período de tolerância. Por favor regularize o pagamento para evitar restrição de escrita.'
            }
        elif ass.estado == 'restrita':
            alerta = {
                'tipo': 'danger',
                'titulo': 'Modo Restrito (Apenas Leitura)',
                'mensagem': 'O período de tolerância expirou. O sistema encontra-se bloqueado para alterações ou cadastros. Regularize a fatura para restabelecer o acesso total.'
            }
        elif ass.estado in ('suspensa', 'cancelada'):
            alerta = {
                'tipo': 'danger',
                'titulo': 'Acesso Suspenso',
                'mensagem': 'O acesso da instituição está suspenso. Apenas o registo de pagamentos e consulta de faturas está disponível.'
            }

        coord = SaasCoordenadasPagamento.get_singleton()
        return Response({
            'success': True,
            'data': {
                'assinatura': SaasAssinaturaSerializer(ass).data,
                'fatura_atual': SaasFaturaSerializer(fatura_aberta).data if fatura_aberta else None,
                'alerta': alerta,
                'faturas': SaasFaturaSerializer(faturas, many=True).data,
                'coordenadas': SaasCoordenadasPagamentoSerializer(coord).data,
            }
        })


class RegistarPagamentoInstituicaoView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        user = request.user
        if not (is_superadmin_user(user) or getattr(user, 'role', '') in PERFIS_PAGAMENTO_ESCOLA):
            return Response(
                {
                    'success': False,
                    'message': 'Acesso restrito. Pagamentos SaaS são de competência exclusiva da direcção da instituição.'
                },
                status=status.HTTP_403_FORBIDDEN
            )
        escola = getattr(user, 'escola', None)
        if not escola and is_superadmin_user(user):
            tenant_id = request.headers.get('X-Tenant-ID') or request.data.get('instituicao_id')
            if tenant_id:
                escola = Escola.objects.filter(id=tenant_id).first()

        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)

        fatura_id = request.data.get('fatura_id')
        metodo = request.data.get('metodo')
        referencia = str(request.data.get('referencia') or '').strip()
        valor_raw = request.data.get('valor')
        comprovativo_file = request.FILES.get('comprovativo')
        comprovativo_base64 = request.data.get('comprovativo_base64')

        if not fatura_id or not metodo or not referencia or not valor_raw:
            return Response({'success': False, 'message': 'Fatura, método, referência e valor são obrigatórios.'}, status=status.HTTP_400_BAD_REQUEST)

        if metodo not in METODOS_PAGAMENTO_VALIDOS:
            return Response({'success': False, 'message': 'Método de pagamento inválido.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(referencia) > 100:
            return Response({'success': False, 'message': 'A referência não pode exceder 100 caracteres.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            fat = SaasFatura.objects.filter(id=fatura_id, instituicao=escola).first()
        except (ValueError, DjangoValidationError):
            fat = None
        if not fat:
            return Response({'success': False, 'message': 'Fatura não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            valor = Decimal(str(valor_raw).strip().replace(',', '.'))
            if not valor.is_finite() or valor <= 0 or valor > VALOR_MAXIMO_PAGAMENTO:
                raise ValueError()
            valor = valor.quantize(Decimal('0.01'))
        except Exception:
            return Response({'success': False, 'message': 'Valor de pagamento inválido.'}, status=status.HTTP_400_BAD_REQUEST)

        # A mesma referência não pode ser usada em dois pagamentos activos da instituição (evita duplicação de comprovativos).
        if SaasPagamento.objects.filter(instituicao=escola, referencia__iexact=referencia, estado__in=['enviado', 'confirmado']).exists():
            return Response({'success': False, 'message': 'Esta referência já foi submetida. Verifique o comprovativo ou utilize outra referência.'}, status=status.HTTP_400_BAD_REQUEST)

        comprovativo_path = None
        comprovativo_url = None

        if comprovativo_file:
            ext = os.path.splitext(comprovativo_file.name)[1].lower()
            if ext not in ('.pdf', '.jpg', '.jpeg', '.png'):
                return Response({'success': False, 'message': 'Formato de ficheiro inválido. Envie PDF, JPG ou PNG.'}, status=status.HTTP_400_BAD_REQUEST)
            if comprovativo_file.size > TAMANHO_MAXIMO_COMPROVATIVO:
                return Response({'success': False, 'message': 'O comprovativo não pode exceder 5 MB.'}, status=status.HTTP_400_BAD_REQUEST)
            cabecalho = comprovativo_file.read(8)
            comprovativo_file.seek(0)
            if not any(cabecalho.startswith(a) for a in ASSINATURAS_FICHEIRO.get(ext, ())):
                return Response({'success': False, 'message': 'O conteúdo do ficheiro não corresponde a um PDF, JPG ou PNG válido.'}, status=status.HTTP_400_BAD_REQUEST)

            nome_seguro = f"comp_{uuid.uuid4().hex[:12]}{ext}"
            caminho_relativo = os.path.join('comprovativos', str(escola.id), str(fat.id), nome_seguro)
            caminho_completo = os.path.join(settings.MEDIA_ROOT, caminho_relativo)
            os.makedirs(os.path.dirname(caminho_completo), exist_ok=True)

            with open(caminho_completo, 'wb+') as dest:
                for chunk in comprovativo_file.chunks():
                    dest.write(chunk)

            comprovativo_path = caminho_relativo
            comprovativo_url = f"/media/{caminho_relativo.replace(os.sep, '/')}"

        elif comprovativo_base64:
            # Suporte para envio base64: apenas data URLs de imagem/PDF com tamanho limitado
            # (recusa "javascript:", HTML e qualquer outro esquema).
            b64 = str(comprovativo_base64)
            if not DATA_URL_COMPROVATIVO.match(b64) or len(b64) > TAMANHO_MAXIMO_COMPROVATIVO * 4 // 3 + 200:
                return Response({'success': False, 'message': 'Comprovativo inválido: envie PDF, JPG ou PNG (máx. 5 MB).'}, status=status.HTTP_400_BAD_REQUEST)
            comprovativo_url = b64
            comprovativo_path = 'base64_encoded'

        pagamento = SaasPagamento.objects.create(
            fatura=fat,
            instituicao=escola,
            metodo=metodo,
            referencia=referencia,
            valor=valor,
            comprovativo_path=comprovativo_path,
            comprovativo_url=comprovativo_url,
            estado='enviado'
        )

        SaasLogAssinatura.objects.create(
            instituicao=escola,
            assinatura=fat.assinatura,
            fatura=fat,
            accao='REGISTO_PAGAMENTO_ENVIADO',
            valor_novo=valor,
            feito_por=user.nome or user.email,
            motivo=f'Comprovativo submetido pela instituição. Ref: {referencia}'
        )

        return Response({
            'success': True,
            'message': 'Comprovativo de pagamento submetido com sucesso! O Super Administrador irá validar a operação.',
            'data': SaasPagamentoSerializer(pagamento).data
        }, status=status.HTTP_201_CREATED)


class SaasCoordenadasPagamentoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Contas do Super Admin: só servem para as assinaturas das instituições, não para propinas
        if getattr(request.user, 'role', '') in ('ALUNO', 'ENCARREGADO', 'PROFESSOR'):
            return Response({'success': False, 'message': 'Acesso restrito à gestão da assinatura da instituição.'},
                            status=status.HTTP_403_FORBIDDEN)
        coord = SaasCoordenadasPagamento.get_singleton()
        return Response({
            'success': True,
            'data': SaasCoordenadasPagamentoSerializer(coord).data
        })

    def post(self, request):
        if not is_superadmin_user(request.user):
            return Response({'success': False, 'message': 'Acesso restrito ao Super Administrador.'}, status=status.HTTP_403_FORBIDDEN)

        coord = SaasCoordenadasPagamento.get_singleton()
        campos = [
            'mpesa_numero', 'mpesa_titular',
            'emola_numero', 'emola_titular',
            'bim_conta', 'bim_nib', 'bim_titular',
            'bci_conta', 'bci_nib', 'bci_titular',
            'nuit_entidade', 'instrucoes_adicionais'
        ]
        for c in campos:
            if c in request.data:
                setattr(coord, c, str(request.data.get(c, '')).strip())
        coord.save()

        return Response({
            'success': True,
            'message': 'Coordenadas de pagamento atualizadas com sucesso.',
            'data': SaasCoordenadasPagamentoSerializer(coord).data
        })


class SaasCalcularAdiantamentoView(APIView):
    """Calcula dinamicamente a quanto tempo adicional corresponde um determinado valor de pagamento"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .saas_services import calcular_tempo_correspondente_valor, adicionar_meses_e_dias

        fatura_id = request.GET.get('fatura_id')
        instituicao_id = request.GET.get('instituicao_id')
        valor_raw = request.GET.get('valor')

        if not valor_raw:
            return Response({'success': False, 'message': 'O parâmetro valor é obrigatório.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            valor = Decimal(str(valor_raw))
            if valor <= 0:
                raise ValueError()
        except Exception:
            return Response({'success': False, 'message': 'Valor inválido.'}, status=status.HTTP_400_BAD_REQUEST)

        fat = None
        ass = None
        if fatura_id:
            fat = SaasFatura.objects.select_related('assinatura', 'assinatura__plano', 'instituicao').filter(id=fatura_id).first()
            if fat:
                ass = fat.assinatura
        elif instituicao_id:
            ass = SaasAssinatura.objects.select_related('plano', 'instituicao').filter(instituicao_id=instituicao_id).order_by('-created_at').first()
            if ass:
                fat = SaasFatura.objects.filter(assinatura=ass, estado__in=['aberta', 'paga_parcial', 'em_atraso']).order_by('periodo_inicio').first()

        if not ass and hasattr(request.user, 'escola') and request.user.escola:
            ass = SaasAssinatura.objects.select_related('plano', 'instituicao').filter(instituicao=request.user.escola).order_by('-created_at').first()
            if ass and not fat:
                fat = SaasFatura.objects.filter(assinatura=ass, estado__in=['aberta', 'paga_parcial', 'em_atraso']).order_by('periodo_inicio').first()

        if not ass:
            return Response({'success': False, 'message': 'Assinatura não localizada.'}, status=status.HTTP_404_NOT_FOUND)

        total_devido = Decimal('0.00')
        if fat:
            total_devido = max(Decimal('0.00'), (fat.valor + fat.multa_aplicada) - fat.valor_pago)

        excedente = max(Decimal('0.00'), valor - total_devido)
        plano = ass.plano
        from .saas_services import preco_mensal_contratado, desconto_contratado_pct
        preco_mensal_efectivo = preco_mensal_contratado(ass)
        tempo = calcular_tempo_correspondente_valor(
            valor=excedente,
            preco_mensal=preco_mensal_efectivo,
            periodicidade=ass.periodicidade,
            desconto_pct=desconto_contratado_pct(ass)
        )

        base_data = ass.proxima_fatura_em or timezone.localdate()
        if fat and fat.periodo_fim and fat.periodo_fim > base_data:
            base_data = fat.periodo_fim

        nova_data = adicionar_meses_e_dias(base_data, tempo['meses'], tempo['dias'])

        desc_partes = []
        if tempo['meses'] > 0:
            desc_partes.append(f"{tempo['meses']} mês(es)")
        if tempo['dias'] > 0:
            desc_partes.append(f"{tempo['dias']} dia(s)")
        desc_str = " e ".join(desc_partes) if desc_partes else "nenhum tempo adicional"

        return Response({
            'success': True,
            'data': {
                'total_devido': float(total_devido),
                'valor_informado': float(valor),
                'valor_excedente': float(excedente),
                'meses_adicionais': tempo['meses'],
                'dias_adicionais': tempo['dias'],
                'tempo_formatado': desc_str,
                'proxima_fatura_atual': str(base_data),
                'nova_proxima_fatura': str(nova_data),
                'plano_nome': plano.nome if plano else 'Plano Básico',
                'preco_mensal': float(preco_mensal_efectivo),
                'facturado_por_pacote': ass.instituicao.facturar_por_pacote and bool(ass.instituicao.pacote_id),
                'periodicidade': ass.periodicidade
            }
        })


class MinhaAssinaturaConfigurarView(APIView):
    """Permite à instituição escolher a sua própria periodicidade de pagamento"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if getattr(user, 'role', '') in ['ALUNO', 'ENCARREGADO', 'PROFESSOR']:
            return Response({'success': False, 'message': 'Acesso restrito à Direcção da instituição.'}, status=status.HTTP_403_FORBIDDEN)

        escola = getattr(user, 'escola', None)
        if not escola and is_superadmin_user(user):
            tenant_id = request.headers.get('X-Tenant-ID') or request.data.get('instituicao_id')
            if tenant_id:
                escola = Escola.objects.filter(id=tenant_id).first()

        if not escola:
            return Response({'success': False, 'message': 'Instituição não identificada.'}, status=status.HTTP_400_BAD_REQUEST)

        ass = SaasAssinatura.objects.filter(instituicao=escola).order_by('-created_at').first()
        if not ass:
            return Response({'success': False, 'message': 'Assinatura não encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        nova_per = request.data.get('periodicidade')
        novo_plano_id = request.data.get('plano_id')

        if nova_per:
            if nova_per not in ['mensal', 'trimestral', 'semestral', 'anual']:
                return Response({'success': False, 'message': 'Periodicidade inválida. Escolha mensal, trimestral, semestral ou anual.'}, status=status.HTTP_400_BAD_REQUEST)
            ass.periodicidade = nova_per

        if novo_plano_id:
            plano = SaasPlano.objects.filter(id=novo_plano_id, activo=True).first()
            if plano:
                ass.plano = plano

        ass.save()
        limpar_cache_assinatura(escola.id)

        SaasLogAssinatura.objects.create(
            instituicao=escola,
            assinatura=ass,
            accao='ALTERACAO_PERIODICIDADE_ESCOLA',
            feito_por=user.nome or user.email,
            motivo=f'Definição da periodicidade para {ass.periodicidade.upper()} pela administração da instituição.'
        )

        return Response({
            'success': True,
            'message': f'Periodicidade da subscrição alterada com sucesso para {ass.periodicidade.upper()}.',
            'data': SaasAssinaturaSerializer(ass).data
        })


class SaasPlanosDisponiveisView(APIView):
    """Lista os planos SaaS activos para selecção"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        planos = SaasPlano.objects.filter(activo=True).order_by('preco_mensal')
        return Response({
            'success': True,
            'data': SaasPlanoSerializer(planos, many=True).data
        })
