import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager

class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('O email é obrigatório.')
        email = self.normalize_email(email)
        extra_fields.setdefault('username', email)
        extra_fields.setdefault('nome', extra_fields.get('first_name') or (email.split('@')[0].replace('.', ' ').title() if email else 'Utilizador'))
        codigo_acesso = extra_fields.get('codigo_acesso')
        user = self.model(email=email, **extra_fields)
        cod = str(codigo_acesso or '').strip()
        if password and not (cod and str(password).strip() == cod):
            user.set_password(password)
        elif cod:
            # Senha inicial = a repetição do código foi pedida (ou nada): usa a regra nova (aluno: data de
            # nascimento; restantes: telefone). Sem esse dado, mantém o código.
            from common.utils.senha_inicial import definir_senha_inicial
            definir_senha_inicial(user)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        # Conta criada sem senha: o código oficial só nasce no save(); a conta fica com a senha inicial do seu perfil
        # (Direcção: aleatória; restantes: telefone ou, sem ele, o código).
        if not password and not cod and user.codigo_acesso and user.escola_id and not user.has_usable_password():
            from common.utils.senha_inicial import definir_senha_inicial
            definir_senha_inicial(user)
            user.save(using=self._db, update_fields=['password'])
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', 'SUPERADMIN')
        return self.create_user(email, password, **extra_fields)

