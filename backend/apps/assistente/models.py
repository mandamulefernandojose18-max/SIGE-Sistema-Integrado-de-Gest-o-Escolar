import uuid
from django.db import models


class ConfiguracaoIA(models.Model):
    """Escolha do Super Admin sobre a IA das perguntas livres. Uma só linha para toda a plataforma; as chaves NÃO ficam aqui."""
    IAS = (('claude', 'Claude Haiku'), ('gemini', 'Gemini'), ('', 'Nenhuma'))

    minha = models.CharField(max_length=10, choices=IAS, blank=True, default='claude')      # a que o Super Admin usa
    para_claude = models.BooleanField(default=True)      # disponíveis aos utilizadores
    para_gemini = models.BooleanField(default=False)     # o texto vai para a Google: so quando o Super Admin ligar
    atualizado_por = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_assistente_config_ia'


class ConsultaAssistente(models.Model):
    """Auditoria das perguntas feitas ao assistente (por escola). Não guarda a resposta nem dados do aluno.

    `util` guarda o "foi útil?" dado pelo utilizador; perguntas 'desconhecida' ou marcadas como não úteis mostram
    à equipa que capacidade criar a seguir.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Nulo = pergunta do Super Admin em modo plataforma (sem escola)
    escola = models.ForeignKey('tenants.Escola', on_delete=models.CASCADE, related_name='consultas_assistente', null=True, blank=True)
    usuario = models.ForeignKey('accounts.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    aluno = models.ForeignKey('alunos.Aluno', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    pergunta = models.CharField(max_length=500)
    intencao = models.CharField(max_length=60, db_index=True)
    pagina = models.CharField(max_length=60, blank=True, default='')
    util = models.BooleanField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_assistente_consultas'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['escola', 'created_at'])]
