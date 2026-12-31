import uuid

from django.conf import settings
from django.db import models


class PlanoAula(models.Model):
    """Guarda só as chaves do professor, da escola e da disciplina; o nome do professor lê-se sempre da conta."""
    ESTADOS = [('RASCUNHO', 'Rascunho'), ('EMITIDO', 'Emitido')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='planos_aula')
    # Vazio nos planos do Super Administrador, que ficam ligados à conta que os criou (autor)
    professor = models.ForeignKey('professores.Professor', on_delete=models.CASCADE, null=True, blank=True, related_name='planos_aula')
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    disciplina = models.ForeignKey('disciplinas.Disciplina', on_delete=models.PROTECT, related_name='planos_aula')
    turma = models.ForeignKey('turmas.Turma', on_delete=models.SET_NULL, null=True, related_name='planos_aula')
    ano_letivo = models.CharField(max_length=10)
    unidade_tematica = models.CharField(max_length=200)
    tema = models.CharField(max_length=200)
    objectivos_gerais = models.TextField()
    duracao = models.PositiveSmallIntegerField(default=90)
    numero_licao = models.PositiveIntegerField(null=True, blank=True)
    contexto = models.TextField(blank=True, default='')
    tipo_aula = models.CharField(max_length=120, blank=True, default='')
    meios = models.CharField(max_length=300, blank=True, default='')
    pre_requisitos = models.CharField(max_length=300, blank=True, default='')
    conteudo = models.JSONField(default=dict)
    estado = models.CharField(max_length=10, choices=ESTADOS, default='RASCUNHO')
    chave_idempotencia = models.CharField(max_length=64, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_planos_aula'
        ordering = ['-updated_at']
        indexes = [models.Index(fields=['escola', 'professor'])]
        constraints = [models.UniqueConstraint(fields=['professor', 'chave_idempotencia'],
                                               condition=~models.Q(chave_idempotencia=''),
                                               name='unique_plano_chave_idempotencia'),
                       models.UniqueConstraint(fields=['autor', 'chave_idempotencia'],
                                               condition=~models.Q(chave_idempotencia=''),
                                               name='unique_plano_autor_chave')]


class PlanoAulaVersao(models.Model):
    """Documento emitido: instantâneo completo, para a 2.ª via sair idêntica mesmo que o perfil ou o catálogo mudem."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='planos_aula_versoes')
    plano = models.ForeignKey(PlanoAula, on_delete=models.CASCADE, related_name='versoes')
    numero = models.PositiveIntegerField()
    professor_nome = models.CharField(max_length=255)
    disciplina_nome = models.CharField(max_length=100)
    tipo_plano = models.CharField(max_length=1)
    dados = models.JSONField()
    resumo = models.CharField(max_length=64)
    emitido_em = models.DateTimeField()

    class Meta:
        db_table = 'sige_planos_aula_versoes'
        ordering = ['numero']
        constraints = [models.UniqueConstraint(fields=['plano', 'numero'], name='unique_plano_versao_numero')]


from .models_docente import (ConfigDocentes, DocentePlanos, PacoteDocente, PagamentoDocente,  # noqa: E402,F401
                             PlanoDocente)
