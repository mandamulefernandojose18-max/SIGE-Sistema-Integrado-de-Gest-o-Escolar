"""Pacotes pagos por número de planos, nos moldes da assinatura das escolas: o docente escolhe o pacote e envia a
referência (e o comprovativo); o Super Administrador confirma ou rejeita, ou regista o pagamento directamente."""
import base64
import binascii
import re
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from . import regras
from .docente import _auditar, _Docente, _SuperAdmin
from .models import ConfigDocentes, DocentePlanos, PacoteDocente, PagamentoDocente
from .saldo_docente import saldo

VALOR_MAXIMO = Decimal('99999999.99')
TAMANHO_MAXIMO = 2 * 1024 * 1024
_ANEXO = re.compile(r'^data:(image/png|image/jpeg|application/pdf);base64,([A-Za-z0-9+/=]+)$')
_ASSINATURAS = {'image/png': b'\x89PNG', 'image/jpeg': b'\xff\xd8\xff', 'application/pdf': b'%PDF'}


def _valor(bruto, minimo_exclusivo=True):
    try:
        v = Decimal(str(bruto).strip().replace(' ', '').replace(',', '.'))
        if not v.is_finite() or v < 0 or (minimo_exclusivo and v == 0) or v > VALOR_MAXIMO:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValidationError({'detail': 'Indique um valor em MZN válido.'})
    return v.quantize(Decimal('0.01'))


def _quantidade(bruto):
    try:
        n = int(str(bruto).strip())
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= 100000:
        raise ValidationError({'detail': 'O número de planos é um inteiro entre 1 e 100 000.'})
    return n


def _anexo(bruto):
    if not bruto:
        return ''
    m = _ANEXO.match(str(bruto))
    try:
        conteudo = base64.b64decode(m.group(2), validate=True) if m else b''
    except (binascii.Error, ValueError):
        conteudo = b''
    if not m or not conteudo.startswith(_ASSINATURAS[m.group(1)]) or len(conteudo) > TAMANHO_MAXIMO:
        raise ValidationError({'detail': 'O comprovativo é uma imagem (PNG ou JPEG) ou um PDF até 2 MB.'})
    return str(bruto)


def _metodo_e_referencia(d):
    metodo = d.get('metodo')
    referencia = ' '.join(regras.limpar_texto(d.get('referencia'), 100).split())
    if metodo not in dict(PagamentoDocente.METODOS):
        raise ValidationError({'detail': 'Seleccione o método de pagamento.'})
    return metodo, referencia


def _referencia_repetida(referencia):
    return PagamentoDocente.objects.filter(referencia__iexact=referencia, estado__in=['enviado', 'confirmado']).exists()


def _pacote(p):
    return {'id': str(p.id), 'nome': p.nome, 'n_planos': p.n_planos, 'preco': str(p.preco), 'ativo': p.ativo}


def _pagamento(p, com_docente=False):
    d = {'id': str(p.id), 'pacote': p.nome_pacote, 'n_planos': p.n_planos, 'valor': str(p.valor),
         'metodo': p.get_metodo_display(), 'referencia': p.referencia, 'estado': p.estado,
         'estado_nome': p.get_estado_display(), 'nota': p.nota, 'tem_comprovativo': bool(p.comprovativo),
         'criado_em': p.created_at}
    if com_docente:
        d.update({'docente': p.docente.usuario.nome, 'escola': p.docente.escola_nome,
                  'codigo': p.docente.usuario.codigo_acesso, 'decidido_por': p.decidido_por})
    return d


def _instrucoes():
    c = ConfigDocentes.objects.filter(pk=1).first()
    return c.instrucoes_pagamento if c else ''


