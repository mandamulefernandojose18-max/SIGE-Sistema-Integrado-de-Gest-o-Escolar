from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.disciplinas.models import Disciplina
from apps.professores.models import AlocacaoDocente, Professor
from apps.turmas.models import Turma
from common.permissions.perfis import DIRECCAO, PEDAGOGICA
from common.utils.tenant import get_tenant_escola

from . import estatisticas as est
from . import exportacao as exp
from . import regras as reg
from .models import DelegadoDisciplina, RegraPedagogica

GESTAO = DIRECCAO | PEDAGOGICA
EQUIPA_ESCOLA = GESTAO | {'PROFESSOR', 'SECRETARIA', 'CHEFE_SECRETARIA'}


def _erro(msg, code=status.HTTP_400_BAD_REQUEST):
    return Response({'success': False, 'message': msg}, status=code)


def _e_gestao(request):
    return getattr(request.user, 'role', '') in GESTAO or getattr(request.user, 'is_superuser', False)


def _escola(request):
    return get_tenant_escola(request)


def _ano(request, escola, chave='ano'):
    ano = (request.query_params.get(chave) or request.query_params.get('ano_letivo') or '').strip()
    return ano or str(getattr(escola, 'ano_letivo_ativo', '') or timezone.localdate().year)


def _nome(p):
    return f'{p.nome} {p.apelido or ""}'.strip() if p else ''


def _meu_professor(request, escola):
    pid = getattr(request.user, 'professor_id', None)
    return Professor.objects.filter(id=pid, escola=escola).first() if pid and escola else None


def _quem(request):
    return getattr(request.user, 'nome', None) or getattr(request.user, 'email', '') or 'Direcção Pedagógica'


def _classe_com_exame(escola, classe):
    """Classe de exame segundo o Plano Curricular. Sem plano configurado não se restringe: devolve None-seguro (True)."""
    from apps.disciplinas import plano
    if not plano.classes_configuradas(escola):
        return True
    return plano.classe_tem_exame(escola, classe)


def _classe_sem_exame(escola, classe):
    from apps.disciplinas import plano
    if not plano.classes_configuradas(escola):
        return True
    return not plano.classe_tem_exame(escola, classe)


def _classes_para_regras(escola, ano):
    """Classes a que se podem definir regras: as das turmas do ano e as do Plano Curricular (as regras definem-se logo a
    seguir ao plano, antes de haver turmas). Quando há turma, usa-se o nome da classe da turma."""
    from apps.disciplinas import plano
    nomes = set(Turma.objects.filter(escola=escola, ano_letivo=ano).values_list('grau_ano', flat=True))
    chaves = {plano.chave_classe(n) for n in nomes}
    nomes |= {n for n in plano.classes_configuradas(escola) if plano.chave_classe(n) not in chaves}
    return sorted(nomes, key=lambda n: (plano.chave_classe(n)[0], int(plano.chave_classe(n)[1]) if plano.chave_classe(n)[1].isdigit() else 0, n))


