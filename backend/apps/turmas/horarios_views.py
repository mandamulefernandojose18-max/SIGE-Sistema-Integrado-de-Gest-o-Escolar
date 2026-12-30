"""Acções dos horários (/api/v1/turmas/horarios/...): gerar, actualizar, publicar, consultar, exportar e avisos."""
from django.http import HttpResponse
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.audit import registrar_auditoria
from apps.disciplinas.models import Disciplina
from apps.professores.models import Professor
from common.permissions.perfis import DIRECCAO, EQUIPA, FINANCAS, PEDAGOGICA
from common.utils.tenant import get_tenant_escola

from . import horarios_avisos as avisos
from . import horarios_export as export
from . import horarios_servico as servico
from .models import HorarioEscolar, IndisponibilidadeProfessor, Turma
from .formacao import ano_activo

GERIR = DIRECCAO | PEDAGOGICA
VER_TUDO = avisos.VEEM_TUDO
PORTAL = frozenset({'ALUNO', 'ENCARREGADO'})

PERFIS_POR_ACCAO = {
    'aprovar': EQUIPA,          # regra própria na acção
    'publicar': frozenset(),    # só a Direcção
    'visto': EQUIPA | PORTAL,
}


def _perfil(user):
    return 'SUPERADMIN' if getattr(user, 'is_superuser', False) else getattr(user, 'role', '')


def _ok(data=None, message='', **extra):
    return Response({'success': True, 'message': message, 'data': data, **extra})


