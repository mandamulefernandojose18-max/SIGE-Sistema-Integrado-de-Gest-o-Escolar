"""
Pacotes de funcionalidades do SIGEIMA (Essencial, Pedagógico, Completo).

- Catálogo de funcionalidades (chave -> rótulo/descrição) usado na matriz do SuperAdmin e no menu das escolas.
- Mapeamento de prefixos da API para a funcionalidade que os protege (aplicado por middleware).
- Cálculo de preço por período: preço mensal do pacote x meses, menos o desconto da periodicidade,
  arredondado a 50 MZN.

Escola sem pacote atribuído (`pacote` nulo) mantém acesso total (retrocompatibilidade).
"""
import time
from decimal import Decimal, ROUND_HALF_UP

# (chave, rótulo, descrição)
CATALOGO_FUNCIONALIDADES = [
    ('exames', 'Exames e classes de exame', 'Configuração e lançamento de notas de exame, MEC.'),
    ('estatisticas', 'Estatísticas de aproveitamento', 'Indicadores de aproveitamento por turma e disciplina.'),
    ('rotina', 'Horários, sumários, presenças e ocorrências', 'Rotina diária da escola.'),
    ('pedagogia', 'Direcção de turma, área pedagógica e DAP', 'Gestão pedagógica e controlo DAP.'),
    ('comunicacao', 'Calendário, transferências e comunicados', 'Comunicação e movimentos de alunos.'),
    ('material_escolar', 'Material escolar', 'Gestão de material escolar.'),
    ('portal_aluno', 'Painel do Aluno e Encarregado', 'Acesso do aluno e do encarregado: notas, faltas e calendário.'),
    ('exportacao', 'Exportação PDF e Excel', 'Documentos oficiais e mapas em .pdf e .xlsx.'),
    ('financas', 'Finanças escolares e Painel Financeiro', 'Pagamentos escolares, despesas, impressão e acesso do perfil Financeiro.'),
    ('auditoria', 'Auditoria avançada', 'Registo detalhado de operações.'),
    ('ia_anti_ia', 'Provas Anti-IA e IA do Guião', 'Escudo anti-IA e assistente de IA (com quota).'),
    ('gateway', 'Gateway SMS, WhatsApp e pagamentos móveis', 'Canais digitais com custo por consumo.'),
    # Recursos comerciais adicionais (sem prefixo de API próprio: definem o que o plano promete à escola).
    ('correcao_provas', 'Correcção automática de provas para avaliações de múltipla escolha', 'Leitura óptica das folhas de resposta, lançamento na caderneta e provas corrigidas.'),
    ('folha_resposta', 'Folhas de resposta personalizadas para provas de múltipla escolha', 'Folhas por aluno/turma e dos admitidos a exame, com QR e código de barras.'),
    ('mapas_estatistica', 'Mapas de Estatística (início do ano)', 'Estatística 03/03 por turma, classe e escola.'),
    ('assistente', 'Assistente do sistema', 'Respostas e relatórios com os dados reais da escola.'),
    ('importacao', 'Importação de Excel/CSV', 'Preencher alunos, professores e notas a partir de ficheiros.'),
    ('documentos_pdf', 'Documentos oficiais em PDF', 'Boletins, declarações, certificados, pautas e guias com carimbo e verificação por QR.'),
    ('perfis_departamento', 'Perfis por departamento', 'Direcção, Secretaria, Pedagógico, Financeiro, Professor e Aluno com permissões próprias.'),
    ('app_movel', 'Aplicação móvel (Android/PWA)', 'Instalação no telemóvel e no computador (exclusivamente online).'),
    ('suporte_prioritario', 'Suporte prioritário', 'Atendimento prioritário do Engenheiro do Sistema.'),
    # Painéis por perfil (a Direcção é sempre incluída; o painel Financeiro segue 'financas' e o do Aluno segue 'portal_aluno').
    ('painel_secretaria', 'Painel da Secretaria', 'Acesso do Chefe de Secretaria e da Secretaria: matrículas, transferências e documentos.'),
    ('painel_pedagogico', 'Painel Pedagógico (DAP)', 'Acesso do Director Adjunto Pedagógico: plano curricular, desbloqueios e estatísticas.'),
    ('painel_professor', 'Painel do Professor', 'Acesso dos professores: caderneta, sumários, provas e correcção.'),
]
CHAVES_FUNCIONALIDADES = [c[0] for c in CATALOGO_FUNCIONALIDADES]