class _Base(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if getattr(request.user, 'role', '') not in EQUIPA_ESCOLA and not getattr(request.user, 'is_superuser', False):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Este perfil não tem acesso à área pedagógica.')


# ------------------------------------------------------------------------------------------ regras
class RegrasView(_Base):
    def get(self, request):
        escola = _escola(request)
        if not escola:
            return _erro('Instituição de ensino não identificada.')
        ano = _ano(request, escola)
        regras = RegraPedagogica.objects.filter(escola=escola, ano_letivo=ano).order_by('tipo', 'classe')
        classes = _classes_para_regras(escola, ano)
        disciplinas = sorted({n.strip() for n in Disciplina.objects.filter(escola=escola).values_list('nome', flat=True) if n})
        return Response({'success': True, 'data': {
            'ano_letivo': ano, 'esquema': reg.esquema(),
            # só os ciclos a que pertencem as classes da escola (com turmas ou no Plano Curricular), deduzidos automaticamente
            'ciclos': {k: v for k, v in reg.CICLOS.items() if any(reg.ciclo_da_classe(c) == k for c in classes)},
            'efeitos': reg.EFEITOS,
            'classes': classes, 'disciplinas': disciplinas, 'pode_editar': _e_gestao(request),
            'classes_com_exame': [c for c in classes if _classe_com_exame(escola, c)],
            'classes_sem_exame': [c for c in classes if not _classe_com_exame(escola, c)],
            'regras': [{'tipo': r.tipo, 'classe': r.classe, 'config': r.config, 'atualizado_por': r.atualizado_por,
                        'atualizado_em': r.updated_at.isoformat()} for r in regras],
        }})

    def put(self, request):
        if not _e_gestao(request):
            return _erro('Só a Direcção Pedagógica define as regras pedagógicas.', status.HTTP_403_FORBIDDEN)
        escola = _escola(request)
        if not escola:
            return _erro('Instituição de ensino não identificada.')
        d = request.data
        tipo, classe = d.get('tipo'), str(d.get('classe') or '').strip()
        ano = str(d.get('ano_letivo') or '').strip() or _ano(request, escola)
        if tipo == 'JURI' and classe not in reg.CICLOS:
            return _erro('Seleccione o ciclo para a regra de formação de júri.')
        if tipo in ('APROVACAO', 'TRANSICAO', 'ADMISSAO_EXAME') and not classe:
            return _erro('Seleccione a classe a que a regra se aplica.')
        if tipo in ('APROVACAO', 'TRANSICAO', 'ADMISSAO_EXAME') and classe not in _classes_para_regras(escola, ano):
            return _erro('A classe seleccionada não está no Plano Curricular nem tem turmas neste ano lectivo.')
        if tipo in ('APROVACAO', 'ADMISSAO_EXAME') and not _classe_com_exame(escola, classe):
            return _erro('Esta regra aplica-se só a classes com exame (veja o Plano Curricular).')
        if tipo == 'TRANSICAO' and not _classe_sem_exame(escola, classe):
            return _erro('A regra de transição aplica-se só a classes sem exame; para esta classe defina a Aprovação.')
        try:
            config = reg.validar_config(tipo, d.get('config'))
        except reg.RegraInvalida as e:
            return _erro(str(e))
        if not config:
            RegraPedagogica.objects.filter(escola=escola, ano_letivo=ano, tipo=tipo, classe=classe).delete()
            return Response({'success': True, 'message': 'Regra removida (não definida).', 'data': None})
        obj, _ = RegraPedagogica.objects.update_or_create(
            escola=escola, ano_letivo=ano, tipo=tipo, classe=classe,
            defaults={'config': config, 'atualizado_por': _quem(request)})
        return Response({'success': True, 'message': 'Regra guardada.',
                         'data': {'tipo': obj.tipo, 'classe': obj.classe, 'config': obj.config}})


# ------------------------------------------------------------------------------------ coordenadores
def _dir(turma, prefixo):
    prof = getattr(turma, 'director_classe' if prefixo == 'dc' else 'director_turma')
    if not prof:
        return None
    return {'professor_id': str(prof.id), 'nome': _nome(prof), 'estado': getattr(turma, f'{prefixo}_status_homologacao'),
            'nomeado_por': getattr(turma, f'{prefixo}_nomeado_por') or '',
            'codigo': getattr(turma, 'codigo_director_classe' if prefixo == 'dc' else 'codigo_director_turma') or ''}


class CoordenadoresView(_Base):
    def get(self, request):
        escola = _escola(request)
        if not escola:
            return _erro('Instituição de ensino não identificada.')
        ano = _ano(request, escola)
        turmas = list(Turma.objects.filter(escola=escola, ano_letivo=ano)
                      .select_related('director_turma', 'director_classe').order_by('grau_ano', 'area', 'nome'))
        classes = {}
        for t in turmas:
            c = classes.setdefault(t.grau_ano, {'classe': t.grau_ano, 'director_classe': None, 'turmas': 0})
            c['turmas'] += 1
            c['director_classe'] = c['director_classe'] or _dir(t, 'dc')
        delegados = DelegadoDisciplina.objects.filter(escola=escola, ano_letivo=ano).select_related('professor')
        return Response({'success': True, 'data': {
            'ano_letivo': ano, 'pode_editar': _e_gestao(request),
            'classes': sorted(classes.values(), key=lambda c: c['classe']),
            'turmas': [{'id': str(t.id), 'nome': t.nome, 'classe': t.grau_ano, 'area': t.area or 'Geral',
                        'director_turma': _dir(t, 'dt')} for t in turmas],
            'delegados': [{'id': str(d.id), 'disciplina': d.disciplina_nome, 'professor_id': str(d.professor_id),
                           'professor': _nome(d.professor), 'nomeado_por': d.nomeado_por, 'estado': d.estado} for d in delegados],
            'disciplinas': sorted({n.strip() for n in Disciplina.objects.filter(escola=escola).values_list('nome', flat=True) if n}),
        }})


def _exigir_gestao(request):
    if not _e_gestao(request):
        return _erro('Só a Direcção Pedagógica nomeia coordenadores.', status.HTTP_403_FORBIDDEN)
    return None


def _professor_da_escola(escola, pid):
    return Professor.objects.filter(id=pid, escola=escola).first() if pid else None


class ExportarCoordenadoresView(_Base):
    """Lista dos coordenadores nomeados (Directores de Classe, de Turma ou Delegados) em PDF ou Excel."""

    def get(self, request):
        escola = _escola(request)
        if not escola:
            return _erro('Instituição de ensino não identificada.')
        if not _e_gestao(request):
            return _erro('Só a Direcção Pedagógica exporta a lista de coordenadores.', status.HTTP_403_FORBIDDEN)
        ano = _ano(request, escola)
        tipo = (request.query_params.get('tipo') or 'DC').upper()
        formato = (request.query_params.get('formato') or 'pdf').lower()
        if tipo not in ('DC', 'DT', 'DD') or formato not in ('pdf', 'xlsx'):
            return _erro('Indique o tipo (DC, DT ou DD) e o formato (pdf ou xlsx).')
        estado = {'HOMOLOGADO': 'Homologado', 'PENDENTE_HOMOLOGACAO': 'A aguardar homologação'}
        if tipo == 'DC':
            titulo, cab, larg = 'DIRECTORES DE CLASSE', ['Classe', 'Director de Classe', 'Turmas', 'Estado'], [4, 9, 3, 6]
            por_classe = {}
            for t in Turma.objects.filter(escola=escola, ano_letivo=ano).select_related('director_classe').order_by('grau_ano'):
                c = por_classe.setdefault(t.grau_ano, {'n': 0, 'dc': None, 'est': ''})
                c['n'] += 1
                if t.director_classe and not c['dc']:
                    c['dc'], c['est'] = _nome(t.director_classe), t.dc_status_homologacao
            linhas = [[k, v['dc'] or 'Sem nomeação', v['n'], estado.get(v['est'], '—' if not v['dc'] else 'Nomeado')]
                      for k, v in sorted(por_classe.items(), key=lambda kv: kv[0]) if v['dc']]
        elif tipo == 'DT':
            titulo, cab, larg = 'DIRECTORES DE TURMA', ['Classe', 'Secção / Área', 'Turma', 'Director de Turma', 'Estado'], [3.5, 5, 3, 8, 5]
            linhas = [[t.grau_ano, t.area or 'Geral', t.nome, _nome(t.director_turma) or 'Sem nomeação',
                       estado.get(t.dt_status_homologacao, '—' if not t.director_turma else 'Nomeado')]
                      for t in Turma.objects.filter(escola=escola, ano_letivo=ano).select_related('director_turma').exclude(director_turma__isnull=True)
                      .order_by('grau_ano', 'area', 'nome')]
        else:
            titulo, cab, larg = 'DELEGADOS DE DISCIPLINA', ['Disciplina', 'Delegado', 'Nomeado por'], [8, 9, 8]
            linhas = [[d.disciplina_nome, _nome(d.professor), d.nomeado_por or '—']
                      for d in DelegadoDisciplina.objects.filter(escola=escola, ano_letivo=ano)
                      .select_related('professor').order_by('disciplina_nome')]
        return _responder_ficheiro(request, escola, titulo, f'Ano lectivo {ano}', cab, linhas, larg,
                                   exp.nome_ficheiro('Coordenadores', tipo, ano), formato)

class NomearDirectorClasseView(_Base):
    """Nomeia (ou retira) o Director de Classe: aparece sozinho em todas as turmas da classe."""

    def post(self, request):
        negado = _exigir_gestao(request)
        if negado:
            return negado
        escola = _escola(request)
        d = request.data
        classe, ano = str(d.get('classe') or '').strip(), str(d.get('ano_letivo') or '').strip() or _ano(request, escola)
        turmas = list(Turma.objects.filter(escola=escola, grau_ano=classe, ano_letivo=ano))
        if not turmas:
            return _erro('Esta classe não tem turmas no ano lectivo seleccionado.')
        prof = None
        if d.get('professor_id'):
            prof = _professor_da_escola(escola, d.get('professor_id'))
            if not prof:
                return _erro('Professor não encontrado nesta instituição.')
        for t in turmas:
            if prof and t.director_classe_id == prof.id:
                continue
            t.director_classe = prof
            t.dc_status_homologacao = 'NAO_DEFINIDO'  # a regra do modelo põe «pendente» e regista quem nomeou
            t.dc_nomeado_por = _quem(request) if prof else None
            t.dc_data_nomeacao = None
            t.save()
        return Response({'success': True, 'message': (f'{_nome(prof)} nomeado(a) Director(a) da {classe}.' if prof
                                                      else f'Director de Classe da {classe} retirado.'),
                         'turmas_actualizadas': len(turmas)})


class NomearDirectorTurmaView(_Base):
    def post(self, request):
        negado = _exigir_gestao(request)
        if negado:
            return negado
        escola = _escola(request)
        d = request.data
        turma = Turma.objects.filter(id=d.get('turma_id'), escola=escola).first() if d.get('turma_id') else None
        if not turma:
            return _erro('Turma não encontrada.')
        prof = None
        if d.get('professor_id'):
            prof = _professor_da_escola(escola, d.get('professor_id'))
            if not prof:
                return _erro('Professor não encontrado nesta instituição.')
        turma.director_turma = prof
        turma.dt_status_homologacao = 'NAO_DEFINIDO'
        turma.dt_nomeado_por = _quem(request) if prof else None
        turma.dt_data_nomeacao = None
        turma.save()
        return Response({'success': True, 'message': (f'{_nome(prof)} nomeado(a) Director(a) da turma {turma.nome}.' if prof
                                                      else f'Director de Turma de {turma.nome} retirado.')})


class DelegadoView(_Base):
    def post(self, request):
        negado = _exigir_gestao(request)
        if negado:
            return negado
        escola = _escola(request)
        d = request.data
        ano = str(d.get('ano_letivo') or '').strip() or _ano(request, escola)
        nome = str(d.get('disciplina_nome') or '').strip()
        if not nome or not Disciplina.objects.filter(escola=escola, nome__iexact=nome).exists():
            return _erro('Seleccione uma disciplina da escola.')
        prof = _professor_da_escola(escola, d.get('professor_id'))
        if not prof:
            return _erro('Seleccione o professor.')
        obj, _ = DelegadoDisciplina.objects.update_or_create(
            escola=escola, ano_letivo=ano, disciplina_nome=nome,
            defaults={'professor': prof, 'nomeado_por': _quem(request), 'estado': 'PENDENTE_HOMOLOGACAO',
                      'homologado_por': '', 'data_homologacao': None})
        return Response({'success': True, 'message': f'{_nome(prof)} nomeado(a) Delegado(a) de {nome}.', 'id': str(obj.id)},
                        status=status.HTTP_201_CREATED)

    def delete(self, request):
        negado = _exigir_gestao(request)
        if negado:
            return negado
        escola = _escola(request)
        n, _ = DelegadoDisciplina.objects.filter(escola=escola, id=request.query_params.get('id')).delete()
        if not n:
            return _erro('Delegado não encontrado.', status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'message': 'Delegado de disciplina retirado.'})


