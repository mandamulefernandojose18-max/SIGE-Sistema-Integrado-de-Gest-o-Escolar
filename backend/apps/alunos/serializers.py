from rest_framework import serializers
from common.isolamento import IsolamentoEscolaMixin
from .models import Aluno, gerar_proxima_matricula
from apps.turmas.models import Turma
from apps.turmas.serializers import TurmaSerializer

class AlunoSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    turma = serializers.PrimaryKeyRelatedField(
        queryset=Turma.objects.all(),
        required=False,
        allow_null=True
    )
    turma_id = serializers.PrimaryKeyRelatedField(
        source='turma',
        queryset=Turma.objects.all(),
        required=False,
        allow_null=True
    )
    turma_nome = serializers.CharField(source='turma.nome', read_only=True, allow_null=True)
    turma_grau = serializers.CharField(source='turma.grau_ano', read_only=True, allow_null=True)
    classe = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    area = serializers.CharField(required=False, default='Geral', allow_blank=True, allow_null=True)
    ano_ingresso = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    matricula = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    nuit = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    # Código de Acesso do aluno (entrada no Portal): código curto derivado do código oficial; só de leitura.
    codigo_acesso = serializers.SerializerMethodField()

    def get_codigo_acesso(self, obj):
        from common.utils.codigo_utilizador import codigo_de_entrada
        return codigo_de_entrada(obj.matricula) if obj.matricula else ''

    # Repetente: ids das disciplinas que vai frequentar (na leitura vêm como [{id, nome, codigo}])
    repetente = serializers.BooleanField(required=False)
    disciplinas_inscritas = serializers.ListField(child=serializers.UUIDField(), required=False, write_only=True)
    foto_base64 = serializers.CharField(write_only=True, required=False, allow_blank=True)
    ultima_escola_ano = serializers.RegexField(r'^(19|20)[0-9]{2}$', required=False, allow_blank=True,
                                               error_messages={'invalid': 'Indique o ano com 4 algarismos (ex.: 2025).'})
    documentos_processo = serializers.ListField(
        child=serializers.ChoiceField(choices=Aluno.DOCUMENTOS_PROCESSO), required=False)
    tem_foto = serializers.SerializerMethodField()

    def get_tem_foto(self, obj):
        return bool(obj.foto_base64)

    def validate_foto_base64(self, value):
        from common.utils.ficha_pessoal import ler_ficha
        campos, erro = ler_ficha({'foto_base64': value})
        if erro:
            raise serializers.ValidationError(erro)
        return campos['foto_base64']

    def _aplicar_repetencia(self, dados, escola, classe, area):
        """Converte os ids escolhidos em [{id, nome, codigo}] da classe; sem «repetente» no pedido nada muda."""
        from apps.disciplinas import plano
        from .inscricao import disciplinas_do_plano
        ids = dados.pop('disciplinas_inscritas', None)
        if 'repetente' not in dados and ids is None:
            return
        repetente = dados.get('repetente', self.instance.repetente if self.instance else False)
        dados['repetente'] = repetente
        if not repetente:
            dados['disciplinas_inscritas'], dados['repetencia_classe'] = [], ''
            return
        if ids is None:
            ids = [d.get('id') for d in (self.instance.disciplinas_inscritas if self.instance else [])]
        da_classe = {str(d.id): d for d in plano.disciplinas_da_classe(escola, classe)} if escola and classe else {}
        escolhidas = [da_classe[str(i)] for i in ids if str(i) in da_classe]
        if not escolhidas and da_classe and disciplinas_do_plano(escola, classe, area):
            raise serializers.ValidationError(
                {'disciplinas_inscritas': 'Aluno repetente: seleccione as disciplinas que vai frequentar.'})
        dados['disciplinas_inscritas'] = [{'id': str(d.id), 'nome': d.nome, 'codigo': d.codigo} for d in escolhidas]
        dados['repetencia_classe'] = str(classe or '')[:50]

    class Meta:
        model = Aluno
        fields = [
            'id', 'matricula', 'ano_ingresso', 'nome', 'apelido', 'classe', 'area', 'turma', 'turma_id', 'turma_nome', 'turma_grau',
            'data_nascimento', 'genero', 'tipo_documento', 'numero_documento', 'nuit',
            'nacionalidade', 'provincia', 'distrito', 'pai', 'mae',
            'nome_responsavel', 'contato_responsavel', 'email_responsavel',
            'encarregado_parentesco', 'encarregado_profissao', 'codigo_acesso', 'codigo_encarregado', 'status',
            'orfandade', 'necessidade_especial', 'meio_transporte', 'tempo_casa_escola', 'local_residencia',
            'repetente', 'disciplinas_inscritas', 'foto_base64', 'tem_foto',
            'ultima_escola', 'ultima_escola_ano', 'documentos_processo',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'codigo_encarregado']
        extra_kwargs = {
            'encarregado_parentesco': {'required': False, 'allow_blank': True},
            'encarregado_profissao': {'required': False, 'allow_blank': True},
            'orfandade': {'required': False},
            'necessidade_especial': {'required': False, 'allow_blank': True},
            'meio_transporte': {'required': False, 'allow_blank': True},
            'tempo_casa_escola': {'required': False, 'allow_blank': True},
            'local_residencia': {'required': False, 'allow_blank': True},
        }

    def validate_nuit(self, value):
        if value is None or str(value).strip() == '':
            return None
        import re
        nuit_str = str(value).strip()
        if not re.match(r'^\d{1,9}$', nuit_str):
            raise serializers.ValidationError("O NUIT deve conter apenas números (no máximo 9 dígitos). Não aceita letras.")
        return nuit_str

    def validate_contato_responsavel(self, value):
        if value:
            import re
            tel_str = str(value).strip()
            if re.search(r'[a-zA-Z\u00C0-\u017F]', tel_str):
                raise serializers.ValidationError("O contacto do encarregado não pode aceitar letras. Insira apenas números.")
        return value

    def validate(self, attrs):
        """Encarregado: Pai/Mãe/Eu próprio preenchem o nome; os outros parentescos exigem o nome escrito à mão."""
        from .encarregado import aplicar_parentesco
        parentesco = attrs.get('encarregado_parentesco')
        if parentesco:
            base = dict(attrs)
            for k in ('pai', 'mae', 'nome', 'apelido'):
                if k not in base and self.instance is not None:
                    base[k] = getattr(self.instance, k, None)
            aplicar_parentesco(base)
            if base.get('nome_responsavel'):
                attrs['nome_responsavel'] = base['nome_responsavel']
            elif parentesco not in ('PAI', 'MAE', 'PROPRIO') and not (attrs.get('nome_responsavel') or getattr(self.instance, 'nome_responsavel', '')):
                raise serializers.ValidationError({'nome_responsavel': 'Indique o nome do encarregado de educação.'})
            elif parentesco in ('PAI', 'MAE'):
                raise serializers.ValidationError({
                    'encarregado_parentesco': 'Preencha primeiro o nome do ' + ('pai' if parentesco == 'PAI' else 'da mãe') + ' do aluno.'})
        self._validar_lugar(attrs)
        return self._validar_area(self._validar_classe(attrs))

    def _validar_lugar(self, attrs):
        """Matrícula e edição: entrar numa turma exige lugar livre."""
        turma = attrs.get('turma')
        if turma is None or (self.instance is not None and self.instance.turma_id == turma.id):
            return
        from apps.turmas.formacao import recusa_de_lugar
        mensagem = recusa_de_lugar(turma, getattr(self.instance, 'id', None))
        if mensagem:
            raise serializers.ValidationError({'turma': mensagem})

    def _validar_classe(self, attrs):
        """Matrícula: sem turma, a classe de ingresso tem de existir no Plano Curricular da escola."""
        classe = attrs.get('classe')
        if attrs.get('turma') is not None or not classe or not str(classe).strip():
            return attrs
        if self.instance is not None and str(classe).strip() == str(self.instance.classe or '').strip():
            return attrs
        from common.utils.tenant import get_tenant_escola
        from apps.disciplinas import plano
        escola = get_tenant_escola(self.context.get('request'))
        if escola and plano.classes_configuradas(escola):
            oficial = plano.nome_classe_oficial(escola, classe)
            if not oficial:
                raise serializers.ValidationError({
                    'classe': f"A classe/nível '{classe}' não está cadastrada no Plano Curricular da escola."
                })
            attrs['classe'] = oficial
            from .area import faz_todas_as_areas
            ok, mensagem = plano.area_valida_para_classe(escola, oficial, attrs.get('area'))
            if not ok and not faz_todas_as_areas(escola, oficial) and attrs.get('area') not in (None, '', 'Geral'):
                raise serializers.ValidationError({'area': mensagem})
        return attrs

    def _validar_area(self, attrs):
        """Obrigatória quando a classe tem Secções / Áreas (só se o pedido mexe em classe, área ou turma)."""
        from common.utils.tenant import get_tenant_escola
        from .area import area_certa
        if self.instance is not None and not any(k in attrs for k in ('area', 'classe', 'turma')):
            return attrs
        atual = lambda campo: attrs[campo] if campo in attrs else getattr(self.instance, campo, None)
        turma = atual('turma')
        classe = (turma.grau_ano if turma else None) or atual('classe')
        escola = getattr(self.instance, 'escola', None) or get_tenant_escola(self.context.get('request')) \
            or getattr(turma, 'escola', None)
        if escola and classe and not area_certa(escola, classe, atual('area'), turma):
            raise serializers.ValidationError({'area': f'A {classe} tem Secções / Áreas: escolha a do aluno.'})
        return attrs

    def create(self, validated_data):
        from .area import area_certa
        ano_ingresso = validated_data.get('ano_ingresso')
        turma = validated_data.get('turma')
        if not ano_ingresso and turma and getattr(turma, 'ano_letivo', None):
            validated_data['ano_ingresso'] = turma.ano_letivo
            ano_ingresso = turma.ano_letivo

        if turma and getattr(turma, 'grau_ano', None):
            validated_data['classe'] = turma.grau_ano
        validated_data['area'] = area_certa(validated_data.get('escola'), validated_data.get('classe'),
                                            validated_data.get('area'), turma)

        escola = validated_data.get('escola')
        validated_data['matricula'] = gerar_proxima_matricula(
            escola=escola,
            ano_ingresso=ano_ingresso,
            classe=validated_data.get('classe'),
            turma=turma,
            area=validated_data.get('area'),
        )
        self._aplicar_repetencia(validated_data, escola, validated_data.get('classe'), validated_data.get('area'))
        aluno = super().create(validated_data)
        from . import historico
        from .area import especifica
        if especifica(aluno.area):
            historico.registar(aluno, historico.CONFIRMADA, descricao=f'Área escolhida na matrícula de {aluno.nome}')
        return aluno

    def update(self, instance, validated_data):
        from .area import area_certa
        validated_data.pop('matricula', None)
        turma = validated_data.get('turma')
        if turma and getattr(turma, 'grau_ano', None):
            validated_data['classe'] = turma.grau_ano
        classe = validated_data.get('classe') or instance.classe
        area = area_certa(instance.escola, classe, validated_data.get('area', instance.area), turma or instance.turma)
        self._aplicar_repetencia(validated_data, instance.escola, classe, area)
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['classe'] = instance.classe or (instance.turma.grau_ano if instance.turma else None)
        turma_area = instance.turma.area if instance.turma else None

        # Só o que se pode afirmar: sem certeza a área vai vazia e marcada «por definir»
        from .area import area_certa, especifica
        cache = self.context.setdefault('_areas', {})
        if especifica(instance.area):
            area_final = instance.area
        else:
            if ('escola', instance.escola_id) not in cache:
                cache[('escola', instance.escola_id)] = instance.escola
            area_final = area_certa(cache[('escola', instance.escola_id)], ret['classe'], instance.area,
                                    instance.turma, cache)
        ret['area_por_definir'] = not area_final

        from .inscricao import e_repetente
        ret['repetente'] = e_repetente(instance)
        ret['disciplinas_inscritas'] = instance.disciplinas_inscritas if ret['repetente'] else []
        ret['area'] = area_final
        ret['grupo'] = area_final
        ret['turma_area'] = turma_area or area_final

        # Preservar o código oficial único da matrícula do aluno (com sufixo sequencial único)
        ret['matricula'] = instance.matricula or gerar_codigo_aluno_oficial(
            escola=instance.escola,
            classe=ret['classe'],
            turma=instance.turma,
            ano=instance.ano_ingresso,
            area=area_final,
            aluno_id=instance.id,
            matricula_existente=instance.matricula,
        )

        if instance.turma:
            ret['turma'] = {
                'id': str(instance.turma.id),
                'nome': instance.turma.nome,
                'grau_ano': instance.turma.grau_ano,
                'turno': getattr(instance.turma, 'turno', ''),
                'area': getattr(instance.turma, 'area', 'Geral'),
            }
            ret['turma_id'] = str(instance.turma.id)
            ret['turma_nome'] = instance.turma.nome
            ret['turma_grau'] = instance.turma.grau_ano
        else:
            ret['turma'] = None
            ret['turma_id'] = None
            ret['turma_nome'] = None
            ret['turma_grau'] = None
        return ret

