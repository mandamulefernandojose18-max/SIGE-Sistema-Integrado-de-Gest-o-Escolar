"""Emissão do certificado: número sequencial, utilizador e instantâneo das notas (a 2.ª via sai igual ao original)."""
from django.db import transaction
from django.utils import timezone

from apps.accounts.audit import registrar_auditoria
from common.permissions.perfis import DIRECCAO, SECRETARIA

from .models import Certificado
from .services import obter_ou_criar_certificado_conclusao

PODEM_EMITIR = DIRECCAO | SECRETARIA


def pode_emitir(user):
    return getattr(user, 'is_superuser', False) or getattr(user, 'role', '') in PODEM_EMITIR


def vigentes(escola, aluno):
    return Certificado.objects.filter(escola=escola, aluno=aluno, tipo='CONCLUSAO', anulado=False)


def emitido_vigente(escola, aluno, ciclo=None):
    """Certificado já emitido (com instantâneo) do ciclo pedido; sem ciclo, o mais recente."""
    qs = vigentes(escola, aluno).exclude(instantaneo__isnull=True)
    if ciclo is not None:
        qs = qs.filter(ciclo=ciclo)
    return qs.order_by('-emitido_em').first()


@transaction.atomic
def registar_emissao(escola, aluno, user, aptidao):
    """Grava a emissão do ciclo (uma só vez). Devolve o `Certificado`."""
    from apps.tenants.models import Escola
    Escola.objects.select_for_update().get(pk=escola.pk)     # serializa a numeração por escola
    ja = emitido_vigente(escola, aluno, aptidao['ciclo'])
    if ja:
        return ja
    nome = getattr(user, 'nome', None) or 'Secretaria'
    cert = vigentes(escola, aluno).filter(instantaneo__isnull=True, ciclo__in=['', aptidao['ciclo']]).first()
    if not cert:
        if vigentes(escola, aluno).exists():    # já tem o de outro ciclo: código novo
            import os
            import uuid
            codigo = f'CERT-{uuid.uuid4().hex[:10].upper()}'
            base = os.environ.get('SIGE_PUBLIC_URL', 'https://sigesaas.duckdns.org').rstrip('/')
            cert = Certificado.objects.create(
                escola=escola, aluno=aluno, tipo='CONCLUSAO', codigo_autenticidade=codigo,
                qrcode_data=f'{base}/verificar-certificado.html?codigo={codigo}', emitido_por=nome)
        else:
            cert = obter_ou_criar_certificado_conclusao(escola, aluno, nome)
    ano = str(timezone.localdate().year)
    ultimo = (Certificado.objects.filter(escola=escola, ano_emissao=ano, numero__isnull=False)
              .order_by('-numero').values_list('numero', flat=True).first())
    turma = aluno.turma
    cert.ciclo = aptidao['ciclo']
    cert.numero = (ultimo or 0) + 1
    cert.ano_emissao = ano
    cert.ano_conclusao = aptidao['ano_conclusao'] or escola.ano_letivo_ativo or ano
    cert.emitido_por = nome
    cert.instantaneo = {
        'disciplinas': aptidao['disciplinas'], 'classe': aptidao['classe'],
        'area': (turma.area if turma else aluno.area) or '', 'turma': turma.nome if turma else '',
        'turno': turma.turno if turma else 'MANHA', 'aluno': aluno.nome_completo, 'data': timezone.localdate().isoformat(),
    }
    cert.save()
    registrar_auditoria(usuario=user, escola=escola, entidade='CERTIFICADO', acao='EMITIDO', objeto_id=cert.id,
                        depois={'numero': cert.numero, 'ano': ano, 'aluno': str(aluno.id), 'ciclo': cert.ciclo},
                        descricao=f'Certificado n.º {cert.numero}/{ano} de {aluno.nome_completo}')
    return cert


def aplicar_instantaneo(aluno, cert):
    """2.ª via: o documento mostra a classe/turma da emissão, mesmo que o aluno já esteja noutra (só em memória)."""
    from apps.turmas.models import Turma
    snap = cert.instantaneo or {}
    classe = snap.get('classe')
    if not classe or (aluno.turma and aluno.turma.grau_ano == classe and aluno.turma.nome == snap.get('turma')):
        return
    aluno.turma = Turma(escola=cert.escola, nome=snap.get('turma') or '', grau_ano=classe,
                        area=snap.get('area') or 'Geral', turno=snap.get('turno') or 'MANHA',
                        ano_letivo=cert.ano_conclusao)
    aluno.classe = classe


def anular(cert, user, motivo):
    cert.anulado = True
    cert.anulado_em = timezone.now()
    cert.motivo_anulacao = motivo[:255]
    cert.save()
    registrar_auditoria(usuario=user, escola=cert.escola, entidade='CERTIFICADO', acao='ANULADO', objeto_id=cert.id,
                        antes={'numero': cert.numero, 'instantaneo': cert.instantaneo}, depois={'motivo': motivo[:255]},
                        descricao=f'Certificado {cert.codigo_autenticidade} anulado')
