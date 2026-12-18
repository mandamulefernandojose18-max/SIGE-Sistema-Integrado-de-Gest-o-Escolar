"""Histórico de Classe, Secção / Área e Turma de cada aluno (no registo de auditoria): quem, quando, antes e depois."""
import contextvars

from .area import especifica

ENTIDADE = 'ALUNO'
MUDANCA = 'COLOCACAO'
CONFIRMADA = 'AREA_CONFIRMADA'

_pedido = contextvars.ContextVar('sige_pedido', default=None)


class AutorDoPedidoMiddleware:
    """Guarda o pedido em curso para o histórico saber quem fez a mudança (o DRF preenche request.user na view)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        marca = _pedido.set(request)
        try:
            return self.get_response(request)
        finally:
            _pedido.reset(marca)


def autor():
    utilizador = getattr(_pedido.get(), 'user', None)
    return utilizador if utilizador is not None and utilizador.is_authenticated else None


def retrato(classe, area, turma_id, turma_nome):
    return {'classe': classe or '', 'area': area or '', 'turma_id': str(turma_id) if turma_id else '',
            'turma': turma_nome or ''}


def _chave(r):
    return (r['classe'].strip().lower(), r['area'].strip().lower() if especifica(r['area']) else '', r['turma_id'])


def registar(aluno, acao, antes=None, depois=None, descricao=''):
    from apps.accounts.audit import registrar_auditoria
    registrar_auditoria(usuario=autor(), escola=aluno.escola, entidade=ENTIDADE, acao=acao, objeto_id=aluno.id,
                        antes=antes, depois=depois, descricao=descricao or f'Colocação de {aluno.nome}')


def registar_se_mudou(aluno, antes):
    turma = aluno.turma
    depois = retrato(aluno.classe, aluno.area, aluno.turma_id, turma.nome if turma else '')
    if _chave(antes) != _chave(depois):
        registar(aluno, MUDANCA, antes, depois)


def registar_turma_eliminada(sender, instance, origin=None, **kwargs):
    # Só quando se elimina a própria turma (numa eliminação da escola desaparece tudo, incluindo o registo)
    if origin is not None and getattr(origin, 'model', type(origin)) is not sender:
        return
    for aluno in instance.alunos.select_related('escola'):
        registar(aluno, MUDANCA, retrato(aluno.classe, aluno.area, instance.id, instance.nome),
                 retrato(aluno.classe, aluno.area, None, ''), f'Turma {instance.nome} eliminada')


def do_aluno(aluno, limite=50):
    from apps.accounts.models import LogAuditoria
    return LogAuditoria.objects.filter(escola=aluno.escola, entidade=ENTIDADE, acao__in=[MUDANCA, CONFIRMADA],
                                       objeto_id=str(aluno.id)).order_by('-created_at')[:limite]


def ids_com_area_confirmada(escola):
    """Alunos cuja área alguém escolheu: na matrícula, ao confirmar, ou mudando-a à mão."""
    from apps.accounts.models import LogAuditoria
    ids = set()
    for r in LogAuditoria.objects.filter(escola=escola, entidade=ENTIDADE, acao__in=[MUDANCA, CONFIRMADA]).values(
            'objeto_id', 'acao', 'usuario_id', 'detalhes_antes', 'detalhes_depois'):
        if r['acao'] == CONFIRMADA:
            ids.add(r['objeto_id'])
        elif r['usuario_id'] and (r['detalhes_antes'] or {}).get('area') != (r['detalhes_depois'] or {}).get('area'):
            ids.add(r['objeto_id'])
    return ids
