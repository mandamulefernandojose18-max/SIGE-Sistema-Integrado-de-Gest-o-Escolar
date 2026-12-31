from rest_framework import serializers
from common.isolamento import IsolamentoEscolaMixin
from .models import Plano, Escola, AssinaturaEscola, AnoLectivo, Pacote
from .pacotes import FUNCIONALIDADES_OCULTAS, FUNCIONALIDADE_POR_MENU, LIMITES_CATALOGO, CHAVES_FUNCIONALIDADES, DESCONTOS_PADRAO, PERIODOS_MESES, tabela_precos, tabela_escaloes, normalizar_escaloes


from . import identidade_visual


class PacoteSerializer(serializers.ModelSerializer):
    preco_mensal = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    precos = serializers.SerializerMethodField()
    total_escolas = serializers.SerializerMethodField()
    limites_disponiveis = serializers.SerializerMethodField()
    tabela_escaloes = serializers.SerializerMethodField()

    def get_limites_disponiveis(self, obj):
        return [{'chave': k, 'rotulo': r} for k, r in LIMITES_CATALOGO.items()]

    class Meta:
        model = Pacote
        fields = ['id', 'codigo', 'nome', 'descricao', 'preco_mensal', 'limite_alunos', 'limite_professores',
                  'funcionalidades', 'limites', 'descontos', 'escaloes', 'unidade_escalao', 'tabela_escaloes',
                  'recomendado', 'ativo', 'ordem', 'precos', 'total_escolas', 'limites_disponiveis']
        read_only_fields = ['id']

    def get_precos(self, obj):
        return tabela_precos(obj)

    def get_tabela_escaloes(self, obj):
        return tabela_escaloes(obj)

    def validate_escaloes(self, valor):
        try:
            return normalizar_escaloes(valor)
        except ValueError as e:
            raise serializers.ValidationError(str(e))

    def get_total_escolas(self, obj):
        return getattr(obj, 'total_escolas_count', None) if hasattr(obj, 'total_escolas_count') else obj.escolas.count()

    def validate_funcionalidades(self, valor):
        if not isinstance(valor, list):
            raise serializers.ValidationError('Deve ser uma lista de funcionalidades.')
        invalidas = [v for v in valor if v not in CHAVES_FUNCIONALIDADES]
        if invalidas:
            raise serializers.ValidationError(f'Funcionalidades desconhecidas: {", ".join(map(str, invalidas))}')
        # As funcionalidades ocultas (ainda indisponíveis) não se escolhem aqui: mantêm-se as que o plano já tinha.
        if self.instance is not None:
            valor = [v for v in valor if v not in FUNCIONALIDADES_OCULTAS] + \
                    [v for v in (self.instance.funcionalidades or []) if v in FUNCIONALIDADES_OCULTAS]
        else:
            valor = [v for v in valor if v not in FUNCIONALIDADES_OCULTAS]
        return list(dict.fromkeys(valor))

    def validate_limites(self, valor):
        if not isinstance(valor, list):
            raise serializers.ValidationError('Deve ser uma lista de limites.')
        limpo, vistas = [], set()
        for it in valor:
            if not isinstance(it, dict):
                raise serializers.ValidationError('Cada limite deve ser um objecto.')
            chave = str(it.get('chave') or '').strip().lower()
            if chave not in LIMITES_CATALOGO:
                raise serializers.ValidationError(f'Limite não aplicado pelo sistema: {chave or "sem item"}.')
            if chave in vistas:
                raise serializers.ValidationError(f'Limite repetido: {LIMITES_CATALOGO[chave]}.')
            try:
                n = int(it.get('valor'))
            except (TypeError, ValueError):
                raise serializers.ValidationError(f'Valor inválido no limite «{LIMITES_CATALOGO[chave]}».')
            if n < 1:
                raise serializers.ValidationError(f'O limite «{LIMITES_CATALOGO[chave]}» deve ser pelo menos 1.')
            vistas.add(chave)
            limpo.append({'chave': chave, 'rotulo': LIMITES_CATALOGO[chave], 'valor': n})
        return limpo
    def validate_descontos(self, valor):
        if not isinstance(valor, dict):
            raise serializers.ValidationError('Deve ser um objecto {periodo: percentagem}.')
        limpo = {}
        for k, v in valor.items():
            if k not in PERIODOS_MESES:
                raise serializers.ValidationError(f'Período desconhecido: {k}')
            try:
                n = float(v)
            except (TypeError, ValueError):
                raise serializers.ValidationError(f'Desconto inválido para {k}.')
            if not 0 <= n <= 90:
                raise serializers.ValidationError(f'O desconto de {k} deve estar entre 0 e 90%.')
            limpo[k] = n
        return {**DESCONTOS_PADRAO, **limpo}

