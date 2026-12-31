"""Relatório de Cadastro de Escola (PDF confidencial, só para o Super Admin).

Reúne, num só documento, todos os dados da instituição cadastrada e o acesso de cada conta da direcção
(código de utilizador e senha). Regras de PDF do SIGEIMA (docs/REGRAS_EXCEL_E_PDF.md): Times New Roman 12 pt,
entrelinha 18 pt, tabelas com `Paragraph` (palavras nunca se sobrepõem), cabeçalho azul centrado repetido em
cada página, moldura exterior grossa, linha dourada por baixo do cabeçalho, linhas interiores finas e zebra.

Senhas — o que se pode e não se pode mostrar:
  * conta ainda no 1.º acesso (``senha_redefinida=False``): a senha inicial aleatória lê-se da cópia cifrada;
  * senha definida no cadastro: existe só cifrada. Só se imprime se o pedido do cadastro a trouxer
    (``senhas_definidas``) E ela conferir com o hash gravado; nunca é guardada nem registada;
  * senha escolhida depois pelo utilizador: irrecuperável; o relatório diz como repô-la.
"""
import io
from decimal import Decimal
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage, KeepTogether, Spacer, Table

from apps.accounts.models import Usuario
from apps.documentos.services.pdf_service import (
    Paragraph, SimpleDocTemplate, TableStyle, _estilo_denso, getSampleStyleSheet, resolver_logo_documento_escola,
)
from common.utils.senha_inicial import senha_inicial_efectiva

AZUL = colors.HexColor('#1E3A8A')
DOURADO = colors.HexColor('#C9A227')
CINZA_LINHA = colors.HexColor('#94A3B8')
ZEBRA = colors.HexColor('#F1F5F9')
VERMELHO = colors.HexColor('#B91C1C')
LARGURA_UTIL = 26.7 * cm            # A4 horizontal (29,7 cm) com margens de 1,5 cm

URL_SISTEMA = 'https://sigeima.duckdns.org/'

# Perfis que entram neste relatório (a direcção e a secretaria; alunos e professores não pertencem ao cadastro).
PERFIS = {
    'ADMIN_ESCOLA': ('Director da Escola', 0),
    'DIRECTOR_ESCOLA': ('Director da Escola', 0),
    'DAP': ('Director Pedagógico', 1),
    'CHEFE_SECRETARIA': ('Chefe da Secretaria', 2),
    'SECRETARIA': ('Secretaria', 3),
    'FINANCEIRO': ('Financeiro', 4),
}
# Campo do pedido de cadastro que traz a senha escolhida para cada perfil.
CAMPO_SENHA_POR_PERFIL = {
    'ADMIN_ESCOLA': 'adminSenha', 'DIRECTOR_ESCOLA': 'adminSenha',
    'DAP': 'dapSenha', 'CHEFE_SECRETARIA': 'secretariaSenha',
}

SENHA_NAO_RECUPERAVEL = 'Definida pelo utilizador ou no cadastro (cifrada, não recuperável). Repor em «Gerir Senha».'


def _t(valor):
    """Texto seguro para um Paragraph (escapa & < >); vazio vira travessão."""
    texto = str(valor).strip() if valor not in (None, '') else ''
    return escape(texto) if texto else '—'


def _dinheiro(valor):
    try:
        v = Decimal(str(valor or 0)).quantize(Decimal('0.01'))
    except Exception:
        return '—'
    inteiro, _, dec = f'{v:.2f}'.partition('.')
    inteiro = f'{int(inteiro):,}'.replace(',', ' ')
    return f'{inteiro},{dec} MZN'


def _data(dt, com_hora=False):
    if not dt:
        return '—'
    try:
        dt = timezone.localtime(dt) if timezone.is_aware(dt) else dt
        return dt.strftime('%d/%m/%Y %H:%M' if com_hora else '%d/%m/%Y')
    except Exception:
        return str(dt)


