from decimal import Decimal

from rest_framework import serializers
from apps.pagamentos.metodos import PEDIDO_SEM_METODO
from common.isolamento import IsolamentoEscolaMixin
from .models import Pagamento, PlanoPagamentoEscola
from apps.alunos.models import Aluno


class PlanoPagamentoEscolaSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    escola_nome = serializers.CharField(source='escola.nome', read_only=True)
    periodicidade_display = serializers.CharField(source='get_periodicidade_display', read_only=True)
    total_faturas = serializers.SerializerMethodField()

    class Meta:
        model = PlanoPagamentoEscola
        fields = [
            'id', 'escola', 'escola_nome', 'nome', 'descricao', 'valor',
            'periodicidade', 'periodicidade_display', 'dia_vencimento_padrao',
            'multa_atraso_percentual', 'multa_atraso_fixo', 'ativo',
            'total_faturas', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'escola', 'created_at', 'updated_at']

    def get_total_faturas(self, obj):
        return obj.pagamentos.count()


class PagamentoSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    aluno_nome = serializers.CharField(source='aluno.nome', read_only=True)
    aluno_matricula = serializers.CharField(source='aluno.matricula', read_only=True)
    turma_nome = serializers.CharField(source='aluno.turma.nome', read_only=True, allow_null=True)
    turma_id = serializers.UUIDField(source='aluno.turma_id', read_only=True, allow_null=True)
    classe = serializers.CharField(source='aluno.turma.grau_ano', read_only=True, allow_null=True)
    tipo = serializers.SerializerMethodField()
    plano_nome = serializers.CharField(source='plano_pagamento.nome', read_only=True, allow_null=True)
    aluno_id = serializers.PrimaryKeyRelatedField(
        queryset=Aluno.objects.all(),
        source='aluno',
        required=False
    )
    plano_pagamento_id = serializers.PrimaryKeyRelatedField(
        queryset=PlanoPagamentoEscola.objects.all(),
        source='plano_pagamento',
        required=False,
        allow_null=True
    )

    class Meta:
        model = Pagamento
        fields = [
            'id', 'aluno', 'aluno_id', 'aluno_nome', 'aluno_matricula', 'turma_nome', 'turma_id', 'classe', 'tipo',
            'plano_pagamento', 'plano_pagamento_id', 'plano_nome',
            'descricao', 'mes_referencia', 'valor', 'valor_pago', 'status',
            'data_vencimento', 'data_pagamento', 'metodo_pagamento', 'recibo_numero', 'guia_numero',
            'comunicado_em', 'comunicado_metodo', 'comunicado_referencia', 'comunicado_telefone',
            'created_at', 'updated_at'
        ]
        # Os números dos documentos (REC-AAAA-NNNNN e GC-AAAA-NNNNN) só o sistema os dá
        read_only_fields = ['id', 'comunicado_em', 'comunicado_metodo', 'comunicado_referencia', 'comunicado_telefone',
                            'recibo_numero', 'guia_numero', 'created_at', 'updated_at']
        extra_kwargs = {
            'aluno': {'required': False}
        }

    def get_tipo(self, obj):
        from .referencias import tipo_da_referencia
        return tipo_da_referencia(obj.mes_referencia)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        aluno = attrs.get('aluno') or (self.instance.aluno if self.instance else None)
        mes_referencia = attrs.get('mes_referencia') or (self.instance.mes_referencia if self.instance else None)
        status_val = attrs.get('status') or (self.instance.status if self.instance else 'PENDENTE')

        if aluno and mes_referencia and status_val != 'CANCELADO':
            qs = Pagamento.objects.filter(
                aluno=aluno,
                mes_referencia=mes_referencia
            ).exclude(status='CANCELADO')
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("A factura já foi gerada no sistema.")
        return attrs

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        al = instance.aluno
        ret['aluno'] = {
            'id': str(al.id),
            'nome': al.nome,
            'apelido': al.apelido or '',
            'matricula': al.matricula,
            'turma': {
                'id': str(al.turma.id),
                'nome': al.turma.nome,
                'grau_ano': al.turma.grau_ano
            } if getattr(al, 'turma', None) else None
        } if al else None
        if instance.plano_pagamento:
            ret['plano'] = {
                'id': str(instance.plano_pagamento.id),
                'nome': instance.plano_pagamento.nome,
                'valor': float(instance.plano_pagamento.valor),
                'periodicidade': instance.plano_pagamento.periodicidade
            }
        else:
            ret['plano'] = None
        return ret

