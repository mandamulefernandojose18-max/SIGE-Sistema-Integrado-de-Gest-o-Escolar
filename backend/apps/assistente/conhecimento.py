"""
Conhecimento do Assistente sobre o PRÓPRIO sistema, sempre actual: junta o que o extractor lê dos ecrãs (extractor.py) com os
guias (guias.py) e responde a perguntas livres — "como…", "onde está o botão…", "que campos tem…", "o que faz esta página?".

Regra de segurança igual à do resto do assistente: só entram páginas e guias do painel do perfil (modulos.py).
Sem correspondência suficiente não responde (devolve None): nunca adivinha.
"""
import json
import math
import re

from . import capacidades as cap
from . import extractor, guias, guias_seguranca

LIMIAR_COBERTURA = 0.6      # parte (ponderada) das palavras da pergunta que o tema tem de conter

_PALAVRAS_VAZIAS = set(
    'como onde que qual quais quando para por pra com sem sobre posso pode podemos podem devo deve quero queria preciso gostaria gostava saber fazer faco faz feito '
    'este esta estes estas esse essa isso isto aquele aqui ali pagina ecra tela portal sistema sige botao menu campo dado opcao area '
    'se ha ter tem tenho serve sao ser estar estou me lhe mais favor por olha diga explica explicar ajuda ajudar funciona funcionam consigo consegue '
    'meu minha meus minhas seu sua nosso nossa dele dela ele ela eles elas voce tu eu nos um uma uns umas ao aos pelo pela num numa '
    'mas ou ja ainda tambem agora depois antes primeiro so apenas muito pouco algum alguma todos todas cada outro outra novo nova fasso facam'.split())

# Verbos de acção comuns a quase todas as páginas: contam menos do que o assunto ("descarregar o MATERIAL").
_ACCOES = frozenset(['registar', 'eliminar', 'exportar', 'editar', 'emitir', 'ver', 'guardar', 'enviar', 'configurar', 'aprovar'])

# Palavras diferentes com o mesmo sentido (depois de tirar plural e levar o verbo ao infinitivo).
_SINONIMOS = {
    **dict.fromkeys(['cadastrar', 'inscrever', 'adicionar', 'criar', 'inserir', 'introduzir', 'lancar', 'acrescentar', 'registro', 'registrar', 'cadastro',
                     'registo', 'adiciono', 'insiro', 'introduzo', 'inscrevo', 'matricular', 'meter', 'meto', 'colocar', 'coloco', 'ponho'], 'registar'),
    **dict.fromkeys(['chamada'], 'presenca'),
    **dict.fromkeys(['recebeu', 'recebido', 'recebimento', 'arrecadou', 'arrecadado'], 'receita'),
    **dict.fromkeys(['devedor'], 'propina'),
    **dict.fromkeys(['apagar', 'remover', 'excluir', 'deletar', 'eliminacao', 'apago', 'removo', 'excluo'], 'eliminar'),
    **dict.fromkeys(['imprimir', 'descarregar', 'descarrego', 'baixar', 'download', 'extrair', 'impressao', 'exportacao', 'imprimo', 'baixo'], 'exportar'),
    **dict.fromkeys(['mudar', 'alterar', 'modificar', 'actualizar', 'atualizar', 'trocar', 'mudo', 'troco', 'modifico', 'actualizo', 'atualizo', 'edicao'], 'editar'),
    **dict.fromkeys(['gerar', 'gero', 'emissao', 'tirar'], 'emitir'),
    **dict.fromkeys(['corrigir', 'corrijo', 'correcao', 'corrigida', 'corrigido'], 'correccao'),
    **dict.fromkeys(['palavra', 'passe', 'password', 'pass'], 'senha'),
    **dict.fromkeys(['estudante', 'educando', 'discente', 'aluna'], 'aluno'),
    **dict.fromkeys(['docente', 'professora'], 'professor'),
    **dict.fromkeys(['mensalidade'], 'propina'),
    **dict.fromkeys(['logo'], 'logotipo'),
    **dict.fromkeys(['gravar', 'salvar', 'gravo', 'salvo'], 'guardar'),
    **dict.fromkeys(['visualizar', 'consultar', 'mostrar', 'mostra', 'vejo', 'consulto'], 'ver'),
    **dict.fromkeys(['nomeio', 'nomeacao'], 'nomear'),
    **dict.fromkeys(['suspendo', 'suspensao'], 'suspender'),
    **dict.fromkeys(['bloqueio', 'bloqueo'], 'bloquear'),
    **dict.fromkeys(['anulo', 'anulacao'], 'anular'),
    **dict.fromkeys(['configuro', 'configuracao', 'defino', 'definicao'], 'configurar'),
    **dict.fromkeys(['aprovo', 'aprovacao'], 'aprovar'),
    **dict.fromkeys(['envio', 'enviado'], 'enviar'),
    **dict.fromkeys(['distribuicao'], 'distribuir'),
    **dict.fromkeys(['mpesa'], 'pesa'),
    **dict.fromkeys(['ferias'], 'feria'),
}