# Funcionalidades ainda não disponíveis: não aparecem nos planos nem se podem escolher. Os painéis por perfil
# ficam sempre incluídos (a escola nunca perde o acesso) e as chaves já gravadas num plano mantêm-se.
FUNCIONALIDADES_OCULTAS = {'painel_secretaria', 'painel_pedagogico', 'painel_professor',
                           'documentos_pdf', 'gateway', 'ia_anti_ia'}
PAINEIS_SEMPRE_INCLUIDOS = ['painel_secretaria', 'painel_pedagogico', 'painel_professor']
# Catálogo completo (com as ocultas): rótulos e descrições para os avisos de «página fora do plano».
CATALOGO_COMPLETO = list(CATALOGO_FUNCIONALIDADES)
# Catálogo mostrado ao Super Admin (sem as ocultas).
CATALOGO_FUNCIONALIDADES = [c for c in CATALOGO_FUNCIONALIDADES if c[0] not in FUNCIONALIDADES_OCULTAS]

# Página (id do menu) -> funcionalidade do plano que a protege. É a ÚNICA fonte: o frontend recebe-a da API
# (campo `menu_funcionalidades`), por isso nunca fica diferente do que o servidor aplica.
FUNCIONALIDADE_POR_MENU = {
    'exames': 'exames', 'calendario-exames': 'exames', 'termos-exame': 'exames',
    'estatisticas-aproveitamento': 'estatisticas', 'estatistica-pedagogica': 'estatisticas',
    'estatistica-inicio-turma': 'mapas_estatistica', 'estatistica-inicio-classe': 'mapas_estatistica',
    'estatistica-inicio-escola': 'mapas_estatistica',
    'horarios': 'rotina', 'sumarios': 'rotina', 'presencas': 'rotina', 'ocorrencias': 'rotina',
    'calendario': 'comunicacao', 'transferencias': 'comunicacao', 'comunicados': 'comunicacao', 'crm': 'comunicacao',
    'material-escolar': 'material_escolar',
    'aluno-notas': 'portal_aluno', 'aluno-faltas': 'portal_aluno', 'aluno-calendario': 'portal_aluno',
    'pagamentos': 'financas', 'contas-pagamento': 'financas', 'despesas': 'financas', 'aluno-pagamentos': 'financas',
    'auditoria': 'auditoria',
    'provas-anti-ia': 'ia_anti_ia', 'prompt-gateway': 'gateway',
    'folha-resposta': 'folha_resposta', 'correcao-provas': 'correcao_provas',
    'coordenadores-pedagogicos': 'pedagogia', 'atribuicoes-cargos': 'pedagogia', 'director-turma': 'pedagogia',
    'director-classe': 'pedagogia', 'minhas-atividades': 'pedagogia',
    'assistente': 'assistente',
}

# Páginas do núcleo oficial (nunca dependem do plano). Todo o id de menu tem de estar aqui ou em
# FUNCIONALIDADE_POR_MENU: o teste `test_menus_classificados` falha se alguém acrescentar uma página sem a classificar.
MENUS_NUCLEO = {
    'dashboard', 'escola', 'assinatura-escola', 'usuarios-senhas', 'funcionarios-secretaria', 'categorias-deficiencias',
    'homologacao', 'turmas', 'professores', 'cadastro-professores', 'regras-pedagogicas', 'plano-curricular', 'desbloqueio',
    'caderneta', 'pautas', 'alunos', 'certificados', 'impressao', 'aluno-perfil', 'professor-perfil', 'guias-marcha', 'prontidao',
    'inscricoes-online',
    'plano-alunos',
    # Só do Super Admin (não se aplicam às escolas)
    'saas', 'gestor-planos', 'administradores-escolas', 'pagamentos-saas', 'acessos',
}

# Subscrição expirada (escola inactiva) = só visualização: não se cadastra, edita, elimina, importa, exporta,
# descarrega nem imprime. Estas regras decidem o que é «ficheiro» (exportar/descarregar/imprimir/importar).
import re as _re