class Usuario(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    nome = models.CharField(max_length=255)
    
    ROLE_CHOICES = [
        ('SUPERADMIN', 'Super Administrador do SaaS'),
        ('ADMIN_ESCOLA', 'Administrador da Escola'),
        ('DIRECTOR_ESCOLA', 'Director de Escola'),
        ('DAP', 'Director Adjunto Pedagógico (DAP)'),
        ('CHEFE_SECRETARIA', 'Chefe de Secretaria'),
        ('SECRETARIA', 'Secretaria'),
        ('PROFESSOR', 'Professor'),
        ('ALUNO', 'Aluno'),
        ('ENCARREGADO', 'Encarregado de Educação'),
        ('FINANCEIRO', 'Financeiro'),
        ('DOCENTE_PLANOS', 'Docente (só Planos de Aula)'),
    ]
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, default='ADMIN_ESCOLA')
    escola = models.ForeignKey(
        'tenants.Escola',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='usuarios'
    )
    ativo = models.BooleanField(default=True)
    telefone = models.CharField(max_length=50, blank=True, null=True)
    avatar_url = models.URLField(blank=True, null=True)
    aluno_id = models.UUIDField(null=True, blank=True)
    professor_id = models.UUIDField(null=True, blank=True)
    codigo_acesso = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    senha_redefinida = models.BooleanField(default=False)
    # Cópia CIFRADA da senha inicial aleatória, só para a Direcção/Super Admin a entregarem a quem ainda não entrou.
    # Apaga-se sozinha quando o utilizador escolhe a sua (ver save). Nunca é serializada. Ver common/utils/senha_inicial.py
    senha_inicial_cifrada = models.TextField(blank=True, default='')
    # Cópia CIFRADA da senha actual (a escolhida pela pessoa), só para o Super Admin a recuperar se ela a esquecer
    # (v2.9.219, decisão do dono do sistema). Nunca é serializada; contas SUPERADMIN nunca a guardam.
    senha_visivel_cifrada = models.TextField(blank=True, default='')
    # Função do funcionário na Secretaria (Chefe da Secretaria, Administrativo, ...); vazio nos outros perfis.
    funcao = models.CharField(max_length=80, blank=True, default='')
    # Ficha pessoal do funcionário (ver common/utils/ficha_pessoal.py)
    genero = models.CharField(max_length=1, blank=True, default='')
    data_nascimento = models.DateField(null=True, blank=True)
    naturalidade = models.CharField(max_length=120, blank=True, default='')
    nome_pai = models.CharField(max_length=255, blank=True, default='')
    nome_mae = models.CharField(max_length=255, blank=True, default='')
    categoria = models.CharField(max_length=100, blank=True, default='')
    area_formacao = models.CharField(max_length=150, blank=True, default='')
    nuit = models.CharField(max_length=9, blank=True, default='')
    deficiencia = models.CharField(max_length=100, blank=True, default='')
    foto_base64 = models.TextField(blank=True, default='')
    # A «naturalidade» guarda o distrito; a província fica aqui
    naturalidade_provincia = models.CharField(max_length=100, blank=True, default='')
    tipo_documento = models.CharField(max_length=100, blank=True, default='')
    numero_documento = models.CharField(max_length=100, blank=True, default='')
    documento_validade = models.DateField(null=True, blank=True)
    documento_local_emissao = models.CharField(max_length=120, blank=True, default='')
    # Dados adicionais (opcionais)
    estado_civil = models.CharField(max_length=30, blank=True, default='')
    habilitacoes = models.CharField(max_length=100, blank=True, default='')
    data_admissao = models.DateField(null=True, blank=True)
    morada = models.CharField(max_length=255, blank=True, default='')
    numero_inss = models.CharField(max_length=30, blank=True, default='')
    contacto_emergencia = models.CharField(max_length=255, blank=True, default='')

    # Autenticação de dois factores (TOTP). O segredo nunca é serializado para a API.
    totp_secret = models.CharField(max_length=64, blank=True, default='')
    totp_ativo = models.BooleanField(default=False)
    totp_ultimo_passo = models.BigIntegerField(null=True, blank=True)
    totp_codigos_recuperacao = models.JSONField(default=list, blank=True)  # hashes SHA-256

    username = models.CharField(max_length=150, unique=True, blank=True)

    objects = UsuarioManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['nome']

    def clean(self):
        super().clean()
        from common.integrity import IntegrityRuleViolation
        from common.utils.geografia_mocambique import codigo_ja_existe_globalmente
        if self.codigo_acesso:
            if codigo_ja_existe_globalmente(
                self.codigo_acesso,
                exclude_usuario_id=self.id,
                exclude_aluno_id=self.aluno_id,
                exclude_prof_id=self.professor_id,
            ):
                raise IntegrityRuleViolation(
                    f"O código de acesso '{self.codigo_acesso}' já está atribuído a outro utilizador, aluno ou funcionário no sistema."
                )

    def set_password(self, raw_password):
        super().set_password(raw_password)
        # Guarda a cópia cifrada da senha actual para o Super Admin (nunca a do próprio Super Admin).
        if raw_password and self.role != 'SUPERADMIN' and not self.is_superuser:
            from common.utils.senha_inicial import cifrar_visivel
            self.senha_visivel_cifrada = cifrar_visivel(str(raw_password))
        else:
            self.senha_visivel_cifrada = ''

    def set_unusable_password(self):
        super().set_unusable_password()
        self.senha_visivel_cifrada = ''

    # Perfis de funcionário sem cadastro próprio (aluno/professor/encarregado têm o código no seu registo)
    PERFIS_COM_CODIGO_AUTOMATICO = ('ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA', 'FINANCEIRO')

    def save(self, *args, **kwargs):
        if not self.username and self.email:
            self.username = self.email
        # Todo o funcionário de uma escola tem código oficial: codigo_escola-ano-sequencial-Luhn
        if not self.codigo_acesso and self.escola_id and self.role in self.PERFIS_COM_CODIGO_AUTOMATICO:
            from common.utils.codigo_utilizador import gerar_codigo_utilizador, prefixo_do_perfil
            self.codigo_acesso = gerar_codigo_utilizador(
                self.escola, exclude_usuario_id=self.id, prefixo=prefixo_do_perfil(self.role))
        if not self.nome and self.email:
            self.nome = self.email.split('@')[0].replace('.', ' ').title()
        # Quem já escolheu a sua senha não deixa em lado nenhum uma cópia da inicial.
        if self.senha_redefinida and self.senha_inicial_cifrada:
            self.senha_inicial_cifrada = ''
        campos = kwargs.get('update_fields')
        if campos is not None and ({'password', 'senha_redefinida'} & set(campos)):
            kwargs['update_fields'] = set(campos) | {'senha_inicial_cifrada', 'senha_visivel_cifrada'}
        self.full_clean()
        super().save(*args, **kwargs)

    class Meta:
        db_table = 'sige_usuarios'
        verbose_name = 'Usuário'
        verbose_name_plural = 'Usuários'
        indexes = [
            models.Index(fields=['escola']),
            models.Index(fields=['role']),
            models.Index(fields=['codigo_acesso']),
        ]
        constraints = [
            # Garante unicidade global de código de acesso — nunca pode haver
            # coincidência entre o código de um aluno e o de qualquer funcionário.
            models.UniqueConstraint(
                fields=['codigo_acesso'],
                condition=models.Q(codigo_acesso__isnull=False),
                name='unique_usuario_codigo_acesso_non_null',
            ),
        ]

    def __str__(self):
        return f"{self.nome} ({self.codigo_acesso or self.email}) - {self.role}"

