"""Percurso do aluno: resultados históricos por disciplina, matrícula por ano lectivo e resultado de cada classe.

Regra comum: nada se apaga nem se sobrepõe. O que deixa de valer fica marcado (anulado / substituído).
"""
import uuid

from django.db import models


class ResultadoDisciplina(models.Model):
    """Aprovação ou reprovação que NÃO está nas cadernetas do SIGEIMA (anos anteriores, transferência, dispensa, recurso).
    As notas lançadas no sistema não são copiadas para aqui: são lidas directamente, para nunca ficarem desactualizadas."""
    SITUACOES = [('APROVADO', 'Aprovado'), ('REPROVADO', 'Reprovado'), ('DISPENSADO', 'Dispensado')]
    TIPOS = [('FREQUENCIA', 'Frequência'), ('EXAME', 'Exame'), ('RECURSO', 'Exame de recurso / época especial'),
             ('EQUIVALENCIA', 'Equivalência (transferência)'), ('DISPENSA', 'Dispensa')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='resultados_disciplina')
    aluno = models.ForeignKey('alunos.Aluno', on_delete=models.CASCADE, related_name='resultados_disciplina')
    disciplina_nome = models.CharField(max_length=100)
    classe = models.CharField(max_length=50)
    ano_lectivo = models.CharField(max_length=10)
    nota = models.PositiveSmallIntegerField(null=True, blank=True)
    situacao = models.CharField(max_length=12, choices=SITUACOES)
    tipo_avaliacao = models.CharField(max_length=15, choices=TIPOS)
    documento = models.CharField(max_length=200, help_text='Pauta, guia ou certificado que comprova o registo')
    registado_por = models.CharField(max_length=255, blank=True, default='')
    anulado = models.BooleanField(default=False)
    motivo_anulacao = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_resultados_disciplina'
        ordering = ['ano_lectivo', 'classe', 'disciplina_nome']
        indexes = [models.Index(fields=['escola', 'aluno'])]


class Matricula(models.Model):
    TIPOS = [('PROVISORIA', 'Provisória'), ('DEFINITIVA', 'Definitiva')]
    ESTADOS = [('ACTIVA', 'Activa'), ('SUBSTITUIDA', 'Substituída'), ('CANCELADA', 'Cancelada')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='matriculas')
    aluno = models.ForeignKey('alunos.Aluno', on_delete=models.CASCADE, related_name='matriculas')
    ano_lectivo = models.CharField(max_length=10)
    classe = models.CharField(max_length=50, help_text='Na provisória é a classe prevista')
    classe_origem = models.CharField(max_length=50, blank=True, default='')
    area = models.CharField(max_length=50, blank=True, default='')
    turma = models.ForeignKey('turmas.Turma', on_delete=models.SET_NULL, null=True, blank=True, related_name='matriculas')
    turma_nome = models.CharField(max_length=100, blank=True, default='')
    tipo = models.CharField(max_length=12, choices=TIPOS, default='DEFINITIVA')
    estado = models.CharField(max_length=12, choices=ESTADOS, default='ACTIVA')
    criado_por = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_matriculas'
        ordering = ['ano_lectivo', 'created_at']
        indexes = [models.Index(fields=['escola', 'ano_lectivo']), models.Index(fields=['aluno'])]
        constraints = [models.UniqueConstraint(fields=['aluno', 'ano_lectivo'], condition=models.Q(estado='ACTIVA'),
                                               name='unique_matricula_activa_aluno_ano')]


class ResultadoClasse(models.Model):
    RESULTADOS = [('TRANSITA', 'Transita'), ('NAO_TRANSITA', 'Não transita'),
                  ('APROVADO', 'Aprovado'), ('REPROVADO', 'Reprovado')]
    POSITIVOS = ('TRANSITA', 'APROVADO')

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='resultados_classe')
    matricula = models.ForeignKey(Matricula, on_delete=models.CASCADE, related_name='resultados')
    resultado = models.CharField(max_length=15, choices=RESULTADOS)
    lancado_por = models.CharField(max_length=255, blank=True, default='')
    substituido = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_resultados_classe'
        ordering = ['created_at']
        constraints = [models.UniqueConstraint(fields=['matricula'], condition=models.Q(substituido=False),
                                               name='unique_resultado_vigente_matricula')]

    @property
    def positivo(self):
        return self.resultado in self.POSITIVOS


class PlanoAlunos(models.Model):
    """Plano de alunos e turmas do ano seguinte: os ajustes da Direcção e a previsão tal como foi guardada."""
    ESTADOS = [('RASCUNHO', 'Rascunho'), ('APROVADO', 'Aprovado')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='planos_alunos')
    ano_base = models.CharField(max_length=10)
    ano_destino = models.CharField(max_length=10)
    parametros = models.JSONField(default=dict, blank=True)
    resultado = models.JSONField(default=dict, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default='RASCUNHO')
    criado_por = models.CharField(max_length=255, blank=True, default='')
    aprovado_por = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_planos_alunos'
        constraints = [models.UniqueConstraint(fields=['escola', 'ano_destino'], name='unique_plano_alunos_ano')]
