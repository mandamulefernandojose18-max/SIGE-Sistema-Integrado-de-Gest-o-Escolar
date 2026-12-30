"""Portal público de auto-inscrição e decisão dos pedidos pela Secretaria.

Público (sem sessão, limitado por origem):
  GET  /api/v1/public/escolas/                        escolas com inscrições abertas
  GET  /api/v1/public/escolas/<id>/oferta/            classes e Secções / Áreas da escola
  POST /api/v1/public/inscrever-aluno/                regista um pedido (não cria aluno)
  POST /api/v1/public/inscricao-estado/               estado do pedido (referência + data de nascimento)
  POST /api/v1/public/inscricao-pagamento/            comunica o pagamento feito à distância
  POST /api/v1/public/inscricao-boletim/              Boletim de Inscrição em PDF, com o estado do pagamento
Escola (Secretaria e Direcção):
  GET  /api/v1/alunos/inscricoes-online/              pedidos do ano
  POST /api/v1/alunos/inscricoes-online/<id>/pagamento/ confirma (ou anula) o pagamento: Finanças e Direcção
  POST /api/v1/alunos/inscricoes-online/<id>/aprovar/ cria o aluno (matrícula, conta, turma) e o recibo
  POST /api/v1/alunos/inscricoes-online/<id>/rejeitar/
  GET/PUT /api/v1/alunos/inscricoes-online/periodo/   ano lectivo, datas, taxa, abrir ou fechar (alterar: só a Direcção)

Fora das datas definidas pela Direcção responde «O período de inscrições expirou». A matrícula só se confirma depois
de o pagamento da taxa ser verificado, seja feito à distância ou na escola (a inscrição presencial continua a existir).
"""
import datetime
import re
import secrets
import uuid
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.disciplinas import plano
from apps.pagamentos.contas import contas_da_escola, formas_da_escola, recusa_forma
from apps.pagamentos.metodos import PEDIDO_SEM_METODO, metodo_oficial
from apps.tenants.models import Escola
from apps.turmas.formacao import recusa_de_lugar
from apps.turmas.models import Turma
from common.permissions.perfis import DIRECCAO, FINANCAS, SECRETARIA, PorPerfil
from common.utils.tenant import get_tenant_escola

from .models import Aluno, PedidoInscricao

IDADE_MINIMA, IDADE_MAXIMA = 5, 80
TIPOS_DOCUMENTO = ('Bilhete de Identidade', 'Passaporte', 'DIRE', 'Cédula Pessoal', 'Certidão de Nascimento')
NOME = re.compile(r"^[^\d<>{}\[\]@#$%^*_=+|\\/]+$")
BI = re.compile(r'^\d{12}[A-Z]$')
TELEFONE = re.compile(r'^\+2588[2-7]\d{7}$')
ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # sem 0/O e 1/I, para se copiar à mão sem enganos
EXPIROU = 'O período de inscrições expirou'
AINDA_NAO = 'O período de inscrições ainda não começou'
FORMAS_A_DISTANCIA = ('MPESA', 'EMOLA', 'TRANSFERENCIA')


def _erro(mensagem, estado=400):
    return Response({'success': False, 'message': mensagem}, status=estado)


def situacao_do_periodo(escola, agora=None):
    """'ABERTA', 'EXPIRADA', 'POR_ABRIR' ou 'FECHADA' (a Direcção não abriu inscrições)."""
    agora = agora or timezone.now()
    if not escola.inscricoes_abertas:
        return 'FECHADA'
    if escola.inscricoes_fim and agora > escola.inscricoes_fim:
        return 'EXPIRADA'
    if escola.inscricoes_inicio and agora < escola.inscricoes_inicio:
        return 'POR_ABRIR'
    return 'ABERTA'


def _disponivel(escola):
    """Escola activa e com a subscrição em dia (em modo só de visualização nada se grava) e com classes cadastradas."""
    from apps.tenants.saas_middleware import modo_de_leitura_da_escola
    return (escola.status == 'ATIVA' and not getattr(escola, 'bloqueada_manualmente', False)
            and modo_de_leitura_da_escola(escola) is None and bool(plano.classes_configuradas(escola)))


