"""
O plano da escola visto pela própria escola: o que inclui, o que falta, quanto do limite já usou, quando expira e
o que acontece depois de cancelada. Alimenta o menu, os avisos e o cartão «página fora do plano» do frontend.

Só leitura (excepto o registo de bloqueios e o pedido de mudança de plano, que gravam `SaasBloqueioPlano`).
"""
import time
from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from .pacotes import (
    CATALOGO_COMPLETO, FUNCIONALIDADE_POR_MENU, LIMIARES_USO,
    LIMITES_CATALOGO, _contar_limite, funcionalidades_da_escola,
)

PERFIS_DIRECCAO = ('SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA')
_ROTULOS = {c[0]: (c[1], c[2]) for c in CATALOGO_COMPLETO}


def rotulo_funcionalidade(chave):
    return _ROTULOS.get(chave, (chave, ''))[0]


# ------------------------------------------------------------------ catálogo e limites
def catalogo_para_escola():
    """{chave: {rotulo, descricao, planos: [nomes dos planos activos que a incluem]}} das funcionalidades que protegem páginas."""
    from .models import Pacote
    usadas = set(FUNCIONALIDADE_POR_MENU.values())
    pacotes = list(Pacote.objects.filter(ativo=True).order_by('ordem', 'preco_mensal').only('nome', 'funcionalidades'))
    saida = {}
    for chave in sorted(usadas):
        rotulo, descricao = _ROTULOS.get(chave, (chave, ''))
        saida[chave] = {
            'rotulo': rotulo, 'descricao': descricao,
            'planos': [p.nome for p in pacotes if chave in (p.funcionalidades or [])],
        }
    return saida