def _estilos():
    base = getSampleStyleSheet()['Normal']
    return {
        'texto': _estilo_denso('RcTexto', base, fontSize=12, leading=16),
        'negrito': _estilo_denso('RcNegrito', base, fontSize=12, leading=16, fontName='Times-Bold'),
        'cab': _estilo_denso('RcCab', base, fontSize=12, leading=15, fontName='Times-Bold', alignment=1,
                             textColor=colors.white),
        'secao': _estilo_denso('RcSecao', base, fontSize=13, leading=18, fontName='Times-Bold', textColor=AZUL,
                               spaceBefore=6, spaceAfter=4),
        'titulo': _estilo_denso('RcTitulo', base, fontSize=16, leading=20, fontName='Times-Bold', alignment=1,
                                textColor=AZUL),
        'sub': _estilo_denso('RcSub', base, fontSize=12, leading=16, alignment=1),
        'aviso': _estilo_denso('RcAviso', base, fontSize=12, leading=16, fontName='Times-Bold', alignment=1,
                               textColor=VERMELHO),
        'senha': _estilo_denso('RcSenha', base, fontSize=13, leading=17, fontName='Times-Bold'),
        'nota': _estilo_denso('RcNota', base, fontSize=12, leading=16),
    }


def _estilo_tabela(com_cabecalho=True):
    cmds = [
        ('BOX', (0, 0), (-1, -1), 1.2, AZUL),
        ('INNERGRID', (0, 0), (-1, -1), 0.4, CINZA_LINHA),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5), ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]
    if com_cabecalho:
        cmds += [
            ('BACKGROUND', (0, 0), (-1, 0), AZUL),
            ('LINEBELOW', (0, 0), (-1, 0), 2, DOURADO),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, ZEBRA]),
        ]
    return TableStyle(cmds)


# --------------------------------------------------------------------------- dados

def _nome_classes(escola):
    nomes = []
    for c in (escola.classes_autorizadas or []):
        nomes.append(str(c.get('nome') if isinstance(c, dict) else c))
    return ', '.join(n for n in nomes if n) or 'Sem restrição'


def dados_da_escola(escola):
    """Pares (rótulo, valor) com todos os dados da instituição, na ordem em que aparecem no relatório."""
    ass = escola.assinaturas.order_by('-data_fim').first()
    plano = escola.plano or (ass.plano if ass else None)
    valor = ass.valor if ass else (plano.preco if plano else 0)
    pacote = escola.pacote.nome if escola.pacote else 'Acesso total'
    categoria = escola.get_categoria_escola_display() if escola.categoria_escola else '—'
    daps = [d for d in (escola.directores_pedagogicos or []) if isinstance(d, dict) and d.get('nome')]
    dap = '; '.join(f"{d['nome']} ({d['ciclo']}.º Ciclo)" if d.get('ciclo') else d['nome'] for d in daps) \
        or escola.dap_nome
    n_contas = Usuario.objects.filter(escola=escola, role__in=list(PERFIS)).count()
    pares = [
        ('Nome da instituição', escola.nome),
        ('Código oficial da escola', escola.codigo_escola),
        ('NUIT', escola.nif_cnpj),
        ('Estado', escola.status),
        ('E-mail institucional', escola.email),
        ('Telefone', (escola.telefone or '').strip()),
        ('Província', escola.provincia),
        ('Distrito', escola.distrito),
    ]
    if (escola.endereco or '').strip():
        pares.append(('Endereço', escola.endereco))
    pares += [
        ('Categoria', categoria),
        ('Regime curricular', escola.get_regime_curricular_display()),
        ('Classes autorizadas', _nome_classes(escola)),
        ('Ano lectivo activo', escola.ano_letivo_ativo),
        ('Data do cadastro', _data(escola.created_at, True)),
        ('Pacote de funcionalidades', pacote),
        ('Plano (período)', plano.nome if plano else '—'),
        ('Valor do contrato', _dinheiro(valor)),
        ('Validade do contrato', f"{_data(ass.data_inicio)} a {_data(ass.data_fim)}" if ass else '—'),
        ('Director da Escola', escola.director_nome),
        ('Director Pedagógico', dap),
        ('Chefe da Secretaria', escola.chefe_secretaria_nome),
        ('Contas de acesso', f'{n_contas} (ver a secção 2)'),
    ]
    return pares