class CategoriaFuncional(models.Model):
    """Categoria profissional (Auxiliar, Técnico, DN1, ...) mantida pela Direcção da escola."""
    PUBLICOS = [('SECRETARIA', 'Funcionários da Secretaria'), ('PROFESSOR', 'Professores'), ('AMBOS', 'Ambos')]
    # Catálogo oficial de arranque (carreiras da função pública e da docência), activado em cada escola nova
    PADRAO = [
        ('Auxiliar', 'SECRETARIA'), ('Técnico', 'SECRETARIA'), ('Assistente Técnico', 'SECRETARIA'),
        ('Técnica em Administração Pública', 'SECRETARIA'), ('Gestor em Administração Pública', 'SECRETARIA'),
        ('DN4', 'PROFESSOR'), ('DN3', 'PROFESSOR'), ('DN2', 'PROFESSOR'), ('DN1', 'PROFESSOR'), ('Especialista de Educação', 'PROFESSOR'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='categorias_funcionais')
    nome = models.CharField(max_length=100)
    aplica_a = models.CharField(max_length=12, choices=PUBLICOS, default='AMBOS')
    ativo = models.BooleanField(default=True)
    ordem = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'sige_categorias_funcionais'
        ordering = ['ordem', 'nome']
        constraints = [models.UniqueConstraint(fields=['escola', 'nome'], name='unique_categoria_funcional_escola')]


class TipoDeficiencia(models.Model):
    """Tipo de deficiência (Visual, Auditiva, ...) mantido pela Direcção da escola."""
    PADRAO = ['Deficiência visual', 'Deficiência auditiva', 'Deficiência física/motora', 'Deficiência intelectual',
              'Albinismo', 'Deficiência múltipla', 'Outra deficiência']
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='tipos_deficiencia')
    nome = models.CharField(max_length=100)
    ativo = models.BooleanField(default=True)
    ordem = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'sige_tipos_deficiencia'
        ordering = ['ordem', 'nome']
        constraints = [models.UniqueConstraint(fields=['escola', 'nome'], name='unique_tipo_deficiencia_escola')]


class LogAcesso(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, null=True, blank=True, related_name='logs_acesso')
    usuario = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_acesso')
    ip = models.CharField(max_length=50, default='127.0.0.1')
    user_agent = models.TextField(blank=True, null=True)
    tipo = models.CharField(max_length=50)  # LOGIN_SUCESSO, LOGIN_FALHA, ACESSO_BLOQUEADO_EXPIRADO
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_logs_acesso'
        indexes = [
            models.Index(fields=['escola']),
            models.Index(fields=['tipo']),
            models.Index(fields=['created_at']),
        ]


class BloqueioLogin(models.Model):
    """Contador de falhas de entrada e bloqueio temporário (3 falhas → 2 h).

    Fica na base de dados (e não na cache de cada processo) para valer em todos os workers.
    A chave é um hash SHA-256 do identificador (e do endereço de origem): não guarda nem um nem outro em claro.
    Não pertence a nenhuma escola: protege a porta de entrada, antes de se saber quem é o utilizador.
    """
    chave = models.CharField(max_length=64, unique=True)
    falhas = models.PositiveIntegerField(default=0)
    primeira_falha = models.DateTimeField()
    bloqueado_ate = models.DateTimeField(null=True, blank=True, db_index=True)
    atualizado_em = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        db_table = 'sige_bloqueios_login'


class LogAuditoria(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, null=True, blank=True, related_name='logs_auditoria')
    usuario = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_auditoria')
    usuario_nome = models.CharField(max_length=255, default='Sistema')
    usuario_role = models.CharField(max_length=50, default='')
    entidade = models.CharField(max_length=50, db_index=True)
    acao = models.CharField(max_length=50, db_index=True)
    objeto_id = models.CharField(max_length=100, db_index=True)
    descricao = models.TextField()
    detalhes_antes = models.JSONField(null=True, blank=True)
    detalhes_depois = models.JSONField(null=True, blank=True)
    ip = models.CharField(max_length=50, default='127.0.0.1')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'sige_logs_auditoria'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['escola', 'entidade']),
            models.Index(fields=['escola', 'created_at']),
            models.Index(fields=['entidade', 'objeto_id']),
        ]

    def __str__(self):
        return f'[{self.created_at}] {self.usuario_nome} ({self.usuario_role}): {self.acao} {self.entidade} ({self.objeto_id})'