def _nivel_uso(atual, limite):
    if not limite or limite <= 0:
        return None, 0
    pct = int(atual * 100 // limite)
    for nome, minimo in LIMIARES_USO:
        if pct >= minimo:
            return nome, pct
    return None, pct


def limites_da_escola(escola):
    """Uso de cada limite do plano: [{chave, rotulo, atual, limite, percentagem, nivel}] (nivel None = sem aviso)."""
    if escola is None or not getattr(escola, 'pacote_id', None):
        return []
    from apps.alunos.models import Aluno
    from apps.professores.models import Professor
    pacote = escola.pacote
    itens = [
        ('alunos', 'Alunos', Aluno.objects.filter(escola=escola).count(), pacote.limite_alunos),
        ('professores', 'Professores', Professor.objects.filter(escola=escola).count(), pacote.limite_professores),
    ]
    for item in (pacote.limites or []):
        chave = item.get('chave')
        if chave in LIMITES_CATALOGO:
            try:
                itens.append((chave, LIMITES_CATALOGO[chave], _contar_limite(escola, chave), int(item.get('valor', 0))))
            except (TypeError, ValueError):
                continue
    saida = []
    for chave, rotulo, atual, limite in itens:
        nivel, pct = _nivel_uso(atual, limite)
        saida.append({'chave': chave, 'rotulo': rotulo, 'atual': atual, 'limite': limite, 'percentagem': pct, 'nivel': nivel})
    return saida


# ------------------------------------------------------------------ assinatura e modo «só visualização»
def modo_leitura(escola):
    """
    Subscrição expirada = escola inactiva e SÓ VISUALIZAÇÃO (não cadastra, edita, elimina, importa nem exporta).
    Devolve {'motivo': 'expirada'|'restrita'|'suspensa'} ou None. Escola bloqueada à mão pelo Super Admin ou removida
    não está em modo de leitura: está bloqueada por inteiro.
    """
    from .saas_middleware import modo_de_leitura_da_escola
    motivo = modo_de_leitura_da_escola(escola)
    return {'motivo': motivo} if motivo else None


def _assinatura(escola):
    from .assinatura_estado import estado_assinatura_escola
    saas = estado_assinatura_escola(escola)
    if not saas:
        return None
    return {'origem': saas['origem'], 'plano': saas['plano'], 'estado': saas['estado'],
            'data': saas['data'].isoformat(), 'dias': saas['dias']}


# ------------------------------------------------------------------ resposta de /saas/meu-plano
def dados_plano(escola, user):
    """O que o frontend precisa para mostrar o plano. A assinatura e os limites só vão para a Direcção."""
    pacote = getattr(escola, 'pacote', None) if getattr(escola, 'pacote_id', None) else None
    incluidas = funcionalidades_da_escola(escola)
    dados = {
        'pacote': {'codigo': pacote.codigo, 'nome': pacote.nome} if pacote else None,
        # Sem pacote = acesso total (lista com todas as funcionalidades do catálogo).
        'funcionalidades': sorted(set(_ROTULOS)) if incluidas is None else sorted(incluidas),
        'menu_funcionalidades': FUNCIONALIDADE_POR_MENU,
        'catalogo': catalogo_para_escola(),
    }
    # Todos os perfis precisam de saber se a escola está só em visualização (o menu e os botões seguem-no).
    dados['modo_leitura'] = modo_leitura(escola)
    if getattr(user, 'role', '') in PERFIS_DIRECCAO:
        dados['assinatura'] = _assinatura(escola)
        dados['limites'] = limites_da_escola(escola)
    return dados


# ------------------------------------------------------------------ bloqueios e pedidos de mudança
_ULTIMO_REGISTO = {}
_INTERVALO_REGISTO = 30   # segundos: no máximo uma gravação por escola e funcionalidade (a contagem é por ocasiões)


def registar_bloqueio(escola, chave):
    """Conta uma tentativa de usar uma funcionalidade fora do plano. Nunca interrompe o pedido."""
    if escola is None or not chave:
        return
    k = (str(escola.id), chave)
    agora = time.time()
    if agora - _ULTIMO_REGISTO.get(k, 0) < _INTERVALO_REGISTO:
        return
    _ULTIMO_REGISTO[k] = agora
    try:
        from .models import SaasBloqueioPlano
        obj, criado = SaasBloqueioPlano.objects.get_or_create(
            instituicao=escola, funcionalidade=chave, defaults={'total': 1, 'ultima_em': timezone.now()})
        if not criado:
            SaasBloqueioPlano.objects.filter(pk=obj.pk).update(total=F('total') + 1, ultima_em=timezone.now())
    except Exception:
        pass


def pedir_mudanca(escola, user, chave, mensagem=''):
    """A Direcção pede ao Super Admin a funcionalidade `chave`. Devolve (ok, texto). Um pedido por funcionalidade e dia."""
    from .models import SaasBloqueioPlano
    if chave not in _ROTULOS:
        return False, 'Funcionalidade desconhecida.'
    incluidas = funcionalidades_da_escola(escola)
    if incluidas is None or chave in incluidas:
        return False, 'Esta funcionalidade já está incluída no plano da sua instituição.'
    obj, _ = SaasBloqueioPlano.objects.get_or_create(instituicao=escola, funcionalidade=chave, defaults={'ultima_em': timezone.now()})
    agora = timezone.now()
    if obj.pedido_em and not obj.pedido_tratado_em and agora - obj.pedido_em < timedelta(hours=24):
        return False, 'O pedido já foi enviado. O Engenheiro do Sistema responde assim que possível.'
    nome = (getattr(user, 'get_full_name', lambda: '')() or getattr(user, 'nome', '') or getattr(user, 'email', '') or '')[:150]
    obj.pedido_em, obj.pedido_por = agora, nome
    obj.pedido_mensagem = (mensagem or '').strip()[:300]
    obj.pedido_tratado_em = None
    obj.save(update_fields=['pedido_em', 'pedido_por', 'pedido_mensagem', 'pedido_tratado_em'])
    return True, f'Pedido enviado: «{rotulo_funcionalidade(chave)}». O Engenheiro do Sistema entrará em contacto.'