# ---------------------------------------------------------------------------------- painel do professor
def cargos_do_professor(escola, prof, ano):
    dc = list(Turma.objects.filter(escola=escola, ano_letivo=ano, director_classe=prof)
              .values_list('grau_ano', flat=True).distinct().order_by('grau_ano'))
    dt = [{'id': str(t.id), 'nome': t.nome, 'classe': t.grau_ano, 'area': t.area or 'Geral'}
          for t in Turma.objects.filter(escola=escola, ano_letivo=ano, director_turma=prof).order_by('grau_ano', 'nome')]
    dd = list(DelegadoDisciplina.objects.filter(escola=escola, ano_letivo=ano, professor=prof)
              .values_list('disciplina_nome', flat=True).order_by('disciplina_nome'))
    leccionadas = sorted({a.disciplina.nome for a in AlocacaoDocente.objects.filter(
        escola=escola, professor=prof, turma__ano_letivo=ano).select_related('disciplina')}, key=str.lower)
    return {'directorClasse': dc, 'directorTurma': dt, 'delegado': dd, 'disciplinas': leccionadas}


class MeusCargosView(_Base):
    def get(self, request):
        escola = _escola(request)
        prof = _meu_professor(request, escola)
        if not prof:
            return _erro('Este perfil não é de um professor.', status.HTTP_404_NOT_FOUND)
        ano = _ano(request, escola)
        return Response({'success': True, 'data': {'ano_letivo': ano, **cargos_do_professor(escola, prof, ano)}})