_PADRAO_ROTA_DE_FICHEIROS = _re.compile(
    r'(^|/)(exportar[\w-]*|exportacao|importar[\w-]*|importacao|pdf|xlsx|docx|zip|csv|download|descarregar[\w-]*|'
    r'imprimir|imprimir-[\w-]+|impressao|folhas-corrigidas)(/|$)'
    # documentos para imprimir (o calendário e os comunicados da escola são consulta e ficam abertos)
    r'|(^|/)documentos/(boletim|declaracao|certificado|recibo|ficha|lote|exportar-tabela|folha-resposta|classes)(/|$)'
    r'|\.(pdf|xlsx|docx|csv|zip)$',
    _re.IGNORECASE,
)
_FORMATOS_DE_FICHEIRO = {'pdf', 'xlsx', 'xls', 'docx', 'doc', 'csv', 'zip', 'excel', 'word'}
_TIPOS_DE_FICHEIRO = (
    'application/pdf', 'application/vnd.', 'application/msword', 'application/zip', 'application/x-zip',
    'application/octet-stream', 'text/csv',
)


def pedido_de_ficheiro(path, query=None):
    """True se o endereço (ou o `?formato=`/`?download=`) é de exportar, descarregar, imprimir ou importar."""
    if _PADRAO_ROTA_DE_FICHEIROS.search(path or ''):
        return True
    if query:
        if str(query.get('formato') or query.get('format') or '').lower() in _FORMATOS_DE_FICHEIRO:
            return True
        if str(query.get('download') or query.get('descarregar') or '').lower() in ('1', 'true', 'sim'):
            return True
    return False


def resposta_e_ficheiro(response):
    """True se a resposta é um ficheiro (anexo, PDF, Excel, Word, CSV, ZIP...). Rede de segurança do «só visualização»."""
    try:
        if str(response.get('Content-Disposition', '')).lower().startswith('attachment'):
            return True
        tipo = str(response.get('Content-Type', '')).lower()
    except Exception:
        return False
    return tipo.startswith(_TIPOS_DE_FICHEIRO)

# Limiares dos avisos de uso dos limites do plano (percentagem do limite).
LIMIARES_USO = (('atingido', 100), ('critico', 95), ('aviso', 80))

# Prefixos da API protegidos por funcionalidade (o núcleo MEC nunca é bloqueado).
PREFIXOS_API_FUNCIONALIDADE = [
    ('/api/v1/pagamentos', 'financas'),
    ('/api/v1/ferramentas/sms', 'gateway'),
    ('/api/v1/ferramentas/whatsapp', 'gateway'),
    ('/api/v1/ferramentas/pagamentos', 'gateway'),
    ('/api/v1/ferramentas/stats', 'gateway'),
    ('/api/v1/escudo', 'ia_anti_ia'),
    ('/api/v1/escola-admin/turmas/horarios', 'rotina'),
    ('/api/v1/turmas/horarios', 'rotina'),
    ('/api/v1/notas/planos-sumarios', 'rotina'),
    ('/api/v1/notas/ocorrencias', 'rotina'),
    ('/api/v1/alunos/presencas', 'rotina'),
    ('/api/v1/alunos/transferencias', 'comunicacao'),
    ('/api/v1/notas/calendario-exames', 'exames'),
    ('/api/v1/notas/juris-exame', 'exames'),
    ('/api/v1/notas/termos-exame', 'exames'),
    ('/api/v1/alunos/me/calendario-exames', 'portal_aluno'),
    ('/api/v1/documentos/calendario', 'comunicacao'),
    ('/api/v1/documentos/comunicados', 'comunicacao'),
    ('/api/v1/material-escolar', 'material_escolar'),
    ('/api/v1/notas/provas-fisicas', 'correcao_provas'),
    ('/api/v1/documentos/folha-resposta', 'folha_resposta'),
    ('/api/v1/impressao/folha-resposta', 'folha_resposta'),
    ('/api/v1/assistente', 'assistente'),
    # Páginas que dependem do plano e ainda não tinham a API protegida (o menu e a API seguem a mesma chave).
    ('/api/v1/alunos/estatistica-inicio-ano', 'mapas_estatistica'),
    ('/api/v1/pautas/estatisticas-gerais', 'estatisticas'),
    ('/api/v1/pedagogico/estatisticas', 'estatisticas'),
    ('/api/v1/pedagogico/coordenadores', 'pedagogia'),
    ('/api/v1/atribuicoes', 'pedagogia'),
    ('/api/v1/crm', 'comunicacao'),
]