class LiquidarPagamentoSerializer(serializers.Serializer):
    valor_pago = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, min_value=Decimal('0.01'))   # nunca ≤ 0 (dava erro 500)
    metodo_pagamento = serializers.CharField(error_messages={'required': PEDIDO_SEM_METODO, 'blank': PEDIDO_SEM_METODO})   # sem valor por omissão
    telefone = serializers.CharField(max_length=50, required=False, allow_blank=True, default='')
    referencia = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')

class GerarPagamentosTurmaSerializer(serializers.Serializer):
    # Sem turma_id: gera para todas as turmas do ano lectivo activo (ou só as da classe indicada)
    turma_id = serializers.UUIDField(required=False, allow_null=True)
    classe = serializers.CharField(required=False, allow_blank=True, default='')
    classes = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    plano_id = serializers.UUIDField(required=False, allow_null=True)
    descricao = serializers.CharField(max_length=255)
    mes_referencia = serializers.CharField(max_length=20)
    valor = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    data_vencimento = serializers.DateField()

    def validate_descricao(self, valor):
        valor = (valor or '').strip()
        if not valor:
            raise serializers.ValidationError('Indique a descrição da cobrança.')
        return valor

    def validate_mes_referencia(self, valor):
        from .referencias import referencia_valida
        valor = (valor or '').strip()
        if not referencia_valida(valor):
            raise serializers.ValidationError(
                'Referência inválida. Use AAAA-MM (mensalidade), MATRIC-AAAA (matrícula) ou EXAME-AAAA-1E / EXAME-AAAA-2E (exame).')
        return valor

    def validate_valor(self, valor):
        if valor <= 0:
            raise serializers.ValidationError('O valor da cobrança tem de ser superior a zero.')
        return valor



from .models import TransacaoFinanceira, FolhaSalario, ItemPatrimonio

class TransacaoFinanceiraSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    campos_de_aprovacao = ('status_aprovacao', 'aprovado_por', 'data_aprovacao', 'registado_por')
    registado_por_nome = serializers.CharField(source='registado_por.nome', read_only=True, default='')
    aprovado_por_nome = serializers.CharField(source='aprovado_por.nome', read_only=True, default='')

    class Meta:
        model = TransacaoFinanceira
        fields = [
            'id', 'escola', 'tipo', 'categoria', 'descricao', 'valor',
            'data', 'forma_pagamento', 'numero_documento', 'status_aprovacao',
            'registado_por', 'registado_por_nome', 'aprovado_por', 'aprovado_por_nome',
            'data_aprovacao', 'observacoes', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

class FolhaSalarioSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    campos_de_aprovacao = ('status', 'aprovado_por', 'processado_por')
    processado_por_nome = serializers.CharField(source='processado_por.nome', read_only=True, default='')
    aprovado_por_nome = serializers.CharField(source='aprovado_por.nome', read_only=True, default='')

    class Meta:
        model = FolhaSalario
        fields = [
            'id', 'escola', 'funcionario_nome', 'funcionario_cargo', 'professor',
            'mes', 'ano', 'salario_base', 'subsidios', 'descontos', 'salario_liquido',
            'status', 'processado_por', 'processado_por_nome', 'aprovado_por', 'aprovado_por_nome',
            'data_pagamento', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

class ItemPatrimonioSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    campos_de_aprovacao = ('status_validacao', 'homologado_por', 'registado_por')
    registado_por_nome = serializers.CharField(source='registado_por.nome', read_only=True, default='')
    homologado_por_nome = serializers.CharField(source='homologado_por.nome', read_only=True, default='')

    class Meta:
        model = ItemPatrimonio
        fields = [
            'id', 'escola', 'codigo', 'nome', 'categoria', 'sala_localizacao',
            'quantidade', 'estado_conservacao', 'valor_estimado', 'status_validacao',
            'registado_por', 'registado_por_nome', 'homologado_por', 'homologado_por_nome',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
