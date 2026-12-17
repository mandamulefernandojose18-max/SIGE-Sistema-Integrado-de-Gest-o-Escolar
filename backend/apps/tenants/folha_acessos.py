"""Folha de acessos da turma (PDF confidencial, só para a Direcção da escola).

Com a senha inicial aleatória (ver ``common/utils/senha_inicial.py``) já ninguém a consegue «adivinhar» pela data de
nascimento ou pelo telefone; a escola precisa de a entregar. Esta folha lista, para uma turma, o código de utilizador e
a senha inicial de cada aluno, para se imprimir e recortar/entregar. Quem já escolheu a sua senha não a mostra (ela só
existe cifrada e irrecuperável; repõe-se em «Gerir Senha»).

Acesso por filtros em cascata (Classe → Secção / Área → Turma), nunca por listas abertas: o ecrã devolve só as
turmas da escola e o PDF só a turma escolhida. Regras de PDF: docs/REGRAS_EXCEL_E_PDF.md.
"""
import io
import uuid
from xml.sax.saxutils import escape

from django.http import HttpResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage, Spacer, Table
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.audit import registrar_auditoria
from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.documentos.services.pdf_service import Paragraph, SimpleDocTemplate, resolver_logo_documento_escola
from apps.turmas.models import Turma
from common.permissions.perfis import PorPerfil
from common.permissions.rbac import IsEscolaAdmin
from common.utils.senha_inicial import senha_inicial_efectiva, tem_senha_aleatoria

from .relatorio_cadastro_pdf import URL_SISTEMA, VERMELHO, AZUL, _data, _estilo_tabela, _estilos, _t

LARGURA_UTIL = 18 * cm                  # A4 vertical (21 cm) com margens de 1,5 cm
JA_MUDOU = 'Já escolheu a sua senha (repor em «Gerir Senha»).'


def acessos_da_turma(turma):
    """Linhas (um aluno por linha) com o código de utilizador e a senha inicial. Não altera nada."""
    alunos = list(Aluno.objects.filter(escola=turma.escola, turma=turma, status='ATIVO').order_by('nome', 'apelido'))
    contas = {u.aluno_id: u for u in Usuario.objects.filter(role='ALUNO', aluno_id__in=[a.id for a in alunos])}
    linhas = []
    for n, a in enumerate(alunos, start=1):
        u = contas.get(a.id)
        if not u:
            codigo, senha, tipo = '', '', 'sem_conta'
        elif u.senha_redefinida:
            codigo, senha, tipo = u.codigo_acesso or '', '', 'mudou'
        else:
            codigo, senha, tipo = u.codigo_acesso or '', senha_inicial_efectiva(u), 'inicial'
        linhas.append({'n': n, 'nome': f'{a.nome} {a.apelido or ""}'.strip(), 'codigo': codigo, 'senha': senha,
                       'tipo': tipo, 'aleatoria': bool(u and tem_senha_aleatoria(u))})
    return linhas


def _rodape(emitido_por):
    from django.utils import timezone
    carimbo = f"Emitido em {_data(timezone.now(), True)}" + (f" por {emitido_por}" if emitido_por else '')

    def desenhar(canvas, doc):
        canvas.saveState()
        canvas.setFont('Times-Roman', 10)
        canvas.drawString(1.5 * cm, 0.9 * cm, f'SIGE — Folha de acessos · {carimbo}')
        canvas.drawRightString(A4[0] - 1.5 * cm, 0.9 * cm, f'Página {doc.page}')
        canvas.setStrokeColor(AZUL)
        canvas.setLineWidth(0.6)
        canvas.line(1.5 * cm, 1.4 * cm, A4[0] - 1.5 * cm, 1.4 * cm)
        canvas.restoreState()
    return desenhar