PERIODOS_MESES = {'mensal': 1, 'trimestral': 3, 'semestral': 6, 'anual': 12}
# Descontos que reproduzem os preços actuais do plano Pedagógico (1500 / 4200 / 7800 / 14500 MZN).
DESCONTOS_PADRAO = {'mensal': 0, 'trimestral': 6.67, 'semestral': 13.33, 'anual': 19.44}

PACOTES_PADRAO = [
    {
        'codigo': 'essencial', 'nome': 'Essencial', 'ordem': 1, 'recomendado': False,
        'descricao': 'Núcleo oficial do MEC: alunos, turmas, caderneta, pautas e certificados.',
        'preco_mensal': Decimal('900'), 'limite_alunos': 300, 'limite_professores': 30,
        'funcionalidades': [],
    },
    {
        'codigo': 'pedagogico', 'nome': 'Pedagógico', 'ordem': 2, 'recomendado': True,
        'descricao': 'Gestão pedagógica completa: exames, rotina, DAP, comunicação e portal do aluno.',
        'preco_mensal': Decimal('1500'), 'limite_alunos': 800, 'limite_professores': 80,
        'funcionalidades': ['exames', 'estatisticas', 'rotina', 'pedagogia', 'comunicacao',
                            'material_escolar', 'portal_aluno', 'exportacao'],
    },
    {
        'codigo': 'completo', 'nome': 'Completo', 'ordem': 3, 'recomendado': False,
        'descricao': 'Tudo do Pedagógico, mais finanças, auditoria, IA e canais digitais.',
        'preco_mensal': Decimal('2400'), 'limite_alunos': 2000, 'limite_professores': 200,
        'funcionalidades': list(CHAVES_FUNCIONALIDADES),
    },
]


def preco_periodo(preco_mensal, meses, desconto_pct):
    """Preço do período = mensal x meses x (1 - desconto), arredondado a 50 MZN."""
    bruto = Decimal(str(preco_mensal)) * Decimal(meses)
    liquido = bruto * (Decimal('100') - Decimal(str(desconto_pct))) / Decimal('100')
    return (liquido / Decimal('50')).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * Decimal('50')


def desconto_periodo(pacote, periodicidade):
    """Desconto (%) do pacote para uma periodicidade (mensal/trimestral/semestral/anual)."""
    descontos = {**DESCONTOS_PADRAO, **(getattr(pacote, 'descontos', None) or {})}
    return Decimal(str(descontos.get(str(periodicidade).lower(), 0)))


def tabela_precos(pacote):
    """Preços por periodicidade de um pacote, com o desconto aplicado."""
    descontos = {**DESCONTOS_PADRAO, **(pacote.descontos or {})}
    saida = {}
    for periodo, meses in PERIODOS_MESES.items():
        d = descontos.get(periodo, 0)
        saida[periodo] = {
            'meses': meses,
            'desconto_percentual': float(d),
            'preco': float(preco_periodo(pacote.preco_mensal, meses, d)),
            'preco_mensal_equivalente': float((preco_periodo(pacote.preco_mensal, meses, d) / meses).quantize(Decimal('1'))),
        }
    return saida


def normalizar_escaloes(lista):
    """
    Valida e normaliza os escalões de volume. Devolve a lista limpa ou levanta ValueError com a mensagem para o utilizador.
    Regras: começa em 1; cada escalão começa logo a seguir ao anterior; só o último vai «até ∞» (ate nulo); valores >= 0.
    """
    if not isinstance(lista, list):
        raise ValueError('Os escalões devem ser uma lista.')
    limpo, esperado = [], 1
    for i, it in enumerate(lista, 1):
        if not isinstance(it, dict):
            raise ValueError(f'Escalão {i}: formato inválido.')
        try:
            de = int(it.get('de'))
            ate = None if it.get('ate') in (None, '') else int(it.get('ate'))
            tarifa = Decimal(str(it.get('preco_unidade')))
            minimo = Decimal(str(it.get('minimo_mensal')))
        except Exception:
            raise ValueError(f'Escalão {i}: indique o início, o fim, o preço por unidade e o mínimo mensal.')
        if de != esperado:
            raise ValueError(f'Escalão {i}: deve começar em {esperado} (sem lacunas nem sobreposição com o anterior).')
        if ate is None and i != len(lista):
            raise ValueError(f'Escalão {i}: só o último escalão pode ficar sem fim («até ∞»).')
        if ate is not None and ate < de:
            raise ValueError(f'Escalão {i}: o fim ({ate}) não pode ser inferior ao início ({de}).')
        if tarifa < 0 or minimo < 0:
            raise ValueError(f'Escalão {i}: os valores não podem ser negativos.')
        limpo.append({'de': de, 'ate': ate, 'preco_unidade': float(tarifa), 'minimo_mensal': float(minimo)})
        esperado = (ate + 1) if ate is not None else None
    if limpo and limpo[-1]['ate'] is not None:
        raise ValueError('O último escalão deve ir «até ∞» (sem fim), para cobrir qualquer número de alunos.')
    return limpo