def _recebe_pedidos(escola):
    return situacao_do_periodo(escola) == 'ABERTA' and _disponivel(escola)


def _escolas_publicas():
    """Também as de prazo terminado ou por começar, para o candidato ler a razão em vez de a escola desaparecer."""
    qs = Escola.objects.filter(status='ATIVA', inscricoes_abertas=True)
    return [e for e in qs.order_by('nome') if _disponivel(e)]


def _escola_publica(pk):
    """(escola, mensagem de recusa): a mensagem vem vazia quando a escola está a receber pedidos."""
    try:
        escola = Escola.objects.filter(pk=uuid.UUID(str(pk))).first()
    except ValueError:
        escola = None
    situacao = situacao_do_periodo(escola) if escola else 'FECHADA'
    if situacao == 'FECHADA' or not _disponivel(escola):
        return None, 'Esta escola não está a receber inscrições.'
    return escola, {'EXPIRADA': EXPIROU, 'POR_ABRIR': AINDA_NAO}.get(situacao, '')


def _formas_a_distancia(escola):
    return [f for f in formas_da_escola(contas_da_escola(escola)) if f in FORMAS_A_DISTANCIA]


def _como_pagar(escola):
    """Só as contas que a escola cadastrou para receber."""
    c = contas_da_escola(escola)
    return {'formas_online': _formas_a_distancia(escola),
            'mpesa_numero': c['mpesa_numero'], 'mpesa_titular': c['mpesa_titular'],
            'emola_numero': c['emola_numero'], 'emola_titular': c['emola_titular'], 'bancos': c['bancos']}


MAX_ESCALOES = 6


def percentagem_de_multa(multas, dia):
    """A percentagem do último escalão já começado nesse dia; zero antes do primeiro."""
    vigor = [m for m in multas or [] if m['a_partir_de'] <= dia.isoformat()]
    return Decimal(max(vigor, key=lambda m: m['a_partir_de'])['percentagem']) if vigor else Decimal('0')


def valor_com_multa(taxa, multas, dia):
    pct = percentagem_de_multa(multas, dia)
    return (Decimal(taxa) * (100 + pct) / 100).quantize(Decimal('0.01')), pct


def _ler_multas(lista):
    """Escalões validados e por ordem de data; ValueError com a mensagem para o utilizador."""
    if not isinstance(lista, list) or len(lista) > MAX_ESCALOES:
        raise ValueError(f'No máximo {MAX_ESCALOES} escalões de multa.')
    saida = {}
    for item in lista:
        try:
            dia = parse_date(str(item.get('a_partir_de') or ''))
            pct = Decimal(str(item.get('percentagem'))).quantize(Decimal('0.01'))
            valida = dia is not None and Decimal('0') < pct <= 100
        except (AttributeError, ValueError, InvalidOperation):
            valida = False
        if not valida:
            raise ValueError('Cada multa tem uma data e uma percentagem entre 0 e 100.')
        if dia.isoformat() in saida:
            raise ValueError('Há duas multas com a mesma data.')
        saida[dia.isoformat()] = str(pct)
    return [{'a_partir_de': d, 'percentagem': p} for d, p in sorted(saida.items())]


def _a_pagar(pedido):
    """O que se paga hoje por um pedido (ou o que foi pago, se já está confirmado)."""
    if pedido.pagamento_confirmado_em:
        return pedido.valor_pago, pedido.multa_percentual
    return valor_com_multa(pedido.valor_taxa, pedido.multas, timezone.localdate())


def _areas(escola, classe):
    return sorted({a.nome for a in plano.areas_da_classe(escola, classe)})


def _nova_referencia():
    return ''.join(secrets.choice(ALFABETO) for _ in range(10))


