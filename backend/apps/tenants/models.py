import uuid
from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator

from decimal import Decimal

class Plano(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=50, unique=True)
    descricao = models.TextField(blank=True, null=True)
    preco = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    duracao_dias = models.IntegerField(default=30, validators=[MinValueValidator(1)])
    max_alunos = models.IntegerField(default=500, validators=[MinValueValidator(1)])
    max_professores = models.IntegerField(default=50, validators=[MinValueValidator(1)])
    ativo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_planos'
        verbose_name = 'Plano'
        verbose_name_plural = 'Planos'
        constraints = [
            models.CheckConstraint(check=models.Q(preco__gte=0), name='check_plano_preco_positivo'),
            models.CheckConstraint(check=models.Q(max_alunos__gte=1), name='check_plano_max_alunos_positivo'),
            models.CheckConstraint(check=models.Q(max_professores__gte=1), name='check_plano_max_professores_positivo'),
        ]

    def clean(self):
        from common.integrity import IntegrityRuleViolation
        if self.preco is not None and self.preco < 0:
            raise IntegrityRuleViolation("O preço do plano não pode ser negativo.")
        if self.max_alunos is not None and self.max_alunos < 1:
            raise IntegrityRuleViolation("A quota máxima de alunos deve ser de pelo menos 1.")
        if self.max_professores is not None and self.max_professores < 1:
            raise IntegrityRuleViolation("A quota máxima de professores deve ser de pelo menos 1.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nome} ({self.preco} MZN)"

class Pacote(models.Model):
    """Pacote de funcionalidades (Essencial, Pedagógico, Completo) que define o preço mensal base."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    codigo = models.SlugField(max_length=40, unique=True)
    nome = models.CharField(max_length=60)
    descricao = models.TextField(blank=True, default='')
    preco_mensal = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    limite_alunos = models.IntegerField(default=500, validators=[MinValueValidator(1)])
    limite_professores = models.IntegerField(default=50, validators=[MinValueValidator(1)])
    funcionalidades = models.JSONField(default=list, blank=True)
    # Limites adicionais por item: [{"chave": "turmas", "rotulo": "Turmas", "valor": 40, "unidade": "turmas"}]
    limites = models.JSONField(default=list, blank=True)
    descontos = models.JSONField(default=dict, blank=True)
    # Preço por escalões de volume: [{"de": 1, "ate": 199, "preco_unidade": 25, "minimo_mensal": 2500}, ..., {"de": 1500, "ate": null, ...}]
    # Vazio = o plano usa só o preço mensal fixo. Mensalidade = maior valor entre tarifa x activos e o mínimo mensal.
    escaloes = models.JSONField(default=list, blank=True)
    unidade_escalao = models.CharField(max_length=10, default='aluno', choices=[('aluno', 'Aluno'), ('formando', 'Formando')])
    recomendado = models.BooleanField(default=False)
    ativo = models.BooleanField(default=True)
    ordem = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_pacotes'
        ordering = ['ordem', 'nome']

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        if self.escolas.exists():
            raise IntegrityError('Eliminação não permitida: há escolas neste pacote. Mude-as para outro pacote ou desactive este.')
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f'{self.nome} ({self.preco_mensal} MZN/mês)'


class EscolaActivaManager(models.Manager):
    """Gestor por omissão: esconde as escolas na lixeira (eliminação reversível). Use `Escola.todas` para vê-las."""
    def get_queryset(self):
        return super().get_queryset().filter(eliminada_em__isnull=True)


class Escola(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=255)
    nif_cnpj = models.CharField(max_length=50, unique=True)
    endereco = models.TextField(blank=True, null=True)
    telefone = models.CharField(max_length=50, blank=True, null=True)
    email = models.EmailField(unique=True)
    logo_url = models.URLField(blank=True, null=True)
    status = models.CharField(max_length=20, default='ATIVA')  # ATIVA, PENDENTE, EXPIRADA, SUSPENSA
    ano_letivo_ativo = models.CharField(max_length=10, default='2026')
    trimestre_ativo = models.CharField(max_length=20, default='1_TRIMESTRE')
    plano = models.ForeignKey(Plano, on_delete=models.SET_NULL, null=True, blank=True, related_name='escolas')
    # Pacote de funcionalidades; nulo = acesso total (retrocompatibilidade)
    pacote = models.ForeignKey('Pacote', on_delete=models.SET_NULL, null=True, blank=True, related_name='escolas')
    # Quando True, as novas faturas usam o preço do pacote; False mantém o preço do plano contratado (contratos antigos)
    facturar_por_pacote = models.BooleanField(default=False)
    data_adesao = models.DateTimeField(default=timezone.now)

    # Dados Oficiais para Documentação MEC
    provincia = models.CharField(max_length=100, default='Maputo')
    distrito = models.CharField(max_length=100, default='Cidade de Maputo')
    tipo_escola = models.CharField(max_length=10, default='S')  # P=Primária, B=Básica, S=Secundária
    director_nome = models.CharField(max_length=255, default='', blank=True)
    director_carreira = models.CharField(max_length=100, default='', blank=True)
    dap_nome = models.CharField(max_length=255, default='', blank=True)
    chefe_secretaria_nome = models.CharField(max_length=255, default='', blank=True)
    usar_emblema_nacional = models.BooleanField(default=True)
    codigo_escola = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    logo_base64 = models.TextField(blank=True, null=True)
    galeria_logos = models.JSONField(default=list, blank=True)
    # Imagens importadas e excepções por tipo de documento (ver identidade_visual.py)
    identidade_visual = models.JSONField(default=dict, blank=True)
    # Assiduidade: % de faltas a partir da qual o aluno entra na lista de risco (null = alertas desactivados)
    limite_faltas_percent = models.PositiveSmallIntegerField(null=True, blank=True)
    modo_uso_logo = models.CharField(
        max_length=30,
        default='DOCUMENTOS',
        choices=[
            ('DOCUMENTOS', 'Uso nos Documentos (Cabeçalho)'),
            ('DOCUMENTOS_E_MARCA_DAGUA', 'Uso nos Documentos e Marca de Água'),
            ('APENAS_MARCA_DAGUA', 'Usar Só e Só como Marca de Água')
        ]
    )
    marca_dagua_url = models.TextField(blank=True, null=True)
    marca_dagua_base64 = models.TextField(blank=True, null=True)
    marca_dagua_modo = models.CharField(
        max_length=30,
        default='EMBLEMA_NACIONAL',
        choices=[
            ('EMBLEMA_NACIONAL', 'Emblema Nacional Oficial'),
            ('MESMO_LOGO', 'Mesmo Logótipo dos Documentos'),
            ('ESPECIFICA', 'Imagem Específica de Marca de Água'),
            ('NENHUM', 'Sem Marca de Água')
        ]
    )
    # Carimbo digital/electrónico da escola. Só é aplicado quando quem emite o documento responde
    # «Sim» à pergunta feita em CADA emissão (nunca há resposta por omissão).
    #   IMAGEM     (A) carimbo visual
    #   SELO       (B) carimbo + código único + QR de verificação pública
    #   ASSINATURA (C) selo + assinatura digital criptográfica (chave própria da escola)
    carimbo_nivel = models.CharField(
        max_length=20,
        default='SELO',
        choices=[
            ('IMAGEM', 'A — Carimbo (imagem)'),
            ('SELO', 'B — Carimbo com selo de autenticidade (código + QR)'),
            ('ASSINATURA', 'C — Carimbo com assinatura digital'),
        ]
    )
    carimbo_origem = models.CharField(
        max_length=10,
        default='GERADO',
        choices=[
            ('GERADO', 'Gerado pelo sistema'),
            ('CARREGADO', 'Imagem carregada pela escola'),
        ]
    )
    carimbo_imagem_base64 = models.TextField(blank=True, null=True)
    config_classes_exames = models.JSONField(default=dict, blank=True)
    # {classes: {nome: {ciclo, fecha_ciclo, proxima_classe}}, certificado: {...}} — ver apps.percurso.config
    config_percurso = models.JSONField(default=dict, blank=True)
    # Enquanto ligada, uma turma com notas não pode ser eliminada (botão no ecrã das Turmas)
    proteger_notas_turmas = models.BooleanField(default=True)
    config_parametros_exames = models.JSONField(
        default=dict,
        blank=True,
        help_text="Configuração de pesos e nota mínima dos exames (peso_frequencia, peso_exame, nota_minima_exame)"
    )
    # Parâmetros gerais definidos pela direcção da escola (ver parametros_gerais.py); vazio = padrão do catálogo
    parametros_gerais = models.JSONField(default=dict, blank=True)
    regime_curricular = models.CharField(
        max_length=20,
        default='CLASSES',
        choices=[
            ('CLASSES', 'Regime por Classes (1ª à 12ª Classe)'),
            ('NIVEIS', 'Regime por Níveis (Nível 1, Nível 2...)')
        ]
    )

    # Categoria e âmbito académico: definidos exclusivamente pelo Super Admin (ver categorias.py)
    categoria_escola = models.CharField(
        max_length=20, blank=True, default='',
        choices=[
            ('PRIMARIO', 'Ensino Primário'),
            ('BASICO_1CICLO', 'Ensino Básico / 1.º Ciclo do Ensino Secundário'),
            ('SEC_2CICLO', '2.º Ciclo do Ensino Secundário'),
            ('SEC_1E2CICLO', '1.º e 2.º Ciclos do Ensino Secundário'),
        ]
    )
    # Classes que a escola pode cadastrar (vazio = sem restrição, escolas anteriores a esta regra)
    classes_autorizadas = models.JSONField(default=list, blank=True)
    # [{ciclo: 1|2|null, nome, usuario_id, classes: [...]}]: até 2 Directores Pedagógicos (1.º e 2.º Ciclos)
    directores_pedagogicos = models.JSONField(default=list, blank=True)

    def get_config_parametros_exames(self):
        cfg = self.config_parametros_exames or {}
        try:
            pf = float(cfg.get('peso_frequencia', 50))
        except (ValueError, TypeError):
            pf = 50.0
        try:
            pe = float(cfg.get('peso_exame', 50))
        except (ValueError, TypeError):
            pe = 50.0
        try:
            nm = float(cfg.get('nota_minima_exame', 10.0))
        except (ValueError, TypeError):
            nm = 10.0
        profs_aut = cfg.get('professores_autorizados_exame', [])
        if not isinstance(profs_aut, list):
            profs_aut = []
        modo_perm = cfg.get('modo_permissao_exames', 'ALGUNS_PROFESSORES')
        return {
            'peso_frequencia': pf,
            'peso_exame': pe,
            'nota_minima_exame': nm,
            'modo_permissao_exames': modo_perm,
            'professores_autorizados_exame': profs_aut,
        }


    # Identidade Visual, Tema e Imagem de Fundo da Instituição
    tema_codigo = models.CharField(max_length=50, default='padrao_azul')
    tema_cor_primaria = models.CharField(max_length=20, default='#1e3a8a', blank=True)
    tema_cor_hover = models.CharField(max_length=20, default='#172554', blank=True)
    tema_cor_sidebar = models.CharField(max_length=20, default='#0f172a', blank=True)
    tema_cor_sidebar_ativa = models.CharField(max_length=20, default='#38bdf8', blank=True)
    imagem_fundo_url = models.TextField(blank=True, null=True)
    imagem_fundo_base64 = models.TextField(blank=True, null=True)
    imagem_fundo_modo = models.CharField(
        max_length=30,
        default='marca_dagua',
        choices=[
            ('marca_dagua', 'Marca de Água Central Sutil'),
            ('cobertura_total', 'Papel de Parede Total (Wallpaper)'),
            ('padrao_textura', 'Padrão Textura Suave'),
            ('nenhum', 'Sem Imagem de Fundo (Apenas Cores)')
        ]
    )
    imagem_fundo_opacidade = models.IntegerField(default=15)
    galeria_fundos = models.JSONField(default=list, blank=True)

    bloqueada_manualmente = models.BooleanField(default=False)
    # Eliminação reversível (lixeira): a escola fica oculta e bloqueada até ser restaurada ou apagada de vez.
    eliminada_em = models.DateTimeField(null=True, blank=True, db_index=True)
    eliminada_por = models.CharField(max_length=150, blank=True, default='')
    status_antes_eliminacao = models.CharField(max_length=20, blank=True, default='')

    objects = EscolaActivaManager()
    todas = models.Manager()

    permitir_visualizacao_notas = models.BooleanField(default=True)
    # Exportação em PDF no Portal do Aluno/Encarregado: só com autorização da Direcção Pedagógica.
    # Sem autorização (Não) o botão PDF fica oculto; com Sim, só os documentos marcados na lista.
    portal_exportacao_pdf = models.BooleanField(default=False)
    portal_exportacao_documentos = models.JSONField(default=list, blank=True)
    modo_publicacao_notas = models.CharField(
        max_length=20,
        default='MANUAL',
        choices=[
            ('MANUAL', '1ª Opção: Modo Imediato / Manual'),
            ('DATAS', '2ª Opção: Modo Programado por Datas')
        ]
    )
    publicacao_notas_trimestre = models.CharField(
        max_length=20,
        default='TODOS',
        choices=[
            ('1_TRIMESTRE', '1. I Trimestre (Apenas 1º Trimestre)'),
            ('2_TRIMESTRE', '2. I e II Trimestre (1º e 2º Trimestre)'),
            ('3_TRIMESTRE', '3. III Trimestre (3º Trimestre)'),
            ('TODOS', '4. Todos os Trimestres (I, II e III)'),
            ('NENHUM', '5. Ocultar / Suspender Visualização')
        ]
    )
    # Intervalos de datas para publicação programada (2ª Opção):
    data_inicio_pub_t1 = models.DateField(null=True, blank=True)
    data_fim_pub_t1 = models.DateField(null=True, blank=True)
    data_inicio_pub_t2 = models.DateField(null=True, blank=True)
    data_fim_pub_t2 = models.DateField(null=True, blank=True)
    data_inicio_pub_todos = models.DateField(null=True, blank=True)
    data_fim_pub_todos = models.DateField(null=True, blank=True)


    # Inscrições Online
    inscricoes_abertas = models.BooleanField(default=False)
    inscricoes_inicio = models.DateTimeField(null=True, blank=True)
    inscricoes_fim = models.DateTimeField(null=True, blank=True)
    inscricoes_taxa = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # taxa da inscrição online (MZN)
    # Multas por atraso no pagamento da taxa: [{'a_partir_de': 'AAAA-MM-DD', 'percentagem': '10'}], definidas pela Direcção
    inscricoes_multas = models.JSONField(default=list, blank=True)
    # Ano lectivo a que os pedidos se destinam (vazio = o activo): só pode ser o activo ou o seguinte
    inscricoes_ano = models.CharField(max_length=4, blank=True, default='')

    @property
    def anos_das_inscricoes(self):
        activo = str(self.ano_letivo_ativo or '')
        if not (len(activo) == 4 and activo.isdigit()):
            activo = str(timezone.localdate().year)
        return [activo, str(int(activo) + 1)]

    @property
    def ano_das_inscricoes(self):
        """Um ano guardado que já passou deixa de valer: os pedidos voltam ao ano activo."""
        anos = self.anos_das_inscricoes
        return self.inscricoes_ano if self.inscricoes_ano in anos else anos[0]

    # Calendarização Oficial de Prazos de Notas (Manual, Automática ou Sempre)
    modo_calendarizacao = models.CharField(max_length=20, default='MANUAL')  # MANUAL, AUTOMATICO, SEMPRE
    tipo_duracao_automatica = models.CharField(max_length=20, default='SEMANAS')  # DIAS, SEMANAS, MESES
    valor_duracao_automatica = models.IntegerField(default=4)
    data_base_automatica = models.DateField(null=True, blank=True)
    data_inicio_t1 = models.DateField(null=True, blank=True)
    data_fim_t1 = models.DateField(null=True, blank=True)
    data_inicio_t2 = models.DateField(null=True, blank=True)
    data_fim_t2 = models.DateField(null=True, blank=True)
    data_inicio_t3 = models.DateField(null=True, blank=True)
    data_fim_t3 = models.DateField(null=True, blank=True)
    permitir_sempre_t1 = models.BooleanField(default=False)
    permitir_sempre_t2 = models.BooleanField(default=False)
    permitir_sempre_t3 = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_escolas'
        verbose_name = 'Escola (Tenant)'
        verbose_name_plural = 'Escolas (Tenants)'
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['email']),
            models.Index(fields=['codigo_escola']),
        ]

    @property
    def codigo_gabinete_director(self):
        from common.utils.geografia_mocambique import obter_codigos_orgaos_escola
        return obter_codigos_orgaos_escola(self)['gabinete_director']

    @property
    def codigo_direccao_pedagogica(self):
        from common.utils.geografia_mocambique import obter_codigos_orgaos_escola
        return obter_codigos_orgaos_escola(self)['direccao_pedagogica']

    @property
    def codigo_secretaria(self):
        from common.utils.geografia_mocambique import obter_codigos_orgaos_escola
        return obter_codigos_orgaos_escola(self)['secretaria']

    def save(self, *args, **kwargs):
        import re
        from common.utils.geografia_mocambique import (
            obter_letra_tipo_escola,
            gerar_codigo_unico_escola,
        )
        self.tipo_escola = obter_letra_tipo_escola(self.tipo_escola, self.nome)
        cod_atual = (self.codigo_escola or '').strip().upper()
        # Aceita o formato oficial (0101S0001) ou um código numérico manual de exactamente 8 dígitos
        if not cod_atual or not re.match(r'^(\d{4}[PBS]\d{4,5}|\d{8})$', cod_atual):
            self.codigo_escola = gerar_codigo_unico_escola(
                provincia=self.provincia,
                distrito=self.distrito,
                tipo_escola=self.tipo_escola,
                nome_escola=self.nome,
                exclude_escola_id=self.id,
            )
        else:
            self.codigo_escola = cod_atual
        # Plano por escalões: o preço depende dos alunos, por isso factura sempre pelo plano (não há contrato fixo)
        if self.pacote_id and not self.facturar_por_pacote and self.pacote.escaloes:
            self.facturar_por_pacote = True
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = {*kwargs['update_fields'], 'facturar_por_pacote'}
        super().save(*args, **kwargs)
        try:
            from .services import garantir_anos_lectivos_escola
            garantir_anos_lectivos_escola(self)
        except Exception:
            pass

    def resolver_publicacao_notas(self, hoje=None):
        """
        Resolve a publicação activa de notas aos alunos.
        Retorna tupla: (publicacao_trimestre, permitir_visualizacao, modo_ativo, info_detalhe)
        """
        from django.utils import timezone
        if hoje is None:
            hoje = timezone.localdate()

        modo = (self.modo_publicacao_notas or 'MANUAL').upper()
        if modo == 'DATAS':
            # 1. Todos os Trimestres (I, II e III)
            if self.data_inicio_pub_todos:
                # Se não houver data_fim_pub_todos definida, a visualização vigora por tempo infinito a partir da data de início
                if self.data_inicio_pub_todos <= hoje and (not self.data_fim_pub_todos or hoje <= self.data_fim_pub_todos):
                    return 'TODOS', True, 'DATAS', {
                        'periodo': 'TODOS',
                        'inicio': str(self.data_inicio_pub_todos),
                        'fim': str(self.data_fim_pub_todos) if self.data_fim_pub_todos else 'Infinito',
                        'rotulo': 'Todos os Trimestres (I, II e III)'
                    }
            # 2. I e II Trimestre (1º e 2º Trimestre)
            if self.data_inicio_pub_t2 and self.data_fim_pub_t2:
                if self.data_inicio_pub_t2 <= hoje <= self.data_fim_pub_t2:
                    return '2_TRIMESTRE', True, 'DATAS', {
                        'periodo': '2_TRIMESTRE',
                        'inicio': str(self.data_inicio_pub_t2),
                        'fim': str(self.data_fim_pub_t2),
                        'rotulo': 'I e II Trimestre (1º e 2º Trimestre)'
                    }
            # 3. I Trimestre (Apenas 1º Trimestre)
            if self.data_inicio_pub_t1 and self.data_fim_pub_t1:
                if self.data_inicio_pub_t1 <= hoje <= self.data_fim_pub_t1:
                    return '1_TRIMESTRE', True, 'DATAS', {
                        'periodo': '1_TRIMESTRE',
                        'inicio': str(self.data_inicio_pub_t1),
                        'fim': str(self.data_fim_pub_t1),
                        'rotulo': 'I Trimestre (Apenas 1º Trimestre)'
                    }
            # Fora de qualquer intervalo programado
            return 'NENHUM', False, 'DATAS', {
                'periodo': 'NENHUM',
                'inicio': None,
                'fim': None,
                'rotulo': 'Fora do Período Programado'
            }

        # Modo MANUAL
        pub = self.publicacao_notas_trimestre or 'TODOS'
        ativa = bool(self.permitir_visualizacao_notas) and (pub != 'NENHUM')
        return pub if ativa else 'NENHUM', ativa, 'MANUAL', None

    def __str__(self):
        return f"{self.nome} [{self.codigo_escola or self.status}]"


def _invalidar_cache_pacotes(sender, instance, **kwargs):
    from .pacotes import limpar_cache_funcionalidades
    limpar_cache_funcionalidades()


def _facturar_pelos_alunos(sender, instance, **kwargs):
    # Um plano que passa a ter escalões muda a facturação das escolas que já o usam
    if instance.escaloes:
        Escola.todas.filter(pacote=instance, facturar_por_pacote=False).update(facturar_por_pacote=True)


models.signals.post_save.connect(_facturar_pelos_alunos, sender=Pacote, dispatch_uid='pacote_escaloes_factura')
models.signals.post_save.connect(_invalidar_cache_pacotes, sender=Pacote, dispatch_uid='cache_pacote_save')
models.signals.post_save.connect(_invalidar_cache_pacotes, sender=Escola, dispatch_uid='cache_escola_pacote_save')


class AssinaturaEscola(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey(Escola, on_delete=models.CASCADE, related_name='assinaturas')
    plano = models.ForeignKey(Plano, on_delete=models.CASCADE, related_name='assinaturas')
    data_inicio = models.DateTimeField(default=timezone.now)
    data_fim = models.DateTimeField()
    valor = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    status = models.CharField(max_length=20, default='ATIVA')  # ATIVA, PENDENTE, EXPIRADA, SUSPENSA
    metodo_pagamento = models.CharField(max_length=50, default='TRANSFERENCIA')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_assinaturas_escolas'
        indexes = [
            models.Index(fields=['escola']),
            models.Index(fields=['status']),
            models.Index(fields=['data_fim']),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(data_fim__gte=models.F('data_inicio')),
                name='check_assinatura_datas_coerentes'
            ),
            models.CheckConstraint(
                check=models.Q(valor__gte=0),
                name='check_assinatura_valor_positivo'
            ),
        ]

    def clean(self):
        from common.integrity import IntegrityRuleViolation
        if self.data_fim and self.data_inicio and self.data_fim < self.data_inicio:
            raise IntegrityRuleViolation("A data de término da assinatura não pode ser anterior à data de início.")
        if self.valor is not None and self.valor < 0:
            raise IntegrityRuleViolation("O valor da assinatura não pode ser negativo.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.escola.nome} - {self.plano.nome} ({self.status})"

class AnoLectivo(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey(Escola, on_delete=models.CASCADE, related_name='anos_lectivos')
    ano = models.CharField(max_length=10, db_index=True)
    descricao = models.CharField(max_length=100, blank=True)
    ativo = models.BooleanField(default=False)
    data_inicio = models.DateField(null=True, blank=True)
    data_fim = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_anos_lectivos'
        verbose_name = 'Ano Lectivo'
        verbose_name_plural = 'Anos Lectivos'
        ordering = ['-ano']
        constraints = [
            models.UniqueConstraint(fields=['escola', 'ano'], name='unique_escola_ano_lectivo')
        ]

    def save(self, *args, **kwargs):
        if not self.descricao:
            self.descricao = f"Ano Lectivo de {self.ano}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.descricao} ({'Activo' if self.ativo else 'Findo'})"


# =====================================================================
# 💳 MODELOS SAAS: PAGAMENTOS, ASSINATURAS E FATURAÇÃO AUTOMÁTICA
# =====================================================================

class SaasPlano(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=100, unique=True)
    descricao = models.TextField(blank=True, null=True)
    preco_mensal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), validators=[MinValueValidator(Decimal('0'))])
    limite_alunos = models.IntegerField(default=500, validators=[MinValueValidator(1)])
    limite_professores = models.IntegerField(default=50, validators=[MinValueValidator(1)])
    limites = models.JSONField(default=dict, blank=True)
    activo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_saas_planos'
        verbose_name = 'Plano SaaS'
        verbose_name_plural = 'Planos SaaS'

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        raise IntegrityError("Eliminação não permitida: planos e dados são invioláveis.")

    def __str__(self):
        return f"{self.nome} ({self.preco_mensal} MZN/mês)"


class SaasAssinatura(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instituicao = models.ForeignKey(Escola, on_delete=models.RESTRICT, related_name='saas_assinaturas')
    plano = models.ForeignKey(SaasPlano, on_delete=models.RESTRICT, related_name='assinaturas')
    periodicidade = models.CharField(
        max_length=20,
        default='mensal',
        choices=[('mensal', 'Mensal'), ('trimestral', 'Trimestral'), ('semestral', 'Semestral'), ('anual', 'Anual')]
    )
    modo_data_limite = models.CharField(
        max_length=20,
        default='automatico',
        choices=[('automatico', 'Automático'), ('dia_fixo', 'Dia Fixo'), ('manual', 'Manual')]
    )
    dia_limite = models.IntegerField(null=True, blank=True)
    dias_tolerancia = models.IntegerField(default=5)
    dias_ate_suspensao = models.IntegerField(default=15)
    data_bloqueio_manual = models.DateField(null=True, blank=True)
    # Nº de alunos indicado à mão: só vale quando a escola AINDA não tem alunos activos no sistema (havendo-os, conta o sistema).
    alunos_manual = models.PositiveIntegerField(null=True, blank=True)
    # Excepção negociada: até esta data a escola não passa a 'suspensa' (fica no máximo em modo restrito)
    suspensao_adiada_ate = models.DateField(null=True, blank=True)
    suspensao_adiada_motivo = models.TextField(blank=True, default='')
    multa_tipo = models.CharField(
        max_length=20,
        default='nenhuma',
        choices=[('nenhuma', 'Nenhuma'), ('fixo', 'Valor Fixo'), ('percentagem', 'Percentagem')]
    )
    multa_valor = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    estado = models.CharField(
        max_length=30,
        default='activa',
        choices=[
            ('teste', 'Teste'),
            ('activa', 'Activa'),
            ('fatura_pendente', 'Fatura Pendente'),
            ('em_atraso', 'Em Atraso'),
            ('restrita', 'Restrita'),
            ('suspensa', 'Suspensa'),
            ('cancelada', 'Cancelada')
        ]
    )
    data_inicio = models.DateTimeField(default=timezone.now)
    proxima_fatura_em = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_saas_assinaturas'
        verbose_name = 'Assinatura SaaS'
        verbose_name_plural = 'Assinaturas SaaS'
        indexes = [
            models.Index(fields=['instituicao']),
            models.Index(fields=['estado']),
            models.Index(fields=['proxima_fatura_em']),
        ]

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        raise IntegrityError("Eliminação não permitida: assinaturas e registos de acesso são invioláveis.")

    def __str__(self):
        return f"{self.instituicao.nome} - {self.plano.nome} [{self.estado}]"


class SaasFatura(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assinatura = models.ForeignKey(SaasAssinatura, on_delete=models.RESTRICT, related_name='faturas')
    instituicao = models.ForeignKey(Escola, on_delete=models.RESTRICT, related_name='saas_faturas')
    numero_fatura = models.CharField(max_length=50)
    periodo_inicio = models.DateField()
    periodo_fim = models.DateField()
    valor = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    multa_aplicada = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    valor_pago = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    data_abertura = models.DateField()
    data_limite = models.DateField()
    data_limite_manual = models.DateField(null=True, blank=True)
    estado = models.CharField(
        max_length=20,
        default='aberta',
        choices=[
            ('aberta', 'Aberta'),
            ('paga_parcial', 'Paga Parcial'),
            ('paga', 'Paga'),
            ('em_atraso', 'Em Atraso'),
            ('anulada', 'Anulada')
        ]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def data_limite_efectiva(self):
        from .saas_services import calcular_data_limite_efectiva_python
        return calcular_data_limite_efectiva_python(self)

    class Meta:
        db_table = 'sige_saas_faturas'
        verbose_name = 'Fatura SaaS'
        verbose_name_plural = 'Faturas SaaS'
        constraints = [
            models.UniqueConstraint(fields=['assinatura', 'periodo_inicio'], name='unique_saas_assinatura_periodo_inicio')
        ]
        indexes = [
            models.Index(fields=['instituicao']),
            models.Index(fields=['estado']),
            models.Index(fields=['data_limite']),
        ]

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        raise IntegrityError("Eliminação não permitida: faturas são permanentes e invioláveis.")

    @property
    def data_limite_efectiva(self):
        if self.data_limite_manual:
            return self.data_limite_manual
        ass = self.assinatura
        if ass.modo_data_limite == 'dia_fixo' and ass.dia_limite:
            import calendar
            ultimo_dia = calendar.monthrange(self.periodo_inicio.year, self.periodo_inicio.month)[1]
            return self.periodo_inicio.replace(day=min(ass.dia_limite, ultimo_dia))
        return self.data_limite

    def __str__(self):
        return f"{self.numero_fatura} - {self.instituicao.nome} ({self.valor} MZN) [{self.estado}]"


class SaasPagamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fatura = models.ForeignKey(SaasFatura, on_delete=models.RESTRICT, related_name='pagamentos')
    instituicao = models.ForeignKey(Escola, on_delete=models.RESTRICT, related_name='saas_pagamentos')
    metodo = models.CharField(
        max_length=50,
        choices=[
            ('M-Pesa', 'M-Pesa'),
            ('e-Mola', 'e-Mola'),
            ('transferencia_bancaria', 'Transferência Bancária'),
            ('numerario', 'Numerário')
        ]
    )
    referencia = models.CharField(max_length=100)
    valor = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    comprovativo_path = models.TextField(null=True, blank=True)
    comprovativo_url = models.TextField(null=True, blank=True)
    estado = models.CharField(
        max_length=20,
        default='enviado',
        choices=[
            ('enviado', 'Enviado'),
            ('confirmado', 'Confirmado'),
            ('rejeitado', 'Rejeitado')
        ]
    )
    confirmado_por = models.CharField(max_length=150, null=True, blank=True)
    confirmado_em = models.DateTimeField(null=True, blank=True)
    motivo_rejeicao = models.TextField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_saas_pagamentos'
        verbose_name = 'Pagamento SaaS'
        verbose_name_plural = 'Pagamentos SaaS'
        indexes = [
            models.Index(fields=['fatura']),
            models.Index(fields=['instituicao']),
            models.Index(fields=['estado']),
        ]

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        raise IntegrityError("Eliminação não permitida: registos de pagamento são invioláveis.")

    def __str__(self):
        return f"{self.metodo} - {self.referencia} ({self.valor} MZN) [{self.estado}]"


class SaasRotinaExecucao(models.Model):
    """Registo de cada execução da rotina diária SaaS (faturação, suspensão e reactivação automáticas)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    executada_em = models.DateTimeField(default=timezone.now, db_index=True)
    sucesso = models.BooleanField(default=True)
    faturas_geradas = models.IntegerField(default=0)
    alteracoes_estado = models.IntegerField(default=0)
    erro = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'sige_saas_rotina_execucoes'
        ordering = ['-executada_em']

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        raise IntegrityError('Eliminação não permitida: registos de execução são imutáveis.')


class SaasLogAssinatura(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instituicao = models.ForeignKey(Escola, on_delete=models.RESTRICT, related_name='saas_logs')
    assinatura = models.ForeignKey(SaasAssinatura, on_delete=models.RESTRICT, null=True, blank=True, related_name='logs')
    fatura = models.ForeignKey(SaasFatura, on_delete=models.RESTRICT, null=True, blank=True, related_name='logs')
    accao = models.CharField(max_length=100)
    estado_anterior = models.CharField(max_length=50, null=True, blank=True)
    estado_novo = models.CharField(max_length=50, null=True, blank=True)
    valor_anterior = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    valor_novo = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    feito_por = models.CharField(max_length=150, default='sistema')
    motivo = models.TextField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_saas_log_assinaturas'
        verbose_name = 'Log de Assinatura SaaS'
        verbose_name_plural = 'Logs de Assinaturas SaaS'
        indexes = [
            models.Index(fields=['instituicao']),
            models.Index(fields=['criado_em']),
        ]

    def delete(self, *args, **kwargs):
        from django.db import IntegrityError
        raise IntegrityError("Eliminação não permitida: registos de auditoria são imutáveis.")

    def __str__(self):
        return f"{self.instituicao.nome} - {self.accao} por {self.feito_por} em {self.criado_em}"


class SaasBloqueioPlano(models.Model):
    """
    Quantas vezes uma escola tentou usar uma funcionalidade que o plano não inclui (uma linha por escola e funcionalidade,
    com contador) e o pedido de mudança de plano que a Direcção possa ter feito. Alimenta os alarmes do Super Admin.
    Não guarda dados de alunos nem de utilizadores: só o nome de quem pediu.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    instituicao = models.ForeignKey(Escola, on_delete=models.CASCADE, related_name='bloqueios_plano')
    funcionalidade = models.CharField(max_length=60)
    total = models.PositiveIntegerField(default=0)
    primeira_em = models.DateTimeField(auto_now_add=True)
    ultima_em = models.DateTimeField(default=timezone.now)
    pedido_em = models.DateTimeField(null=True, blank=True)
    pedido_por = models.CharField(max_length=150, blank=True, default='')
    pedido_mensagem = models.TextField(blank=True, default='')
    pedido_tratado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'sige_saas_bloqueios_plano'
        unique_together = [('instituicao', 'funcionalidade')]
        indexes = [models.Index(fields=['ultima_em']), models.Index(fields=['pedido_em'])]

    def __str__(self):
        return f'{self.instituicao_id} · {self.funcionalidade} · {self.total}'


class SaasPrecoAlunos(models.Model):
    """Última mensalidade calculada pelos alunos activos (planos por escalões). Ver preco_alunos.py."""
    escola = models.OneToOneField(Escola, on_delete=models.CASCADE, related_name='preco_alunos')
    alunos = models.PositiveIntegerField(default=0)
    mensalidade = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    actualizado_em = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'sige_saas_preco_alunos'

    def __str__(self):
        return f'{self.escola_id} · {self.alunos} alunos · {self.mensalidade} MZN'


class SaasCoordenadasPagamento(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mpesa_numero = models.CharField(max_length=50, blank=True, default='')
    mpesa_titular = models.CharField(max_length=150, blank=True, default='')
    emola_numero = models.CharField(max_length=50, blank=True, default='')
    emola_titular = models.CharField(max_length=150, blank=True, default='')
    bim_conta = models.CharField(max_length=50, blank=True, default='')
    bim_nib = models.CharField(max_length=50, blank=True, default='')
    bim_titular = models.CharField(max_length=150, blank=True, default='')
    bci_conta = models.CharField(max_length=50, blank=True, default='')
    bci_nib = models.CharField(max_length=50, blank=True, default='')
    bci_titular = models.CharField(max_length=150, blank=True, default='')
    nuit_entidade = models.CharField(max_length=50, blank=True, default='')
    instrucoes_adicionais = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_saas_coordenadas'
        verbose_name = 'Coordenadas de Pagamento SaaS'
        verbose_name_plural = 'Coordenadas de Pagamento SaaS'

    @classmethod
    def get_singleton(cls):
        obj = cls.objects.first()
        if not obj:
            obj = cls.objects.create()
        return obj

    def __str__(self):
        return f"Coordenadas de Pagamento SaaS (Atualizado: {self.updated_at})"



class SaasWebhookToken(models.Model):
    """Credencial própria (revogável) para um telemóvel/serviço reencaminhar SMS de pagamento.

    Só serve para `POST /saas/webhook/sms/`; não dá acesso a mais nada. O valor em claro é mostrado
    uma única vez na criação: na base de dados guarda-se apenas o hash SHA-256.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=100)
    prefixo = models.CharField(max_length=12)
    token_hash = models.CharField(max_length=64, unique=True)
    criado_por = models.CharField(max_length=150, blank=True, default='')
    criado_em = models.DateTimeField(auto_now_add=True)
    revogado_em = models.DateTimeField(null=True, blank=True)
    ultimo_uso_em = models.DateTimeField(null=True, blank=True)
    usos = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'sige_saas_webhook_tokens'
        verbose_name = 'Token de Webhook SaaS'
        verbose_name_plural = 'Tokens de Webhook SaaS'
        ordering = ['-criado_em']

    @property
    def activo(self):
        return self.revogado_em is None

    def __str__(self):
        return f"{self.nome} ({self.prefixo}…)"


class AvisoSector(models.Model):
    """Pedido «Notificar»: quem ficou bloqueado avisa o sector que tem de fazer o cadastro (ver avisos.py)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='avisos_sector')
    sector = models.CharField(max_length=12)   # direccao | pedagogico | secretaria | financas | superadmin
    assunto = models.CharField(max_length=80)
    titulo = models.CharField(max_length=200)
    pagina = models.CharField(max_length=60, blank=True, default='')
    # Vazio = aviso automático do sistema (ex.: preço actualizado pelos alunos activos)
    remetente = models.ForeignKey('accounts.Usuario', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    remetente_nome = models.CharField(max_length=255)
    remetente_sector = models.CharField(max_length=60, blank=True, default='')
    criado_em = models.DateTimeField(default=timezone.now)
    atendido_em = models.DateTimeField(null=True, blank=True)
    atendido_por = models.CharField(max_length=255, blank=True, default='')

    class Meta:
        db_table = 'sige_avisos_sector'
        ordering = ['-criado_em']
        indexes = [models.Index(fields=['escola', 'sector', 'atendido_em'])]