class EstatisticaProfessorView(_Base):
    """Aproveitamento pedagógico por disciplina leccionada (por trimestre e turma) — alimenta o mapa do Delegado."""

    def get(self, request):
        escola = _escola(request)
        prof = _meu_professor(request, escola)
        if not prof and _e_gestao(request):
            prof = _professor_da_escola(escola, request.query_params.get('professor_id'))
        if not prof:
            return _erro('Professor não identificado.', status.HTTP_404_NOT_FOUND)
        ano = _ano(request, escola)
        blocos = est.estatistica_do_professor(escola, prof, ano)
        filtro = (request.query_params.get('disciplina') or '').strip().lower()
        if filtro:
            blocos = [b for b in blocos if b['disciplina'].lower() == filtro]
        return Response({'success': True, 'data': {'ano_letivo': ano, 'professor': _nome(prof), 'disciplinas': blocos}})


def _responder_ficheiro(request, escola, titulo, subtitulo, cab, linhas, larguras, nome, formato):
    from apps.documentos.services.pdf_service import DocumentoSemLogoError
    try:
        if formato == 'xlsx':
            dados = exp.xlsx_tabela(escola, titulo, subtitulo, cab, linhas)
            tipo, ext = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'xlsx'
        else:
            dados = exp.pdf_tabela(escola, titulo, subtitulo, cab, linhas, larguras)
            tipo, ext = 'application/pdf', 'pdf'
    except DocumentoSemLogoError as e:
        return Response({'detail': str(e), 'message': str(e)}, status=409)
    resp = HttpResponse(dados, content_type=tipo)
    resp['Content-Disposition'] = f'attachment; filename="{nome}.{ext}"'
    return resp


