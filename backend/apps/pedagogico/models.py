import uuid

from django.db import models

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
