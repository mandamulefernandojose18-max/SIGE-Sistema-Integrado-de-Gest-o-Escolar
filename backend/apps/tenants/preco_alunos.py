"""
Preço em função dos alunos activos (planos por escalões).

Cada entrada, saída ou transferência de aluno recalcula a mensalidade da escola e, se o número de alunos activos ou o
valor mudar, grava o novo estado, regista no histórico SaaS e notifica o Super Administrador (e a Direcção, quando a
escola é facturada pelo pacote). Alterações feitas sem sinais (`update()` em massa) e mudanças de plano ou de escalões
são apanhadas por `reconciliar()`, chamado pelo Gestor SaaS, pelos alarmes e pela rotina diária.

Faturas já emitidas não mudam: o novo valor vale a partir da fatura seguinte.
"""
import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_init, post_save
from django.utils import timezone

from .models import AvisoSector, Escola, Pacote, SaasAssinatura, SaasLogAssinatura, SaasPrecoAlunos
from .pacotes import alunos_a_facturar, mensal_por_escaloes

logger = logging.getLogger(__name__)

ASSUNTO = 'preco_alunos'


def _mt(valor):
    return f'{valor:,.2f}'.replace(',', ' ').replace('.', ',').removesuffix(',00') + ' MZN'


def _ultima_assinatura(escola):
    return SaasAssinatura.objects.filter(instituicao=escola).select_related('plano').order_by('-created_at').first()


def calcular(escola, assinatura=None):
    """{'alunos', 'mensalidade', 'facturado'} da escola; None se o plano dela não é por escalões de alunos."""
    pacote = escola.pacote if escola.pacote_id else None
    if pacote is None or not pacote.escaloes:
        return None
    n, _origem = alunos_a_facturar(escola, getattr(assinatura, 'alunos_manual', None))
    return {'alunos': n, 'mensalidade': mensal_por_escaloes(pacote, n), 'facturado': bool(escola.facturar_por_pacote)}


def _notificar(escola, antes, actual):
    """Uma notificação por atender por escola e sector: a nova substitui a anterior (não acumulam numa importação)."""
    if antes is None:
        texto = f"Alunos activos: {actual['alunos']}. Mensalidade: {_mt(actual['mensalidade'])}"
    else:
        texto = (f"Alunos activos: {antes.alunos} → {actual['alunos']}. "
                 f"Mensalidade: {_mt(antes.mensalidade)} → {_mt(actual['mensalidade'])}")
    destinos = [('superadmin', 'saas', f'{escola.nome} · {texto}'
                 + ('' if actual['facturado'] else ' (contrato fixo: a facturação não muda)'))]
    if actual['facturado']:
        destinos.append(('direccao', 'assinatura-escola', texto))
    for sector, pagina, titulo in destinos:
        AvisoSector.objects.filter(escola=escola, sector=sector, assunto=ASSUNTO, atendido_em=None).delete()
        AvisoSector.objects.create(escola=escola, sector=sector, assunto=ASSUNTO, titulo=titulo[:200], pagina=pagina,
                                   remetente=None, remetente_nome='Sistema', remetente_sector='automático')


def sincronizar(escola_id, por_evento=False):
    """
    Recalcula uma escola. `por_evento` = houve um movimento de aluno: notifica mesmo sem estado anterior.
    Sem estado anterior e sem evento (primeira leitura) grava só a base, sem notificar. Devolve True se actualizou.
    """
    escola = Escola.objects.select_related('pacote').filter(id=escola_id).first()
    if escola is None:
        return False
    assinatura = _ultima_assinatura(escola)
    actual = calcular(escola, assinatura)
    if actual is None:
        return False
    with transaction.atomic():
        Escola.objects.select_for_update().filter(id=escola.id).first()   # evita duas notificações em simultâneo
        antes = SaasPrecoAlunos.objects.filter(escola=escola).first()
        if antes and antes.alunos == actual['alunos'] and antes.mensalidade == actual['mensalidade']:
            return False
        SaasPrecoAlunos.objects.update_or_create(escola=escola, defaults={
            'alunos': actual['alunos'], 'mensalidade': actual['mensalidade'], 'actualizado_em': timezone.now()})
        if antes is None and (not por_evento or actual['alunos'] == 0):
            return False
        if assinatura:
            SaasLogAssinatura.objects.create(
                instituicao=escola, assinatura=assinatura, accao='ACTUALIZAR_PRECO_ALUNOS',
                valor_anterior=antes.mensalidade if antes else None, valor_novo=actual['mensalidade'], feito_por='sistema',
                motivo=f"Alunos activos: {antes.alunos if antes else '—'} → {actual['alunos']}"
                       + ('' if actual['facturado'] else ' (contrato fixo)'))
        _notificar(escola, antes, actual)
    return True


def sincronizar_sem_falhar(escola_id, por_evento=False):
    """O preço nunca impede o cadastro de um aluno nem a abertura do painel."""
    try:
        return sincronizar(escola_id, por_evento)
    except Exception:
        logger.exception('Falha ao actualizar o preço por alunos activos da escola %s', escola_id)
        return False


def reconciliar():
    """Todas as escolas com plano por escalões. Devolve quantas foram actualizadas."""
    pacotes = [p.id for p in Pacote.objects.only('id', 'escaloes') if p.escaloes]
    ids = Escola.objects.filter(pacote_id__in=pacotes).values_list('id', flat=True)
    return sum(1 for escola_id in list(ids) if sincronizar_sem_falhar(escola_id))


# ---- Sinais dos alunos ----
def _chave(aluno):
    # __dict__ para não disparar a leitura de campos adiados (only/defer)
    return aluno.__dict__.get('escola_id'), aluno.__dict__.get('status')


def _guardar_original(sender, instance, **kwargs):
    instance._preco_original = _chave(instance)


def _agendar(escola_id):
    if escola_id:
        transaction.on_commit(lambda: sincronizar_sem_falhar(escola_id, por_evento=True))


def _aluno_gravado(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    antes, agora = getattr(instance, '_preco_original', (None, None)), _chave(instance)
    if not created and antes == agora:
        return
    instance._preco_original = agora
    _agendar(agora[0])
    if antes[0] != agora[0]:
        _agendar(antes[0])


def _aluno_eliminado(sender, instance, **kwargs):
    _agendar(instance.escola_id)


def ligar_sinais():
    from apps.alunos.models import Aluno
    post_init.connect(_guardar_original, sender=Aluno, dispatch_uid='preco_alunos_init')
    post_save.connect(_aluno_gravado, sender=Aluno, dispatch_uid='preco_alunos_save')
    post_delete.connect(_aluno_eliminado, sender=Aluno, dispatch_uid='preco_alunos_delete')
