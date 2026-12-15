import uuid
from datetime import timedelta

from django.db import models
from django.utils import timezone

DIAS_RETENCAO = 30


def _expira_por_omissao():
    return timezone.now() + timedelta(days=DIAS_RETENCAO)


class ItemLixeira(models.Model):
    """Registo apagado (com tudo o que o apagar em cascata levou consigo), guardado para ser restaurado.

    `dados` é uma fotografia JSON (serializador nativo do Django) do objecto e dos dependentes;
    restaurar volta a gravá-los tal e qual. Passados DIAS_RETENCAO dias o item é eliminado de vez.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, null=True, blank=True,
                               related_name='itens_lixeira')
    modelo = models.CharField(max_length=120, db_index=True)      # ex.: 'alunos.aluno'
    modulo = models.CharField(max_length=60, blank=True, default='', db_index=True)  # rótulo legível: 'Alunos'
    objeto_id = models.CharField(max_length=64)
    titulo = models.CharField(max_length=255)
    detalhe = models.CharField(max_length=255, blank=True, default='')
    total_registos = models.PositiveIntegerField(default=1)
    dados = models.JSONField(default=list)
    eliminado_em = models.DateTimeField(default=timezone.now, db_index=True)
    eliminado_por = models.CharField(max_length=150, blank=True, default='')
    expira_em = models.DateTimeField(default=_expira_por_omissao, db_index=True)

    class Meta:
        ordering = ['-eliminado_em']
        indexes = [models.Index(fields=['escola', '-eliminado_em'])]

    def __str__(self):
        return f'{self.modulo or self.modelo}: {self.titulo}'