class PlanoSerializer(serializers.ModelSerializer):
    preco = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)

    class Meta:
        model = Plano
        fields = '__all__'

class AssinaturaEscolaSerializer(serializers.ModelSerializer):
    plano_nome = serializers.CharField(source='plano.nome', read_only=True)
    valor = serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False)
    valor_pago = serializers.DecimalField(source='valor', max_digits=12, decimal_places=2, coerce_to_string=False, read_only=True)

    class Meta:
        model = AssinaturaEscola
        fields = '__all__'

class EscolaListSerializer(serializers.ModelSerializer):
    plano_nome = serializers.CharField(source='plano.nome', read_only=True)
    assinatura_ativa = serializers.SerializerMethodField()
    assinaturas = serializers.SerializerMethodField()
    _count = serializers.SerializerMethodField()
    codigo_gabinete_director = serializers.ReadOnlyField()
    codigo_direccao_pedagogica = serializers.ReadOnlyField()
    codigo_secretaria = serializers.ReadOnlyField()
    codigos_orgaos = serializers.SerializerMethodField()
    plano = serializers.SerializerMethodField()
    pacote_nome = serializers.CharField(source='pacote.nome', read_only=True, default=None)
    pacote_codigo = serializers.CharField(source='pacote.codigo', read_only=True, default=None)
    funcionalidades = serializers.SerializerMethodField()
    menu_funcionalidades = serializers.SerializerMethodField()
    suspensao_adiada = serializers.SerializerMethodField()
    validade = serializers.SerializerMethodField()
    preco_alunos = serializers.SerializerMethodField()

    def get_preco_alunos(self, obj):
        """Mensalidade pelos alunos activos (só planos por escalões); None nos restantes."""
        registo = getattr(obj, 'preco_alunos', None)
        if registo is None or not (obj.pacote_id and obj.pacote.escaloes):
            return None
        return {'alunos': registo.alunos, 'mensalidade': float(registo.mensalidade),
                'facturado': obj.facturar_por_pacote, 'actualizado_em': registo.actualizado_em}

    def get_funcionalidades(self, obj):
        """Funcionalidades efectivas: sem pacote = acesso total."""
        if not obj.pacote_id:
            return list(CHAVES_FUNCIONALIDADES)
        return list(obj.pacote.funcionalidades or [])

    def get_menu_funcionalidades(self, obj):
        """Página (id do menu) -> funcionalidade do plano: o frontend usa-o para esconder e recusar páginas fora do plano."""
        return dict(FUNCIONALIDADE_POR_MENU)

    def get_validade(self, obj):
        """
        Validade mostrada na lista de escolas: a da FACTURAÇÃO (próxima fatura da assinatura SaaS = fim do período pago),
        que é a que decide o acesso; só sem assinatura SaaS cai para o fim do contrato antigo.
        {'origem': 'saas'|'legado', 'data': 'AAAA-MM-DD', 'estado': str} ou None.
        """
        todas = sorted(obj.saas_assinaturas.all(), key=lambda a: a.created_at, reverse=True)
        ass = todas[0] if todas else None
        if ass and ass.proxima_fatura_em:
            return {'origem': 'saas', 'data': str(ass.proxima_fatura_em), 'estado': ass.estado}
        antigas = sorted(obj.assinaturas.all(), key=lambda a: a.data_fim or a.created_at, reverse=True)
        if antigas and antigas[0].data_fim:
            return {'origem': 'legado', 'data': str(antigas[0].data_fim.date()), 'estado': str(antigas[0].status).lower()}
        return None

    def get_suspensao_adiada(self, obj):
        """Excepção activa 'não suspender até' da assinatura mais recente (None se não existir)."""
        from django.utils import timezone
        todas = sorted(obj.saas_assinaturas.all(), key=lambda a: a.created_at, reverse=True)
        ass = todas[0] if todas else None
        if ass and ass.suspensao_adiada_ate and ass.suspensao_adiada_ate >= timezone.localdate():
            return {'ate': str(ass.suspensao_adiada_ate), 'motivo': ass.suspensao_adiada_motivo}
        return None

    class Meta:
        model = Escola
        fields = [
            'pacote', 'pacote_nome', 'pacote_codigo', 'funcionalidades', 'menu_funcionalidades', 'facturar_por_pacote', 'suspensao_adiada',
            'validade',
            'id', 'nome', 'nif_cnpj', 'email', 'telefone', 'provincia', 'distrito',
            'tipo_escola', 'director_nome', 'director_carreira', 'dap_nome', 'chefe_secretaria_nome',
            'usar_emblema_nacional', 'codigo_escola', 'status', 'ano_letivo_ativo', 'trimestre_ativo',
            'data_adesao', 'created_at', 'updated_at',
            'plano_id', 'plano_nome', 'plano', 'assinatura_ativa', 'assinaturas', '_count',
            'codigo_gabinete_director', 'codigo_direccao_pedagogica', 'codigo_secretaria',
            'codigos_orgaos', 'bloqueada_manualmente', 'permitir_visualizacao_notas', 'logo_url',
            'eliminada_em', 'eliminada_por',
            'categoria_escola', 'regime_curricular', 'classes_autorizadas', 'directores_pedagogicos',
            'preco_alunos'
        ]

    def get_plano(self, obj):
        if obj.plano:
            return {
                'id': str(obj.plano.id),
                'nome': obj.plano.nome,
                'preco': float(obj.plano.preco) if obj.plano.preco is not None else 0.0,
                'duracao_dias': obj.plano.duracao_dias
            }
        return None

    def get_codigos_orgaos(self, obj):
        from common.utils.geografia_mocambique import obter_codigos_orgaos_escola
        return obter_codigos_orgaos_escola(obj)

    def get_assinatura_ativa(self, obj):
        if hasattr(obj, '_prefetched_objects_cache') and 'assinaturas' in obj._prefetched_objects_cache:
            ass_list = sorted(obj.assinaturas.all(), key=lambda a: a.data_fim or a.created_at, reverse=True)
            ass = ass_list[0] if ass_list else None
        else:
            ass = obj.assinaturas.order_by('-data_fim').first()
        if ass:
            val = float(ass.valor) if ass.valor is not None else 0.0
            return {
                'id': str(ass.id),
                'plano': ass.plano.nome if ass.plano else 'MENSAL',
                'data_inicio': ass.data_inicio,
                'data_fim': ass.data_fim,
                'status': ass.status,
                'valor': val,
                'valor_pago': val
            }
        return None

    def get_assinaturas(self, obj):
        ativa = self.get_assinatura_ativa(obj)
        return [ativa] if ativa else []

    def get__count(self, obj):
        if hasattr(obj, 'total_alunos_count') and hasattr(obj, 'total_professores_count'):
            return {
                'alunos': obj.total_alunos_count,
                'professores': obj.total_professores_count
            }
        return {
            'alunos': getattr(obj, 'total_alunos_count', 0),
            'professores': getattr(obj, 'total_professores_count', 0)
        }