def escalao_para(pacote, quantidade):
    """Escalão que cobre `quantidade` (>=1); None se o pacote não tem escalões."""
    esc = getattr(pacote, 'escaloes', None) or []
    if not esc:
        return None
    n = max(int(quantidade or 0), 1)
    for e in esc:
        if n >= e['de'] and (e['ate'] is None or n <= e['ate']):
            return e
    return esc[-1]


def mensal_por_escaloes(pacote, quantidade):
    """Mensalidade pelos escalões: maior valor entre tarifa x activos e o mínimo mensal; None sem escalões."""
    e = escalao_para(pacote, quantidade)
    if e is None:
        return None
    por_volume = Decimal(str(e['preco_unidade'])) * Decimal(int(quantidade or 0))
    return max(por_volume, Decimal(str(e['minimo_mensal']))).quantize(Decimal('0.01'))


def tabela_escaloes(pacote):
    """Escalões com os valores de cada período (por unidade e mínimo do período, com o desconto do período)."""
    esc = getattr(pacote, 'escaloes', None) or []
    if not esc:
        return []
    descontos = {**DESCONTOS_PADRAO, **(getattr(pacote, 'descontos', None) or {})}
    saida = []
    for e in esc:
        periodos = {}
        for periodo, meses in PERIODOS_MESES.items():
            fator = (Decimal('100') - Decimal(str(descontos.get(periodo, 0)))) / Decimal('100')
            periodos[periodo] = {
                'preco_unidade': float((Decimal(str(e['preco_unidade'])) * meses * fator).quantize(Decimal('0.01'))),
                'minimo': float(preco_periodo(e['minimo_mensal'], meses, descontos.get(periodo, 0))),
            }
        saida.append({**e, 'periodos': periodos})
    return saida


def contar_activos(escola):
    """Alunos activos da escola (base da mensalidade por escalões)."""
    from apps.alunos.models import Aluno
    return Aluno.objects.filter(escola=escola, status='ATIVO').count()


def alunos_a_facturar(escola, manual=None):
    """
    (quantidade, origem). Havendo alunos activos no sistema, conta SEMPRE o sistema (automático);
    o número manual só vale enquanto a escola ainda não tem alunos activos.
    """
    n = contar_activos(escola)
    if n > 0:
        return n, 'automatico'
    if manual:
        return int(manual), 'manual'
    return 0, 'sem_alunos'


# ---- Funcionalidades efectivas de uma escola (cache curto, como o estado da assinatura) ----
_CACHE = {}
_TTL = 45


def limpar_cache_funcionalidades(escola_id=None):
    if escola_id:
        _CACHE.pop(str(escola_id), None)
    else:
        _CACHE.clear()


def funcionalidades_da_escola(escola):
    """Lista de chaves incluídas no pacote da escola; None = acesso total (sem pacote)."""
    if escola is None:
        return None
    chave = str(escola.id)
    agora = time.time()
    c = _CACHE.get(chave)
    if c and agora - c[0] < _TTL:
        return c[1]
    from .models import Pacote
    pacote_id = getattr(escola, 'pacote_id', None)
    if not pacote_id:
        valor = None
    else:
        p = Pacote.objects.filter(id=pacote_id).only('funcionalidades').first()
        valor = None if p is None else list(dict.fromkeys(list(p.funcionalidades or []) + PAINEIS_SEMPRE_INCLUIDOS))
    _CACHE[chave] = (agora, valor)
    return valor