def contas_da_escola(escola, senhas_definidas=None):
    """Contas da direcção com código de utilizador e senha (quando se pode mostrar). Não altera nada."""
    senhas_definidas = senhas_definidas or {}
    ciclos = {str(d.get('usuario_id')): d.get('ciclo') for d in (escola.directores_pedagogicos or [])
              if isinstance(d, dict) and d.get('usuario_id')}
    contas = []
    qs = Usuario.objects.filter(escola=escola, role__in=list(PERFIS)).order_by('date_joined')
    for u in qs:
        rotulo, ordem = PERFIS[u.role]
        ciclo = ciclos.get(str(u.id))
        if u.role == 'DAP' and ciclo:
            rotulo = f'{rotulo} — {ciclo}.º Ciclo'
        if not u.senha_redefinida:
            senha, tipo = senha_inicial_efectiva(u), 'inicial'
        else:
            candidata = str(senhas_definidas.get(CAMPO_SENHA_POR_PERFIL.get(u.role, ''), '') or '').strip()
            if candidata and u.check_password(candidata):
                senha, tipo = candidata, 'definida'
            else:
                senha, tipo = '', 'cifrada'
        contas.append({
            'ordem': (ordem, u.date_joined), 'perfil': rotulo, 'nome': u.nome, 'email': u.email,
            'codigo': u.codigo_acesso, 'senha': senha, 'tipo_senha': tipo,
            'activa': bool(u.ativo and u.is_active),
        })
    contas.sort(key=lambda c: c['ordem'])
    return contas


# --------------------------------------------------------------------------- PDF

def _tabela_dados(pares, est):
    """Dados da instituição em 4 colunas (rótulo | valor | rótulo | valor), larguras somam a largura útil."""
    larguras = [4.6 * cm, 8.75 * cm, 4.6 * cm, 8.75 * cm]
    longos = {'Classes autorizadas', 'Endereço'}
    linhas, pend = [], []
    estilos_extra = []
    largas = set()                      # linhas de valor largo (células 2 a 4 fundidas)

    def _par(rot, val):
        return [Paragraph(escape(rot), est['negrito']), Paragraph(_t(val), est['texto'])]

    for rot, val in pares:
        if rot in longos:
            if pend:                       # fecha a linha em curso antes de uma linha larga
                linhas.append(pend + ['', ''])
                pend = []
            linhas.append([Paragraph(escape(rot), est['negrito']), Paragraph(_t(val), est['texto']), '', ''])
            largas.add(len(linhas) - 1)
            estilos_extra.append(('SPAN', (1, len(linhas) - 1), (3, len(linhas) - 1)))
            continue
        pend += _par(rot, val)
        if len(pend) == 4:
            linhas.append(pend)
            pend = []
    if pend:
        linhas.append(pend + ['', ''])
    tabela = Table(linhas, colWidths=larguras)
    estilo = _estilo_tabela(com_cabecalho=False)
    for i in range(len(linhas)):        # fundo claro só nas células de rótulo (a 3.ª não existe nas linhas largas)
        estilo.add('BACKGROUND', (0, i), (0, i), ZEBRA)
        if i not in largas:
            estilo.add('BACKGROUND', (2, i), (2, i), ZEBRA)
    for cmd in estilos_extra:
        estilo.add(*cmd)
    tabela.setStyle(estilo)
    return tabela


def _tabela_contas(contas, est):
    larguras = [4.2 * cm, 5.3 * cm, 4.0 * cm, 6.4 * cm, 6.8 * cm]          # = 26,7 cm
    cab = [Paragraph(h, est['cab']) for h in ('Perfil', 'Nome', 'Código de utilizador', 'E-mail', 'Senha')]
    linhas = [cab]
    for c in contas:
        if c['tipo_senha'] == 'cifrada':
            senha = Paragraph(escape(SENHA_NAO_RECUPERAVEL), est['texto'])
        else:
            rotulo = 'inicial' if c['tipo_senha'] == 'inicial' else 'definida no cadastro'
            senha = Paragraph(f"{escape(c['senha']) or '—'}<br/><font name=\"Times-Italic\">({rotulo})</font>",
                              est['senha'])
        perfil = escape(c['perfil']) + ('' if c['activa'] else '<br/><font color="#B91C1C">(conta inactiva)</font>')
        linhas.append([Paragraph(perfil, est['negrito']), Paragraph(_t(c['nome']), est['texto']),
                       Paragraph(_t(c['codigo']), est['senha']), Paragraph(_t(c['email']), est['texto']), senha])
    if len(linhas) == 1:
        linhas.append([Paragraph('Esta escola ainda não tem contas da direcção.', est['texto']), '', '', '', ''])
    tabela = Table(linhas, colWidths=larguras, repeatRows=1)
    estilo = _estilo_tabela()
    estilo.add('ALIGN', (0, 0), (-1, 0), 'CENTER')
    if len(linhas) == 2 and not contas:
        estilo.add('SPAN', (0, 1), (-1, 1))
    tabela.setStyle(estilo)
    return tabela


