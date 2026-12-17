import uuid
from django.db import models
from django.core.validators import MinValueValidator

class Professor(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='professores')
    codigo = models.CharField(max_length=50, blank=True, null=True, db_index=True)  # Código fixo (ex: 0101S0001-2026-00002-5)
    nome = models.CharField(max_length=255)
    apelido = models.CharField(max_length=100, blank=True, null=True)
    genero = models.CharField(max_length=10, default='M')
    email = models.EmailField()
    telefone = models.CharField(max_length=50, blank=True, null=True)
    tipo_documento = models.CharField(max_length=100, default='Bilhete de Identidade')
    numero_documento = models.CharField(max_length=100, blank=True, null=True)
    nuit = models.CharField(max_length=50, blank=True, null=True)
    nacionalidade = models.CharField(max_length=100, default='Moçambicana')
    provincia = models.CharField(max_length=100, default='Maputo')
    distrito = models.CharField(max_length=100, default='Cidade de Maputo')
    carreira = models.CharField(max_length=100, default='DN1')
    especialidade = models.CharField(max_length=100)
    # Ficha pessoal (mesma lógica dos funcionários da Secretaria; a «categoria» do professor é a carreira)
    data_nascimento = models.DateField(null=True, blank=True)
    naturalidade = models.CharField(max_length=120, blank=True, default='')
    nome_pai = models.CharField(max_length=255, blank=True, default='')
    nome_mae = models.CharField(max_length=255, blank=True, default='')
    area_formacao = models.CharField(max_length=150, blank=True, default='')
    deficiencia = models.CharField(max_length=100, blank=True, default='')
    foto_base64 = models.TextField(blank=True, default='')
    naturalidade_provincia = models.CharField(max_length=100, blank=True, default='')
    documento_validade = models.DateField(null=True, blank=True)
    documento_local_emissao = models.CharField(max_length=120, blank=True, default='')
    estado_civil = models.CharField(max_length=30, blank=True, default='')
    habilitacoes = models.CharField(max_length=100, blank=True, default='')
    data_admissao = models.DateField(null=True, blank=True)
    morada = models.CharField(max_length=255, blank=True, default='')
    numero_inss = models.CharField(max_length=30, blank=True, default='')
    contacto_emergencia = models.CharField(max_length=255, blank=True, default='')
    carga_horaria_semanal = models.IntegerField(default=20, validators=[MinValueValidator(1)])
    carga_maxima_por_classe = models.JSONField(default=dict, blank=True, null=True)
    ativo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_professores'
        verbose_name = 'Professor'
        verbose_name_plural = 'Professores'
        indexes = [
            models.Index(fields=['escola']),
            models.Index(fields=['email']),
            models.Index(fields=['codigo']),
        ]

    def clean(self):
        super().clean()
        from common.integrity import IntegrityRuleViolation
        from common.utils.geografia_mocambique import codigo_ja_existe_globalmente
        if self.codigo and codigo_ja_existe_globalmente(self.codigo, exclude_prof_id=self.id):
            raise IntegrityRuleViolation(
                f"O código de funcionário/professor '{self.codigo}' já está em uso ou coincide com o código de um aluno ou outro funcionário."
            )

    def save(self, *args, **kwargs):
        # O código do Professor é FIXO: só é gerado uma única vez no registo (ou se estiver vazio)
        from common.utils.codigo_utilizador import codigo_valido
        if not codigo_valido(self.codigo, getattr(self.escola, 'codigo_escola', None)):
            from common.utils.geografia_mocambique import gerar_codigo_fixo_professor
            self.codigo = gerar_codigo_fixo_professor(self.escola, exclude_prof_id=self.id)
        self.full_clean()
        super().save(*args, **kwargs)

        # Sincronizar conta de acesso (Usuario) com o código fixo do professor
        try:
            from apps.accounts.models import Usuario
            nome_completo = f"{self.nome} {self.apelido or ''}".strip()
            # Só reaproveita contas já ligadas a este professor, ou contas do MESMO
            # perfil (PROFESSOR) com o mesmo e-mail. Nunca "sequestra" a conta de um
            # Superadmin/Director/etc. que partilhe o e-mail: nesse caso cria conta própria.
            u = Usuario.objects.filter(professor_id=self.id, role='PROFESSOR').first()
            if not u and self.email:
                u = Usuario.objects.filter(
                    email__iexact=self.email, role='PROFESSOR', escola_id=self.escola_id,
                ).first()
            if not u:
                email_cand = (self.email or '').strip().lower()
                if not email_cand or Usuario.objects.filter(email__iexact=email_cand).exists():
                    slug_c = (self.codigo or str(self.id)[:8]).lower().replace('.', '_')
                    email_cand = f"{slug_c}@sige.edu.mz"
                Usuario.objects.create_user(
                    email=email_cand,
                    password=self.codigo,
                    nome=nome_completo,
                    role='PROFESSOR',
                    escola=self.escola,
                    telefone=self.telefone or '',
                    professor_id=self.id,
                    codigo_acesso=self.codigo,
                    senha_redefinida=False,
                )
            else:
                changed = False
                if u.professor_id != self.id:
                    u.professor_id = self.id
                    changed = True
                if u.codigo_acesso != self.codigo:
                    u.codigo_acesso = self.codigo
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
            pass

    def __str__(self):
        return f"{self.nome} [{self.codigo or self.especialidade}]"

class AlocacaoDocente(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='alocacoes')
    professor = models.ForeignKey(Professor, on_delete=models.CASCADE, related_name='alocacoes')
    disciplina = models.ForeignKey('disciplinas.Disciplina', on_delete=models.CASCADE, related_name='alocacoes')
    turma = models.ForeignKey('turmas.Turma', on_delete=models.CASCADE, related_name='alocacoes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_professor_disciplina_turma'
        verbose_name = 'Alocação Docente'
        verbose_name_plural = 'Alocações Docentes'
        indexes = [
            models.Index(fields=['escola']),
            models.Index(fields=['professor']),
            models.Index(fields=['disciplina']),
            models.Index(fields=['turma']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['escola', 'professor', 'disciplina', 'turma'],
                name='unique_alocacao_docente_disciplina_turma'
            ),
        ]

    def clean(self):
        from common.integrity import validar_integridade_tenant
        validar_integridade_tenant(self, professor=self.professor, disciplina=self.disciplina, turma=self.turma)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)