# Perfil -> permissão do plano que dá acesso ao respectivo painel (a Direcção nunca é bloqueada).
PERMISSAO_POR_PERFIL = {
    'CHEFE_SECRETARIA': 'painel_secretaria', 'SECRETARIA': 'painel_secretaria',
    'DAP': 'painel_pedagogico', 'PROFESSOR': 'painel_professor',
    'FINANCEIRO': 'financas', 'ALUNO': 'portal_aluno', 'ENCARREGADO': 'portal_aluno',
}
# Rotas que continuam acessíveis a um perfil bloqueado (iniciar/terminar sessão e ler a própria sessão).
ROTAS_LIVRES_PERFIL = ('/api/v1/auth/',)

# Rotas usadas pelo núcleo MEC (ex.: caderneta) que ficam sempre acessíveis.
EXCECOES_NUCLEO = (
    '/api/v1/alunos/presencas/faltas-trimestre',
    # Lidos no arranque de qualquer professor para saber que páginas de cargo mostrar (nunca bloqueiam a entrada).
    '/api/v1/atribuicoes/meus-cargos',
    '/api/v1/pedagogico/meus-cargos',
)


def mensagem_limite_excedido(escola, tipo):
    """
    Mensagem de erro se a escola já atingiu o limite do pacote ('alunos' ou 'professores'); None se pode adicionar.
    Escola sem pacote não tem limite.
    """
    if escola is None or not getattr(escola, 'pacote_id', None):
        return None
    pacote = escola.pacote
    if tipo == 'alunos':
        from apps.alunos.models import Aluno
        atual, limite, rotulo = Aluno.objects.filter(escola=escola).count(), pacote.limite_alunos, 'alunos'
    else:
        from apps.professores.models import Professor
        atual, limite, rotulo = Professor.objects.filter(escola=escola).count(), pacote.limite_professores, 'professores'
    if atual >= limite:
        return (f'Limite do pacote {pacote.nome} atingido: {atual} de {limite} {rotulo}. '
                f'Contacte o Engenheiro do Sistema para mudar para um pacote superior.')
    return None


# Limites adicionais que o sistema realmente aplica (chave -> rótulo). Alunos e professores têm campos próprios.
# Para acrescentar um novo, juntar aqui a chave e a contagem em _contar_limite e aplicar mensagem_limite_extra ao criar o item.
LIMITES_CATALOGO = {'turmas': 'Turmas', 'disciplinas': 'Disciplinas'}


def _contar_limite(escola, chave):
    if chave == 'turmas':
        from apps.turmas.models import Turma
        return Turma.objects.filter(escola=escola).count()
    if chave == 'disciplinas':
        from apps.disciplinas.models import Disciplina
        return Disciplina.objects.filter(escola=escola).count()
    return None


def mensagem_limite_extra(escola, chave):
    """Limite adicional (definido no plano) de um item contável; None se não há limite ou ainda cabe."""
    if escola is None or not getattr(escola, 'pacote_id', None) or chave not in LIMITES_CATALOGO:
        return None
    pacote = escola.pacote
    item = next((x for x in (pacote.limites or []) if x.get('chave') == chave), None)
    if item is None:
        return None
    atual = _contar_limite(escola, chave)
    if atual >= int(item.get('valor', 0)):
        return (f"Limite do pacote {pacote.nome} atingido: {atual} de {item['valor']} {LIMITES_CATALOGO[chave].lower()}. "
                f'Contacte o Engenheiro do Sistema para mudar para um pacote superior.')
    return None


def mensagem_limite_para(escola, chave, novos):
    """Como `mensagem_limite_extra`, mas para criar vários itens de uma vez."""
    if escola is None or not getattr(escola, 'pacote_id', None) or novos <= 0:
        return None
    pacote = escola.pacote
    item = next((x for x in (pacote.limites or []) if x.get('chave') == chave), None)
    if item is None or chave not in LIMITES_CATALOGO:
        return None
    livres = max(0, int(item.get('valor', 0)) - _contar_limite(escola, chave))
    if novos > livres:
        return (f"Limite do pacote {pacote.nome}: pode criar mais {livres} {LIMITES_CATALOGO[chave].lower()} "
                f"e este pedido cria {novos}. Contacte o Engenheiro do Sistema para mudar para um pacote superior.")
    return None


def funcionalidade_para_caminho(caminho):
    if caminho.startswith(EXCECOES_NUCLEO):
        return None
    for prefixo, chave in PREFIXOS_API_FUNCIONALIDADE:
        if caminho.startswith(prefixo):
            return chave
    return None
