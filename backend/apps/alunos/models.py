import uuid
import datetime
import logging
from django.db import models
from django.db.models.signals import pre_delete

from . import historico

logger = logging.getLogger(__name__)


def gerar_proxima_matricula(escola=None, ano_ingresso=None, classe=None, turma=None, area=None, aluno_id=None, numero=None, matricula_existente=None):
    from common.utils.geografia_mocambique import gerar_codigo_aluno_oficial
    return gerar_codigo_aluno_oficial(
        escola=escola,
        classe=classe,
        turma=turma,
        ano=ano_ingresso,
        area=area,
        aluno_id=aluno_id,
        numero=numero,
        matricula_existente=matricula_existente,
    )

class Aluno(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='alunos')
    turma = models.ForeignKey('turmas.Turma', on_delete=models.SET_NULL, null=True, blank=True, related_name='alunos')
    classe = models.CharField(max_length=50, blank=True, null=True)  # ex: 10ª Classe
    area = models.CharField(max_length=50, default='Geral', blank=True, null=True)  # ex: Geral, Ciências, Letras
    ano_ingresso = models.CharField(max_length=10, default='2026', blank=True, null=True)
    matricula = models.CharField(max_length=80, db_index=True)  # ex: 0101S0001.2026.00003.3
    nome = models.CharField(max_length=255)
    apelido = models.CharField(max_length=100, blank=True, null=True)
    data_nascimento = models.DateField()
    genero = models.CharField(max_length=10)  # M, F
    tipo_documento = models.CharField(max_length=100, default='Bilhete de Identidade')
    numero_documento = models.CharField(max_length=100, blank=True, null=True)
    nuit = models.CharField(max_length=50, blank=True, null=True)
    nacionalidade = models.CharField(max_length=100, default='Moçambicana')
    provincia = models.CharField(max_length=100, default='', blank=True)          # vazio = não registada
    distrito = models.CharField(max_length=100, default='', blank=True)
    pai = models.CharField(max_length=255, blank=True, null=True)
    mae = models.CharField(max_length=255, blank=True, null=True)
    nome_responsavel = models.CharField(max_length=255, blank=True, null=True)
    contato_responsavel = models.CharField(max_length=50, blank=True, null=True)
    email_responsavel = models.EmailField(blank=True, null=True)
    # Encarregado de Educação: parentesco (preenche o nome automaticamente), profissão e código de acesso ao Portal
    PARENTESCO_CHOICES = [('PAI', 'Pai'), ('MAE', 'Mãe'), ('PROPRIO', 'Eu próprio'), ('IRMAO', 'Irmão/Irmã'), ('TIO', 'Tio/Tia'),
                          ('SOBRINHO', 'Sobrinho/Sobrinha'), ('AVO', 'Avô/Avó'), ('OUTRO', 'Outro')]
    encarregado_parentesco = models.CharField(max_length=10, choices=PARENTESCO_CHOICES, blank=True, default='')
    encarregado_profissao = models.CharField(max_length=120, blank=True, default='')
    codigo_encarregado = models.CharField(max_length=100, blank=True, default='', db_index=True)
    status = models.CharField(max_length=20, default='ATIVO')  # ATIVO, INATIVO, TRANSFERIDO, EVADIDO

    # Dados recolhidos na matrícula para o Mapa Estatístico de Início do Ano
    ORFANDADE_CHOICES = [('NENHUMA', 'Não é órfão'), ('PAI', 'Órfão de pai'), ('MAE', 'Órfão de mãe'), ('AMBOS', 'Órfão de pai e mãe')]
    NEE_CHOICES = [
        ('DV', 'Deficiência visual'), ('DAU', 'Deficiência auditiva'), ('DFM', 'Deficiência física/motora'),
        ('DI', 'Deficiência intelectual (atraso mental)'),
        ('DAP', 'Dificuldades de aprendizagem'), ('ALB', 'Albinismo'), ('PC', 'Problemas comportamentais'),
        ('OUTRA', 'Outra necessidade educativa especial'),
    ]
    TRANSPORTE_CHOICES = [
        ('A_PE', 'A pé'), ('BICICLETA', 'Bicicleta'), ('MOTORIZADA', 'Motorizada'),
        ('TRANSPORTE_PUBLICO', 'Transporte público (chapa/machimbombo)'), ('CARRO', 'Carro particular'), ('OUTRO', 'Outro'),
    ]
    TEMPO_CHOICES = [
        ('ATE_30', 'Até 30 minutos'), ('DE_30_A_60', 'De 30 a 60 minutos'),
        ('DE_60_A_90', 'De 60 a 90 minutos'), ('MAIS_90', 'Mais de 90 minutos'),
    ]
    orfandade = models.CharField(max_length=10, choices=ORFANDADE_CHOICES, default='NENHUMA', blank=True)
    necessidade_especial = models.CharField(max_length=10, choices=NEE_CHOICES, blank=True, default='')
    meio_transporte = models.CharField(max_length=20, choices=TRANSPORTE_CHOICES, blank=True, default='')
    tempo_casa_escola = models.CharField(max_length=12, choices=TEMPO_CHOICES, blank=True, default='')
    local_residencia = models.CharField(max_length=120, blank=True, default='')

    # Repetência: o repetente frequenta só as disciplinas indicadas [{id, nome, codigo}], na classe em que foram escolhidas
    repetente = models.BooleanField(default=False)
    repetencia_classe = models.CharField(max_length=50, blank=True, default='')
    disciplinas_inscritas = models.JSONField(default=list, blank=True)

    # Percurso anterior e documentação do processo individual entregue na matrícula
    DOCUMENTOS_PROCESSO = [
        ('BI', 'BI'), ('PASSAPORTE', 'Passaporte'), ('DIRE', 'DIRE'), ('CERTIDAO_NASCIMENTO', 'Certidão de Nascimento'),
        ('BOLETIM_NASCIMENTO', 'Boletim de Nascimento'), ('CEDULA', 'Cédula Pessoal'),
        ('CERTIFICADO_ANTERIOR', 'Certificado da classe anterior'),
    ]
    ultima_escola = models.CharField(max_length=150, blank=True, default='')
    ultima_escola_ano = models.CharField(max_length=4, blank=True, default='')
    documentos_processo = models.JSONField(default=list, blank=True)  # vazio = não entregou
    foto_base64 = models.TextField(blank=True, default='')  # fotografia meio corpo (opcional)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_alunos'
        verbose_name = 'Aluno'
        verbose_name_plural = 'Alunos'
        indexes = [
            models.Index(fields=['escola']),
            models.Index(fields=['turma']),
            models.Index(fields=['classe']),
            models.Index(fields=['area']),
            models.Index(fields=['ano_ingresso']),
            models.Index(fields=['matricula']),
            models.Index(fields=['status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['escola', 'matricula'],
                name='unique_aluno_escola_matricula'
            ),
        ]

    def clean(self):
        super().clean()
        from common.integrity import validar_integridade_tenant, IntegrityRuleViolation
        from common.utils.geografia_mocambique import codigo_ja_existe_globalmente
        if self.turma:
            validar_integridade_tenant(self, turma=self.turma)
        if self.matricula and codigo_ja_existe_globalmente(self.matricula, exclude_aluno_id=self.id):
            raise IntegrityRuleViolation(
                f"O código de aluno/matrícula '{self.matricula}' já está em uso ou coincide com o código de um funcionário ou outro aluno."
            )

    def save(self, *args, **kwargs):
        if not self.ano_ingresso:
            if self.turma and getattr(self.turma, 'ano_letivo', None):
                self.ano_ingresso = self.turma.ano_letivo
            elif self.escola and getattr(self.escola, 'ano_letivo_ativo', None):
                self.ano_ingresso = self.escola.ano_letivo_ativo
            else:
                self.ano_ingresso = str(datetime.date.today().year)

        if self.turma and getattr(self.turma, 'grau_ano', None):
            self.classe = self.turma.grau_ano

        # Secção / Área: nunca se adivinha (ver apps.alunos.area); '' = por definir
        from .area import area_certa
        self.area = area_certa(self.escola, self.classe, self.area, self.turma)

        # Código do Aluno (documentos): codigo_escola.ano_ingresso.sequencial.Luhn. É permanente (não muda com classe,
        # turma ou área): só se gera quando falta, está fora do formato ou pertence a outra escola.
        from common.utils.geografia_mocambique import gerar_codigo_aluno_oficial
        self.matricula = gerar_codigo_aluno_oficial(
            escola=self.escola,
            ano=self.ano_ingresso,
            aluno_id=self.id,
            matricula_existente=self.matricula,
        )

        self.full_clean()
        campos = kwargs.get('update_fields')
        sem_colocacao = campos is not None and not {'classe', 'area', 'turma', 'turma_id'} & set(campos)
        guardado = None if self._state.adding or sem_colocacao else type(self).objects.filter(pk=self.pk).values(
            'classe', 'area', 'turma_id', 'turma__nome').first()
        super().save(*args, **kwargs)
        if guardado:
            historico.registar_se_mudou(self, historico.retrato(
                guardado['classe'], guardado['area'], guardado['turma_id'], guardado['turma__nome']))

        # Sincronizar conta de acesso (Usuario) do aluno com o código oficial (senha inicial = repetir o código)
        try:
            from apps.accounts.models import Usuario
            nome_completo = f"{self.nome} {self.apelido or ''}".strip()
            from common.utils.codigo_utilizador import codigo_de_entrada
            curto = codigo_de_entrada(self.matricula)   # a entrada usa o código curto
            u = Usuario.objects.filter(aluno_id=self.id, role='ALUNO').first()
            if not u:
                email_cand = f"aluno.{str(self.id)[:8].lower()}@sige.edu.mz"
                Usuario.objects.create_user(
                    email=email_cand,
                    password=curto,
                    nome=nome_completo,
                    role='ALUNO',
                    escola=self.escola,
                    telefone=self.contato_responsavel or '',
                    aluno_id=self.id,
                    codigo_acesso=curto,
                    senha_redefinida=False,
                )
            else:
                changed = False
                if u.codigo_acesso != curto:
                    u.codigo_acesso = curto
                    if not u.senha_redefinida:
                        from common.utils.senha_inicial import garantir_senha_inicial
                        garantir_senha_inicial(u)
                    changed = True
                if u.escola_id != self.escola_id:
                    u.escola = self.escola
                    changed = True
                if changed:
                    u.save()
        except Exception:
            # Não impede a matrícula, mas fica registado: sem conta o aluno não consegue entrar.
            logger.exception('Falha ao criar/actualizar a conta de acesso do aluno %s', self.id)

        # Código do Encarregado de Educação (dá acesso ao Portal do educando)
        try:
            from .encarregado import sincronizar_encarregado
            sincronizar_encarregado(self)
        except Exception:
            logger.exception('Falha ao sincronizar a conta do encarregado do aluno %s', self.id)

    @property
    def nome_completo(self):
        nome = (self.nome or '').strip()
        apelido = (self.apelido or '').strip()
        if not apelido:
            return nome
        if not nome:
            return apelido
        if nome.lower().endswith(apelido.lower()):
            return nome
        return f"{nome} {apelido}"

    def __str__(self):
        return f"{self.nome} ({self.matricula})"


# Eliminar uma turma deixa os alunos sem turma sem passar pelo save(): fica registado aqui
pre_delete.connect(historico.registar_turma_eliminada, sender='turmas.Turma')

class PresencaAluno(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='presencas_alunos')
    aluno = models.ForeignKey(Aluno, on_delete=models.CASCADE, related_name='presencas')
    turma = models.ForeignKey('turmas.Turma', on_delete=models.CASCADE, related_name='presencas_alunos')
    disciplina = models.ForeignKey('disciplinas.Disciplina', on_delete=models.CASCADE, null=True, blank=True, related_name='presencas_alunos')
    professor = models.ForeignKey('professores.Professor', on_delete=models.SET_NULL, null=True, blank=True, related_name='presencas_registadas')
    data = models.DateField(db_index=True)
    STATUS_CHOICES = [
        ('PRESENTE', 'Presente'),
        ('FALTA_JUSTIFICADA', 'Falta Justificada'),
        ('FALTA_INJUSTIFICADA', 'Falta Injustificada'),
        ('ATRASO', 'Atraso'),
    ]
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default='PRESENTE')
    # Nº de aulas do tempo lectivo: 1 = aula simples (1 falta); 2 = aula dupla (2 faltas por cada ausência)
    aulas = models.PositiveSmallIntegerField(default=1, choices=[(1, 'Aula simples (1)'), (2, 'Aula dupla (2)')])
    # Faltas (de `aulas`) já justificadas: 0..aulas. Reduz as faltas efectivas do aluno.
    aulas_justificadas = models.PositiveSmallIntegerField(default=0)
    observacao = models.CharField(max_length=255, blank=True, default='')
    registado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True)
    # Justificação posterior (secretaria/direcção) de uma falta injustificada
    justificacao = models.CharField(max_length=255, blank=True, default='')
    justificada_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    justificada_em = models.DateTimeField(null=True, blank=True)
    # Pedido de justificação feito pelo aluno/encarregado; a decisão é da secretaria/direcção
    pedido_justificacao = models.CharField(max_length=255, blank=True, default='')
    pedido_justificacao_em = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_presencas_alunos'
        verbose_name = 'Presença de Aluno'
        verbose_name_plural = 'Presenças de Alunos'
        indexes = [
            models.Index(fields=['escola', 'turma', 'data']),
            models.Index(fields=['aluno', 'data']),
            models.Index(fields=['status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['aluno', 'turma', 'disciplina', 'data'],
                name='unique_presenca_aluno_turma_disciplina_data'
            )
        ]

    def __str__(self):
        return f'{self.aluno.nome} - {self.data} - {self.status}'

    @property
    def eh_falta(self):
        return self.status in ('FALTA_JUSTIFICADA', 'FALTA_INJUSTIFICADA')

    @property
    def faltas_brutas(self):
        """Aula simples = 1 falta; aula dupla = 2 faltas (automático)."""
        return (self.aulas or 1) if self.eh_falta else 0

    @property
    def faltas_efectivas(self):
        return max(self.faltas_brutas - (self.aulas_justificadas or 0), 0)


class JustificacaoFalta(models.Model):
    """Registo auditável de uma justificação de N faltas de um aluno numa disciplina/trimestre.
    `alocacao` guarda quantas faltas foram abatidas em cada presença ({presenca_id: n}) para poder anular."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='justificacoes_faltas')
    aluno = models.ForeignKey(Aluno, on_delete=models.CASCADE, related_name='justificacoes_faltas')
    disciplina = models.ForeignKey('disciplinas.Disciplina', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    trimestre = models.PositiveSmallIntegerField()
    quantidade = models.PositiveSmallIntegerField()
    motivo = models.CharField(max_length=255)
    alocacao = models.JSONField(default=dict)
    justificada_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    anulada = models.BooleanField(default=False)
    anulada_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    anulada_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'sige_justificacoes_faltas'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['escola', 'aluno'])]


class TransferenciaAnulacao(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='transferencias_anulacoes')
    aluno = models.ForeignKey(Aluno, on_delete=models.CASCADE, related_name='transferencias_anulacoes')
    TIPO_CHOICES = [
        ('TRANSFERENCIA_SAIDA', 'Transferência de Saída'),
        ('TRANSFERENCIA_ENTRADA', 'Transferência de Entrada'),
        ('ANULACAO_MATRICULA', 'Anulação de Matrícula'),
    ]
    tipo = models.CharField(max_length=30, choices=TIPO_CHOICES)
    escola_origem_destino = models.CharField(max_length=255, blank=True, default='')
    motivo = models.TextField()
    guia_numero = models.CharField(max_length=100, blank=True, default='')
    STATUS_CHOICES = [
        ('PENDENTE', 'Pendente de Aprovação'),
        ('APROVADO', 'Aprovado pelo Director'),
        ('REJEITADO', 'Rejeitado'),
        ('CANCELADO', 'Cancelado'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDENTE')
    solicitado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, related_name='solicitacoes_transferencia')
    aprovado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='aprovacoes_transferencia')
    data_solicitacao = models.DateField(auto_now_add=True)
    data_aprovacao = models.DateTimeField(null=True, blank=True)
    observacoes = models.TextField(blank=True, default='')

    MOTIVO_CATEGORIA_CHOICES = [
        ('MUDANCA_RESIDENCIA', 'Mudança de residência'),
        ('DESISTENCIA', 'Desistência'),
        ('FALTA_ASSIDUIDADE', 'Falta de assiduidade'),
        ('PEDIDO_ENCARREGADO', 'Pedido do encarregado de educação'),
        ('OUTRO', 'Outro'),
    ]
    motivo_categoria = models.CharField(max_length=30, choices=MOTIVO_CATEGORIA_CHOICES, default='OUTRO')
    # Retrato do aluno no momento do pedido (a turma pode mudar depois da aprovação).
    classe_snapshot = models.CharField(max_length=50, blank=True, default='')
    turma_snapshot = models.CharField(max_length=100, blank=True, default='')
    ano_letivo_snapshot = models.CharField(max_length=10, blank=True, default='')
    # Estado do aluno antes do processo, para repor em caso de rejeição/cancelamento (transferência de entrada).
    estado_anterior_aluno = models.CharField(max_length=20, blank=True, default='')
    # Quitação: {'biblioteca': bool, 'material': bool, 'documentos': bool}; a das propinas é calculada dos pagamentos reais.
    quitacao = models.JSONField(default=dict, blank=True)
    quitacao_dispensada = models.BooleanField(default=False)
    quitacao_justificacao = models.TextField(blank=True, default='')
    # Rejeição / cancelamento
    motivo_rejeicao = models.TextField(blank=True, default='')
    rejeitado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='rejeicoes_transferencia')
    data_rejeicao = models.DateTimeField(null=True, blank=True)
    # Documento oficial
    numero_sequencial = models.PositiveIntegerField(null=True, blank=True)
    ano_guia = models.CharField(max_length=4, blank=True, default='')
    codigo_verificacao = models.CharField(max_length=24, blank=True, default='', db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_transferencias_anulacoes'
        verbose_name = 'Transferência / Anulação'
        verbose_name_plural = 'Transferências e Anulações'
        indexes = [
            models.Index(fields=['escola', 'tipo']),
            models.Index(fields=['aluno']),
            models.Index(fields=['status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['escola', 'ano_guia', 'numero_sequencial'],
                condition=models.Q(numero_sequencial__isnull=False),
                name='unique_guia_transferencia_escola_ano_numero',
            ),
        ]

    def __str__(self):
        return f'{self.tipo}: {self.aluno.nome} ({self.status})'

    @property
    def numero_guia_oficial(self):
        if not self.numero_sequencial:
            return ''
        prefixo = 'DA' if self.tipo == 'ANULACAO_MATRICULA' else 'GT'
        return f'{prefixo}-{self.ano_guia}-{self.numero_sequencial:04d}'


class PedidoInscricao(models.Model):
    """Pedido de auto-inscrição enviado no portal público. Não é um aluno: a matrícula, o código de acesso e a conta só
    nascem quando a Secretaria (ou a Direcção) o aprova."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='pedidos_inscricao')
    referencia = models.CharField(max_length=12, unique=True)   # entregue ao candidato para consultar o estado
    ano_letivo = models.CharField(max_length=10)
    classe = models.CharField(max_length=50)
    area = models.CharField(max_length=50, blank=True, default='')
    TURNO_CHOICES = [('MANHA', 'Manhã'), ('TARDE', 'Tarde'), ('NOITE', 'Noite')]
    turno = models.CharField(max_length=10, choices=TURNO_CHOICES, default='MANHA')

    nome = models.CharField(max_length=255)
    apelido = models.CharField(max_length=100)
    genero = models.CharField(max_length=1)
    data_nascimento = models.DateField()
    tipo_documento = models.CharField(max_length=100)
    numero_documento = models.CharField(max_length=40)
    nuit = models.CharField(max_length=9, blank=True, default='')
    pai = models.CharField(max_length=255, blank=True, default='')
    mae = models.CharField(max_length=255, blank=True, default='')
    nome_responsavel = models.CharField(max_length=255)
    contato_responsavel = models.CharField(max_length=20)

    # Pagamento da taxa: o candidato escolhe pagar à distância ou na escola; a matrícula só se confirma depois de
    # as Finanças (ou a Direcção) verificarem o pagamento.
    FORMA_CHOICES = [('ONLINE', 'Online'), ('PRESENCIAL', 'Presencial')]
    forma_pagamento = models.CharField(max_length=10, choices=FORMA_CHOICES, default='PRESENCIAL')
    valor_taxa = models.DecimalField(max_digits=12, decimal_places=2, default=0)   # o que vigorava ao pedir
    pagamento_metodo = models.CharField(max_length=20, blank=True, default='')     # MPESA, EMOLA, TRANSFERENCIA, POS, NUMERARIO
    pagamento_referencia = models.CharField(max_length=100, blank=True, default='')
    multas = models.JSONField(default=list, blank=True)             # escalões em vigor quando o pedido foi feito
    pagamento_data = models.DateField(null=True, blank=True)        # dia em que se pagou (decide a multa)
    multa_percentual = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    valor_pago = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    pagamento_confirmado_em = models.DateTimeField(null=True, blank=True)
    pagamento_confirmado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    ESTADO_CHOICES = [('PENDENTE', 'Pendente'), ('APROVADO', 'Aprovado'), ('REJEITADO', 'Rejeitado')]
    estado = models.CharField(max_length=10, choices=ESTADO_CHOICES, default='PENDENTE')
    motivo_rejeicao = models.CharField(max_length=255, blank=True, default='')
    aluno = models.ForeignKey(Aluno, on_delete=models.SET_NULL, null=True, blank=True, related_name='pedidos_inscricao')
    decidido_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    decidido_em = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_pedidos_inscricao'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['escola', 'ano_letivo', 'estado'])]
        constraints = [
            # Um só pedido por decidir por documento, escola e ano.
            models.UniqueConstraint(fields=['escola', 'ano_letivo', 'numero_documento'],
                                    condition=models.Q(estado='PENDENTE'), name='unique_pedido_pendente_documento'),
        ]

    def __str__(self):
        return f'{self.referencia} - {self.nome} {self.apelido} ({self.estado})'


def _caminho_anexo_transferencia(instance, filename):
    import os
    ext = os.path.splitext(filename)[1].lower()
    return f'transferencias/{instance.transferencia_id}/{uuid.uuid4().hex}{ext}'


class AnexoTransferencia(models.Model):
    """Documento anexo a um processo (pedido do encarregado, guia da outra escola)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transferencia = models.ForeignKey(TransferenciaAnulacao, on_delete=models.CASCADE, related_name='anexos')
    ficheiro = models.FileField(upload_to=_caminho_anexo_transferencia, max_length=255)
    nome_original = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100, blank=True, default='')
    tamanho = models.PositiveIntegerField(default=0)
    carregado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_transferencias_anexos'
        ordering = ['created_at']
