"""API dos planos de aula. O servidor é a única autoridade sobre o nome, a escola e a atribuição do professor."""
import hashlib
import json

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.accounts.audit import registrar_auditoria
from apps.disciplinas.models import DisciplinaCatalogo
from apps.disciplinas.plano import mesma_classe
from apps.escudo.services.ia_sige import IAIndisponivel
from apps.professores.models import AlocacaoDocente, Professor
from common.permissions.perfis import DIRECCAO, PEDAGOGICA
from common.utils.tenant import get_tenant_escola

from . import documentos, figuras, ia, regras
from .models import PlanoAula, PlanoAulaVersao

CAMPOS = ('disciplina_id', 'turma_id', 'unidade_tematica', 'tema', 'objectivos_gerais', 'duracao', 'numero_licao',
          'contexto', 'tipo_aula', 'meios', 'pre_requisitos', 'chave_idempotencia', 'conteudo')
IDENTIDADE = ('nome', 'professor', 'professor_nome', 'professor_id', 'tenant_id', 'escola', 'escola_id')
TIPOS = {'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'pdf': 'application/pdf'}


class LimiteIA(UserRateThrottle):
    scope = 'planos_ia'
    rate = '10/hour'


class LimiteEmissao(UserRateThrottle):
    scope = 'planos_emissao'
    rate = '30/hour'


def _registar(request, escola, evento, objeto='', **extra):
    """Auditoria só de acrescentar; apenas identificadores (sem dados pessoais nos detalhes)."""
    registrar_auditoria(usuario=request.user, escola=escola, entidade='PLANO_AULA', acao=evento,
                        objeto_id=objeto or getattr(request.user, 'id', ''), depois=extra or None,
                        descricao=evento.replace('_', ' ').capitalize())


class _Base(APIView):
    permission_classes = [IsAuthenticated]

    def escola(self, request):
        escola = get_tenant_escola(request)
        if not escola:
            raise ValidationError({'escola': 'Nenhuma instituição identificada.'})
        return escola

    def professor(self, request):
        escola = self.escola(request)
        prof = None
        if request.user.role == 'PROFESSOR' and request.user.professor_id:
            prof = Professor.objects.filter(pk=request.user.professor_id, escola=escola, ativo=True).first()
        if not prof:
            _registar(request, escola, 'ACESSO_NEGADO')
            raise PermissionDenied('Só o professor, com conta activa, cria e emite os seus planos de aula.')
        return escola, prof

    def consulta(self, request):
        """(escola, queryset visível): o professor vê os seus; Direcção e Pedagógico vêem os da escola."""
        escola = self.escola(request)
        perfil = request.user.role
        qs = PlanoAula.objects.filter(escola=escola).select_related('disciplina', 'turma', 'professor')
        if perfil == 'PROFESSOR':
            return escola, qs.filter(professor_id=request.user.professor_id)
        if perfil in DIRECCAO | PEDAGOGICA or request.user.is_superuser:
            return escola, qs
        _registar(request, escola, 'ACESSO_NEGADO')
        raise PermissionDenied('O seu perfil não tem acesso aos planos de aula.')

    def pedido(self, request, escola):
        """Lista de permissão: nome/escola vindos do cliente são ignorados (registo) ou recusados se forem de outrem."""
        dados = request.data if isinstance(request.data, dict) else {}
        forjados = [k for k in IDENTIDADE if k in dados]
        if forjados:
            _registar(request, escola, 'CAMPO_DE_IDENTIDADE_IGNORADO', campos=forjados)
            from apps.tenants.models import Escola
            valores = {k: str(dados[k]) for k in forjados}
            alheia = any(valores.get(k) and Escola.objects.filter(pk__in=_uuids(valores[k])).exclude(pk=escola.pk).exists()
                         for k in ('tenant_id', 'escola', 'escola_id'))
            alheio = valores.get('professor_id') and Professor.objects.filter(
                pk__in=_uuids(valores['professor_id'])).exclude(pk=request.user.professor_id).exists()
            if alheia or alheio:
                raise PermissionDenied('Pedido com escola ou professor de outra conta: recusado.')
        estranhos = sorted(set(dados) - set(CAMPOS) - set(IDENTIDADE))
        if estranhos:
            raise ValidationError({'detail': f"Campos não aceites: {', '.join(estranhos)}."})
        return {k: dados[k] for k in CAMPOS if k in dados}

    def handle_exception(self, exc):
        if isinstance(exc, regras.Erro):
            return Response({'success': False, 'erro': exc.codigo, 'mensagem': exc.mensagem, 'message': exc.mensagem,
                             'detalhes': exc.detalhes}, status=exc.estado)
        if isinstance(exc, IAIndisponivel):
            return Response({'success': False, 'message': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return super().handle_exception(exc)


def _uuids(valor):
    import uuid
    try:
        return [uuid.UUID(str(valor))]
    except ValueError:
        return []


def _aplicar(plano, d):
    """Valida e copia os campos da aula para o plano (sem gravar)."""
    for campo, limite, obrigatorio in (('unidade_tematica', 200, 'Unidade temática'), ('tema', 200, 'Tema'),
                                       ('objectivos_gerais', 2000, 'Objectivos gerais'), ('contexto', 2000, ''),
                                       ('tipo_aula', 120, ''), ('meios', 300, ''), ('pre_requisitos', 300, '')):
        if campo in d:
            setattr(plano, campo, regras.limpar_texto(d[campo], limite))
        if obrigatorio and not getattr(plano, campo):
            raise ValidationError({'detail': f'Preencha o campo «{obrigatorio}».'})
    try:
        plano.duracao = int(d.get('duracao', plano.duracao or 90))
        licao = d.get('numero_licao', plano.numero_licao)
        plano.numero_licao = None if licao in (None, '') else int(licao)
    except (TypeError, ValueError):
        raise ValidationError({'duracao': 'A duração e o número da lição são números inteiros.'})
    if plano.duracao not in regras.DURACOES:
        raise ValidationError({'duracao': "Seleccione a duração: 45' ou 90'."})
    if plano.numero_licao is not None and plano.numero_licao < 1:
        raise ValidationError({'numero_licao': 'O número da lição é um inteiro positivo.'})


def _serializar(plano, completo=False):
    d = {
        'id': str(plano.id), 'tema': plano.tema, 'disciplina': plano.disciplina.nome, 'disciplina_id': str(plano.disciplina_id),
        'classe': plano.turma.grau_ano if plano.turma else '', 'turma': plano.turma.nome if plano.turma else '',
        'turma_id': str(plano.turma_id or ''), 'estado': plano.estado, 'atualizado_em': plano.updated_at,
        'versoes': [{'numero': v.numero, 'emitido_em': v.emitido_em} for v in plano.versoes.all()],
    }
    if completo:
        d.update({k: getattr(plano, k) for k in ('unidade_tematica', 'objectivos_gerais', 'duracao', 'numero_licao',
                                                   'contexto', 'tipo_aula', 'meios', 'pre_requisitos')})
        d['conteudo'] = regras.sanear_conteudo(plano.conteudo, plano.duracao)
    return d


class OpcoesView(_Base):
    """O que o professor pode escolher (cascata Classe → Turma → Disciplina) e o nome que sairá no documento."""

    def get(self, request):
        escola, prof = self.professor(request)
        try:
            nome, aviso = regras.nome_completo_valido(request.user), ''
        except regras.Erro as e:
            nome, aviso = '', e.mensagem
        atribuicoes = []
        for a in (AlocacaoDocente.objects.filter(escola=escola, professor=prof, turma__ano_letivo=escola.ano_letivo_ativo)
                  .select_related('turma', 'disciplina', 'disciplina__catalogo')):
            item = regras.atributos(escola, a.disciplina)
            atribuicoes.append({'classe': a.turma.grau_ano, 'turma_id': str(a.turma_id), 'turma': a.turma.nome,
                                'disciplina_id': str(a.disciplina_id), 'disciplina': a.disciplina.nome,
                                'configurada': item.activa})
        return Response({'success': True, 'data': {
            'professor': nome, 'aviso_nome': aviso, 'escola': escola.nome, 'atribuicoes': atribuicoes,
            'duracoes': regras.DURACOES, 'max_momentos': regras.MAX_MOMENTOS, 'ia': ia.disponivel(),
            'momentos': [nome for nome, _ in regras.MOMENTOS],
            'limites': {'exemplos': regras.EXEMPLOS, 'pratica': regras.EXERCICIOS, 'problemas': regras.PROBLEMAS}}})


class PlanosView(_Base):
    def get(self, request):
        _, qs = self.consulta(request)
        try:
            pagina = max(1, int(request.query_params.get('pagina') or 1))
        except ValueError:
            pagina = 1
        termo = (request.query_params.get('q') or '').strip()
        if termo:
            qs = qs.filter(tema__icontains=termo)
        total = qs.count()
        linhas = qs.prefetch_related('versoes')[(pagina - 1) * 20:pagina * 20]
        return Response({'success': True, 'data': {'total': total, 'pagina': pagina, 'paginas': max(1, (total + 19) // 20),
                                                    'linhas': [_serializar(p) for p in linhas]}})

    def post(self, request):
        escola, prof = self.professor(request)
        d = self.pedido(request, escola)
        chave = str(d.get('chave_idempotencia') or '')[:64]
        if chave:
            ja = PlanoAula.objects.filter(professor=prof, chave_idempotencia=chave).first()
            if ja:
                return Response({'success': True, 'data': _serializar(ja, completo=True)})
        from apps.disciplinas.models import Disciplina
        from apps.turmas.models import Turma
        disciplina = Disciplina.objects.filter(pk__in=_uuids(d.get('disciplina_id')), escola=escola).first()
        turma = Turma.objects.filter(pk__in=_uuids(d.get('turma_id')), escola=escola).first()
        if not disciplina or not turma:
            _registar(request, escola, 'ATRIBUICAO_RECUSADA')
            raise regras.Erro('ATRIBUICAO_RECUSADA', 'Seleccione uma disciplina e uma turma suas.', 403)
        try:
            regras.validar_atribuicao(escola, prof, disciplina, turma)
        except regras.Erro as e:
            _registar(request, escola, 'ATRIBUICAO_RECUSADA', disciplina=str(disciplina.id), turma=str(turma.id))
            raise e
        plano = PlanoAula(escola=escola, professor=prof, disciplina=disciplina, turma=turma, duracao=90,
                          ano_letivo=turma.ano_letivo, chave_idempotencia=chave)
        _aplicar(plano, d)
        plano.conteudo = regras.sanear_conteudo(d.get('conteudo'), plano.duracao)
        try:
            with transaction.atomic():
                plano.save()
        except IntegrityError:          # duplo clique em simultâneo
            plano = PlanoAula.objects.get(professor=prof, chave_idempotencia=chave)
        _registar(request, escola, 'PLANO_CRIADO', plano.id)
        return Response({'success': True, 'data': _serializar(plano, completo=True)}, status=status.HTTP_201_CREATED)


class PlanoView(_Base):
    def get(self, request, pk):
        _, qs = self.consulta(request)
        return Response({'success': True, 'data': _serializar(get_object_or_404(qs, pk=pk), completo=True)})

    def put(self, request, pk):
        escola, prof = self.professor(request)
        d = self.pedido(request, escola)
        plano = get_object_or_404(PlanoAula, pk=pk, escola=escola, professor=prof)
        _aplicar(plano, d)
        if 'conteudo' in d:
            plano.conteudo = regras.sanear_conteudo(d['conteudo'], plano.duracao)
        plano.estado = 'RASCUNHO'
        plano.save()
        return Response({'success': True, 'data': _serializar(plano, completo=True)})


class RascunhoIAView(_Base):
    throttle_classes = [LimiteIA]

    def post(self, request, pk):
        escola, prof = self.professor(request)
        plano = get_object_or_404(PlanoAula, pk=pk, escola=escola, professor=prof)
        item = regras.validar_atribuicao(escola, prof, plano.disciplina, plano.turma) if plano.turma else None
        if not item:
            raise regras.Erro('ATRIBUICAO_RECUSADA', 'A turma deste plano já não existe.', 403)
        plano.conteudo = ia.redigir(plano, item)
        plano.estado = 'RASCUNHO'
        plano.save()
        _registar(request, escola, 'RASCUNHO_IA', plano.id)
        return Response({'success': True, 'data': _serializar(plano, completo=True)})


def _logo(escola):
    from apps.documentos.services.pdf_service import resolver_logo_documento_escola
    logo = resolver_logo_documento_escola(escola)[0]
    if not logo:
        raise regras.Erro('SEM_LOGOTIPO', 'Nenhum documento sai sem o logótipo da escola. '
                          'A Direcção define-o em Definições & Logótipo.')
    return logo


class EmitirView(_Base):
    throttle_classes = [LimiteEmissao]

    def post(self, request, pk):
        escola, prof = self.professor(request)
        self.pedido(request, escola)
        try:
            nome = regras.nome_completo_valido(request.user)     # lido uma só vez, usado nos dois ficheiros
        except regras.Erro as e:
            _registar(request, escola, 'NOME_EM_FALTA', pk)
            raise e
        with transaction.atomic():
            plano = get_object_or_404(PlanoAula.objects.select_for_update(), pk=pk, escola=escola, professor=prof)
            if not plano.turma:
                raise regras.Erro('ATRIBUICAO_RECUSADA', 'A turma deste plano já não existe.', 403)
            item = regras.validar_atribuicao(escola, prof, plano.disciplina, plano.turma)
            conteudo = regras.verificar_para_emissao(plano)
            agora = timezone.localtime()
            cabecalho = {
                'professor': nome, 'escola': escola.nome, 'disciplina': item.nome, 'tipo_plano': item.tipo_plano,
                'rotulo_exemplos': 'Exemplos Resolvidos' if item.tipo_plano == 'A' else 'Casos, textos ou esquemas analisados',
                'classe': plano.turma.grau_ano, 'turma': plano.turma.nome, 'tema': plano.tema,
                'unidade': plano.unidade_tematica, 'objectivos': plano.objectivos_gerais, 'duracao': plano.duracao,
                'licao': plano.numero_licao, 'meios': plano.meios, 'tipo_aula': plano.tipo_aula,
                'pre_requisitos': plano.pre_requisitos,
            }
            resumo = hashlib.sha256(json.dumps([cabecalho, conteudo], sort_keys=True).encode()).hexdigest()
            versao = plano.versoes.order_by('-numero').first()
            novo = not versao or versao.resumo != resumo
            if novo:
                dados = {'cabecalho': {**cabecalho, 'data': agora.strftime('%d/%m/%Y %H:%M')}, 'conteudo': conteudo,
                         # as figuras ficam gravadas com a versão: a 2.ª via sai igual
                         'figuras': figuras.escolher(item.nome, plano.tema, plano.unidade_tematica)}
                logo = _logo(escola)
                # Os dois têm de sair: se um falhar, nada fica gravado nem é entregue
                documentos.gerar_docx(dados, logo)
                paginas, limite = documentos.contar_paginas(documentos.gerar_pdf(dados, logo)), conteudo['max_paginas']
                if limite and paginas > limite:
                    raise regras.Erro('PLANO_LONGO', 'O plano ultrapassa o número máximo de páginas que definiu.', detalhes=[
                        f'O plano ocupa {paginas} páginas e o limite é {limite}: reduza os textos ou aumente o limite.'])
                versao = PlanoAulaVersao.objects.create(
                    escola=escola, plano=plano, numero=(versao.numero + 1) if versao else 1, professor_nome=nome,
                    disciplina_nome=item.nome, tipo_plano=item.tipo_plano, dados=dados, resumo=resumo, emitido_em=agora)
                plano.estado = 'EMITIDO'
                plano.save(update_fields=['estado', 'updated_at'])
                _registar(request, escola, 'NOME_APLICADO', plano.id, versao=versao.numero)
        return Response({'success': True, 'data': {'versao': versao.numero, 'nova': novo}},
                        status=status.HTTP_201_CREATED if novo else status.HTTP_200_OK)


class DescarregarView(_Base):
    def get(self, request, pk, numero, formato):
        escola, qs = self.consulta(request)
        plano = get_object_or_404(qs, pk=pk)
        versao = get_object_or_404(PlanoAulaVersao, plano=plano, numero=numero)
        gerar = documentos.gerar_docx if formato == 'docx' else documentos.gerar_pdf
        conteudo = gerar(versao.dados, _logo(escola))
        resposta = HttpResponse(conteudo, content_type=TIPOS[formato])
        nome = regras.nome_ficheiro(versao.dados['cabecalho']['tema'], timezone.localtime(versao.emitido_em), formato)
        from urllib.parse import quote
        resposta['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote(nome)}"
        _registar(request, escola, 'DOCUMENTO_DESCARREGADO', plano.id, versao=versao.numero, formato=formato)
        return resposta


class CatalogoView(_Base):
    """Atributos de plano de aula das disciplinas do catálogo da escola (tabela já existente)."""
    TEXTOS = {'codigo': 20, 'figuras': 200}
    ESCOLHAS = {'area_plano': ('COMUM', 'CIENCIAS', 'LETRAS'), 'tipo_plano': ('', 'A', 'B'),
                'usa_matematica': ('SIM', 'NAO', 'OCASIONAL')}

    @staticmethod
    def _item(d):
        return {'id': str(d.id), 'nome': d.nome, 'codigo': d.codigo, 'classes': d.classes, 'area_plano': d.area_plano,
                'tipo_plano': d.tipo_plano, 'usa_matematica': d.usa_matematica, 'figuras': d.figuras, 'activa': d.activa}

    def get(self, request, pk=None):
        escola, _ = self.consulta(request)
        itens = DisciplinaCatalogo.objects.filter(escola=escola)
        if pk:
            return Response({'success': True, 'data': self._item(get_object_or_404(itens, pk=pk))})
        return Response({'success': True, 'data': [self._item(d) for d in itens]})

    def put(self, request, pk=None):
        escola = self.escola(request)
        if request.user.role not in DIRECCAO | PEDAGOGICA and not request.user.is_superuser:
            raise PermissionDenied('O catálogo é gerido pela Direcção.')
        item = get_object_or_404(DisciplinaCatalogo, pk=pk, escola=escola)
        antes = self._item(item)
        d = request.data
        for campo, limite in self.TEXTOS.items():
            if campo in d:
                setattr(item, campo, regras.limpar_texto(d[campo], limite))
        for campo, validos in self.ESCOLHAS.items():
            if campo in d:
                if d[campo] not in validos:
                    raise ValidationError({campo: 'Valor inválido.'})
                setattr(item, campo, d[campo])
        if 'activa' in d:
            item.activa = bool(d['activa'])
        if 'classes' in d:
            from apps.percurso import config
            existentes = config.nomes_de_classes(escola)
            pedidas = d['classes'] if isinstance(d['classes'], list) else []
            item.classes = [c for c in existentes if any(mesma_classe(c, p) for p in pedidas)]
        item.save()
        registrar_auditoria(usuario=request.user, escola=escola, entidade='CATALOGO_DISCIPLINA', acao='ALTERADO',
                            objeto_id=item.id, antes=antes, depois=self._item(item))
        return Response({'success': True, 'data': self._item(item)})
