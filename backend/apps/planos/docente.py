"""Planos de aula automáticos para docentes cadastrados pelo Super Administrador.

O Super Administrador cadastra o docente (as credenciais são geradas pelo sistema). O docente escolhe disciplina,
classe, tipo de aula, turmas e tema; o resto do plano é gerado pela IA no formato dos planos-modelo.
"""
import logging
import re
import threading
from types import SimpleNamespace
from urllib.parse import quote

from django.db import IntegrityError, close_old_connections, transaction
from django.db.models import Count, Q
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
from apps.accounts.models import Usuario
from apps.escudo.services.catalogo import CLASSES, DISCIPLINAS
from apps.escudo.services.ia_sigeima import IAIndisponivel
from apps.tenants.models import Escola
from common.utils.geografia_mocambique import DISTRITOS_POR_PROVINCIA, PROVINCIAS_MOCAMBIQUE
from common.utils.senha_inicial import definir_senha_inicial, senha_inicial_de

from . import documentos, figuras, ia, regras
from .models import DocentePlanos, PlanoDocente
from .saldo_docente import PRAZO_GERACAO, a_gerar, saldo

logger = logging.getLogger(__name__)

PERFIL = 'DOCENTE_PLANOS'
PREFIXO_CODIGO = 'DOC.'
TIPOS = {'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'pdf': 'application/pdf'}
_TURMAS = re.compile(r'[^0-9A-Za-zÀ-ÿ ,.ºª-]')


class LimiteGeracao(UserRateThrottle):
    scope = 'planos_docente_gerar'
    rate = '15/hour'


def _auditar(request, acao, objeto):
    registrar_auditoria(usuario=request.user, escola=None, entidade='PLANO_DOCENTE', acao=acao, objeto_id=objeto,
                        descricao=acao.replace('_', ' ').capitalize())


# ---------------------------------------------------------------- cadastro (Super Administrador)
class _SuperAdmin(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.user.role != 'SUPERADMIN':
            raise PermissionDenied('Só o Super Administrador cadastra os docentes dos planos de aula.')


def _dados_docente(dados, docente=None):
    def texto(campo, limite, actual=''):
        return regras.limpar_texto(dados[campo], limite) if campo in dados else actual

    d = docente
    saida = {
        'nome': regras.normalizar_nome(texto('nome', 255, d.usuario.nome if d else '')),
        'escola_nome': ' '.join(texto('escola', 200, d.escola_nome if d else '').split()),
        'genero': texto('genero', 1, d.genero if d else '').upper(),
        'telefone': texto('telefone', 50, d.telefone if d else ''),
        'email': texto('email', 254, d.email if d else '').lower(),
        'provincia': texto('provincia', 100, d.provincia if d else ''),
        'distrito': texto('distrito', 100, d.distrito if d else ''),
    }
    erros = {}
    if len(saida['nome'].split()) < 2 or any(c.isdigit() for c in saida['nome']) or '@' in saida['nome']:
        erros['nome'] = 'Indique o nome completo do docente.'
    if not saida['escola_nome']:
        erros['escola'] = 'Indique a escola.'
    if saida['genero'] not in ('M', 'F'):
        erros['genero'] = 'Seleccione o género.'
    if len(re.sub(r'\D', '', saida['telefone'])) < 9:
        erros['telefone'] = 'Indique o contacto de telefone (pelo menos 9 algarismos).'
    if saida['email'] and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', saida['email']):
        erros['email'] = 'O e-mail não é válido.'
    # Só quando vierem no pedido: cadastros antigos com texto livre continuam a poder ser desactivados
    if 'provincia' in dados or 'distrito' in dados:
        if saida['provincia'] and saida['provincia'] not in PROVINCIAS_MOCAMBIQUE:
            erros['provincia'] = 'Seleccione a província na lista.'
        elif saida['distrito'] and saida['distrito'] not in DISTRITOS_POR_PROVINCIA.get(saida['provincia'], []):
            erros['distrito'] = 'Seleccione um distrito da província indicada.'
    if erros:
        raise ValidationError({**erros, 'detail': ' '.join(erros.values())})
    return saida


class CatalogoView(_SuperAdmin):
    """Províncias e distritos para o cadastro, e as escolas do sistema no distrito escolhido."""

    def get(self, request):
        provincia = (request.query_params.get('provincia') or '').strip()
        distrito = (request.query_params.get('distrito') or '').strip()
        escolas = []
        if provincia and distrito:
            escolas = list(Escola.objects.filter(provincia__iexact=provincia, distrito__iexact=distrito)
                           .order_by('nome').values_list('nome', flat=True).distinct())
        return Response({'success': True, 'data': {'provincias': PROVINCIAS_MOCAMBIQUE, 'distritos': DISTRITOS_POR_PROVINCIA,
                                                   'escolas': escolas}})


def _item_docente(d):
    u = d.usuario
    primeiro = not u.senha_redefinida
    return {'id': str(d.id), 'nome': u.nome, 'escola': d.escola_nome, 'genero': d.genero, 'telefone': d.telefone,
            'email': d.email, 'provincia': d.provincia, 'distrito': d.distrito, 'activo': u.ativo and u.is_active,
            'codigo': u.codigo_acesso, 'planos': getattr(d, 'total_planos', 0), 'saldo': saldo(d)['disponiveis'],
            # Só enquanto o docente não a trocar; depois só se gera outra
            'senha_inicial': senha_inicial_de(u) if primeiro else ''}


def _proximo_codigo():
    numeros = [int(c[len(PREFIXO_CODIGO):]) for c in Usuario.objects.filter(
        codigo_acesso__startswith=PREFIXO_CODIGO).values_list('codigo_acesso', flat=True)
        if c[len(PREFIXO_CODIGO):].isdigit()]
    return f'{PREFIXO_CODIGO}{max(numeros, default=0) + 1}'


def criar_docente(d):
    """Cria a conta e o perfil, com código e palavra-passe gerados pelo sistema."""
    for _ in range(5):          # dois cadastros em simultâneo disputam o mesmo número
        codigo = _proximo_codigo()
        try:
            with transaction.atomic():
                usuario = Usuario(nome=d['nome'], email=f"{codigo.lower()}@docentes.sigeima.invalid", role=PERFIL,
                                  escola=None, telefone=d['telefone'], genero=d['genero'], codigo_acesso=codigo)
                definir_senha_inicial(usuario)
                usuario.save()
                return DocentePlanos.objects.create(usuario=usuario, **{k: v for k, v in d.items() if k != 'nome'})
        except IntegrityError:
            continue
    raise ValidationError({'detail': 'Não foi possível atribuir o código. Tente de novo.'})


class DocentesView(_SuperAdmin):
    def get(self, request):
        qs = DocentePlanos.objects.select_related('usuario').annotate(total_planos=Count('planos'))
        termo = (request.query_params.get('q') or '').strip()
        if termo:
            qs = qs.filter(Q(usuario__nome__icontains=termo) | Q(escola_nome__icontains=termo)
                           | Q(usuario__codigo_acesso__iexact=termo))
        try:
            pagina = max(1, int(request.query_params.get('pagina') or 1))
        except ValueError:
            pagina = 1
        total = qs.count()
        linhas = qs.order_by('escola_nome', 'usuario__nome')[(pagina - 1) * 20:pagina * 20]
        return Response({'success': True, 'data': {'total': total, 'pagina': pagina, 'paginas': max(1, (total + 19) // 20),
                                                    'ia': ia.disponivel(), 'linhas': [_item_docente(d) for d in linhas]}})

    def post(self, request):
        d = _dados_docente(request.data)
        if DocentePlanos.objects.filter(usuario__nome__iexact=d['nome'], escola_nome__iexact=d['escola_nome']).exists():
            raise ValidationError({'detail': 'Este docente já está cadastrado nesta escola.'})
        docente = criar_docente(d)
        _auditar(request, 'DOCENTE_CADASTRADO', docente.id)
        return Response({'success': True, 'data': _item_docente(docente)}, status=status.HTTP_201_CREATED)


class DocenteView(_SuperAdmin):
    def put(self, request, pk):
        docente = get_object_or_404(DocentePlanos.objects.select_related('usuario'), pk=pk)
        usuario = docente.usuario
        d = _dados_docente(request.data, docente)
        with transaction.atomic():
            for campo, valor in d.items():
                if campo != 'nome':
                    setattr(docente, campo, valor)
            docente.save()
            usuario.nome, usuario.telefone, usuario.genero = d['nome'], d['telefone'], d['genero']
            if 'activo' in request.data:
                usuario.ativo = usuario.is_active = bool(request.data['activo'])
            usuario.save()
        _auditar(request, 'DOCENTE_ALTERADO', docente.id)
        return Response({'success': True, 'data': _item_docente(docente)})


class NovaSenhaView(_SuperAdmin):
    def post(self, request, pk):
        docente = get_object_or_404(DocentePlanos.objects.select_related('usuario'), pk=pk)
        usuario = docente.usuario
        definir_senha_inicial(usuario)
        usuario.senha_redefinida = False
        usuario.save()
        _auditar(request, 'DOCENTE_NOVA_SENHA', docente.id)
        return Response({'success': True, 'data': _item_docente(docente)})


# ---------------------------------------------------------------- o docente
class _Docente(APIView):
    permission_classes = [IsAuthenticated]

    def docente(self, request):
        docente = (DocentePlanos.objects.select_related('usuario').filter(usuario=request.user).first()
                   if request.user.role == PERFIL else None)
        if not docente:
            raise PermissionDenied('Esta página é só dos docentes cadastrados para os planos de aula.')
        return docente


def _serializar(p):
    estado, erro = p.estado, p.erro
    if estado == 'A_GERAR' and timezone.now() - p.updated_at > PRAZO_GERACAO:
        estado, erro = 'ERRO', 'A geração não terminou. Gere de novo.'
    return {'id': str(p.id), 'disciplina': p.disciplina, 'classe': p.classe, 'tipo_aula': p.get_tipo_aula_display(),
            'turmas': p.turmas, 'tema': p.tema, 'duracao': p.duracao, 'estado': estado, 'erro': erro,
            'criado_em': p.created_at}


class OpcoesView(_Docente):
    def get(self, request):
        d = self.docente(request)
        return Response({'success': True, 'data': {
            'professor': d.usuario.nome, 'genero': d.genero, 'escola': d.escola_nome, 'ia': ia.disponivel(),
            'disciplinas': sorted(DISCIPLINAS, key=str.casefold), 'classes': CLASSES,
            'tipos_aula': [{'valor': v, 'nome': n} for v, n in PlanoDocente.TIPOS_AULA], 'duracoes': regras.DURACOES}})


def _atributos(disciplina):
    """Mesma dedução dos planos das escolas: disciplinas de cálculo levam o plano de tipo A."""
    import unicodedata
    sem = ''.join(c for c in unicodedata.normalize('NFKD', disciplina.lower()) if not unicodedata.combining(c))
    calculo = bool(regras._DE_CALCULO.search(sem))
    return SimpleNamespace(nome=disciplina, tipo_plano='A' if calculo else 'B',
                           usa_matematica='SIM' if calculo else 'OCASIONAL')


def gerar(plano_id):
    """Gera o conteúdo e confirma que o Word e o PDF saem. Qualquer falha fica escrita no plano."""
    plano = PlanoDocente.objects.select_related('docente__usuario').get(pk=plano_id)
    try:
        item = _atributos(plano.disciplina)
        campos, conteudo = ia.redigir_docente(item, plano.classe, plano.tema, plano.get_tipo_aula_display(), plano.duracao,
                                            plano.max_paginas)
        docente = plano.docente
        cabecalho = {
            'professor': docente.usuario.nome, 'rotulo_professor': 'Professora' if docente.genero == 'F' else 'Professor',
            'escola': docente.escola_nome, 'disciplina': item.nome, 'tipo_plano': item.tipo_plano,
            'rotulo_exemplos': 'Exemplos Resolvidos' if item.tipo_plano == 'A' else 'Casos, textos ou esquemas analisados',
            'classe': plano.classe, 'turma': '', 'turmas': plano.turmas, 'tema': plano.tema,
            'unidade': campos['unidade_tematica'], 'objectivos': campos['objectivos_gerais'], 'duracao': plano.duracao,
            'licao': plano.numero_licao, 'meios': campos['meios'], 'tipo_aula': plano.get_tipo_aula_display(),
            'pre_requisitos': campos['pre_requisitos'], 'data': timezone.localtime().strftime('%d/%m/%Y %H:%M'),
        }
        dados = {'cabecalho': cabecalho, 'conteudo': conteudo,
                 'figuras': figuras.do_plano(item.nome, plano.tema, campos['unidade_tematica'], campos.get('grafico'))}
        documentos.gerar_docx(dados, None)
        documentos.gerar_pdf(dados, None)
        plano.dados, plano.estado, plano.erro = dados, 'PRONTO', ''
    except IAIndisponivel as e:
        plano.estado, plano.erro = 'ERRO', str(e)[:300]
    except Exception:
        logger.exception('Falha ao gerar o plano de docente %s', plano_id)
        plano.estado, plano.erro = 'ERRO', 'Não foi possível gerar este plano. Gere de novo.'
    plano.save(update_fields=['dados', 'estado', 'erro', 'updated_at'])


def lancar(plano_id):
    """A IA demora minutos: gera-se fora do pedido."""
    def correr():
        close_old_connections()
        try:
            gerar(plano_id)
        finally:
            close_old_connections()
    threading.Thread(target=correr, daemon=True).start()


class PlanosView(_Docente):
    def get_throttles(self):
        return [LimiteGeracao()] if self.request.method == 'POST' else super().get_throttles()

    def get(self, request):
        qs = self.docente(request).planos.filter(eliminado_em__isnull=True)
        try:
            pagina = max(1, int(request.query_params.get('pagina') or 1))
        except ValueError:
            pagina = 1
        total = qs.count()
        return Response({'success': True, 'data': {
            'total': total, 'pagina': pagina, 'paginas': max(1, (total + 9) // 10),
            'linhas': [_serializar(p) for p in qs.defer('dados')[(pagina - 1) * 10:pagina * 10]]}})

    def post(self, request):
        docente = self.docente(request)
        d = request.data if isinstance(request.data, dict) else {}
        disciplina, classe, tipo = (str(d.get(c) or '').strip() for c in ('disciplina', 'classe', 'tipo_aula'))
        tema = ' '.join(regras.limpar_texto(d.get('tema'), 200).split())
        turmas = ' '.join(_TURMAS.sub('', str(d.get('turmas') or '')).split())[:60].strip(' ,.')
        if disciplina not in DISCIPLINAS:
            raise ValidationError({'detail': 'Seleccione a disciplina na lista.'})
        if classe not in CLASSES:
            raise ValidationError({'detail': 'Seleccione a classe na lista.'})
        if tipo not in dict(PlanoDocente.TIPOS_AULA):
            raise ValidationError({'detail': 'Seleccione o tipo de aula.'})
        if len(tema) < 3:
            raise ValidationError({'detail': 'Escreva o tema da aula.'})
        try:
            duracao = int(d.get('duracao') or 90)
            licao = None if d.get('numero_licao') in (None, '') else int(d['numero_licao'])
            max_paginas = int(d.get('max_paginas') or 0)
        except (TypeError, ValueError):
            raise ValidationError({'detail': 'A duração, o número da lição e o de páginas são números inteiros.'})
        if not 0 <= max_paginas <= regras.MAX_PAGINAS:
            raise ValidationError({'detail': f'O número de páginas vai até {regras.MAX_PAGINAS}.'})
        if duracao not in regras.DURACOES or (licao is not None and not 1 <= licao <= 1000):
            raise ValidationError({'detail': "Duração de 45' ou 90' e número de lição positivo."})
        if not ia.disponivel():
            raise ValidationError({'detail': 'A geração automática ainda não está activada no SIGEIMA.'})
        with transaction.atomic():      # dois pedidos em simultâneo não gastam o mesmo saldo
            DocentePlanos.objects.select_for_update().get(pk=docente.pk)
            if a_gerar(docente).exists():
                raise ValidationError({'detail': 'Já está um plano a ser gerado. Aguarde que termine.'})
            if not saldo(docente)['disponiveis']:
                raise ValidationError({'detail': 'Não tem planos disponíveis. Adquira um pacote.'})
            plano = PlanoDocente.objects.create(docente=docente, disciplina=disciplina, classe=classe, tipo_aula=tipo,
                                                turmas=turmas, tema=tema, duracao=duracao, numero_licao=licao,
                                                max_paginas=max_paginas)
        _auditar(request, 'PLANO_PEDIDO', plano.id)
        transaction.on_commit(lambda: lancar(plano.id))
        return Response({'success': True, 'data': _serializar(plano)}, status=status.HTTP_202_ACCEPTED)


class PlanoView(_Docente):
    def get(self, request, pk):
        return Response({'success': True, 'data': _serializar(self._plano(request, pk))})

    def _plano(self, request, pk):
        return get_object_or_404(self.docente(request).planos, pk=pk, eliminado_em__isnull=True)

    def delete(self, request, pk):
        plano = self._plano(request, pk)
        if a_gerar(self.docente(request)).filter(pk=plano.pk).exists():
            raise ValidationError({'detail': 'Este plano ainda está a ser gerado. Aguarde que termine.'})
        plano.eliminado_em, plano.dados = timezone.now(), {}
        plano.save(update_fields=['eliminado_em', 'dados', 'updated_at'])
        _auditar(request, 'PLANO_ELIMINADO', plano.id)
        return Response({'success': True, 'data': {}})


class DescarregarView(_Docente):
    def get(self, request, pk, formato):
        plano = get_object_or_404(self.docente(request).planos, pk=pk, estado='PRONTO', eliminado_em__isnull=True)
        gerar_ficheiro = documentos.gerar_docx if formato == 'docx' else documentos.gerar_pdf
        resposta = HttpResponse(gerar_ficheiro(plano.dados, None), content_type=TIPOS[formato])
        nome = regras.nome_ficheiro(plano.tema, timezone.localtime(plano.created_at), formato)
        resposta['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote(nome)}"
        _auditar(request, 'DOCUMENTO_DESCARREGADO', plano.id)
        return resposta