_CACHE = {}


def _sem_parenteses(texto):
    return re.sub(r'\s*\([^()]*\)', '', texto or '').strip()


def palavras(texto):
    """Palavras com sentido de um texto, na forma canónica (usada na pergunta E no conhecimento)."""
    out = []
    for t in cap.normalizar(texto).split():
        if len(t) < 3 or t in cap._ARTIGOS or t in _PALAVRAS_VAZIAS:
            continue
        t = _SINONIMOS.get(t, cap._VERBOS.get(t, t))
        t = cap._singular(t)
        t = _SINONIMOS.get(t, cap._VERBOS.get(t, t))
        if t not in _PALAVRAS_VAZIAS:
            out.append(t)
    return out


def dados():
    """O conhecimento extraído: em desenvolvimento lê os ecrãs; em produção lê o ficheiro gerado no deploy (e relê se mudar)."""
    if (extractor.FRONTEND / 'js' / 'app.js').exists():
        versao = ('fonte', max((f.stat().st_mtime for p in ('pages/*/*.html', 'js/modules/*/*.js', 'js/app.js') for f in extractor.FRONTEND.glob(p)), default=0))
        ler = extractor.gerar
    elif extractor.DESTINO.exists():
        versao = ('ficheiro', extractor.DESTINO.stat().st_mtime)

        def ler():
            return json.loads(extractor.DESTINO.read_text(encoding='utf-8'))
    else:
        return {'mapa_paineis': {}, 'proprios': {}, 'titulos': {}, 'ecras': {}, 'versao': None}
    if _CACHE.get('versao') != versao:
        _CACHE.clear()
        _CACHE.update(versao=versao, dados={**(ler() or {}), 'versao': versao})
    return _CACHE['dados']


def _titulo(d, role, view):
    painel = d.get('mapa_paineis', {}).get(role, '')
    t = d.get('titulos', {}).get(view, {})
    return t.get(painel) or t.get('painel-direcao') or t.get('*') or next(iter(t.values()), None)


def _ecra(d, role, view):
    """O conteúdo do ecrã que este perfil abre (mesma regra de pastas do frontend)."""
    painel = d.get('mapa_paineis', {}).get(role, '')
    pasta = painel if view in d.get('proprios', {}).get(painel, []) else ('painel-superadmin' if painel == 'painel-superadmin' else 'painel-escola')
    ecras = d.get('ecras', {})
    for p in (pasta, 'painel-escola', 'painel-superadmin', 'painel-professor', 'painel-aluno', 'painel-financeiro'):
        if f'{p}/{view}' in ecras:
            return ecras[f'{p}/{view}']
    return {}