class TransferirAlunoSerializer(serializers.Serializer):
    turma_destino_id = serializers.UUIDField(required=False)
    novaTurmaId = serializers.UUIDField(required=False)
    motivo = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        dest = attrs.get('turma_destino_id') or attrs.get('novaTurmaId')
        if not dest:
            raise serializers.ValidationError({'turma_destino_id': 'A turma de destino é obrigatória.'})
        attrs['turma_destino_id'] = dest
        return attrs


from .models import PresencaAluno, TransferenciaAnulacao

class PresencaAlunoSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    aluno_nome = serializers.CharField(source='aluno.nome_completo', read_only=True)
    aluno_matricula = serializers.CharField(source='aluno.matricula', read_only=True)
    turma_nome = serializers.CharField(source='turma.nome', read_only=True)
    disciplina_nome = serializers.CharField(source='disciplina.nome', read_only=True, default='')
    trimestre = serializers.SerializerMethodField()

    def get_trimestre(self, obj):
        from .services_assiduidade import trimestre_da_data
        return trimestre_da_data(obj.data, obj.escola)

    class Meta:
        model = PresencaAluno
        fields = [
            'id', 'escola', 'aluno', 'aluno_nome', 'aluno_matricula',
            'turma', 'turma_nome', 'disciplina', 'disciplina_nome',
            'professor', 'data', 'trimestre', 'status', 'aulas', 'aulas_justificadas', 'observacao', 'registado_por',
            'justificacao', 'justificada_em', 'pedido_justificacao', 'pedido_justificacao_em',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'escola', 'professor', 'registado_por', 'aulas_justificadas',
                            'justificacao', 'justificada_em', 'pedido_justificacao', 'pedido_justificacao_em',
                            'created_at', 'updated_at']