def _rodape(emitido_por):
    carimbo = f"Emitido em {_data(timezone.now(), True)}" + (f" por {emitido_por}" if emitido_por else '')

    def desenhar(canvas, doc):
        canvas.saveState()
        canvas.setFont('Times-Roman', 10)
        canvas.setFillColor(colors.HexColor('#475569'))
        canvas.drawString(1.5 * cm, 0.9 * cm, f'SIGEIMA — Relatório de Cadastro · {carimbo}')
        canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 0.9 * cm, f'Página {doc.page}')
        canvas.setStrokeColor(AZUL)
        canvas.setLineWidth(0.6)
        canvas.line(1.5 * cm, 1.4 * cm, landscape(A4)[0] - 1.5 * cm, 1.4 * cm)
        canvas.restoreState()
    return desenhar


def gerar_relatorio_cadastro_pdf(escola, senhas_definidas=None, emitido_por=''):
    """Devolve os bytes do PDF do relatório de cadastro da escola."""
    est = _estilos()
    elementos = []

    logo_bytes, _, _, _ = resolver_logo_documento_escola(None)      # Emblema Nacional (documento do SIGEIMA)
    if logo_bytes:
        logo = RLImage(io.BytesIO(logo_bytes), width=1.6 * cm, height=1.6 * cm)
        logo.hAlign = 'CENTER'
        elementos += [logo, Spacer(1, 0.15 * cm)]
    elementos += [
        Paragraph('SIGEIMA — SISTEMA INFORMÁTICO DE GESTÃO ESCOLAR INTEGRADA E MONITORIA ACADÉMICA', est['sub']),
        Paragraph('Relatório de Cadastro de Instituição de Ensino', est['titulo']),
        Paragraph('DOCUMENTO CONFIDENCIAL — contém as credenciais de acesso da direcção. '
                  'Entregue-o apenas à Direcção da escola.', est['aviso']),
        Spacer(1, 0.3 * cm),
        Paragraph('1. Dados da instituição', est['secao']),
        _tabela_dados(dados_da_escola(escola), est),
        Spacer(1, 0.3 * cm),
    ]

    contas = contas_da_escola(escola, senhas_definidas)
    bloco_contas = [Paragraph('2. Contas de acesso e senhas', est['secao']), _tabela_contas(contas, est)]
    # Poucas contas: título e tabela ficam juntos na mesma página; muitas: a tabela parte-se e repete o cabeçalho.
    elementos += [KeepTogether(bloco_contas)] if len(contas) <= 6 else bloco_contas

    elementos += [
        Spacer(1, 0.3 * cm),
        Paragraph('3. Como entrar', est['secao']),
        Paragraph(f'Abra <b>{URL_SISTEMA}</b>, escreva o <b>código de utilizador</b> (ou o e-mail) e a senha da '
                  'conta. No primeiro acesso o sistema pede ao pessoal da escola que escolha uma senha nova e pessoal.',
                  est['nota']),
        Paragraph('A senha inicial é aleatória (formato XXXX-XXXX; maiúsculas e minúsculas valem o mesmo e o hífen é '
                  'opcional). Depois de a senha ser mudada ela deixa de poder ser consultada: '
                  'se for esquecida, o Super Admin repõe-na em «Gerir Senha».', est['nota']),
    ]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.2 * cm,
        bottomMargin=1.9 * cm, title=f'Relatório de Cadastro — {escola.nome}', author='SIGEIMA',
    )
    rodape = _rodape(emitido_por)
    doc.build(elementos, onFirstPage=rodape, onLaterPages=rodape)
    return buf.getvalue()