class Tema:
    """Uma página do painel: o que o ecrã tem + os guias que falam dela."""

    def __init__(self, view, titulo, categoria, ecra, guias):
        self.view, self.titulo, self.categoria, self.ecra, self.guias = view, titulo, categoria, ecra, guias
        pesos = {}

        def juntar(textos, peso):
            for t in textos:
                for p in palavras(t):
                    pesos[p] = max(pesos.get(p, 0), peso)

        for g in guias:
            juntar([g['texto']], 1.0)
            juntar(g['chaves'], 3.0)
        juntar(ecra.get('notas', []), 1.0)
        juntar(ecra.get('colunas', []), 1.0)
        juntar(ecra.get('campos', []), 1.5)
        juntar(ecra.get('seccoes', []) + ecra.get('abas', []) + ecra.get('janelas', []), 2.0)
        juntar(ecra.get('botoes', []), 2.5)
        juntar([titulo], 3.0)
        self.pesos = pesos
        self.nucleo = set(palavras(titulo))
        self.rotulos = [(campo, r, set(palavras(r))) for campo in ('botoes', 'abas', 'janelas', 'campos', 'seccoes', 'colunas') for r in ecra.get(campo, [])]


def _guias_permitidos(role, modulos):
    textos = {'guia_' + g['id']: g['texto'] for g in guias.GUIAS + guias_seguranca.GUIAS_SEGURANCA}
    textos.pop('guia_assistente_guia', None)      # a ajuda do próprio assistente não é um guia de página
    out = []
    for c in cap.CAPACIDADES:
        if c.nome not in textos or not cap.permitido(c, role, modulos):
            continue
        out.append({'texto': textos[c.nome], 'destino': c.destino_proprio if (role in cap.PROPRIO and c.destino_proprio) else c.destino, 'chaves': c.chaves, 'nome': c.nome})
    return out


def temas(role, modulos):
    """Temas do painel deste perfil (reconstruídos só quando os ecrãs mudam)."""
    d = dados()
    chave = (role, frozenset(modulos), len(cap.CAPACIDADES))
    guardados = _CACHE.setdefault('temas', {})
    if chave not in guardados:
        guias = _guias_permitidos(role, modulos)
        lista = []
        for view in sorted(modulos):
            t = _titulo(d, role, view)
            if not t:
                continue
            lista.append(Tema(view, t[0], t[1] or '', _ecra(d, role, view), [g for g in guias if g['destino'] == view]))
        soltos = [g for g in guias if g['destino'] not in modulos]
        for g in soltos:    # guias sem página (sair, recuperar acesso, menu…): cada um é um tema
            lista.append(Tema(None, '', '', {}, [g]))
        guardados[chave] = lista
    return guardados[chave]


def _corrigir(palavra, vocabulario):
    """Erro de escrita numa palavra longa ("certficado")."""
    import difflib
    if palavra in vocabulario or len(palavra) < 6:
        return palavra
    m = difflib.get_close_matches(palavra, vocabulario, n=1, cutoff=0.86)
    return m[0] if m else palavra


def procurar(pergunta, role, modulos, pagina=None, k=4):
    """[(pontos, cobertura, rótulos_que_casam, Tema, palavras)] do mais provável para o menos."""
    lista = temas(role, modulos)
    if not lista:
        return []
    frequencia = {}
    for t in lista:
        for p in t.pesos:
            frequencia[p] = frequencia.get(p, 0) + 1
    q = list(dict.fromkeys(_corrigir(p, frequencia) for p in palavras(pergunta)))
    if not q:
        return []
    idf = {p: math.log(1 + len(lista) / (frequencia.get(p, 0) or 0.5)) * (0.5 if p in _ACCOES else 1) for p in q}
    total = sum(idf.values())
    out = []
    for t in lista:
        achadas = [p for p in q if p in t.pesos]
        if not achadas:
            continue
        cobertura = sum(idf[p] for p in achadas) / total
        pontos = sum(idf[p] * t.pesos[p] for p in achadas)
        rotulos = []
        for campo, rotulo, tokens in t.rotulos:
            comum = tokens & set(q)
            if comum:
                rotulos.append((sum(idf[p] for p in comum) / total, len(comum) / len(tokens), campo, rotulo))
        rotulos.sort(key=lambda r: (-r[0], -r[1]))
        if rotulos:
            pontos += 3 * rotulos[0][0] * total
        pontos += 2 * sum(idf[p] for p in achadas if p in t.nucleo)
        if pagina and t.view == pagina:
            pontos += 1.5
        out.append((pontos * cobertura, cobertura, rotulos, t, q))
    out.sort(key=lambda x: -x[0])
    return out[:k]