class PedidoPublicoSerializer(serializers.Serializer):
    escola = serializers.UUIDField()
    classe = serializers.CharField(max_length=50)
    area = serializers.CharField(max_length=50, required=False, allow_blank=True, default='')
    turno = serializers.ChoiceField(choices=[c for c, _ in PedidoInscricao.TURNO_CHOICES])
    nome = serializers.CharField(max_length=255)
    apelido = serializers.CharField(max_length=100)
    genero = serializers.ChoiceField(choices=['M', 'F'])
    data_nascimento = serializers.DateField()
    tipo_documento = serializers.ChoiceField(choices=TIPOS_DOCUMENTO)
    numero_documento = serializers.CharField(max_length=40)
    nuit = serializers.RegexField(r'^\d{1,9}$', required=False, allow_blank=True, default='',
                                  error_messages={'invalid': 'O NUIT tem só algarismos (no máximo 9).'})
    pai = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')
    mae = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')
    nome_responsavel = serializers.CharField(max_length=255)
    contato_responsavel = serializers.CharField(max_length=25)
    forma_pagamento = serializers.ChoiceField(choices=[c for c, _ in PedidoInscricao.FORMA_CHOICES])
    pagamento_metodo = serializers.CharField(max_length=20, required=False, allow_blank=True, default='')
    pagamento_referencia = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    site = serializers.CharField(max_length=200, required=False, allow_blank=True)   # armadilha anti-robô

    def validate_data_nascimento(self, valor):
        hoje = timezone.localdate()
        idade = hoje.year - valor.year - ((hoje.month, hoje.day) < (valor.month, valor.day))
        if not IDADE_MINIMA <= idade <= IDADE_MAXIMA:
            raise serializers.ValidationError('Confirme a data de nascimento.')
        return valor

    def validate_contato_responsavel(self, valor):
        numero = re.sub(r'[\s\-()]', '', valor)
        if re.fullmatch(r'8[2-7]\d{7}', numero):
            numero = f'+258{numero}'
        if not TELEFONE.match(numero):
            raise serializers.ValidationError('Indique um número de telemóvel moçambicano (+258 8X XXX XXXX).')
        return numero

    def validate(self, dados):
        for campo in ('nome', 'apelido', 'nome_responsavel', 'pai', 'mae'):
            valor = ' '.join(dados.get(campo, '').split())
            if valor and not NOME.match(valor):
                raise serializers.ValidationError({campo: 'Use só letras, espaços, apóstrofos, pontos e hífenes.'})
            dados[campo] = valor
        numero = re.sub(r'\s', '', dados['numero_documento']).upper()
        if dados['tipo_documento'] == 'Bilhete de Identidade' and not BI.match(numero):
            raise serializers.ValidationError({'numero_documento': 'O BI tem 12 algarismos seguidos de 1 letra.'})
        if not re.fullmatch(r'[A-Z0-9/\-.]{4,40}', numero):
            raise serializers.ValidationError({'numero_documento': 'Número de documento inválido.'})
        dados['numero_documento'] = numero
        return dados