class TransferenciaAnulacaoSerializer(serializers.ModelSerializer):
    aluno = serializers.PrimaryKeyRelatedField(queryset=Aluno.objects.all(), required=False)
    aluno_nome = serializers.CharField(source='aluno.nome_completo', read_only=True)
    aluno_matricula = serializers.CharField(source='aluno.matricula', read_only=True)
    aluno_estado = serializers.CharField(source='aluno.status', read_only=True)
    turma_nome = serializers.SerializerMethodField()
    tipo_display = serializers.CharField(source='get_tipo_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    motivo_categoria_display = serializers.CharField(source='get_motivo_categoria_display', read_only=True)
    numero_guia = serializers.CharField(source='numero_guia_oficial', read_only=True)
    solicitado_por_nome = serializers.SerializerMethodField()
    aprovado_por_nome = serializers.SerializerMethodField()
    rejeitado_por_nome = serializers.SerializerMethodField()
    dias_pendente = serializers.SerializerMethodField()
    atrasado = serializers.SerializerMethodField()
    quitacao_info = serializers.SerializerMethodField()
    anexos = serializers.SerializerMethodField()
    pode_documento = serializers.SerializerMethodField()

    class Meta:
        model = TransferenciaAnulacao
        fields = [
            'id', 'escola', 'aluno', 'aluno_nome', 'aluno_matricula', 'aluno_estado', 'turma_nome',
            'tipo', 'tipo_display', 'escola_origem_destino', 'motivo', 'motivo_categoria', 'motivo_categoria_display',
            'guia_numero', 'numero_guia', 'codigo_verificacao',
            'status', 'status_display', 'solicitado_por', 'solicitado_por_nome', 'aprovado_por', 'aprovado_por_nome',
            'rejeitado_por_nome', 'motivo_rejeicao', 'data_rejeicao',
            'data_solicitacao', 'data_aprovacao', 'observacoes',
            'classe_snapshot', 'turma_snapshot', 'ano_letivo_snapshot',
            'quitacao_info', 'quitacao_dispensada', 'quitacao_justificacao',
            'dias_pendente', 'atrasado', 'anexos', 'pode_documento',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'escola', 'guia_numero', 'codigo_verificacao', 'status', 'solicitado_por', 'aprovado_por',
            'motivo_rejeicao', 'data_rejeicao', 'data_solicitacao', 'data_aprovacao',
            'classe_snapshot', 'turma_snapshot', 'ano_letivo_snapshot',
            'quitacao_dispensada', 'quitacao_justificacao', 'created_at', 'updated_at',
        ]
        extra_kwargs = {'motivo': {'required': False, 'allow_blank': True}}

    def get_turma_nome(self, obj):
        return obj.turma_snapshot or (obj.aluno.turma.nome if obj.aluno.turma else '')

    @staticmethod
    def _nome(u):
        return (getattr(u, 'nome', '') or getattr(u, 'email', '')) if u else ''

    def get_solicitado_por_nome(self, obj):
        return self._nome(obj.solicitado_por)

    def get_aprovado_por_nome(self, obj):
        return self._nome(obj.aprovado_por)

    def get_rejeitado_por_nome(self, obj):
        return self._nome(obj.rejeitado_por)

    def get_dias_pendente(self, obj):
        if obj.status != 'PENDENTE':
            return 0
        from django.utils import timezone
        return max(0, (timezone.localdate() - obj.data_solicitacao).days)

    def get_atrasado(self, obj):
        from apps.tenants.parametros_gerais import valor
        prazo = valor(getattr(obj, 'escola', None), 'transferencia_prazo_alerta_dias')
        return obj.status == 'PENDENTE' and self.get_dias_pendente(obj) > prazo

    def get_quitacao_info(self, obj):
        # Só interessa enquanto o processo está em curso (evita consultas em listas históricas).
        if obj.status != 'PENDENTE' or obj.tipo == 'TRANSFERENCIA_ENTRADA':
            return None
        from .services_transferencias import quitacao_info
        return quitacao_info(obj)

    def get_anexos(self, obj):
        return [{'id': str(a.id), 'nome': a.nome_original, 'tamanho': a.tamanho, 'tipo': a.content_type}
                for a in obj.anexos.all()]

    def get_pode_documento(self, obj):
        return obj.status == 'APROVADO' and bool(obj.numero_sequencial)