class EstatisticaClasseView(_Base):
    """Mapa estatístico do Director de Classe (construído a partir do aproveitamento de cada turma). JSON, PDF ou Excel."""

    def get(self, request):
        escola = _escola(request)
        classe = (request.query_params.get('classe') or '').strip()
        if not classe:
            return _erro('Seleccione a classe.')
        ano = _ano(request, escola)
        if not _e_gestao(request):
            prof = _meu_professor(request, escola)
            if not prof or not Turma.objects.filter(escola=escola, ano_letivo=ano, grau_ano=classe, director_classe=prof).exists():
                return _erro('Só o Director de Classe (ou a Direcção Pedagógica) vê o mapa desta classe.', status.HTTP_403_FORBIDDEN)
        periodo = (request.query_params.get('periodo') or 'ANUAL').upper()
        dados = est.estatistica_da_classe(escola, classe, ano, periodo)
        formato = (request.query_params.get('formato') or 'json').lower()
        if formato not in ('pdf', 'xlsx'):
            return Response({'success': True, 'data': dados})
        cab, linhas = exp.tabela_classe(dados)
        titulo = f'MAPA ESTATÍSTICO DO APROVEITAMENTO DA CLASSE — {classe}'
        return _responder_ficheiro(request, escola, titulo, f'Ano lectivo {ano} · {dados["periodo"].replace("_", " ").title()}',
                                   cab, linhas, [3, 4.5, 1.7, 1.7, 1.7, 2, 2, 1.8, 2, 1.8], exp.nome_ficheiro('Aproveitamento_Classe', classe, ano), formato)