def _frases(texto, q, maximo=3):
    """As frases do guia que melhor respondem (mantém a ordem original e o contexto da primeira)."""
    frases = [f.strip() for f in re.split(r'(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÀÇ«"0-9])', texto) if f.strip()]
    if len(frases) <= maximo:
        return ' '.join(frases)
    pontos = [(len(set(palavras(f)) & set(q)), -i) for i, f in enumerate(frases)]
    melhores = [i for _p, i in sorted(((p, -menos_i) for p, menos_i in pontos if p > 0), key=lambda x: (-x[0], x[1]))][:maximo]
    if not melhores:
        melhores = list(range(maximo))
    return ' '.join(frases[i] for i in sorted(melhores))


def _guia_do_tema(tema, q):
    if not tema.guias:
        return None
    return max(tema.guias, key=lambda g: (len(set(palavras(' '.join(g['chaves']))) & set(q)) * 3 + len(set(palavras(g['texto'])) & set(q)),
                                          -len(g['texto']) if set(q) else 0))


def _onde(tema):
    return f'Na página «{tema.titulo}»' + (f' (menu lateral, {tema.categoria})' if tema.categoria else '')


def _linha(titulo, itens, maximo=14):
    itens = [f'«{i}»' for i in itens]
    return f'{titulo}: ' + cap._lista(itens, maximo) + '.' if itens else ''


def descrever(tema, intencao='pagina', q=()):
    """Resposta sobre uma página inteira, só com o que ela realmente tem."""
    e = tema.ecra
    partes = [_onde(tema) + ':']
    guia = _guia_do_tema(tema, q)
    if intencao == 'campos':
        partes.append(_linha('Campos', e.get('campos', []), 30) or 'Esta página não tem campos a preencher.')
        if e.get('obrigatorios'):
            partes.append(_linha('Obrigatórios', e['obrigatorios'], 20))
    elif intencao == 'botoes':
        partes.append(_linha('Botões', e.get('botoes', []), 30) or 'Esta página não tem botões próprios.')
    else:
        if guia:
            partes.append(guia['texto'] if len(guia['texto']) <= 700 else _frases(guia['texto'], q, 4))
        partes.append(_linha('Separadores', e.get('abas', [])))
        if not guia:
            partes.append(_linha('Secções', e.get('seccoes', []), 8))
        partes.append(_linha('O que pode fazer (botões)', e.get('botoes', [])))
        if not guia:
            partes.append(_linha('Campos', e.get('campos', [])))
            partes.append(_linha('A lista mostra', e.get('colunas', [])))
    if len(partes) == 1:
        partes.append('Abra a página para ver o conteúdo.')
    return '\n'.join(p for p in partes if p)


def intencao_da_pergunta(texto):
    if any(f in texto for f in (' que campos', ' quais os campos', ' quais sao os campos', ' o que preencher', ' o que preciso preencher', ' que dados preciso', ' campos obrigatorios')):
        return 'campos'
    if any(f in texto for f in (' que botoes', ' quais os botoes', ' quais sao os botoes')):
        return 'botoes'
    if any(f in texto for f in (' o que faz ', ' para que serve', ' o que posso fazer', ' o que e a pagina', ' o que tem ', ' explica', ' como funciona', ' fala me sobre', ' ajuda com', ' ajuda sobre')):
        return 'pagina'
    return 'como'


