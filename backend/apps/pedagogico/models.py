import uuid

from django.db import models
from django.utils import timezone

TIPO_REGRA_CHOICES = [
    ('APROVACAO', 'Aprovação (classes com exame)'),
    ('TRANSICAO', 'Transição (classes sem exame)'),
    ('ADMISSAO_EXAME', 'Admissão ao exame'),
    ('JURI', 'Formação de júri por ciclo'),
]


class RegraPedagogica(models.Model):
    """Regra pedagógica definida pela Direcção Pedagógica (aprovação, transição, admissão ao exame, formação de júri).

    `classe` guarda a classe (ex.: «10ª Classe») ou, nas regras de júri, o ciclo («1_CICLO», «2_CICLO»);
    vazio = regra geral da escola. `config` é validado por `regras.validar_config`.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='regras_pedagogicas')
    ano_letivo = models.CharField(max_length=10)
    tipo = models.CharField(max_length=20, choices=TIPO_REGRA_CHOICES)
    classe = models.CharField(max_length=50, blank=True, default='')
    config = models.JSONField(default=dict, blank=True)
    atualizado_por = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_regras_pedagogicas'
        verbose_name = 'Regra Pedagógica'
        verbose_name_plural = 'Regras Pedagógicas'
        constraints = [
            models.UniqueConstraint(fields=['escola', 'ano_letivo', 'tipo', 'classe'], name='unique_regra_pedagogica'),
        ]
        indexes = [models.Index(fields=['escola', 'ano_letivo', 'tipo'])]

    def __str__(self):
        return f'{self.get_tipo_display()} · {self.classe or "geral"} · {self.ano_letivo}'


class DelegadoDisciplina(models.Model):
    """Delegado de Disciplina nomeado pela Direcção Pedagógica: coordena a disciplina (pelo nome) em toda a escola."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='delegados_disciplina')
    ano_letivo = models.CharField(max_length=10)
    professor = models.ForeignKey('professores.Professor', on_delete=models.CASCADE, related_name='delegacoes')
    disciplina_nome = models.CharField(max_length=150)
    nomeado_por = models.CharField(max_length=255, blank=True, default='')
    ESTADOS = [('PENDENTE_HOMOLOGACAO', 'A aguardar homologação'), ('HOMOLOGADO', 'Homologado')]
    estado = models.CharField(max_length=25, choices=ESTADOS, default='PENDENTE_HOMOLOGACAO')
    homologado_por = models.CharField(max_length=255, blank=True, default='')
    data_homologacao = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_delegados_disciplina'
        verbose_name = 'Delegado de Disciplina'
        verbose_name_plural = 'Delegados de Disciplina'
        constraints = [
            models.UniqueConstraint(fields=['escola', 'ano_letivo', 'disciplina_nome'], name='unique_delegado_por_disciplina'),
        ]

    def clean(self):
        from common.integrity import validar_integridade_tenant
        validar_integridade_tenant(self, professor=self.professor)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'Delegado de {self.disciplina_nome} · {self.professor_id}'


class DecisaoHomologacao(models.Model):
    """Registo permanente de cada homologação/aprovação (ou rejeição) feita pelo Director da Escola.

    Fica separado por sector de proveniência (Pedagógico, Secretaria, Finanças): o Director vê quantos e quais
    decidiu em cada sector e o sector que submeteu recebe a resposta (ver `homologacao.respostas`).
    """
    SECTORES = [('PEDAGOGICO', 'Sector Pedagógico'), ('SECRETARIA', 'Secretaria'), ('FINANCAS', 'Finanças')]
    DECISOES = [('HOMOLOGADO', 'Homologado / aprovado'), ('REJEITADO', 'Rejeitado')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='decisoes_homologacao')
    sector = models.CharField(max_length=20, choices=SECTORES)
    tipo = models.CharField(max_length=30)
    ref_id = models.CharField(max_length=80, blank=True, default='')
    titulo = models.CharField(max_length=255)
    detalhe = models.CharField(max_length=500, blank=True, default='')
    proposto_por = models.CharField(max_length=255, blank=True, default='')
    decisao = models.CharField(max_length=12, choices=DECISOES)
    decidido_por = models.CharField(max_length=255, blank=True, default='')
    motivo = models.TextField(blank=True, default='')
    decidido_em = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'sige_decisoes_homologacao'
        verbose_name = 'Decisão de Homologação'
        verbose_name_plural = 'Decisões de Homologação'
        ordering = ['-decidido_em']
        indexes = [models.Index(fields=['escola', 'sector', '-decidido_em'])]

    def __str__(self):
        return f'{self.get_decisao_display()} · {self.titulo}'


class VistoHomologacao(models.Model):
    """Até quando cada utilizador de um sector já viu as respostas do Director (as posteriores são «novas»)."""
    user = models.OneToOneField('accounts.Usuario', on_delete=models.CASCADE, related_name='visto_homologacao')
    visto_em = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'sige_visto_homologacao'