class EscolaSerializer(serializers.ModelSerializer):
    plano_nome = serializers.CharField(source='plano.nome', read_only=True)
    assinatura_ativa = serializers.SerializerMethodField()
    assinaturas = AssinaturaEscolaSerializer(many=True, read_only=True)
    _count = serializers.SerializerMethodField()
    logo_url = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    galeria_logos = serializers.JSONField(required=False, allow_null=True)
    imagem_fundo_url = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    galeria_fundos = serializers.JSONField(required=False, allow_null=True)
    marca_dagua_url = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    codigo_gabinete_director = serializers.ReadOnlyField()
    codigo_direccao_pedagogica = serializers.ReadOnlyField()
    codigo_secretaria = serializers.ReadOnlyField()
    codigos_orgaos = serializers.SerializerMethodField()
    pacote_nome = serializers.CharField(source='pacote.nome', read_only=True, default=None)
    pacote_codigo = serializers.CharField(source='pacote.codigo', read_only=True, default=None)
    funcionalidades = serializers.SerializerMethodField()
    menu_funcionalidades = serializers.SerializerMethodField()

    def get_menu_funcionalidades(self, obj):
        return dict(FUNCIONALIDADE_POR_MENU)

    class Meta:
        model = Escola
        fields = '__all__'
        # O carimbo só se altera em /certificados/carimbo/ (exclusivo do director/administrador).
        read_only_fields = ['id', 'created_at', 'updated_at',
                            'carimbo_nivel', 'carimbo_origem', 'carimbo_imagem_base64',
                            'eliminada_em', 'eliminada_por', 'status_antes_eliminacao',
                            # Só se altera em /escola-admin/identidade-visual/ (valida cada imagem)
                            'identidade_visual',
                            # Só o Super Admin define a categoria, o regime e as classes (views do Super Admin)
                            'categoria_escola', 'classes_autorizadas', 'directores_pedagogicos',
                            'regime_curricular']

    def get_funcionalidades(self, obj):
        """Funcionalidades efectivas: sem pacote = acesso total."""
        if not obj.pacote_id:
            return list(CHAVES_FUNCIONALIDADES)
        return list(obj.pacote.funcionalidades or [])

    def get_codigos_orgaos(self, obj):
        from common.utils.geografia_mocambique import obter_codigos_orgaos_escola
        return obter_codigos_orgaos_escola(obj)

    def to_internal_value(self, data):
        data = data.copy() if hasattr(data, 'copy') else dict(data)
        if 'email' in data and isinstance(data['email'], str):
            import re
            data['email'] = re.sub(r'\.+@', '@', data['email'].strip()).lower()
        return super().to_internal_value(data)

    def validate(self, attrs):
        logo_val = attrs.get('logo_url')
        if logo_val and str(logo_val).startswith('data:'):
            attrs['logo_base64'] = logo_val
            attrs['logo_url'] = None
        elif 'logo_url' in attrs and (logo_val == '' or logo_val is None):
            attrs['logo_url'] = None
            attrs['logo_base64'] = None
        md_val = attrs.get('marca_dagua_url')
        if md_val and str(md_val).startswith('data:'):
            attrs['marca_dagua_base64'] = md_val
            attrs['marca_dagua_url'] = None
        elif 'marca_dagua_url' in attrs and (md_val == '' or md_val is None):
            attrs['marca_dagua_url'] = None
            attrs['marca_dagua_base64'] = None

        galeria = attrs.get('galeria_logos')
        if galeria is not None and not isinstance(galeria, list):
            attrs['galeria_logos'] = []

        fundo_val = attrs.get('imagem_fundo_url')
        if fundo_val and str(fundo_val).startswith('data:'):
            attrs['imagem_fundo_base64'] = fundo_val
            attrs['imagem_fundo_url'] = None
        elif 'imagem_fundo_url' in attrs and (fundo_val == '' or fundo_val is None):
            attrs['imagem_fundo_url'] = None
            attrs['imagem_fundo_base64'] = None
        # Quem muda a imagem no cartão «Fundo do Sistema» passa a ver essa, em vez da escolhida em Logótipos e Emblemas
        if self.instance is not None and ('imagem_fundo_url' in attrs or 'imagem_fundo_base64' in attrs):
            novo = attrs.get('imagem_fundo_base64') or attrs.get('imagem_fundo_url') or ''
            actual = self.instance.imagem_fundo_base64 or self.instance.imagem_fundo_url or ''
            guardado = self.instance.identidade_visual if isinstance(self.instance.identidade_visual, dict) else {}
            if novo != actual and guardado.get('marca_sistema'):
                attrs['identidade_visual'] = {**guardado, 'marca_sistema': None}
        galeria_f = attrs.get('galeria_fundos')
        if galeria_f is not None and not isinstance(galeria_f, list):
            attrs['galeria_fundos'] = []
        cfg_exames = attrs.get('config_classes_exames')
        if cfg_exames is not None and not isinstance(cfg_exames, dict):
            attrs['config_classes_exames'] = {}
        regime = attrs.get('regime_curricular')
        if regime and regime not in ['CLASSES', 'NIVEIS']:
            attrs['regime_curricular'] = 'CLASSES'
        return super().validate(attrs)

    def validate_nif_cnpj(self, value):
        if value:
            import re
            nuit_str = str(value).strip()
            if not re.match(r'^\d{1,9}$', nuit_str):
                raise serializers.ValidationError("O NUIT da instituição deve conter apenas números (no máximo 9 dígitos). Não aceita letras.")
            return nuit_str
        return value

    def validate_telefone(self, value):
        if value:
            import re
            tel_str = str(value).strip()
            if re.search(r'[a-zA-Z\u00C0-\u017F]', tel_str):
                raise serializers.ValidationError("O telefone da instituição não pode aceitar letras. Insira apenas números.")
        return value

    def get_assinatura_ativa(self, obj):
        if hasattr(obj, '_prefetched_objects_cache') and 'assinaturas' in obj._prefetched_objects_cache:
            ass_list = sorted(obj.assinaturas.all(), key=lambda a: a.data_fim or a.created_at, reverse=True)
            ass = ass_list[0] if ass_list else None
        else:
            ass = obj.assinaturas.order_by('-data_fim').first()
        if ass:
            val = float(ass.valor) if ass.valor is not None else 0.0
            return {
                'id': str(ass.id),
                'plano': ass.plano.nome if ass.plano else 'MENSAL',
                'data_inicio': ass.data_inicio,
                'data_fim': ass.data_fim,
                'status': ass.status,
                'valor': val,
                'valor_pago': val
            }
        return None

    def get__count(self, obj):
        if hasattr(obj, 'total_alunos_count') and hasattr(obj, 'total_professores_count'):
            return {
                'alunos': obj.total_alunos_count,
                'professores': obj.total_professores_count
            }
        from apps.alunos.models import Aluno
        from apps.professores.models import Professor
        return {
            'alunos': Aluno.objects.filter(escola=obj).count(),
            'professores': Professor.objects.filter(escola=obj).count()
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['logo_url'] = instance.logo_url or instance.logo_base64 or None
        data['galeria_logos'] = instance.galeria_logos if isinstance(instance.galeria_logos, list) else []
        data['imagem_fundo_url'] = instance.imagem_fundo_url or instance.imagem_fundo_base64 or None
        data['galeria_fundos'] = instance.galeria_fundos if isinstance(instance.galeria_fundos, list) else []
        data['config_classes_exames'] = instance.config_classes_exames if isinstance(instance.config_classes_exames, dict) else {}
        data['marca_dagua_url'] = instance.marca_dagua_url or instance.marca_dagua_base64 or None
        data['marca_dagua_modo'] = instance.marca_dagua_modo or 'EMBLEMA_NACIONAL'
        data['modo_uso_logo'] = instance.modo_uso_logo or 'DOCUMENTOS'
        data['tem_carimbo_imagem'] = bool(instance.carimbo_imagem_base64)
        data.pop('carimbo_imagem_base64', None)  # imagem pesada: não viaja em todas as respostas da escola
        data.pop('identidade_visual', None)
        # Exportações de listas feitas no navegador respeitam a escolha para «Listas»
        escolhido = identidade_visual.escolha(instance, 'cabecalho', 'lista')
        data['logo_listas'] = (escolhido[1] or 'img/emblema-mocambique.png') if escolhido else None
        # Marca de água do próprio sistema (fundo dos ecrãs): None = vale o fundo do cartão «Fundo do Sistema»
        data['marca_sistema'] = identidade_visual.marca_sistema_de(instance)
        data['codigo_gabinete_director'] = instance.codigo_gabinete_director
        data['codigo_direccao_pedagogica'] = instance.codigo_direccao_pedagogica
        data['codigo_secretaria'] = instance.codigo_secretaria
        if instance.plano:
            data['plano_id'] = str(instance.plano.id)
            data['plano'] = {
                'id': str(instance.plano.id),
                'nome': instance.plano.nome,
                'preco': float(instance.plano.preco) if instance.plano.preco is not None else 0.0,
                'duracao_dias': instance.plano.duracao_dias
            }
        else:
            data['plano_id'] = None
            data['plano'] = None
        return data

class AnoLectivoSerializer(IsolamentoEscolaMixin, serializers.ModelSerializer):
    class Meta:
        model = AnoLectivo
        fields = ['id', 'ano', 'descricao', 'ativo', 'data_inicio', 'data_fim', 'created_at']


