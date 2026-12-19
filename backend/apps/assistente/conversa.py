"""
O lado "conversa" do Assistente: cumprimentos, o que se pode perguntar, "esta página" e, quando nenhuma capacidade percebe a
pergunta, a resposta a partir do conhecimento dos ecrãs (conhecimento.py), da IA opcional (ia.py) ou os temas mais próximos.

Cada função devolve (intenção, {'texto': …, extras}) ou None.
"""
from . import capacidades as cap
from . import conhecimento, ia

_CUMPRIMENTOS = {'ola', 'oi', 'ola assistente', 'bom dia', 'boa tarde', 'boa noite', 'saudacoes', 'ola bom dia', 'ola boa tarde', 'ola boa noite', 'bons dias'}
_AGRADECIMENTOS = {'obrigado', 'obrigada', 'muito obrigado', 'muito obrigada', 'ok obrigado', 'ok obrigada', 'obrigado pela ajuda', 'obrigada pela ajuda', 'valeu',
                   'agradecido', 'agradecida'}
_AJUDA = ('o que posso perguntar', 'o que posso te perguntar', 'o que posso lhe perguntar', 'que perguntas posso fazer', 'que posso perguntar', 'o que sabes fazer',
          'o que sabes', 'o que podes fazer', 'para que serves', 'ajuda')
_LISTAR_MENU = (' que paginas', ' quais as paginas', ' quais sao as paginas', ' que menus', ' quais os menus', ' quais sao os menus',
                ' que modulos', ' quais os modulos', ' quais sao os modulos')
_PROCEDIMENTO = (' como ', ' onde ', ' que campos', ' que botoes', ' posso ', ' para que serve', ' o que faz ')


def _acao(r):
    extra = {'texto': r['texto']}
    if r.get('destino'):
        extra['acao'] = {'destino': r['destino'], 'rotulo': r.get('rotulo') or 'Abrir'}
    if r.get('sugestoes'):
        extra['sugestoes'] = r['sugestoes']
    return extra


def _menu(ctx, maximo=10):
    linhas = [f'{categoria}: {cap._lista(paginas, maximo)}.' for categoria, paginas in conhecimento.paginas_por_categoria(ctx.role, ctx.modulos).items()]
    return '\n'.join(linhas)


def e_procedimento(texto):
    estado = any(p in texto for p in (' como esta ', ' como estao ', ' como vai ', ' como vao ', ' como anda', ' como esta o ', ' como esta a '))
    return not estado and any(p in texto for p in _PROCEDIMENTO)


def social(ctx):
    """Respondido antes de tudo: nada disto é uma consulta de dados."""
    frase = ctx.texto.strip()
    if frase in _CUMPRIMENTOS:
        nome = (getattr(ctx.user, 'nome', '') or '').split(' ')[0]
        return 'conversa', {'texto': f'Olá{", " + nome if nome else ""}! Pergunte-me o que quiser sobre o seu portal: dados, regras do MEC ou como se faz. '
                                     'Por exemplo, "o que posso perguntar?".'}
    if frase in _AGRADECIMENTOS:
        return 'conversa', {'texto': 'De nada. Se precisar de mais alguma coisa, é só perguntar.'}
    if frase in _AJUDA:
        guia = cap.POR_NOME['guia_assistente_guia']
        r = guia.handler(ctx)
        extra = {'texto': r['texto'] + '\nPode perguntar "o que faz a página X?", "que campos tem X?" ou "como faço…" sobre:\n' + _menu(ctx),
                 'acao': {'destino': guia.destino, 'rotulo': guia.rotulo}}
        if r.get('sugestoes'):
            extra['sugestoes'] = r['sugestoes']
        return guia.nome, extra
    if any(f in ctx.texto for f in _LISTAR_MENU):
        return 'sistema', {'texto': 'Páginas do seu painel:\n' + _menu(ctx, 30) + '\nPergunte "o que faz a página X?" para saber o que há em cada uma.'}
    aqui = any(f in ctx.texto for f in (' esta pagina', ' nesta pagina', ' desta pagina', ' este ecra', ' neste ecra', ' deste ecra'))
    if aqui and ctx.pagina and ctx.pagina in ctx.modulos and ctx.pagina != 'assistente':
        r = conhecimento.responder(ctx.pergunta, ctx.role, ctx.modulos, ctx.pagina)
        if r and r.get('destino') == ctx.pagina:
            return 'sistema', _acao(r)
    return None


def _fora_do_plano(ctx, view):
    """Aviso quando a página existe no painel mas o plano (pacote) da escola não a inclui."""
    if ctx.escola is None or not view:
        return ''
    from apps.tenants.pacotes import FUNCIONALIDADE_POR_MENU, funcionalidades_da_escola
    codigo = FUNCIONALIDADE_POR_MENU.get(view)
    incluidas = funcionalidades_da_escola(ctx.escola) if codigo else None
    return '\nAtenção: esta página não está incluída no plano actual da escola.' if incluidas is not None and codigo not in incluidas else ''


def do_sistema(ctx, estrito=False):
    """Resposta a partir dos ecrãs e guias do painel, se houver correspondência segura (estrito: todas as palavras)."""
    r = conhecimento.responder(ctx.pergunta, ctx.role, ctx.modulos, ctx.pagina, minimo=0.99 if estrito else conhecimento.LIMIAR_COBERTURA)
    if r is None:
        return None
    r['texto'] += _fora_do_plano(ctx, r.get('destino'))
    return 'sistema', _acao(r)


def nao_percebida(ctx, mensagem):
    """Última linha: a IA (se ligada); senão, diz que não sabe e propõe as páginas mais próximas. Nunca fica sem caminho."""
    texto = ia.responder(ctx.pergunta, ctx.role, ctx.modulos, ctx.escola, ctx.pagina, ctx.ia)
    if texto:
        return ia.INTENCAO, {'texto': texto}
    temas = conhecimento.proximos_temas(ctx.pergunta, ctx.role, ctx.modulos, ctx.pagina)
    if not temas:
        return 'desconhecida', {'texto': mensagem}
    nomes = [conhecimento._sem_parenteses(t) for t in temas]
    return 'desconhecida', {'texto': mensagem + ' Talvez esteja numa destas páginas: ' + ', '.join(f'«{n}»' for n in nomes) + '.',
                            'sugestoes': [f'O que faz a página {n}?' for n in nomes]}
