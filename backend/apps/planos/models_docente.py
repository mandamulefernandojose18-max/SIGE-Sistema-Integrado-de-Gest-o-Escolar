"""Docentes que só usam os Planos de Aula, cadastrados pelo Super Administrador.

São contas da plataforma: a função ainda não está disponível nas escolas, por isso não têm `escola_id` (o nome da
escola é o que o Super Administrador escreve no cadastro). O isolamento é por conta: cada docente só vê o que é seu.
"""
import uuid

from django.conf import settings
from django.db import models


class DocentePlanos(models.Model):
    GENEROS = [('M', 'Masculino'), ('F', 'Feminino')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='docente_planos')
    escola_nome = models.CharField(max_length=200)
    genero = models.CharField(max_length=1, choices=GENEROS)
    telefone = models.CharField(max_length=50)
    email = models.EmailField(blank=True, default='')
    provincia = models.CharField(max_length=100, blank=True, default='')
    distrito = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_docentes_planos'
        ordering = ['escola_nome', 'usuario__nome']


class PacoteDocente(models.Model):
    """Pacote à venda: um número de planos por um preço em MZN. Definido pelo Super Administrador."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=60, unique=True)
    n_planos = models.PositiveIntegerField()
    preco = models.DecimalField(max_digits=12, decimal_places=2)
    ativo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_pacotes_docente'
        ordering = ['n_planos', 'preco']


class PagamentoDocente(models.Model):
    """Compra de planos. Só os pagamentos confirmados dão saldo. Guarda o nome, a quantidade e o valor do pacote no
    momento da compra, para uma mudança de preços não alterar o que já foi pago."""
    METODOS = [('mpesa', 'M-Pesa'), ('emola', 'e-Mola'), ('transferencia', 'Transferência bancária'),
               ('deposito', 'Depósito bancário'), ('numerario', 'Numerário'), ('outro', 'Outro')]
    ESTADOS = [('enviado', 'Por confirmar'), ('confirmado', 'Confirmado'), ('rejeitado', 'Rejeitado')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    docente = models.ForeignKey(DocentePlanos, on_delete=models.CASCADE, related_name='pagamentos')
    pacote = models.ForeignKey(PacoteDocente, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    nome_pacote = models.CharField(max_length=60)
    n_planos = models.PositiveIntegerField()
    valor = models.DecimalField(max_digits=12, decimal_places=2)
    metodo = models.CharField(max_length=20, choices=METODOS)
    referencia = models.CharField(max_length=100)
    comprovativo = models.TextField(blank=True, default='')     # data URL (imagem ou PDF), só servido ao SA e ao dono
    estado = models.CharField(max_length=10, choices=ESTADOS, default='enviado')
    nota = models.CharField(max_length=300, blank=True, default='')
    decidido_por = models.CharField(max_length=150, blank=True, default='')
    decidido_em = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sige_pagamentos_docente'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['docente', 'estado']), models.Index(fields=['referencia'])]


class ConfigDocentes(models.Model):
    """Registo único: para onde o docente paga (escrito pelo Super Administrador)."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    instrucoes_pagamento = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'sige_config_docentes'


class PlanoDocente(models.Model):
    """Plano gerado automaticamente. `dados` é o instantâneo completo: o Word e o PDF saem sempre dele."""
    ESTADOS = [('A_GERAR', 'A gerar'), ('PRONTO', 'Pronto'), ('ERRO', 'Erro')]
    TIPOS_AULA = [('NOVA', 'Nova (Introdutória)'), ('CONTINUACAO', 'Continuação')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    docente = models.ForeignKey(DocentePlanos, on_delete=models.CASCADE, related_name='planos')
    disciplina = models.CharField(max_length=100)
    classe = models.CharField(max_length=40)
    tipo_aula = models.CharField(max_length=12, choices=TIPOS_AULA)
    turmas = models.CharField(max_length=60, blank=True, default='')   # opcional: «1, 3, 4 e 6»
    tema = models.CharField(max_length=200)
    duracao = models.PositiveSmallIntegerField(default=90)
    numero_licao = models.PositiveIntegerField(null=True, blank=True)
    max_paginas = models.PositiveSmallIntegerField(default=0)     # 0 = sem limite
    estado = models.CharField(max_length=8, choices=ESTADOS, default='A_GERAR')
    erro = models.CharField(max_length=300, blank=True, default='')
    dados = models.JSONField(default=dict)
    eliminado_em = models.DateTimeField(null=True, blank=True)   # escondido e sem conteúdo; continua a contar no saldo
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sige_planos_docente'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['docente', 'created_at'])]