def responder(pergunta, role, modulos, pagina=None, minimo=LIMIAR_COBERTURA):
    """Resposta a uma pergunta sobre o sistema, ou None. Devolve {'texto', 'destino', 'rotulo', 'sugestoes'}."""
    texto = cap.normalizar(pergunta)
    intencao = intencao_da_pergunta(texto)
    achados = procurar(pergunta, role, modulos, pagina)
    aqui = any(f in texto for f in (' esta pagina', ' nesta pagina', ' deste ecra', ' este ecra', ' neste ecra', ' aqui '))
    if aqui and pagina and pagina in modulos:
        tema = next((t for t in temas(role, modulos) if t.view == pagina), None)
        if tema and (not achados or intencao != 'como' or achados[0][3] is not tema):
            return _fechar(tema, descrever(tema, intencao, palavras(pergunta)), [])
    if not achados:
        return None
    _pontos, cobertura, rotulos, tema, q = achados[0]
    forte = any(tema.pesos[p] >= 2 for p in q if p in tema.pesos)
    if cobertura < minimo or not forte or (len(q) == 1 and tema.pesos.get(q[0], 0) < 2.5):
        return None
    outros = [t for p, c, _r, t, _q in achados[1:] if c >= LIMIAR_COBERTURA and t.view and t is not tema]
    if tema.view is None:        # guia sem página
        return _fechar(tema, _frases(tema.guias[0]['texto'], q, 4), outros)
    if intencao != 'como':
        return _fechar(tema, descrever(tema, intencao, q), outros)
    guia = _guia_do_tema(tema, q)
    botoes = [r for _peso, _justeza, campo, r in rotulos if campo == 'botoes'][:3]
    outros_rotulos = [r for peso, _justeza, campo, r in rotulos if campo in ('abas', 'janelas', 'campos') and peso >= 0.4][:3]
    partes = [_onde(tema) + ':']
    if botoes:
        partes.append(('Use o botão ' if len(botoes) == 1 else 'Use os botões ') + ', '.join(f'«{b}»' for b in botoes) + '.')
    if outros_rotulos:
        partes.append('Veja também: ' + ', '.join(f'«{r}»' for r in outros_rotulos) + '.')
    if guia and set(palavras(guia['texto'] + ' ' + ' '.join(guia['chaves']))) & set(q):
        partes.append(_frases(guia['texto'], q))
    if len(partes) == 1:
        partes.append(_linha('Botões', tema.ecra.get('botoes', [])) or 'Abra a página para continuar.')
    return _fechar(tema, '\n'.join(partes), outros)


def _fechar(tema, texto, outros):
    r = {'texto': texto, 'destino': tema.view, 'rotulo': f'Abrir {_sem_parenteses(tema.titulo)}' if tema.view else None}
    if outros:
        r['sugestoes'] = [f'O que faz a página {_sem_parenteses(t.titulo)}?' for t in outros[:3]]
    return r


def proximos_temas(pergunta, role, modulos, pagina=None, k=3):
    """Títulos das páginas mais parecidas com uma pergunta que não foi percebida (para "quis dizer…?")."""
    return [t.titulo for _p, c, _r, t, _q in procurar(pergunta, role, modulos, pagina, k + 2) if t.view and c >= 0.3][:k]


def paginas_por_categoria(role, modulos):
    """{categoria: [títulos]} do painel — a lista do que se pode perguntar, sempre igual ao menu real."""
    d, out = dados(), {}
    for view in sorted(modulos):
        t = _titulo(d, role, view)
        if t and view != 'assistente':
            out.setdefault(t[1] or 'Geral', []).append(_sem_parenteses(t[0]))
    return out


def contexto_para_ia(pergunta, role, modulos, pagina=None, limite=6000):
    """Excertos (só do painel do perfil) para a camada de IA opcional. Sem dados de pessoas."""
    achados = procurar(pergunta, role, modulos, pagina, 5)
    blocos = [descrever(t, 'pagina', q) if t.view else t.guias[0]['texto'] for _p, _c, _r, t, q in achados]
    menu = '; '.join(f'{c}: {", ".join(v)}' for c, v in paginas_por_categoria(role, modulos).items())
    regras = ' '.join(cap.TEXTO_REGRA.values()) + ' ' + cap.APROVACAO_GERAL + ' ' + cap.APROVACAO_12
    return f'MENU DO UTILIZADOR: {menu}\n\nPÁGINAS E GUIAS RELEVANTES:\n' + '\n\n'.join(blocos)[:limite] + f'\n\nREGRAS DO MEC: {regras}'