class EstatisticaDelegadoView(_Base):
    """Aproveitamento de todos os professores que leccionam a disciplina (Delegado de Disciplina). JSON, PDF ou Excel."""

    def get(self, request):
        escola = _escola(request)
        disciplina = (request.query_params.get('disciplina') or '').strip()
        if not disciplina:
            return _erro('Seleccione a disciplina.')
        ano = _ano(request, escola)
        if not _e_gestao(request):
            prof = _meu_professor(request, escola)
            if not prof or not DelegadoDisciplina.objects.filter(
                    escola=escola, ano_letivo=ano, professor=prof, disciplina_nome__iexact=disciplina).exists():
                return _erro('Só o Delegado da Disciplina (ou a Direcção Pedagógica) vê este mapa.', status.HTTP_403_FORBIDDEN)
        try:
            trimestre = int(request.query_params.get('trimestre') or 1)
        except ValueError:
            trimestre = 1
        if trimestre not in (1, 2, 3):
            return _erro('Trimestre inválido.')
        blocos = est.estatistica_do_delegado(escola, disciplina, ano)
        formato = (request.query_params.get('formato') or 'json').lower()
        if formato not in ('pdf', 'xlsx'):
            return Response({'success': True, 'data': {'ano_letivo': ano, 'disciplina': disciplina, 'professores': blocos}})
        cab, linhas = exp.tabela_delegado(blocos, trimestre)
        titulo = f'APROVEITAMENTO PEDAGÓGICO DA DISCIPLINA — {disciplina.upper()}'
        return _responder_ficheiro(request, escola, titulo, f'Ano lectivo {ano} · {exp.NOME_TRIMESTRE[trimestre]}',
                                   cab, linhas, [4.5, 2.5, 2, 1.7, 1.7, 1.7, 1.7, 1.5, 1.7, 1.5, 1.5],
                                   exp.nome_ficheiro('Aproveitamento_Disciplina', disciplina, ano, f'T{trimestre}'), formato)


# --------------------------------------------------------------------------- homologação (Director da Escola)
DIRECTORES = frozenset({'SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA'})


def _e_director(request):
    return getattr(request.user, 'role', '') in DIRECTORES or getattr(request.user, 'is_superuser', False)


class _BaseHomologacao(_Base):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not _e_director(request):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('A homologação é competência exclusiva do Director da Escola.')


class HomologacaoView(_BaseHomologacao):
    """Tudo o que aguarda a homologação do Director (Sector Pedagógico e Secretaria), actualizado a cada consulta."""

    def get(self, request):
        from . import homologacao as hom
        escola = _escola(request)
        if not escola:
            return _erro('Instituição de ensino não identificada.')
        dados = hom.resumo(escola)
        if request.query_params.get('so_total'):
            return Response({'success': True, 'data': {'total': dados['total'], 'por_sector': dados['por_sector']}})
        return Response({'success': True, 'data': dados})


class _BaseResposta(APIView):
    """Respostas do Director: abertas também às Finanças (o `_Base` pedagógico não as admite); cada vista filtra pelo sector."""
    permission_classes = [IsAuthenticated]


class HomologacaoDecididosView(_BaseResposta):
    """Já homologado/aprovado ou rejeitado, SEPARADO por sector.

    O Director vê os três sectores (Pedagógico, Secretaria e Finanças); cada sector só vê as respostas às suas
    submissões. `?so_total=1` devolve apenas o que ainda não viu (alimenta o aviso visível e o contador no menu).
    """

    def get(self, request):
        from . import homologacao as hom
        escola = _escola(request)
        if not escola:
            return _erro('Instituição de ensino não identificada.')
        if hom.sector_do_utilizador(request.user) == '':
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Só o Director e os sectores que submetem para homologação veem estas respostas.')
        p = request.query_params
        try:
            limite, offset = int(p.get('limite') or 100), int(p.get('offset') or 0)
        except ValueError:
            return _erro('Paginação inválida.')
        dados = hom.decididos(escola, request.user, sector=p.get('sector') or None, tipo=p.get('tipo') or None,
                              decisao=(p.get('decisao') or '').upper() or None, limite=limite, offset=offset,
                              so_total=bool(p.get('so_total')))
        return Response({'success': True, 'data': dados})


class HomologacaoVistasView(_BaseResposta):
    """O sector marcou como vistas as respostas do Director (apaga o aviso)."""

    def post(self, request):
        from . import homologacao as hom
        if not hom.sector_do_utilizador(request.user):
            return Response({'success': True})   # a Direcção não tem respostas por ver
        hom.marcar_vistas(request.user)
        return Response({'success': True})