class _Publica(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []


class EscolasAbertasView(_Publica):
    def get(self, request):
        return Response({'success': True, 'data': [
            {'id': str(e.id), 'nome': e.nome, 'provincia': e.provincia or '', 'distrito': e.distrito or '',
             'situacao': situacao_do_periodo(e)}
            for e in _escolas_publicas()]})


class OfertaEscolaView(_Publica):
    def get(self, request, pk):
        escola, recusa = _escola_publica(pk)
        if recusa:
            return _erro(recusa, 404 if escola is None else 400)
        fim = escola.inscricoes_fim
        return Response({'success': True, 'data': {
            'ano_letivo': escola.ano_das_inscricoes,
            'fim': timezone.localtime(fim).date().isoformat() if fim else '',
            'taxa': str(escola.inscricoes_taxa), 'multas': escola.inscricoes_multas, 'pagamento': _como_pagar(escola),
            'a_pagar_hoje': str(valor_com_multa(escola.inscricoes_taxa, escola.inscricoes_multas, timezone.localdate())[0]),
            'classes': [{'nome': c, 'areas': _areas(escola, c)} for c in sorted(plano.classes_configuradas(escola),
                                                                              key=plano.chave_classe)],
        }})


class InscreverAlunoView(_Publica):
    throttle_scope = 'inscricao'

    def post(self, request):
        s = PedidoPublicoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        if d.pop('site', ''):                       # robô preencheu a armadilha: finge sucesso sem guardar
            return Response({'success': True, 'data': {'referencia': _nova_referencia()}}, status=201)
        escola, recusa = _escola_publica(d.pop('escola'))
        if recusa:
            return _erro(recusa)
        erro = _ler_pagamento(escola, d)
        if erro:
            return _erro(erro)
        classe = plano.nome_classe_oficial(escola, d['classe'])
        if not classe:
            return _erro('A classe escolhida não existe nesta escola.')
        areas = _areas(escola, classe)
        if areas and d['area'] not in areas:
            return _erro(f'A {classe} tem Secções / Áreas: escolha uma.')
        d['classe'], d['area'] = classe, d['area'] if areas else ''
        try:
            with transaction.atomic():
                pedido = PedidoInscricao.objects.create(
                    escola=escola, referencia=_nova_referencia(), valor_taxa=escola.inscricoes_taxa,
                    multas=escola.inscricoes_multas,
                    ano_letivo=escola.ano_das_inscricoes, **d)
        except IntegrityError:
            return _erro('Já existe um pedido por decidir com este documento nesta escola.')
        return Response({'success': True, 'data': {'referencia': pedido.referencia}}, status=201)


def _ler_pagamento(escola, d):
    """Normaliza a forma de pagamento do pedido; devolve a mensagem de erro ou ''."""
    referencia = ' '.join(d.get('pagamento_referencia', '').split())
    if d['forma_pagamento'] == 'PRESENCIAL':
        d['pagamento_metodo'], d['pagamento_referencia'] = '', ''
        return ''
    formas = _formas_a_distancia(escola)
    if not formas:
        return 'Esta escola só recebe o pagamento presencialmente.'
    metodo = metodo_oficial(d.get('pagamento_metodo')) if d.get('pagamento_metodo') else ''
    if metodo and metodo not in formas:
        return 'Essa forma de pagamento não está configurada pela escola.'
    if referencia and not metodo:
        return PEDIDO_SEM_METODO
    d['pagamento_metodo'], d['pagamento_referencia'] = metodo or '', referencia
    return ''


def _pedido_do_candidato(dados):
    referencia = str(dados.get('referencia') or '').strip().upper()
    try:
        nascimento = parse_date(str(dados.get('data_nascimento') or ''))
    except ValueError:
        nascimento = None
    if not (referencia and nascimento):
        return None
    return PedidoInscricao.objects.select_related('escola', 'aluno__turma').filter(
        referencia=referencia, data_nascimento=nascimento).first()


class PagamentoInscricaoView(_Publica):
    """O candidato comunica o pagamento feito à distância; quem o confirma é a escola."""
    throttle_scope = 'verificacao'

    def post(self, request):
        pedido = _pedido_do_candidato(request.data)
        if pedido is None:
            return _erro('Não há nenhum pedido com essa referência e data de nascimento.', 404)
        if pedido.estado != 'PENDENTE' or pedido.pagamento_confirmado_em:
            return _erro('O pagamento deste pedido já não pode ser alterado.', 409)
        d = {'forma_pagamento': 'ONLINE', 'pagamento_metodo': str(request.data.get('pagamento_metodo') or '')[:20],
             'pagamento_referencia': str(request.data.get('pagamento_referencia') or '')[:100]}
        erro = _ler_pagamento(pedido.escola, d)
        if erro:
            return _erro(erro)
        if not d['pagamento_referencia']:
            return _erro('Indique a referência (número) da transacção.')
        for campo, valor in d.items():
            setattr(pedido, campo, valor)
        pedido.save(update_fields=list(d))
        return Response({'success': True})


class EstadoInscricaoView(_Publica):
    """Só o estado: a matrícula não se mostra, porque o código de acesso (e a senha inicial) derivam dela."""
    throttle_scope = 'verificacao'

    def post(self, request):
        pedido = _pedido_do_candidato(request.data)
        if pedido is None:
            return _erro('Não há nenhum pedido com essa referência e data de nascimento.', 404)
        turma = pedido.aluno.turma if pedido.aluno else None
        a_pagar, multa = _a_pagar(pedido)
        return Response({'success': True, 'data': {
            'referencia': pedido.referencia, 'escola': pedido.escola.nome, 'classe': pedido.classe,
            'ano_letivo': pedido.ano_letivo, 'estado': pedido.estado, 'turma': turma.nome if turma else '',
            'motivo_rejeicao': pedido.motivo_rejeicao if pedido.estado == 'REJEITADO' else '',
            'forma_pagamento': pedido.forma_pagamento, 'taxa': str(pedido.valor_taxa), 'multas': pedido.multas,
            'a_pagar': str(a_pagar), 'multa_percentual': str(multa),
            'pagamento_confirmado': bool(pedido.pagamento_confirmado_em),
            'pagamento_comunicado': bool(pedido.pagamento_referencia),
            'pagamento': _como_pagar(pedido.escola),
        }})


class BoletimInscricaoView(_Publica):
    """O próprio candidato descarrega o boletim, com a referência e a data de nascimento."""
    throttle_scope = 'verificacao'

    def post(self, request):
        from apps.documentos.services.pdf_service import DocumentoSemLogoError
        from .boletim_inscricao import pdf_boletim_inscricao
        pedido = _pedido_do_candidato(request.data)
        if pedido is None:
            return _erro('Não há nenhum pedido com essa referência e data de nascimento.', 404)
        a_pagar, multa = _a_pagar(pedido)
        try:
            pdf = pdf_boletim_inscricao(pedido.escola, pedido, a_pagar, multa)
        except DocumentoSemLogoError:
            return _erro('A escola ainda não pode emitir o boletim. Peça-o na Secretaria.', 409)
        resposta = HttpResponse(pdf, content_type='application/pdf')
        resposta['Content-Disposition'] = f'attachment; filename="boletim_inscricao_{pedido.referencia}.pdf"'
        return resposta


# ------------------------------------------------------------------------------------------------ Escola
class _DaEscola(APIView):
    permission_classes = [IsAuthenticated, PorPerfil]
    perfis_leitura = SECRETARIA | FINANCAS      # além da Direcção
    perfis_escrita = SECRETARIA


def _pedido_dict(p):
    a_pagar, multa = _a_pagar(p)
    return {
        'a_pagar': str(a_pagar), 'multa_percentual': str(multa),
        'pagamento_data': p.pagamento_data.isoformat() if p.pagamento_data else '',
        'id': str(p.id), 'referencia': p.referencia, 'ano_letivo': p.ano_letivo, 'classe': p.classe, 'area': p.area,
        'turno': p.get_turno_display(), 'nome': p.nome, 'apelido': p.apelido, 'genero': p.genero,
        'data_nascimento': p.data_nascimento.isoformat(), 'tipo_documento': p.tipo_documento,
        'numero_documento': p.numero_documento, 'nuit': p.nuit, 'pai': p.pai, 'mae': p.mae,
        'nome_responsavel': p.nome_responsavel, 'contato_responsavel': p.contato_responsavel,
        'estado': p.estado, 'motivo_rejeicao': p.motivo_rejeicao, 'criado_em': p.created_at.isoformat(),
        'forma_pagamento': p.forma_pagamento, 'valor_taxa': str(p.valor_taxa), 'pagamento_metodo': p.pagamento_metodo,
        'pagamento_referencia': p.pagamento_referencia, 'pagamento_confirmado': bool(p.pagamento_confirmado_em),
    }


class PedidosInscricaoView(_DaEscola):
    """Lista paginada (altura constante para qualquer número de pedidos), com filtros de ano, estado e classe."""
    POR_PAGINA = 20

    def get(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return _erro('Nenhuma escola seleccionada.')
        ano = request.query_params.get('ano') or escola.ano_das_inscricoes
        anos = set(PedidoInscricao.objects.filter(escola=escola).values_list('ano_letivo', flat=True))
        do_ano = PedidoInscricao.objects.filter(escola=escola, ano_letivo=ano)
        contagem = {e: do_ano.filter(estado=e).count() for e, _ in PedidoInscricao.ESTADO_CHOICES}
        qs = do_ano.filter(estado=request.query_params.get('estado') or 'PENDENTE')
        if request.query_params.get('classe'):
            qs = qs.filter(classe=request.query_params['classe'])
        total = qs.count()
        paginas = max(1, -(-total // self.POR_PAGINA))
        try:
            pagina = min(max(int(request.query_params.get('pagina') or 1), 1), paginas)
        except ValueError:
            pagina = 1
        inicio = (pagina - 1) * self.POR_PAGINA
        return Response({'success': True, 'data': {
            'ano_letivo': ano, 'contagem': contagem,
            'anos': sorted(anos | {escola.ano_das_inscricoes, escola.anos_das_inscricoes[0]}, reverse=True),
            'pode_decidir': request.user.is_superuser or request.user.role in DIRECCAO | SECRETARIA,
            'pode_confirmar': request.user.is_superuser or request.user.role in DIRECCAO | FINANCAS,
            'formas': formas_da_escola(contas_da_escola(escola)), 'total': total, 'pagina': pagina, 'paginas': paginas,
            'classes': sorted(plano.classes_configuradas(escola), key=plano.chave_classe),
            'pedidos': [_pedido_dict(p) for p in qs.order_by('created_at')[inicio:inicio + self.POR_PAGINA]],
        }})


def _turmas_possiveis(pedido):
    """Turmas da classe (e da Secção / Área) do pedido, no ano dele, com o número de lugares livres."""
    from apps.turmas.formacao import ocupantes
    saida = []
    for t in Turma.objects.filter(escola=pedido.escola, ano_letivo=pedido.ano_letivo).order_by('nome'):
        if not plano.mesma_classe(t.grau_ano, pedido.classe):
            continue
        if pedido.area and t.area not in (pedido.area, '', None, 'Geral'):
            continue
        saida.append({'id': str(t.id), 'nome': t.nome, 'area': t.area or '', 'turno': t.turno or '',
                      'vagas': max(0, t.capacidade_maxima - len(ocupantes(t)))})
    return saida


def _pedido_da_escola(request, pk, bloquear=False):
    escola = get_tenant_escola(request)
    if not escola:
        return None
    qs = PedidoInscricao.objects.filter(escola=escola, pk=pk)
    return (qs.select_for_update() if bloquear else qs).first()


class TurmasDoPedidoView(_DaEscola):
    def get(self, request, pk):
        pedido = _pedido_da_escola(request, pk)
        if pedido is None:
            return _erro('Pedido não encontrado.', 404)
        return Response({'success': True, 'data': _turmas_possiveis(pedido)})


class PagamentoPedidoView(_DaEscola):
    """Confirmar (ou anular a confirmação de) um pagamento é das Finanças e da Direcção."""
    perfis_escrita = FINANCAS

    @transaction.atomic
    def post(self, request, pk):
        pedido = _pedido_da_escola(request, pk, bloquear=True)
        if pedido is None:
            return _erro('Pedido não encontrado.', 404)
        if pedido.estado != 'PENDENTE':
            return _erro('Este pedido já foi decidido.', 409)
        if request.data.get('anular') in (True, 'true', '1', 1):
            pedido.pagamento_confirmado_em, pedido.pagamento_confirmado_por = None, None
            pedido.pagamento_data, pedido.multa_percentual, pedido.valor_pago = None, 0, 0
        else:
            metodo = metodo_oficial(request.data.get('metodo'))
            if not metodo:
                return _erro(PEDIDO_SEM_METODO)
            recusa = recusa_forma(pedido.escola, metodo)
            if recusa:
                return _erro(recusa)
            referencia = ' '.join(str(request.data.get('referencia') or '').split())[:100]
            if metodo != 'NUMERARIO' and not (referencia or pedido.pagamento_referencia):
                return _erro('Indique a referência (número) da transacção verificada.')
            hoje = timezone.localdate()
            try:
                dia = parse_date(str(request.data.get('data') or '')) or hoje
            except ValueError:
                return _erro('Data do pagamento inválida.')
            if dia > hoje:
                return _erro('A data do pagamento não pode ser futura.')
            pedido.pagamento_data = dia
            pedido.valor_pago, pedido.multa_percentual = valor_com_multa(pedido.valor_taxa, pedido.multas, dia)
            pedido.pagamento_metodo = metodo
            pedido.pagamento_referencia = referencia or pedido.pagamento_referencia
            pedido.pagamento_confirmado_em, pedido.pagamento_confirmado_por = timezone.now(), request.user
        pedido.save(update_fields=['pagamento_metodo', 'pagamento_referencia', 'pagamento_confirmado_em',
                                   'pagamento_confirmado_por', 'pagamento_data', 'multa_percentual', 'valor_pago'])
        return Response({'success': True, 'data': _pedido_dict(pedido)})


def _emitir_recibo(pedido, aluno):
    """A taxa verificada entra nas Finanças como cobrança de matrícula já paga, com o seu recibo."""
    from apps.pagamentos.models import Pagamento
    from apps.pagamentos.numeracao import proximo_numero
    pago_em = timezone.make_aware(datetime.datetime.combine(pedido.pagamento_data, datetime.time(12)))
    multa = f', com multa de {pedido.multa_percentual.normalize():f}%' if pedido.multa_percentual else ''
    pagamento = Pagamento.objects.create(
        escola=pedido.escola, aluno=aluno, descricao=f'Taxa de matrícula {pedido.ano_letivo} (inscrição online{multa})',
        mes_referencia=f'MATRIC-{pedido.ano_letivo}', valor=pedido.valor_pago, valor_pago=pedido.valor_pago,
        status='PAGO', data_vencimento=pago_em, data_pagamento=pago_em, metodo_pagamento=pedido.pagamento_metodo,
        recibo_numero=proximo_numero(pedido.escola, 'REC'))
    return pagamento.recibo_numero


class AprovarPedidoView(_DaEscola):
    """Cria o aluno pelas mesmas regras da matrícula na Secretaria (serializer, lotação e limite do pacote)."""

    @transaction.atomic
    def post(self, request, pk):
        from apps.tenants.pacotes import mensagem_limite_excedido
        from .serializers import AlunoSerializer
        pedido = _pedido_da_escola(request, pk, bloquear=True)
        if pedido is None:
            return _erro('Pedido não encontrado.', 404)
        if pedido.estado != 'PENDENTE':
            return _erro('Este pedido já foi decidido.', 409)
        if not pedido.pagamento_confirmado_em:
            return _erro('A matrícula só se confirma depois de as Finanças ou a Direcção confirmarem o pagamento.')
        escola = pedido.escola
        limite = mensagem_limite_excedido(escola, 'alunos')
        if limite:
            return _erro(limite)
        if Aluno.objects.filter(escola=escola, numero_documento__iexact=pedido.numero_documento).exists():
            return _erro('Já existe um aluno desta escola com este número de documento. '
                         'Confirme o processo dele em «Alunos & Matrículas» e rejeite o pedido.')
        dados = {
            'nome': pedido.nome, 'apelido': pedido.apelido, 'genero': pedido.genero,
            'data_nascimento': pedido.data_nascimento.isoformat(), 'tipo_documento': pedido.tipo_documento,
            'numero_documento': pedido.numero_documento, 'nuit': pedido.nuit, 'pai': pedido.pai, 'mae': pedido.mae,
            'nome_responsavel': pedido.nome_responsavel, 'contato_responsavel': pedido.contato_responsavel,
            'classe': pedido.classe, 'area': pedido.area or 'Geral', 'ano_ingresso': pedido.ano_letivo,
        }
        turma_id = str(request.data.get('turma_id') or '')
        if turma_id:
            if turma_id not in {t['id'] for t in _turmas_possiveis(pedido)}:
                return _erro('A turma escolhida não é da classe e Secção / Área do pedido.')
            turma = Turma.objects.select_for_update().get(pk=turma_id, escola=escola)
            cheia = recusa_de_lugar(turma)
            if cheia:
                return _erro(cheia)
            dados['turma'] = turma_id
        s = AlunoSerializer(data=dados, context={'request': request})
        s.is_valid(raise_exception=True)
        aluno = s.save(escola=escola)
        recibo = _emitir_recibo(pedido, aluno)
        pedido.estado, pedido.aluno = 'APROVADO', aluno
        pedido.decidido_por, pedido.decidido_em = request.user, timezone.now()
        pedido.save(update_fields=['estado', 'aluno', 'decidido_por', 'decidido_em'])
        return Response({'success': True, 'data': {
            'matricula': aluno.matricula, 'codigo_acesso': s.data.get('codigo_acesso'),
            'turma': aluno.turma.nome if aluno.turma else '', 'recibo_numero': recibo,
        }})


class RejeitarPedidoView(_DaEscola):
    @transaction.atomic
    def post(self, request, pk):
        motivo = ' '.join(str(request.data.get('motivo') or '').split())[:255]
        if not motivo:
            return _erro('Indique o motivo da rejeição: o candidato vê-o ao consultar o pedido.')
        pedido = _pedido_da_escola(request, pk, bloquear=True)
        if pedido is None:
            return _erro('Pedido não encontrado.', 404)
        if pedido.estado != 'PENDENTE':
            return _erro('Este pedido já foi decidido.', 409)
        if pedido.pagamento_confirmado_em:
            return _erro('Este pedido tem o pagamento confirmado: as Finanças ou a Direcção anulam primeiro a '
                         'confirmação (e devolvem o valor).', 409)
        pedido.estado, pedido.motivo_rejeicao = 'REJEITADO', motivo
        pedido.decidido_por, pedido.decidido_em = request.user, timezone.now()
        pedido.save(update_fields=['estado', 'motivo_rejeicao', 'decidido_por', 'decidido_em'])
        return Response({'success': True})


class PeriodoInscricoesView(_DaEscola):
    perfis_escrita = frozenset()          # abrir e fechar é só da Direcção (que o PorPerfil já deixa passar)

    def _resposta(self, request, escola):
        dia = lambda d: timezone.localtime(d).date().isoformat() if d else ''
        return Response({'success': True, 'data': {
            'abertas': escola.inscricoes_abertas, 'inicio': dia(escola.inscricoes_inicio),
            'fim': dia(escola.inscricoes_fim), 'taxa': str(escola.inscricoes_taxa),
            'multas': escola.inscricoes_multas, 'ano': escola.ano_das_inscricoes, 'anos': escola.anos_das_inscricoes,
            'situacao': situacao_do_periodo(escola), 'a_receber': _recebe_pedidos(escola),
            'pode_alterar': request.user.is_superuser or request.user.role in DIRECCAO,
        }})

    def get(self, request):
        escola = get_tenant_escola(request)
        return self._resposta(request, escola) if escola else _erro('Nenhuma escola seleccionada.')

    def put(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            return _erro('Nenhuma escola seleccionada.')
        abertas = request.data.get('abertas') in (True, 'true', '1', 1)
        inicio = parse_date(str(request.data.get('inicio') or ''))
        fim = parse_date(str(request.data.get('fim') or ''))
        if abertas and not (inicio and fim):
            return _erro('Indique a data de início e a data de fim.')
        if inicio and fim and fim < inicio:
            return _erro('A data de fim é anterior à de início.')
        try:
            taxa = Decimal(str(request.data.get('taxa') or '0')).quantize(Decimal('0.01'))
        except InvalidOperation:
            return _erro('Valor da taxa inválido.')
        if not Decimal('0') <= taxa < Decimal('10000000'):
            return _erro('Valor da taxa inválido.')
        try:
            multas = _ler_multas(request.data['multas']) if 'multas' in request.data else escola.inscricoes_multas
        except ValueError as e:
            return _erro(str(e))
        if abertas and taxa <= 0:
            return _erro('Indique o valor da taxa de inscrição: a matrícula confirma-se com o pagamento.')
        if abertas and not formas_da_escola(contas_da_escola(escola)):
            return _erro('Cadastre primeiro as formas de pagamento em Finanças → Contas de Pagamento.')
        if abertas and not plano.classes_configuradas(escola):
            return _erro('Cadastre primeiro as classes no Plano Curricular.')
        ano = str(request.data.get('ano') or escola.ano_das_inscricoes)
        if ano not in escola.anos_das_inscricoes:
            return _erro('O ano lectivo das inscrições é o activo ou o seguinte.')
        no_dia = lambda d, hora: timezone.make_aware(datetime.datetime.combine(d, hora)) if d else None
        escola.inscricoes_abertas = abertas
        escola.inscricoes_inicio = no_dia(inicio, datetime.time.min)
        escola.inscricoes_fim = no_dia(fim, datetime.time(23, 59, 59))
        escola.inscricoes_taxa, escola.inscricoes_multas = taxa, multas
        escola.inscricoes_ano = ano
        escola.save(update_fields=['inscricoes_abertas', 'inscricoes_inicio', 'inscricoes_fim', 'inscricoes_taxa',
                                   'inscricoes_multas', 'inscricoes_ano'])
        return self._resposta(request, escola)
