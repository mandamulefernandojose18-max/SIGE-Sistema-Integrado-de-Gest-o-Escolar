"""Boletim de Inscrição (online) em PDF, com a nota do estado do pagamento. Uma página A4, Times New Roman 12.

Nunca leva a matrícula nem o código de acesso: a senha inicial deriva deles e o boletim sai no portal público.
"""
import io

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm

from apps.documentos.services.pdf_service import (
    Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, gerar_cabecalho_mec, getSampleStyleSheet,
)
from apps.tenants.identidade_visual import cor_titulo, documento

AZUL = colors.HexColor('#1E3A8A')
ESTADOS = {'PENDENTE': 'A aguardar decisão', 'APROVADO': 'Aprovado', 'REJEITADO': 'Rejeitado'}


def _esc(t):
    return str('' if t is None else t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _data(d):
    return d.strftime('%d/%m/%Y') if d else ''


def _dinheiro(v):
    return f'{float(v):,.2f}'.replace(',', ' ').replace('.', ',') + ' MZN'


def nota_do_pagamento(pedido, a_pagar, multa):
    """(título, texto, cor de fundo) conforme o pagamento está confirmado, comunicado ou por efectuar."""
    valor = _dinheiro(a_pagar) + (f' (inclui multa de {float(multa):g}%)' if multa else '')
    metodo = {'MPESA': 'M-Pesa', 'EMOLA': 'e-Mola', 'TRANSFERENCIA': 'Transferência bancária', 'POS': 'POS',
              'NUMERARIO': 'Numerário'}.get(pedido.pagamento_metodo, pedido.pagamento_metodo)
    referencia = f' Referência da transacção: {pedido.pagamento_referencia}.' if pedido.pagamento_referencia else ''
    if pedido.pagamento_confirmado_em:
        return ('PAGAMENTO CONFIRMADO',
                f'Valor pago: {valor}, em {_data(pedido.pagamento_data)}, por {metodo}.{referencia}', '#DCFCE7')
    if pedido.estado == 'REJEITADO':
        return ('SEM PAGAMENTO CONFIRMADO', 'O pedido foi rejeitado pela escola.', '#FEE2E2')
    if pedido.pagamento_referencia:
        return ('PAGAMENTO COMUNICADO, POR CONFIRMAR',
                f'Valor: {valor}, por {metodo}.{referencia} A escola ainda vai verificar o pagamento.', '#FEF9C3')
    return ('PAGAMENTO POR EFECTUAR',
            f'Valor a pagar em {_data(timezone.localdate())}: {valor}. '
            'A matrícula só se confirma depois de o pagamento ser verificado pela escola.', '#FEE2E2')


@documento('ficha')
def pdf_boletim_inscricao(escola, pedido, a_pagar, multa):
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    normal = ParagraphStyle('BiN', fontName='Times-Roman', fontSize=12, leading=15)
    centro = ParagraphStyle('BiC', parent=normal, alignment=1)
    titulo = ParagraphStyle('BiT', parent=centro, fontName='Times-Bold')
    secao = ParagraphStyle('BiS', parent=titulo, textColor=colors.white)
    util = A4[0] - 3 * cm

    def quadro(nome, campos):
        campos = [(r, v) for r, v in campos if v]
        linhas = [[Paragraph(_esc(nome), secao), '']]
        linhas += [[Paragraph(f'<b>{_esc(r)}</b>', normal), Paragraph(_esc(v), normal)] for r, v in campos]
        t = Table(linhas, colWidths=[util * 0.34, util * 0.66])
        t.setStyle(TableStyle([
            ('SPAN', (0, 0), (-1, 0)), ('BACKGROUND', (0, 0), (-1, 0), cor_titulo(AZUL)),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('BOX', (0, 0), (-1, -1), 1.2, AZUL),
            ('INNERGRID', (0, 1), (-1, -1), 0.4, colors.HexColor('#94A3B8')),
            ('BACKGROUND', (0, 1), (0, -1), colors.HexColor('#F1F5F9'))]))
        return [t, Spacer(1, 0.3 * cm)]

    el = gerar_cabecalho_mec(styles, escola.nome, escola.provincia, escola.distrito, compacto=True, escola=escola)
    el.append(Paragraph(f'<b>BOLETIM DE INSCRIÇÃO — {_esc(pedido.ano_letivo)}</b>', titulo))
    el.append(Paragraph(f'Inscrição online · Referência <b>{_esc(pedido.referencia)}</b> · '
                        f'Pedido em {_data(timezone.localtime(pedido.created_at))}', centro))
    el.append(Spacer(1, 0.3 * cm))
    el += quadro('Inscrição', [
        ('Classe', pedido.classe), ('Secção / Área', pedido.area), ('Turno', pedido.get_turno_display()),
        ('Estado do pedido', ESTADOS.get(pedido.estado, pedido.estado)),
        ('Motivo da rejeição', pedido.motivo_rejeicao if pedido.estado == 'REJEITADO' else '')])
    el += quadro('Candidato', [
        ('Nome completo', f'{pedido.nome} {pedido.apelido}'),
        ('Género', 'Feminino' if pedido.genero == 'F' else 'Masculino'),
        ('Data de nascimento', _data(pedido.data_nascimento)),
        (pedido.tipo_documento, pedido.numero_documento), ('NUIT', pedido.nuit),
        ('Pai', pedido.pai), ('Mãe', pedido.mae)])
    el += quadro('Encarregado de Educação', [
        ('Nome', pedido.nome_responsavel), ('Contacto', pedido.contato_responsavel)])

    cabeca, texto, fundo = nota_do_pagamento(pedido, a_pagar, multa)
    nota = Table([[Paragraph(f'<b>{cabeca}</b>', titulo)], [Paragraph(_esc(texto), centro)]], colWidths=[util])
    nota.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(fundo)), ('BOX', (0, 0), (-1, -1), 1.4, AZUL)]))
    el.append(nota)
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                      topMargin=0.8 * cm, bottomMargin=0.8 * cm).build(el)
    return buf.getvalue()