class AccoesHorario:
    def _escola(self):
        escola = get_tenant_escola(self.request) or getattr(self.request.user, 'escola', None)
        if not escola:
            raise ValidationError({'escola': 'Seleccione primeiro a escola.'})
        return escola

    def _dados(self):
        return self.request.query_params if self.request.method == 'GET' else self.request.data

    def _ano(self, escola):
        valor = str(self._dados().get('ano') or '').strip()
        return valor if len(valor) == 4 and valor.isdigit() else ano_activo(escola)

    def _exigir(self, perfis):
        if _perfil(self.request.user) not in perfis:
            raise PermissionDenied('O seu perfil não tem permissão para esta operação.')

    def _turma(self, escola, turma_id):
        try:
            turma = Turma.objects.filter(escola=escola, id=turma_id).first()
        except (ValueError, TypeError, ValidationError):
            turma = None
        except Exception:
            turma = None
        if not turma:
            raise ValidationError({'turma_id': 'Turma não encontrada nesta escola.'})
        return turma

    def _professor(self, escola, professor_id):
        try:
            prof = Professor.objects.filter(escola=escola, id=professor_id).first()
        except Exception:
            prof = None
        if not prof:
            raise ValidationError({'professor_id': 'Professor não encontrado nesta escola.'})
        return prof

    def _ambito(self):
        d = self.request.data
        escola = self._escola()
        turno = str(d.get('turno') or '').strip().upper() or None
        turma_id = str(d.get('turma_id') or '').strip() or None
        if turma_id:
            self._turma(escola, turma_id)
        return escola, self._ano(escola), turno, str(d.get('classe') or '').strip() or None, turma_id

    def _turmas_do_ambito(self):
        escola, ano, turno, classe, turma_id = self._ambito()
        turmas = servico.turmas_no_ambito(escola, ano, turno, classe, turma_id)
        if not turmas:
            raise ValidationError({'turmas': 'Não há turmas neste âmbito.'})
        return escola, ano, turmas

    # ------------------------------------------------------------------ preparação
    @action(detail=False, methods=['get'])
    def opcoes(self, request):
        escola = self._escola()
        ano = self._ano(escola)
        perfil = _perfil(request.user)
        data = {'ano': ano, 'perfil': perfil, 'pode_gerir': perfil in GERIR, 'pode_publicar': perfil in DIRECCAO,
                've_tudo': perfil in VER_TUDO, 'turnos': servico.TURNOS, 'dias': servico.DIAS, 'turmas': [], 'professores': []}
        if perfil in VER_TUDO:
            data['turmas'] = [{'id': str(t.id), 'classe': t.grau_ano, 'nome': t.nome, 'area': t.area or 'Geral',
                               'turno': servico.normalizar_turno(t.turno)}
                              for t in servico.turmas_no_ambito(escola, ano)]
            data['professores'] = [{'id': str(p.id), 'nome': f'{p.nome} {p.apelido or ""}'.strip()}
                                   for p in Professor.objects.filter(escola=escola, ativo=True).order_by('nome', 'apelido')]
        if perfil in PORTAL:
            from apps.alunos.educando import educandos_ids
            from apps.alunos.models import Aluno
            data['turmas'] = [{'id': str(a.turma_id), 'classe': a.turma.grau_ano, 'nome': a.turma.nome,
                               'area': a.turma.area or 'Geral', 'turno': servico.normalizar_turno(a.turma.turno),
                               'aluno': f'{a.nome} {getattr(a, "apelido", "") or ""}'.strip()}
                              for a in Aluno.objects.filter(id__in=educandos_ids(request.user), escola=escola,
                                                            turma__isnull=False).select_related('turma')]
        if perfil in GERIR:
            data['rascunhos'] = HorarioEscolar.objects.filter(
                escola=escola, turma__ano_letivo=ano, status_aprovacao=servico.RASCUNHO).values('turma_id').distinct().count()
        return _ok(data)

    @action(detail=False, methods=['get', 'post'])
    def configuracao(self, request):
        self._exigir(GERIR)
        escola = self._escola()
        ano = self._ano(escola)
        if request.method == 'POST':
            cfg = servico.guardar_configuracao(escola, ano, request.data)
            registrar_auditoria(request.user, escola, 'HORARIO', 'ALTERACAO', None, f'Configuração do turno {cfg["turno"]} ({ano})')
            return _ok(cfg, 'Configuração guardada.')
        return _ok([{**servico.configuracao(escola, ano, t), 'horas': [
            {'tempo': n, 'inicio': f'{i // 60:02d}:{i % 60:02d}', 'fim': f'{f // 60:02d}:{f % 60:02d}'}
            for n, i, f in servico.horas_dos_tempos(servico.configuracao(escola, ano, t))]} for t in servico.TURNOS])

    @action(detail=False, methods=['get', 'post'])
    def blocos(self, request):
        """Distribuição dos tempos por disciplina (duplas por omissão), definida pela área pedagógica."""
        self._exigir(GERIR)
        escola = self._escola()
        ano = self._ano(escola)
        if request.method == 'POST':
            servico.guardar_regra_blocos(escola, ano, request.data)
            registrar_auditoria(request.user, escola, 'HORARIO', 'ALTERACAO', None, f'Distribuição das aulas em blocos ({ano})')
        disciplinas = {}
        for nome, classe in Disciplina.objects.filter(escola=escola, ano_letivo=ano).values_list('nome', 'classe'):
            disciplinas.setdefault(nome.strip().lower(), {'nome': nome.strip(), 'classes': set()})['classes'].add(classe or '')
        regras = [{'classe': c, 'disciplina': d, 'nome': disciplinas.get(d, {}).get('nome', d), 'distribuicao': v}
                  for (c, d), v in sorted(servico.regras_blocos(escola, ano).items())]
        return _ok({'disciplinas': [{'chave': k, 'nome': v['nome'], 'classes': sorted(v['classes'])}
                                    for k, v in sorted(disciplinas.items())], 'regras': regras},
                   'Distribuição guardada.' if request.method == 'POST' else '')

    @action(detail=False, methods=['get', 'post'])
    def indisponibilidades(self, request):
        self._exigir(GERIR)
        escola = self._escola()
        prof = self._professor(escola, self._dados().get('professor_id'))
        if request.method == 'POST':
            novas = []
            for i in request.data.get('itens') or []:
                try:
                    dia, turno, tempo = int(i['dia']), str(i['turno']).upper(), int(i.get('tempo') or 0)
                except (KeyError, TypeError, ValueError):
                    raise ValidationError({'itens': 'Indique dia, turno e tempo.'})
                if dia not in servico.DIAS or turno not in servico.TURNOS or not 0 <= tempo <= 12:
                    raise ValidationError({'itens': 'Dia, turno ou tempo inválido.'})
                novas.append((dia, turno, tempo))
            IndisponibilidadeProfessor.objects.filter(escola=escola, professor=prof).delete()
            IndisponibilidadeProfessor.objects.bulk_create(
                [IndisponibilidadeProfessor(escola=escola, professor=prof, dia_semana=d, turno=t, tempo=n) for d, t, n in set(novas)])
            registrar_auditoria(request.user, escola, 'HORARIO', 'ALTERACAO', prof.id, f'Indisponibilidades de {prof.nome}')
        itens = [{'dia': i.dia_semana, 'turno': i.turno, 'tempo': i.tempo}
                 for i in IndisponibilidadeProfessor.objects.filter(escola=escola, professor=prof).order_by('turno', 'dia_semana', 'tempo')]
        return _ok(itens, 'Disponibilidade guardada.' if request.method == 'POST' else '')

    @action(detail=False, methods=['post'])
    def verificar(self, request):
        self._exigir(GERIR)
        escola, ano, turno, classe, turma_id = self._ambito()
        return _ok(servico.verificar(escola, ano, servico.turmas_no_ambito(escola, ano, turno, classe, turma_id)))

    # ------------------------------------------------------------------ geração e publicação
    @action(detail=False, methods=['post'])
    def gerar(self, request):
        self._exigir(GERIR)
        escola, ano, turno, classe, turma_id = self._ambito()
        actualizar = str(request.data.get('actualizar', '')).lower() in ('1', 'true', 'sim')
        r = servico.gerar(escola, ano, request.user, turno, classe, turma_id, actualizar=actualizar)
        verbo = 'actualizado' if actualizar else 'gerado'
        registrar_auditoria(request.user, escola, 'HORARIO', 'ALTERACAO' if actualizar else 'CRIACAO', None,
                            f'Horário {verbo} em rascunho: {r["turmas"]} turma(s), {r["colocadas"]} tempo(s), {ano}')
        return _ok(r, f'Rascunho {verbo}: {r["colocadas"]} tempo(s) em {r["turmas"]} turma(s).')

    @action(detail=False, methods=['post'])
    def publicar(self, request):
        self._exigir(DIRECCAO)
        escola, ano, turmas = self._turmas_do_ambito()
        n = servico.publicar(escola, [t.id for t in turmas], request.user)
        if not n:
            raise ValidationError({'rascunho': 'Não há rascunho para aprovar neste âmbito.'})
        registrar_auditoria(request.user, escola, 'HORARIO', 'APROVACAO', None, f'Horário aprovado e publicado: {n} tempo(s), {ano}')
        return _ok({'tempos': n}, f'Horário aprovado e publicado ({n} tempos). Os portais foram avisados.')

    @action(detail=False, methods=['post'])
    def descartar(self, request):
        self._exigir(GERIR)
        escola, ano, turmas = self._turmas_do_ambito()
        n = servico.descartar(escola, [t.id for t in turmas])
        registrar_auditoria(request.user, escola, 'HORARIO', 'EXCLUSAO', None, f'Rascunho de horário descartado: {n} tempo(s), {ano}')
        return _ok({'tempos': n}, 'Rascunho descartado. O horário aprovado mantém-se.')

    def _aula(self, escola):
        try:
            aula = HorarioEscolar.objects.select_related('turma').filter(escola=escola, id=self.request.data.get('aula_id')).first()
        except Exception:
            aula = None
        if not aula:
            raise ValidationError({'aula_id': 'Aula não encontrada.'})
        return aula

    @action(detail=False, methods=['post'])
    def fixar(self, request):
        self._exigir(GERIR)
        escola = self._escola()
        aula = self._aula(escola)
        fixo = str(request.data.get('fixo', 'true')).lower() in ('1', 'true', 'sim')
        servico.garantir_rascunho(escola, aula.turma, request.user)
        HorarioEscolar.objects.filter(escola=escola, turma=aula.turma, status_aprovacao=servico.RASCUNHO,
                                      dia_semana=aula.dia_semana, tempo=aula.tempo).update(fixo=fixo)
        return _ok({'fixo': fixo}, 'Aula fixada.' if fixo else 'Aula libertada.')

    @action(detail=False, methods=['post'])
    def mover(self, request):
        self._exigir(GERIR)
        escola = self._escola()
        aula = self._aula(escola)
        try:
            dia, tempo = int(request.data.get('dia')), int(request.data.get('tempo'))
        except (TypeError, ValueError):
            raise ValidationError({'destino': 'Indique o dia e o tempo de destino.'})
        servico.mover(escola, aula, dia, tempo, request.user)
        return _ok(message='Aula movida no rascunho.')

    # ------------------------------------------------------------------ consulta e exportação
    def _consulta(self):
        """(ambito, escola, ano, versao, [(titulo, subtitulo, linhas, cfgs)]) com o que o perfil pode ver."""
        p = self.request.query_params
        escola = self._escola()
        ano = self._ano(escola)
        perfil = _perfil(self.request.user)
        if perfil in FINANCAS or not (perfil in VER_TUDO or perfil == 'PROFESSOR' or perfil in PORTAL):
            raise PermissionDenied('O seu perfil não consulta horários.')
        versao = 'rascunho' if str(p.get('versao')).lower() == 'rascunho' and perfil in GERIR else 'vigente'
        base = (HorarioEscolar.objects.filter(escola=escola, turma__ano_letivo=ano)
                .select_related('turma', 'disciplina', 'professor'))
        vigente = base.filter(status_aprovacao=servico.APROVADO)

        def linhas(filtro):
            if versao == 'vigente':
                return list(vigente.filter(**filtro))
            com_rascunho = set(base.filter(status_aprovacao=servico.RASCUNHO).values_list('turma_id', flat=True))
            return (list(base.filter(status_aprovacao=servico.RASCUNHO, **filtro))
                    + list(vigente.exclude(turma_id__in=com_rascunho).filter(**filtro)))

        ambito = str(p.get('ambito') or ('professor' if p.get('professor_id') or perfil == 'PROFESSOR' else 'turma')).lower()
        if perfil == 'PROFESSOR':
            ambito = 'professor'   # o professor vê sempre e só o seu horário
        if perfil in PORTAL:
            ambito = 'turma'

        if ambito == 'carga':  # carga horária de todos os professores
            if perfil not in GERIR:
                raise PermissionDenied('A carga horária dos professores é da Direcção e da área pedagógica.')
            turmas = servico.turmas_no_ambito(escola, ano, p.get('turno') or None, p.get('classe') or None)
            todas = linhas({'turma_id__in': [t.id for t in turmas]})
            return ambito, escola, ano, versao, servico.carga_dos_professores(escola, turmas, todas)

        def cfgs(turnos):
            return {t: servico.configuracao(escola, ano, t) for t in turnos}

        if ambito == 'professor':
            pid = self.request.user.professor_id if perfil == 'PROFESSOR' else p.get('professor_id')
            if not pid:
                raise ValidationError({'professor_id': 'Sem professor para mostrar o horário.'})
            prof = self._professor(escola, pid)
            ls = linhas({'professor_id': prof.id})
            turnos = {servico.normalizar_turno(h.turma.turno) for h in ls} or {'MANHA'}
            blocos = [(f'Horário do Professor {prof.nome} {prof.apelido or ""}'.strip(), '', ls, cfgs(turnos))]
        elif ambito == 'turma':
            turma_id = p.get('turma_id')
            if perfil in PORTAL:
                from apps.alunos.educando import educandos_ids
                from apps.alunos.models import Aluno
                minhas = [str(t) for t in Aluno.objects.filter(id__in=educandos_ids(self.request.user), escola=escola)
                          .values_list('turma_id', flat=True) if t]
                if not turma_id:
                    turma_id = minhas[0] if minhas else None
                elif str(turma_id) not in minhas:
                    raise PermissionDenied('Só pode consultar o horário da sua turma.')
                if not turma_id:
                    raise ValidationError({'turma_id': 'Ainda não está colocado numa turma.'})
            turma = self._turma(escola, turma_id)
            ano = turma.ano_letivo
            base = (HorarioEscolar.objects.filter(escola=escola, turma=turma).select_related('turma', 'disciplina', 'professor'))
            vigente = base.filter(status_aprovacao=servico.APROVADO)
            ls = linhas({'turma_id': turma.id})
            turno = servico.normalizar_turno(turma.turno)
            sub = f'{turma.area or "Geral"} · Turno da {servico.TURNOS[turno]}' + (f' · Sala {turma.sala}' if turma.sala else '')
            blocos = [(f'Horário da Turma {turma.grau_ano} · {turma.nome}', sub, ls, cfgs({turno}))]
        else:  # geral: um quadro por turma
            if perfil not in VER_TUDO:
                raise PermissionDenied('O mapa geral é da Direcção e da Secretaria.')
            turmas = servico.turmas_no_ambito(escola, ano, p.get('turno') or None, p.get('classe') or None)
            todas = linhas({'turma_id__in': [t.id for t in turmas]})
            blocos = []
            for t in turmas:
                turno = servico.normalizar_turno(t.turno)
                blocos.append((f'Horário da Turma {t.grau_ano} · {t.nome}', f'{t.area or "Geral"} · Turno da {servico.TURNOS[turno]}',
                               [h for h in todas if h.turma_id == t.id], cfgs({turno})))
        return ambito, escola, ano, versao, blocos

    @action(detail=False, methods=['get'])
    def grelha(self, request):
        ambito, escola, ano, versao, blocos = self._consulta()
        titulo, sub, linhas, cfgs = blocos[0] if blocos else ('', '', [], {})
        alvo = {}
        if linhas:
            alvo = ({'professor_id': linhas[0].professor_id} if ambito == 'professor' else {'turma_id': linhas[0].turma_id})
        return _ok({'ambito': ambito, 'ano': ano, 'versao': versao, 'titulo': titulo, 'subtitulo': sub,
                    'quadros': servico.grelha(linhas, cfgs),
                    'actualizado_em': avisos.ultima_actualizacao(escola, **alvo) if alvo else '',
                    'choques': servico.choques(linhas) if versao == 'rascunho' else []})

    @action(detail=False, methods=['get'])
    def exportar(self, request):
        formato = str(request.query_params.get('formato') or 'pdf').lower()
        if formato not in ('pdf', 'xlsx'):
            raise ValidationError({'formato': 'Escolha PDF ou Excel.'})
        if formato == 'xlsx' and _perfil(request.user) not in VER_TUDO:
            raise PermissionDenied('O Excel é da Direcção e da Secretaria; use o PDF.')
        ambito, escola, ano, versao, blocos = self._consulta()
        rascunho = versao == 'rascunho'
        if ambito == 'carga':
            gerador = export.pdf_carga if formato == 'pdf' else export.xlsx_carga
            dados = gerador(escola, ano, blocos, rascunho=rascunho)
        else:
            conteudo = [(t, s, servico.grelha(ls, c)) for t, s, ls, c in blocos]
            gerador = export.pdf_horarios if formato == 'pdf' else export.xlsx_horarios
            dados = gerador(escola, ano, ambito, conteudo, rascunho=rascunho)
        tipo = 'application/pdf' if formato == 'pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        resp = HttpResponse(dados, content_type=tipo)
        nome = 'carga_horaria_professores' if ambito == 'carga' else f'horario_{ambito}'
        resp['Content-Disposition'] = f'attachment; filename="{nome}_{ano}.{formato}"'
        return resp

    # ------------------------------------------------------------------ avisos
    @action(detail=False, methods=['get'])
    def novidades(self, request):
        escola = get_tenant_escola(request) or getattr(request.user, 'escola', None)
        return _ok(avisos.novidades(request.user, escola))

    @action(detail=False, methods=['post'])
    def visto(self, request):
        avisos.marcar_visto(request.user)
        return _ok()