def gerar_folha_acessos_pdf(turma, emitido_por=''):
    """Bytes do PDF da folha de acessos da turma."""
    est = _estilos()
    linhas = acessos_da_turma(turma)
    elementos = []
    logo_bytes, _, _, _ = resolver_logo_documento_escola(turma.escola)
    if logo_bytes:
        logo = RLImage(io.BytesIO(logo_bytes), width=1.6 * cm, height=1.6 * cm)
        logo.hAlign = 'CENTER'
        elementos += [logo, Spacer(1, 0.1 * cm)]
    elementos += [
        Paragraph(escape(turma.escola.nome or 'Escola').upper(), est['sub']),
        Paragraph('Folha de Acessos da Turma', est['titulo']),
        Paragraph(f'{escape(turma.grau_ano or "")} · {escape(turma.area or "")} · Turma {escape(turma.nome or "")} · '
                  f'Ano lectivo {escape(turma.ano_letivo or "")}', est['sub']),
        Paragraph('DOCUMENTO CONFIDENCIAL — entregue a cada aluno apenas a sua senha e destrua a folha depois.',
                  est['aviso']),
        Spacer(1, 0.25 * cm),
    ]

    larguras = [1.3 * cm, 7.2 * cm, 4.2 * cm, 5.3 * cm]                       # = 18 cm
    dados = [[Paragraph(h, est['cab']) for h in ('N.º', 'Nome do aluno', 'Código de utilizador', 'Senha inicial')]]
    for l in linhas:
        if l['tipo'] == 'inicial':
            senha = Paragraph(escape(l['senha']) or '—', est['senha'])
        elif l['tipo'] == 'mudou':
            senha = Paragraph(f'<font name="Times-Italic">{escape(JA_MUDOU)}</font>', est['texto'])
        else:
            senha = Paragraph('<font name="Times-Italic">Sem conta de acesso.</font>', est['texto'])
        dados.append([Paragraph(str(l['n']), est['texto']), Paragraph(_t(l['nome']), est['texto']),
                      Paragraph(_t(l['codigo']), est['senha']), senha])
    if len(dados) == 1:
        dados.append([Paragraph('Esta turma ainda não tem alunos activos.', est['texto']), '', '', ''])
    tabela = Table(dados, colWidths=larguras, repeatRows=1)
    estilo = _estilo_tabela()
    estilo.add('ALIGN', (0, 0), (-1, 0), 'CENTER')
    if len(dados) == 2 and not linhas:
        estilo.add('SPAN', (0, 1), (-1, 1))
    tabela.setStyle(estilo)
    elementos += [tabela, Spacer(1, 0.3 * cm), Paragraph('Como entrar', est['secao']),
                  Paragraph(f'Abra <b>{URL_SISTEMA}</b>, escreva o <b>código de utilizador</b> e a <b>senha inicial</b>. '
                            'Na primeira entrada o sistema pede ao aluno que escolha uma senha pessoal; a senha inicial '
                            'deixa então de existir.', est['nota'])]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.2 * cm,
                            bottomMargin=1.9 * cm, title=f'Folha de acessos — {turma.nome}', author='SIGE')
    rodape = _rodape(emitido_por)
    doc.build(elementos, onFirstPage=rodape, onLaterPages=rodape)
    return buf.getvalue()


# --------------------------------------------------------------------------- API

class _SoDireccao(APIView):
    # Mesma regra do Cofre: as senhas iniciais só se consultam na Direcção (a secretaria repõe, não lê).
    permission_classes = [IsAuthenticated, IsEscolaAdmin, PorPerfil]
    perfis_leitura = frozenset()

    def _escola(self, request):
        from common.utils.tenant import get_tenant_escola
        return get_tenant_escola(request)


class FolhaAcessosOpcoesView(_SoDireccao):
    """As turmas da escola (classe, secção/área, nome) para os filtros em cascata do ecrã."""

    def get(self, request):
        escola = self._escola(request)
        if not escola:
            return Response({'success': True, 'data': []})
        qs = Turma.objects.filter(escola=escola)
        ano = (request.query_params.get('ano') or '').strip()
        if ano:
            qs = qs.filter(ano_letivo=ano)
        dados = [{'id': str(t.id), 'nome': t.nome, 'classe': t.grau_ano, 'area': t.area, 'ano_letivo': t.ano_letivo}
                 for t in qs.order_by('grau_ano', 'area', 'nome')]
        return Response({'success': True, 'data': dados})


class FolhaAcessosPDFView(_SoDireccao):
    def get(self, request):
        escola = self._escola(request)
        if not escola:
            return Response({'success': False, 'message': 'Escolha a escola.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            turma_id = uuid.UUID((request.query_params.get('turma') or '').strip())
        except ValueError:
            return Response({'success': False, 'message': 'Escolha a turma.'}, status=status.HTTP_400_BAD_REQUEST)
        turma = Turma.objects.filter(id=turma_id, escola=escola).select_related('escola').first()
        if not turma:
            return Response({'success': False, 'message': 'Turma não encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        pdf = gerar_folha_acessos_pdf(turma, emitido_por=request.user.nome or request.user.email)
        fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
        registrar_auditoria(
            usuario=request.user, escola=escola, entidade='TURMA', acao='FOLHA_ACESSOS', objeto_id=turma.id,
            descricao=f'{request.user.nome or request.user.email} emitiu a folha de acessos (com senhas iniciais) da turma {turma.nome}.',
            ip=(fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or '127.0.0.1')
        nome = ''.join(c if c.isalnum() else '_' for c in f'{turma.grau_ano}_{turma.nome}')[:60]
        resp = HttpResponse(pdf, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="Folha_Acessos_{nome}.pdf"'
        resp['Cache-Control'] = 'no-store, private'      # contém senhas: nunca fica em cache
        resp['Pragma'] = 'no-cache'
        return resp