def _quem_homologa(request, escola):
    return getattr(request.user, 'nome', None) or getattr(escola, 'director_nome', None) or 'Director da Escola'


def _decisao(request):
    d = str(request.data.get('decisao') or '').upper()
    return d if d in ('HOMOLOGAR', 'REJEITAR') else None


def _motivo(request):
    """Motivo (opcional) que o Director escreve ao rejeitar: vai na resposta ao sector que submeteu."""
    return str(request.data.get('motivo') or '').strip()[:1000]


class HomologarDirectorClasseView(_BaseHomologacao):
    def post(self, request):
        from . import homologacao as hom
        escola = _escola(request)
        d = _decisao(request)
        classe, ano = str(request.data.get('classe') or '').strip(), str(request.data.get('ano_letivo') or '').strip()
        if not d or not classe or not ano:
            return _erro('Indique a classe, o ano lectivo e a decisão.')
        n = hom.decidir_director_classe(escola, classe, ano, d == 'HOMOLOGAR', _quem_homologa(request, escola), _motivo(request))
        if not n:
            return _erro('Não há nomeação pendente para esta classe.', status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'message': 'Director de Classe homologado.' if d == 'HOMOLOGAR' else 'Nomeação recusada.'})


class HomologarDirectorTurmaView(_BaseHomologacao):
    def post(self, request):
        from . import homologacao as hom
        escola = _escola(request)
        d = _decisao(request)
        turma = Turma.objects.filter(id=request.data.get('turma_id'), escola=escola).first() if request.data.get('turma_id') else None
        if not d or not turma:
            return _erro('Indique a turma e a decisão.')
        if not hom.decidir_director_turma(turma, d == 'HOMOLOGAR', _quem_homologa(request, escola), _motivo(request)):
            return _erro('Não há nomeação pendente para esta turma.', status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'message': 'Director de Turma homologado.' if d == 'HOMOLOGAR' else 'Nomeação recusada.'})


class HomologarHorariosView(_BaseHomologacao):
    def post(self, request):
        from . import homologacao as hom
        escola = _escola(request)
        if _decisao(request) != 'HOMOLOGAR' or not request.data.get('turma_id'):
            return _erro('Indique a turma e homologue o horário.')
        n = hom.homologar_horarios(escola, request.data.get('turma_id'), request.user)
        if not n:
            return _erro('Não há horário em rascunho para esta turma.', status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'message': f'Horário homologado ({n} tempo(s)).'})


class HomologarCalendarioView(_BaseHomologacao):
    def post(self, request):
        from apps.documentos.models import CalendarioEscolar
        from . import homologacao as hom
        escola = _escola(request)
        d = _decisao(request)
        ev = CalendarioEscolar.objects.filter(id=request.data.get('id'), escola=escola, status_aprovacao='PROPOSTO_DAP') \
            .select_related('criado_por').first() if request.data.get('id') else None
        if not d or not ev:
            return _erro('Evento proposto não encontrado.', status.HTTP_404_NOT_FOUND)
        quem = _quem_homologa(request, escola)
        hom.registar_calendario(escola, ev, d == 'HOMOLOGAR', quem, _motivo(request))   # antes de a rejeição apagar o evento
        if d == 'HOMOLOGAR':
            ev.status_aprovacao = 'APROVADO_DIRECTOR'
            ev.aprovado_por = request.user
            ev.save()
            return Response({'success': True, 'message': 'Evento do calendário homologado.'})
        ev.delete()
        return Response({'success': True, 'message': 'Proposta recusada e retirada do calendário.'})

class HomologarDelegadoView(_BaseHomologacao):
    def post(self, request):
        from . import homologacao as hom
        escola = _escola(request)
        d = _decisao(request)
        if not d or not request.data.get('id'):
            return _erro('Indique o delegado e a decisão.')
        if not hom.decidir_delegado(escola, request.data.get('id'), d == 'HOMOLOGAR', _quem_homologa(request, escola), _motivo(request)):
            return _erro('Não há nomeação pendente para este delegado.', status.HTTP_404_NOT_FOUND)
        return Response({'success': True, 'message': 'Delegado de Disciplina homologado.' if d == 'HOMOLOGAR' else 'Nomeação recusada.'})