def _pagina(request, qs, por_pagina=10):
    try:
        n = max(1, int(request.query_params.get('pagina') or 1))
    except ValueError:
        n = 1
    total = qs.count()
    return qs[(n - 1) * por_pagina:n * por_pagina], {'total': total, 'pagina': n,
                                                     'paginas': max(1, (total + por_pagina - 1) // por_pagina)}


def _ficheiro(pagamento):
    m = _ANEXO.match(pagamento.comprovativo or '')
    if not m:
        raise NotFound('Este pagamento não tem anexo.')
    resposta = HttpResponse(base64.b64decode(m.group(2)), content_type=m.group(1))
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'private, no-store'
    extensao = {'image/png': 'png', 'image/jpeg': 'jpg', 'application/pdf': 'pdf'}[m.group(1)]
    resposta['Content-Disposition'] = f'attachment; filename="comprovativo.{extensao}"'
    return resposta


# ---------------------------------------------------------------- o docente
class MinhaAssinaturaView(_Docente):
    """Saldo, pacotes à venda, instruções de pagamento e histórico."""

    def get(self, request):
        docente = self.docente(request)
        linhas, paginacao = _pagina(request, docente.pagamentos.all())
        return Response({'success': True, 'data': {
            'saldo': saldo(docente), 'instrucoes': _instrucoes(),
            'pacotes': [_pacote(p) for p in PacoteDocente.objects.filter(ativo=True)],
            'metodos': [{'valor': v, 'nome': n} for v, n in PagamentoDocente.METODOS],
            'pagamentos': [_pagamento(p) for p in linhas], **paginacao}})

    def post(self, request):
        docente = self.docente(request)
        d = request.data
        pacote = PacoteDocente.objects.filter(ativo=True, pk=_uuid(d.get('pacote_id'))).first()
        if not pacote:
            raise ValidationError({'detail': 'Seleccione o pacote.'})
        metodo, referencia = _metodo_e_referencia(d)
        if len(referencia) < 4:
            raise ValidationError({'detail': 'Indique a referência da transacção (pelo menos 4 caracteres).'})
        anexo = _anexo(d.get('comprovativo'))
        with transaction.atomic():
            DocentePlanos.objects.select_for_update().get(pk=docente.pk)
            if docente.pagamentos.filter(estado='enviado').count() >= 3:
                raise ValidationError({'detail': 'Já tem 3 pagamentos por confirmar. Aguarde a confirmação.'})
            if _referencia_repetida(referencia):
                raise ValidationError({'detail': 'Esta referência já foi usada noutro pagamento.'})
            pag = PagamentoDocente.objects.create(
                docente=docente, pacote=pacote, nome_pacote=pacote.nome, n_planos=pacote.n_planos, valor=pacote.preco,
                metodo=metodo, referencia=referencia, comprovativo=anexo)
        _auditar(request, 'PAGAMENTO_ENVIADO', pag.id)
        return Response({'success': True, 'data': _pagamento(pag)}, status=status.HTTP_201_CREATED)


def _uuid(valor):
    import uuid
    try:
        return uuid.UUID(str(valor))
    except ValueError:
        return None


# ---------------------------------------------------------------- Super Administrador
class PacotesView(_SuperAdmin):
    def get(self, request):
        return Response({'success': True, 'data': {'pacotes': [_pacote(p) for p in PacoteDocente.objects.all()],
                                                    'instrucoes': _instrucoes()}})

    def post(self, request):
        """Cria o pacote, ou altera-o quando vem o `id`."""
        d = request.data
        pacote = get_object_or_404(PacoteDocente, pk=_uuid(d.get('id'))) if d.get('id') else PacoteDocente()
        nome = ' '.join(regras.limpar_texto(d.get('nome'), 60).split())
        if not nome:
            raise ValidationError({'detail': 'Indique o nome do pacote.'})
        if PacoteDocente.objects.filter(nome__iexact=nome).exclude(pk=pacote.pk).exists():
            raise ValidationError({'detail': 'Já existe um pacote com esse nome.'})
        pacote.nome, pacote.n_planos, pacote.preco = nome, _quantidade(d.get('n_planos')), _valor(d.get('preco'))
        pacote.ativo = bool(d.get('ativo', True))
        pacote.save()
        _auditar(request, 'PACOTE_GRAVADO', pacote.id)
        return Response({'success': True, 'data': _pacote(pacote)})


class InstrucoesView(_SuperAdmin):
    def put(self, request):
        texto = regras.limpar_texto(request.data.get('instrucoes'), 1000)
        ConfigDocentes.objects.update_or_create(pk=1, defaults={'instrucoes_pagamento': texto})
        _auditar(request, 'INSTRUCOES_PAGAMENTO', 1)
        return Response({'success': True, 'data': {'instrucoes': texto}})


class PagamentosView(_SuperAdmin):
    def get(self, request):
        qs = PagamentoDocente.objects.select_related('docente__usuario')
        estado = request.query_params.get('estado')
        if estado in dict(PagamentoDocente.ESTADOS):
            qs = qs.filter(estado=estado)
        linhas, paginacao = _pagina(request, qs)
        return Response({'success': True, 'data': {
            'linhas': [_pagamento(p, com_docente=True) for p in linhas],
            'por_confirmar': PagamentoDocente.objects.filter(estado='enviado').count(), **paginacao}})

    def post(self, request):
        """Pagamento recebido por outro meio, ou planos oferecidos (valor 0): registado e confirmado num passo."""
        d = request.data
        docente = get_object_or_404(DocentePlanos, pk=_uuid(d.get('docente_id')))
        nota = ' '.join(regras.limpar_texto(d.get('observacao'), 300).split())
        if len(nota) < 5:
            raise ValidationError({'detail': 'A observação é obrigatória: indique como o pagamento foi recebido.'})
        pacote = PacoteDocente.objects.filter(pk=_uuid(d.get('pacote_id'))).first()
        n_planos = pacote.n_planos if pacote else _quantidade(d.get('n_planos'))
        valor = pacote.preco if pacote else _valor(d.get('valor'), minimo_exclusivo=False)
        metodo, referencia = _metodo_e_referencia(d)
        with transaction.atomic():
            DocentePlanos.objects.select_for_update().get(pk=docente.pk)
            if referencia and _referencia_repetida(referencia):
                raise ValidationError({'detail': 'Esta referência já foi usada noutro pagamento.'})
            pag = PagamentoDocente.objects.create(
                docente=docente, pacote=pacote, nome_pacote=pacote.nome if pacote else 'Avulso', n_planos=n_planos,
                valor=valor, metodo=metodo, referencia=referencia or 'DIRECTO', estado='confirmado', nota=nota,
                decidido_por=(request.user.nome or request.user.email)[:150], decidido_em=timezone.now())
        _auditar(request, 'PAGAMENTO_REGISTADO', pag.id)
        return Response({'success': True, 'data': _pagamento(pag, com_docente=True)}, status=status.HTTP_201_CREATED)


class DecidirPagamentoView(_SuperAdmin):
    def post(self, request, pk, decisao):
        nota = ' '.join(regras.limpar_texto(request.data.get('nota'), 300).split())
        if decisao == 'rejeitar' and len(nota) < 5:
            raise ValidationError({'detail': 'Indique o motivo da rejeição.'})
        with transaction.atomic():
            pag = get_object_or_404(PagamentoDocente.objects.select_for_update(), pk=pk)
            if pag.estado != 'enviado':
                raise ValidationError({'detail': 'Este pagamento já foi decidido.'})
            pag.estado = 'confirmado' if decisao == 'confirmar' else 'rejeitado'
            pag.nota, pag.decidido_em = nota, timezone.now()
            pag.decidido_por = (request.user.nome or request.user.email)[:150]
            pag.save(update_fields=['estado', 'nota', 'decidido_em', 'decidido_por'])
        _auditar(request, f'PAGAMENTO_{pag.estado.upper()}', pag.id)
        return Response({'success': True, 'data': {'estado': pag.estado}})


class ComprovativoView(_SuperAdmin):
    def get(self, request, pk):
        return _ficheiro(get_object_or_404(PagamentoDocente, pk=pk))
