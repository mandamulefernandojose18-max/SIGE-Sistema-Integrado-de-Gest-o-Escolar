"""Lixeira do sistema: apagar passa a ser reversível durante DIAS_RETENCAO dias.

Uso nas vistas, no lugar de `obj.delete()`:

    from apps.lixeira.services import enviar_para_lixeira
    enviar_para_lixeira(obj, request)

Antes de apagar, o objecto e tudo o que cai com ele em cascata é fotografado (JSON) para `ItemLixeira`.
`restaurar_item` volta a gravar essa fotografia; `eliminar_definitivo` e `purgar_expirados` apagam-na de vez.
"""
import json

from django.core import serializers
from django.db import IntegrityError, transaction
from django.db.models.deletion import Collector
from django.utils import timezone

from .models import ItemLixeira

LIMITE_REGISTOS = 5000  # protecção: uma cascata enorme não cabe numa só linha da lixeira


def _autor(request):
    user = getattr(request, 'user', None)
    if not user or not getattr(user, 'is_authenticated', False):
        return 'Sistema'
    return (getattr(user, 'nome', '') or getattr(user, 'get_full_name', lambda: '')()
            or getattr(user, 'username', '') or getattr(user, 'email', '') or str(user))[:150]


def _recolher(instancia):
    """Objecto + dependentes que o apagar levaria, pais primeiro (ordem segura para restaurar)."""
    using = instancia._state.db or 'default'
    c = Collector(using=using)
    c.collect([instancia])
    c.sort()
    vistos, ordenados = set(), []

    def juntar(objs):
        for o in objs:
            chave = (o._meta.label, str(o.pk))
            if chave not in vistos:
                vistos.add(chave)
                ordenados.append(o)

    for _modelo, objs in reversed(list(c.data.items())):
        juntar(objs)
    for qs in c.fast_deletes:
        juntar(list(qs))
    # a raiz vai sempre primeiro
    ordenados.sort(key=lambda o: 0 if (o._meta.label, str(o.pk)) == (instancia._meta.label, str(instancia.pk)) else 1)
    return ordenados


def enviar_para_lixeira(instancia, request=None, escola=None, titulo=None, detalhe=''):
    """Fotografa e apaga `instancia`. Devolve o ItemLixeira (ou None se a cascata for demasiado grande
    e o apagar tiver de ser definitivo — nesse caso levanta ValueError e nada é apagado)."""
    from common.utils.tenant import get_tenant_escola

    meta = instancia._meta
    with transaction.atomic():
        objs = _recolher(instancia)
        if len(objs) > LIMITE_REGISTOS:
            raise ValueError('Este registo tem demasiados dependentes para ir para a lixeira.')
        dados = json.loads(serializers.serialize('json', objs))
        escola_obj = escola or (getattr(instancia, 'escola', None) if hasattr(instancia, 'escola_id') else None)
        if escola_obj is None and request is not None:
            escola_obj = get_tenant_escola(request)
        item = ItemLixeira.objects.create(
            escola=escola_obj if getattr(escola_obj, 'pk', None) else None,
            modelo=meta.label_lower,
            modulo=str(meta.verbose_name_plural).capitalize(),
            objeto_id=str(instancia.pk),
            titulo=(titulo or str(instancia))[:255],
            detalhe=(detalhe or (f'+ {len(objs) - 1} registo(s) associado(s)' if len(objs) > 1 else ''))[:255],
            total_registos=len(objs),
            dados=dados,
            eliminado_por=_autor(request),
        )
        instancia.delete()
    return item


def restaurar_item(item):
    """Volta a gravar o objecto e os dependentes. Levanta ValueError com mensagem legível se não for possível.

    Numa turma, volta também a colocar os alunos e devolve quantos voltaram (nos outros registos devolve None).
    """
    alunos = None
    try:
        with transaction.atomic():
            for obj in serializers.deserialize('json', json.dumps(item.dados), ignorenonexistent=True):
                modelo = obj.object.__class__
                if modelo._base_manager.filter(pk=obj.object.pk).exists():
                    continue
                obj.save()
            if item.modelo == 'turmas.turma':
                from apps.alunos.historico import recolocar_na_turma
                from apps.turmas.models import Turma
                turma = Turma.objects.filter(pk=item.objeto_id).first()
                alunos = recolocar_na_turma(turma) if turma else 0
            item.delete()
    except IntegrityError:
        raise ValueError('Não foi possível restaurar: já existe um registo igual ou um dado de que dependia foi apagado.')
    except Exception as exc:  # modelo removido, campo alterado, etc.
        raise ValueError(f'Não foi possível restaurar este item ({exc.__class__.__name__}).')
    return alunos


def eliminar_definitivo(item):
    item.delete()


def purgar_expirados(escola=None):
    qs = ItemLixeira.objects.filter(expira_em__lte=timezone.now())
    if escola is not None:
        qs = qs.filter(escola=escola)
    n, _ = qs.delete()
    return n


class LixeiraDestroyMixin:
    """Para ModelViewSet: o DELETE passa a enviar para a lixeira em vez de apagar de vez."""

    def perform_destroy(self, instance):
        enviar_para_lixeira(instance, self.request)
