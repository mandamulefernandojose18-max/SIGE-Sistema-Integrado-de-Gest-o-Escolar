"""Dashboard de cada portal (antes «Síntese do Portal»): um indicador real por cada página, mais os gráficos (graficos.py).

Regra (skill `dashboard-portais`): página nova ou alterada num menu do frontend tem de ter aqui a sua entrada em
PORTAIS e o seu indicador em INDICADORES. `tests/test_sintese_portais.py` compara isto com os menus de `js/app.js`
e falha (bloqueando o deploy automático) quando ficam diferentes.
"""
import logging
from datetime import timedelta
from functools import cached_property

from django.db.models import Count, Q, Sum
from django.utils import timezone

logger = logging.getLogger(__name__)

# As próprias páginas de resumo não se resumem a si mesmas.
PAGINAS_DE_RESUMO = {'dashboard', 'sintese'}

_GESTAO = (
    'escola assinatura-escola usuarios-senhas funcionarios-secretaria categorias-deficiencias auditoria homologacao '
    'calendario turmas horarios professores coordenadores-pedagogicos atribuicoes-cargos regras-pedagogicas '
    'plano-curricular desbloqueio caderneta pautas exames calendario-exames provas-anti-ia folha-resposta '
    'estatisticas-aproveitamento estatistica-inicio-turma estatistica-inicio-classe estatistica-inicio-escola '
    'material-escolar sumarios planos-de-aula alunos inscricoes-online percurso plano-alunos presencas transferencias certificados ocorrencias '
    'impressao pagamentos contas-pagamento despesas comunicados crm assistente assistente-relatorio prontidao'
)

PORTAIS = {
    'painel-superadmin': ('saas gestor-planos administradores-escolas planos-de-aula pagamentos-saas prompt-gateway '
                          'usuarios-senhas acessos assistente assistente-relatorio material-portais').split(),
    'painel-direcao': _GESTAO.split(),
    'painel-escola': [v for v in _GESTAO.split()
                      if v not in ('funcionarios-secretaria', 'categorias-deficiencias', 'coordenadores-pedagogicos',
                                   'atribuicoes-cargos', 'regras-pedagogicas', 'plano-curricular')]
    + ['coordenadores-pedagogicos', 'atribuicoes-cargos', 'regras-pedagogicas', 'plano-curricular'],
    'painel-pedagogico': (
        'estatisticas-aproveitamento calendario turmas horarios professores coordenadores-pedagogicos '
        'atribuicoes-cargos regras-pedagogicas plano-curricular desbloqueio caderneta pautas exames '
        'estatistica-inicio-turma estatistica-inicio-classe estatistica-inicio-escola calendario-exames provas-anti-ia '
        'folha-resposta sumarios planos-de-aula alunos percurso presencas ocorrencias transferencias material-escolar '
        'comunicados crm assistente funcionarios-secretaria categorias-deficiencias prontidao respostas-homologacao'
    ).split(),
    'painel-secretaria': (
        'alunos inscricoes-online percurso transferencias presencas turmas pautas certificados termos-exame guias-marcha impressao '
        'calendario horarios cadastro-professores professores pagamentos ocorrencias comunicados crm assistente '
        'prontidao respostas-homologacao'
    ).split(),
    'painel-professor': (
        'caderneta director-turma director-classe presencas sumarios planos-de-aula ocorrencias horarios pautas exames '
        'provas-anti-ia folha-resposta correcao-provas estatisticas-aproveitamento estatistica-pedagogica '
        'material-escolar comunicados minhas-atividades professor-perfil assistente'
    ).split(),
    'painel-aluno': (
        'aluno-perfil aluno-notas aluno-faltas aluno-calendario horarios aluno-pagamentos material-escolar comunicados '
        'assistente'
    ).split(),
    'painel-financeiro': (
        'pagamentos contas-pagamento despesas impressao prompt-gateway alunos inscricoes-online transferencias calendario comunicados '
        'assistente prontidao respostas-homologacao'
    ).split(),
}

PAINEL_POR_ROLE = {
    'SUPERADMIN': 'painel-superadmin', 'ADMIN_ESCOLA': 'painel-direcao', 'DIRECTOR_ESCOLA': 'painel-direcao',
    'DAP': 'painel-pedagogico', 'CHEFE_SECRETARIA': 'painel-secretaria', 'SECRETARIA': 'painel-secretaria',
    'PROFESSOR': 'painel-professor', 'ALUNO': 'painel-aluno', 'ENCARREGADO': 'painel-aluno',
    'FINANCEIRO': 'painel-financeiro',
}


def modelo(app, nome):
    from django.apps import apps
    return apps.get_model(app, nome)


def v(rotulo, valor, tom='', moeda=False):
    """Um número da síntese. tom: '' (informativo), 'alerta' (pede acção quando > 0), 'ok'."""
    if tom == 'alerta' and not valor:
        tom = ''
    return {'r': rotulo, 'v': valor, 't': tom, 'm': moeda}


class Contexto:
    """Querysets já limitados à escola, ao ano lectivo e ao que o perfil pode ver."""

    def __init__(self, painel, user, escola, ano, aluno=None):
        self.painel = painel
        self.user = user
        self.escola = escola
        self.ano = ano
        self.aluno = aluno
        self.hoje = timezone.localdate()

    @property
    def prof_id(self):
        return getattr(self.user, 'professor_id', None)

    @property
    def e_professor(self):
        return self.painel == 'painel-professor'

    @property
    def e_aluno(self):
        return self.painel == 'painel-aluno'

    @cached_property
    def ano_civil(self):
        return int(self.ano) if str(self.ano).isdigit() else self.hoje.year

    def da_escola(self, app, nome, **filtros):
        return modelo(app, nome).objects.filter(escola=self.escola, **filtros)

    # --- âmbito do docente / aluno -------------------------------------------------
    @cached_property
    def alocacoes(self):
        if not self.prof_id:
            return modelo('professores', 'AlocacaoDocente').objects.none()
        return self.da_escola('professores', 'AlocacaoDocente', professor_id=self.prof_id, turma__ano_letivo=self.ano)

    @cached_property
    def turmas(self):
        qs = self.da_escola('turmas', 'Turma', ano_letivo=self.ano)
        if self.e_professor:
            return qs.filter(id__in=self.alocacoes.values('turma_id'))
        if self.e_aluno:
            return qs.filter(id=getattr(self.aluno, 'turma_id', None))
        return qs

    @cached_property
    def alunos(self):
        qs = self.da_escola('alunos', 'Aluno', status='ATIVO')
        if self.e_professor:
            return qs.filter(turma_id__in=self.turmas.values('id'))
        if self.e_aluno:
            return qs.filter(id=getattr(self.aluno, 'id', None))
        return qs

    def do_ambito(self, qs, campo_professor='professor_id', campo_aluno='aluno_id'):
        if self.e_professor:
            return qs.filter(**{campo_professor: self.prof_id}) if self.prof_id else qs.none()
        if self.e_aluno:
            return qs.filter(**{campo_aluno: getattr(self.aluno, 'id', None)}) if self.aluno else qs.none()
        return qs

    @cached_property
    def notas(self):
        qs = self.da_escola('notas', 'Nota', turma__ano_letivo=self.ano)
        if self.e_professor:
            pares = Q(pk__in=[])
            for t, d in self.alocacoes.values_list('turma_id', 'disciplina_id'):
                pares |= Q(turma_id=t, disciplina_id=d)
            qs = qs.filter(pares)
        return qs

    def notas_publicadas(self):
        """Médias do próprio aluno nos trimestres publicados; None quando a Direcção não publicou."""
        pub, permitido = self.escola.resolver_publicacao_notas()[:2]
        if not permitido or pub == 'NENHUM':
            return None
        notas = self.do_ambito(self.notas.filter(media_final__isnull=False))
        visiveis = {'1_TRIMESTRE': ['1_TRIMESTRE'], '2_TRIMESTRE': ['1_TRIMESTRE', '2_TRIMESTRE']}.get(pub)
        return notas.filter(periodo__in=visiveis) if visiveis else notas

    @cached_property
    def pagamentos(self):
        return self.do_ambito(self.da_escola('pagamentos', 'Pagamento', data_vencimento__year=self.ano_civil))


def _soma(qs, campo):
    return float(qs.aggregate(s=Sum(campo))['s'] or 0)


def _positivas(c):
    notas = c.notas.filter(media_final__isnull=False)
    total = notas.count()
    boas = notas.filter(media_final__gte=10).count()
    return [v('Médias lançadas', total), v('Aproveitamento (%)', round(100 * boas / total) if total else 0),
            v('Médias negativas', total - boas, 'alerta')]


def _genero(qs):
    return [v('Alunos', qs.count()), v('Homens', qs.filter(genero='M').count()), v('Mulheres', qs.filter(genero='F').count())]


# ---------------------------------------------------------------- Gestão e governação
def i_escola(c):
    e = c.escola
    return [v('Logótipo carregado', 'Sim' if (e.logo_base64 or e.logo_url or e.usar_emblema_nacional) else 'Não'),
            v('Director registado', 'Sim' if e.director_nome else 'Não')]


def i_assinatura(c):
    ass = c.escola.assinaturas.order_by('-data_fim').first()
    dias = max(0, (ass.data_fim - timezone.now()).days) if ass and ass.data_fim else None
    return [v('Estado', c.escola.status), v('Dias restantes', '—' if dias is None else dias)]


def i_usuarios(c):
    if c.painel == 'painel-superadmin':
        qs = modelo('accounts', 'Usuario').objects.all()
    else:
        qs = c.da_escola('accounts', 'Usuario')
    return [v('Contas activas', qs.filter(ativo=True).count()), v('Contas inactivas', qs.filter(ativo=False).count())]


def i_funcionarios(c):
    qs = c.da_escola('accounts', 'Usuario', role__in=['SECRETARIA', 'CHEFE_SECRETARIA'])
    return [v('Activos', qs.filter(ativo=True).count()), v('Inactivos', qs.filter(ativo=False).count())]


def i_categorias(c):
    return [v('Categorias', c.da_escola('accounts', 'CategoriaFuncional', ativo=True).count()),
            v('Deficiências', c.da_escola('accounts', 'TipoDeficiencia', ativo=True).count())]


def i_auditoria(c):
    qs = c.da_escola('accounts', 'LogAuditoria')
    return [v('Operações hoje', qs.filter(created_at__date=c.hoje).count()), v('Total registado', qs.count())]


def i_homologacao(c):
    from apps.pedagogico.homologacao import pendentes
    decisoes = c.da_escola('pedagogico', 'DecisaoHomologacao')
    return [v('Por homologar', len(pendentes(c.escola)), 'alerta'), v('Já decididos', decisoes.count())]


def i_respostas(c):
    sector = {'painel-pedagogico': 'PEDAGOGICO', 'painel-secretaria': 'SECRETARIA', 'painel-financeiro': 'FINANCAS'}[c.painel]
    qs = c.da_escola('pedagogico', 'DecisaoHomologacao', sector=sector)
    return [v('Homologados', qs.filter(decisao__startswith='HOMOLOG').count() + qs.filter(decisao__startswith='APROV').count(), 'ok'),
            v('Rejeitados', qs.filter(decisao__startswith='REJEIT').count())]


def i_prontidao(c):
    from apps.tenants.prontidao import avaliar
    estado = avaliar(c.escola, c.user.role) or avaliar(c.escola, 'DIRECTOR_ESCOLA')
    sectores = estado['sectores'] if estado else []
    total = sum(s['total'] for s in sectores)
    feitas = sum(s['concluidas'] for s in sectores)
    return [v('Configurado (%)', round(100 * feitas / total) if total else 100),
            v('Etapas por concluir', total - feitas, 'alerta')]


# ---------------------------------------------------------------- Área pedagógica
def i_calendario(c):
    qs = c.da_escola('documentos', 'CalendarioEscolar', data_inicio__year=c.ano_civil)
    if c.e_aluno or c.e_professor:
        qs = qs.filter(status_aprovacao='APROVADO_DIRECTOR')
    return [v('Eventos no ano', qs.count()), v('Próximos', qs.filter(data_inicio__gte=c.hoje).count())]


def i_turmas(c):
    return [v('Turmas', c.turmas.count()),
            v('Sem director de turma', c.turmas.filter(director_turma__isnull=True).count(), 'alerta')]


def i_horarios(c):
    qs = c.da_escola('turmas', 'HorarioEscolar', turma__ano_letivo=c.ano)
    if c.e_professor:
        qs = qs.filter(professor_id=c.prof_id) if c.prof_id else qs.none()
    elif c.e_aluno:
        qs = qs.filter(turma_id__in=c.turmas.values('id'))
    vigente = qs.filter(status_aprovacao='APROVADO')
    saida = [v('Tempos lectivos', vigente.count()), v('Turmas com horário', vigente.values('turma_id').distinct().count())]
    if not (c.e_aluno or c.e_professor):
        saida.append(v('Por aprovar', qs.filter(status_aprovacao='RASCUNHO').count(), 'alerta'))
    from apps.turmas.horarios_avisos import novidades
    saida.append(v('Actualizações por ver', novidades(c.user, c.escola)['total'], 'alerta'))
    return saida


def i_professores(c):
    docentes = c.da_escola('professores', 'Professor', ativo=True)
    alocados = c.da_escola('professores', 'AlocacaoDocente', turma__ano_letivo=c.ano).values('professor_id').distinct()
    return [v('Docentes activos', docentes.count()),
            v('Sem turma atribuída', docentes.exclude(id__in=alocados).count(), 'alerta')]


def i_cadastro_professores(c):
    qs = c.da_escola('professores', 'Professor')
    return [v('Activos', qs.filter(ativo=True).count()), v('Inactivos', qs.filter(ativo=False).count())]


def i_coordenadores(c):
    delegados = c.da_escola('pedagogico', 'DelegadoDisciplina', ano_letivo=c.ano)
    return [v('Directores de turma', c.turmas.filter(director_turma__isnull=False).count()),
            v('Directores de classe', c.turmas.filter(director_classe__isnull=False).values('grau_ano').distinct().count()),
            v('Delegados', delegados.count())]


def i_atribuicoes(c):
    qs = c.do_ambito(c.da_escola('atribuicoes', 'AtribuicaoCargo', ano_letivo=c.ano))
    return [v('Actividades', qs.count()), v('Por concluir', qs.exclude(estado='CONCLUIDA').count(), 'alerta'),
            v('Fora do prazo', qs.exclude(estado='CONCLUIDA').filter(prazo__lt=c.hoje).count(), 'alerta')]


def i_regras(c):
    return [v('Regras definidas', c.da_escola('pedagogico', 'RegraPedagogica', ano_letivo=c.ano).count())]


def i_plano_curricular(c):
    return [v('Disciplinas', c.da_escola('disciplinas', 'Disciplina', ano_letivo=c.ano).count()),
            v('Secções / Áreas', c.da_escola('disciplinas', 'AreaSeccao').count())]


def i_desbloqueio(c):
    qs = c.da_escola('notas', 'PermissaoEdicaoNotas', ativa=True, data_expiracao__gt=timezone.now())
    return [v('Desbloqueios activos', qs.count())]


def i_caderneta(c):
    if c.e_professor:
        cadernetas = c.alocacoes.count()
    else:
        cadernetas = c.da_escola('professores', 'AlocacaoDocente', turma__ano_letivo=c.ano).count()
    com_notas = c.notas.values('turma_id', 'disciplina_id').distinct().count()
    return [v('Cadernetas', cadernetas), v('Com notas', com_notas), v('Sem notas', max(0, cadernetas - com_notas), 'alerta')]


def i_pautas(c):
    qs = c.da_escola('pautas', 'Pauta', ano_letivo=c.ano)
    if c.e_professor:
        qs = qs.filter(turma_id__in=c.turmas.values('id'))
    return [v('Pautas', qs.count()), v('Fechadas', qs.filter(status='FECHADA').count(), 'ok')]


def i_exames(c):
    qs = c.da_escola('notas', 'NotaExame', ano_letivo=c.ano)
    if c.e_professor:
        qs = qs.filter(turma_id__in=c.turmas.values('id'))
    return [v('Candidatos', qs.values('aluno_id').distinct().count()),
            v('Resultados pendentes', qs.filter(resultado='Pendente').count(), 'alerta')]


def i_calendario_exames(c):
    return [v('Exames marcados', c.da_escola('notas', 'CalendarioExame', ano_letivo=c.ano).count()),
            v('Júris', c.da_escola('notas', 'JuriExame', ano_letivo=c.ano).count())]


def i_provas_anti_ia(c):
    qs = c.da_escola('escudo', 'ProvaEscudo', criada_em__year=c.ano_civil)
    if c.e_professor:
        qs = qs.filter(criado_por=c.user)
    return [v('Provas blindadas', qs.count())]


def i_folha_resposta(c):
    qs = c.da_escola('notas', 'GabaritoGuardado')
    if c.e_professor:
        qs = qs.filter(criado_por=c.user)
    return [v('Gabaritos guardados', qs.count())]


def i_correcao(c):
    provas = c.da_escola('notas', 'ProvaFisica', criado_por=c.user)
    folhas = c.da_escola('notas', 'CorrecaoProva', prova__criado_por=c.user)
    return [v('Provas', provas.count()), v('Folhas corrigidas', folhas.exclude(estado='RASCUNHO').count(), 'ok'),
            v('Folhas pendentes', c.da_escola('notas', 'FolhaPendente', criado_por=c.user).count(), 'alerta')]


def i_estatistica(c):
    return _positivas(c)


def i_inicio_turma(c):
    com_alunos = c.alunos.filter(turma__ano_letivo=c.ano)
    return [v('Turmas com alunos', com_alunos.values('turma_id').distinct().count())] + _genero(com_alunos)


def i_inicio_classe(c):
    com_alunos = c.alunos.filter(turma__ano_letivo=c.ano)
    return [v('Classes com alunos', com_alunos.values('turma__grau_ano').distinct().count())] + _genero(com_alunos)


def i_inicio_escola(c):
    return _genero(c.alunos)


def i_material(c):
    qs = c.da_escola('material_escolar', 'MaterialEscolar')
    if c.e_aluno:
        qs = qs.filter(classe=getattr(c.aluno, 'classe', None) or getattr(getattr(c.aluno, 'turma', None), 'grau_ano', ''))
    return [v('Materiais', qs.count())]


def i_sumarios(c):
    qs = c.do_ambito(c.da_escola('notas', 'PlanoAulaSumario', data__year=c.ano_civil))
    return [v('Sumários', qs.count()), v('Por validar', qs.filter(status_validacao='PENDENTE').count(), 'alerta')]


def i_planos_de_aula(c):
    if c.painel == 'painel-superadmin':
        qs = modelo('planos', 'PlanoAula').objects.all()
        docentes = modelo('planos', 'PlanoDocente').objects
        return [v('Planos', qs.count()), v('Emitidos', qs.filter(estado='EMITIDO').count(), 'ok'),
                v('Docentes com acesso', modelo('planos', 'DocentePlanos').objects.filter(usuario__ativo=True).count()),
                v('Planos gerados', docentes.filter(estado='PRONTO').count(), 'ok'),
                v('Pagamentos por confirmar', modelo('planos', 'PagamentoDocente').objects.filter(estado='enviado').count(), 'alerta')]
    else:
        qs = c.do_ambito(c.da_escola('planos', 'PlanoAula', ano_letivo=c.ano))
    return [v('Planos', qs.count()), v('Emitidos', qs.filter(estado='EMITIDO').count(), 'ok'),
            v('Rascunhos', qs.filter(estado='RASCUNHO').count())]


# ---------------------------------------------------------------- Secretaria e alunos
def i_alunos(c):
    activos = c.alunos
    saida = [v('Matriculados', activos.count())]
    if not (c.e_aluno or c.e_professor):
        saida.append(v('Sem turma', activos.filter(turma__isnull=True).count(), 'alerta'))
    return saida + [v('Raparigas', activos.filter(genero='F').count())]


def i_inscricoes_online(c):
    qs = c.da_escola('alunos', 'PedidoInscricao', ano_letivo=c.escola.ano_das_inscricoes if c.ano == c.escola.anos_das_inscricoes[0] else c.ano)
    pendentes = qs.filter(estado='PENDENTE')
    return [v('Por decidir', pendentes.count(), 'alerta'),
            v('Pagamento por confirmar', pendentes.filter(pagamento_confirmado_em__isnull=True).count()),
            v('Aprovados', qs.filter(estado='APROVADO').count(), 'ok')]


def i_percurso(c):
    from apps.percurso.motor import pendentes
    matriculas = c.da_escola('percurso', 'Matricula', ano_lectivo=c.ano, estado='ACTIVA')
    return [v('Matrículas do ano', matriculas.count()), v('Sem resultado', len(pendentes(c.escola, c.ano)))]


def i_plano_alunos(c):
    p = c.da_escola('percurso', 'PlanoAlunos', ano_base=c.ano).first()
    totais = (p.resultado or {}).get('totais', {}) if p else {}
    return [v('Alunos previstos', totais.get('total', 0)), v('Turmas previstas', totais.get('turmas', 0)),
            v('Por aprovar', 1 if p and p.estado == 'RASCUNHO' else 0, 'alerta')]


def i_presencas(c):
    qs = c.da_escola('alunos', 'PresencaAluno', data__year=c.ano_civil)
    if c.e_professor:
        qs = qs.filter(turma_id__in=c.alocacoes.values('turma_id'), disciplina_id__in=c.alocacoes.values('disciplina_id'))
    elif c.e_aluno:
        qs = c.do_ambito(qs)
    return [v('Presenças registadas', qs.filter(status='PRESENTE').count()),
            v('Faltas injustificadas', qs.filter(status='FALTA_INJUSTIFICADA').count(), 'alerta'),
            v('Faltas justificadas', qs.filter(status='FALTA_JUSTIFICADA').count())]


def i_transferencias(c):
    qs = c.da_escola('alunos', 'TransferenciaAnulacao', data_solicitacao__year=c.ano_civil)
    return [v('Pedidos', qs.count()), v('Pendentes', qs.filter(status='PENDENTE').count(), 'alerta')]


def i_certificados(c):
    qs = c.da_escola('certificados', 'Certificado', created_at__year=c.ano_civil)
    return [v('Emitidos', qs.filter(anulado=False).count()), v('Anulados', qs.filter(anulado=True).count())]


def i_termos(c):
    return [v('Termos emitidos', c.da_escola('notas', 'TermoExame', ano_letivo=c.ano).count())]


def i_guias(c):
    return [v('Funcionários abrangidos', c.da_escola('accounts', 'Usuario', ativo=True).exclude(role__in=['ALUNO', 'ENCARREGADO']).count())]


def i_ocorrencias(c):
    qs = c.da_escola('notas', 'OcorrenciaDisciplinar', data__year=c.ano_civil)
    if c.e_professor:
        qs = qs.filter(autor=c.user)
    return [v('Ocorrências', qs.count()), v('Aguardam parecer', qs.filter(status_validacao='REGISTADA').count(), 'alerta')]


def i_impressao(c):
    qs = c.da_escola('documentos', 'LogImpressao', created_at__year=c.ano_civil)
    return [v('Documentos emitidos', qs.count()), v('Hoje', qs.filter(created_at__date=c.hoje).count())]


# ---------------------------------------------------------------- Finanças
def i_pagamentos(c):
    qs = c.pagamentos
    em_divida = qs.filter(status__in=['PENDENTE', 'ATRASADO'])
    return [v('Recebido', _soma(qs.filter(status='PAGO'), 'valor_pago'), 'ok', moeda=True),
            v('Por receber', _soma(em_divida, 'valor'), moeda=True),
            v('Cobranças vencidas', em_divida.filter(data_vencimento__lt=c.hoje).count(), 'alerta')]


def i_contas(c):
    conta = c.da_escola('pagamentos', 'ContasPagamentoEscola').first()
    n = sum([bool(conta.mpesa_numero), bool(conta.emola_numero), bool(conta.bancos), bool(conta.numerario_aceita)]) if conta else 0
    return [v('Formas configuradas', n)]


def i_despesas(c):
    qs = c.da_escola('pagamentos', 'TransacaoFinanceira', data__year=c.ano_civil)
    aprovadas = qs.filter(status_aprovacao='APROVADO_DIRECTOR')
    return [v('Receitas aprovadas', _soma(aprovadas.filter(tipo='RECEITA'), 'valor'), moeda=True),
            v('Despesas aprovadas', _soma(aprovadas.filter(tipo='DESPESA'), 'valor'), moeda=True),
            v('Por aprovar', qs.filter(status_aprovacao='PENDENTE').count(), 'alerta')]


# ---------------------------------------------------------------- Comunicação e apoio
def i_comunicados(c):
    qs = c.da_escola('documentos', 'ComunicadoEscolar', status='PUBLICADO')
    if c.e_professor:
        qs = qs.filter(publico_alvo__in=['TODOS', 'PROFESSORES'])
    elif c.e_aluno:
        qs = qs.filter(publico_alvo__in=['TODOS', 'ENCARREGADOS' if c.user.role == 'ENCARREGADO' else 'ALUNOS'])
    return [v('Activos', qs.count()), v('Urgentes', qs.filter(prioridade='URGENTE').count(), 'alerta')]


def i_crm(c):
    qs = c.da_escola('crm', 'Atendimento')
    return [v('Atendimentos abertos', qs.exclude(estado='RESOLVIDO').count(), 'alerta'),
            v('Resolvidos', qs.filter(estado='RESOLVIDO').count(), 'ok')]


def i_assistente(c):
    qs = modelo('assistente', 'ConsultaAssistente').objects.filter(usuario=c.user)
    return [v('Perguntas feitas', qs.count())]


def i_relatorio_assistente(c):
    qs = modelo('assistente', 'ConsultaAssistente').objects.all()
    if c.painel != 'painel-superadmin':
        qs = qs.filter(escola=c.escola)
    return [v('Perguntas recebidas', qs.count()), v('Marcadas como não úteis', qs.filter(util=False).count(), 'alerta')]


def i_gateway(c):
    if c.painel == 'painel-superadmin':
        return [v('Mensagens SMS', modelo('ferramentas', 'MensagemSMS').objects.count())]
    cfg = c.da_escola('ferramentas', 'ConfiguracaoGateway').first()
    return [v('SMS configurado', 'Sim' if cfg and cfg.android_gateway_url else 'Não'),
            v('WhatsApp activo', 'Sim' if cfg and cfg.whatsapp_ativo else 'Não')]


# ---------------------------------------------------------------- Docente
def i_director_turma(c):
    turmas = c.da_escola('turmas', 'Turma', ano_letivo=c.ano, director_turma_id=c.prof_id) if c.prof_id else c.turmas.none()
    return [v('Turmas que dirige', turmas.count()),
            v('Alunos', c.da_escola('alunos', 'Aluno', status='ATIVO', turma__in=turmas).count())]


def i_director_classe(c):
    turmas = c.da_escola('turmas', 'Turma', ano_letivo=c.ano, director_classe_id=c.prof_id) if c.prof_id else c.turmas.none()
    return [v('Classes que dirige', turmas.values('grau_ano').distinct().count()), v('Turmas', turmas.count())]


def i_perfil_docente(c):
    return [v('Disciplinas', c.alocacoes.values('disciplina_id').distinct().count()),
            v('Turmas', c.turmas.count()), v('Alunos', c.alunos.count())]


# ---------------------------------------------------------------- Aluno / encarregado
def i_aluno_perfil(c):
    a = c.aluno
    return [v('Classe', (a and (a.classe or getattr(a.turma, 'grau_ano', ''))) or '—'),
            v('Turma', getattr(getattr(a, 'turma', None), 'nome', None) or '—')]


def i_aluno_notas(c):
    """Só o que a Direcção publicou: o resumo nunca revela notas por publicar."""
    notas = c.notas_publicadas()
    if notas is None:
        return [v('Notas', 'Não publicadas')]
    return [v('Médias publicadas', notas.count()), v('Negativas', notas.filter(media_final__lt=10).count(), 'alerta')]


def i_aluno_calendario(c):
    classe = getattr(c.aluno, 'classe', '') or getattr(getattr(c.aluno, 'turma', None), 'grau_ano', '')
    exames = c.da_escola('notas', 'CalendarioExame', ano_letivo=c.ano, classe=classe)
    return i_calendario(c) + [v('Exames da classe', exames.count())]


# ---------------------------------------------------------------- Super Admin
def i_saas(c):
    qs = modelo('tenants', 'Escola').objects.all()
    return [v('Instituições', qs.count()), v('Activas', qs.filter(status='ATIVA').count(), 'ok'),
            v('Expiradas / suspensas', qs.filter(status__in=['EXPIRADA', 'SUSPENSA']).count(), 'alerta'),
            v('Preços actualizados (30 dias)', modelo('tenants', 'SaasLogAssinatura').objects.filter(
                accao='ACTUALIZAR_PRECO_ALUNOS', criado_em__gte=timezone.now() - timedelta(days=30)).count())]


def i_gestor_planos(c):
    pedidos = modelo('tenants', 'SaasBloqueioPlano').objects.filter(pedido_em__isnull=False, pedido_tratado_em__isnull=True)
    return [v('Planos activos', modelo('tenants', 'Pacote').objects.filter(ativo=True).count()),
            v('Pedidos de mudança', pedidos.count(), 'alerta')]


def i_administradores(c):
    qs = modelo('accounts', 'Usuario').objects.filter(role='ADMIN_ESCOLA')
    return [v('Activos', qs.filter(ativo=True).count()), v('Inactivos', qs.filter(ativo=False).count())]


def i_pagamentos_saas(c):
    faturas = modelo('tenants', 'SaasFatura').objects.all()
    pagamentos = modelo('tenants', 'SaasPagamento').objects.all()
    return [v('Recebido', _soma(pagamentos.filter(estado='confirmado'), 'valor'), 'ok', moeda=True),
            v('Faturas em atraso', faturas.filter(estado='em_atraso').count(), 'alerta'),
            v('Por confirmar', pagamentos.filter(estado='enviado').count(), 'alerta')]


def i_acessos(c):
    qs = modelo('accounts', 'LogAcesso').objects.all()
    contagem = qs.filter(created_at__date=c.hoje).aggregate(n=Count('id'), u=Count('usuario_id', distinct=True))
    return [v('Acessos hoje', contagem['n']), v('Utilizadores hoje', contagem['u'])]


def i_material_portais(c):
    from apps.documentos.views_material import ficheiros
    return [v('Documentos disponíveis', len(ficheiros()))]


INDICADORES = {
    'material-portais': i_material_portais,
    'escola': i_escola, 'assinatura-escola': i_assinatura, 'usuarios-senhas': i_usuarios,
    'funcionarios-secretaria': i_funcionarios, 'categorias-deficiencias': i_categorias, 'auditoria': i_auditoria,
    'homologacao': i_homologacao, 'respostas-homologacao': i_respostas, 'prontidao': i_prontidao,
    'calendario': i_calendario, 'turmas': i_turmas, 'horarios': i_horarios, 'professores': i_professores,
    'cadastro-professores': i_cadastro_professores, 'coordenadores-pedagogicos': i_coordenadores,
    'atribuicoes-cargos': i_atribuicoes, 'minhas-atividades': i_atribuicoes, 'regras-pedagogicas': i_regras,
    'plano-curricular': i_plano_curricular, 'desbloqueio': i_desbloqueio, 'caderneta': i_caderneta, 'pautas': i_pautas,
    'exames': i_exames, 'calendario-exames': i_calendario_exames, 'provas-anti-ia': i_provas_anti_ia,
    'folha-resposta': i_folha_resposta, 'correcao-provas': i_correcao, 'estatisticas-aproveitamento': i_estatistica,
    'estatistica-pedagogica': i_estatistica, 'estatistica-inicio-turma': i_inicio_turma,
    'estatistica-inicio-classe': i_inicio_classe, 'estatistica-inicio-escola': i_inicio_escola,
    'material-escolar': i_material, 'sumarios': i_sumarios, 'planos-de-aula': i_planos_de_aula, 'alunos': i_alunos,
    'inscricoes-online': i_inscricoes_online, 'percurso': i_percurso, 'plano-alunos': i_plano_alunos, 'presencas': i_presencas, 'transferencias': i_transferencias,
    'certificados': i_certificados, 'termos-exame': i_termos, 'guias-marcha': i_guias, 'ocorrencias': i_ocorrencias,
    'impressao': i_impressao, 'pagamentos': i_pagamentos, 'contas-pagamento': i_contas, 'despesas': i_despesas,
    'comunicados': i_comunicados, 'crm': i_crm, 'assistente': i_assistente, 'assistente-relatorio': i_relatorio_assistente,
    'prompt-gateway': i_gateway,
    'director-turma': i_director_turma, 'director-classe': i_director_classe, 'professor-perfil': i_perfil_docente,
    'aluno-perfil': i_aluno_perfil, 'aluno-notas': i_aluno_notas, 'aluno-faltas': i_presencas,
    'aluno-calendario': i_aluno_calendario, 'aluno-pagamentos': i_pagamentos, 'saas': i_saas,
    'gestor-planos': i_gestor_planos, 'administradores-escolas': i_administradores,
    'pagamentos-saas': i_pagamentos_saas, 'acessos': i_acessos,
}


def sintese(painel, user, escola, ano, aluno=None):
    """{itens: {pagina: [numeros]}, falhas: [paginas]} — uma falha num indicador não derruba a síntese."""
    contexto = Contexto(painel, user, escola, ano, aluno)
    itens, falhas = {}, []
    for pagina in PORTAIS[painel]:
        try:
            itens[pagina] = INDICADORES[pagina](contexto)
        except Exception:
            logger.exception('Síntese do portal: falhou o indicador %s (%s)', pagina, painel)
            falhas.append(pagina)
    from .graficos import graficos
    lista, falhas_graficos = graficos(contexto)
    dados = {'painel': painel, 'ano_letivo': str(ano), 'itens': itens, 'graficos': lista, 'falhas': falhas + falhas_graficos}
    if painel == 'painel-superadmin':   # para escolher a instituição a detalhar
        dados['escolas'] = [{'id': str(i), 'nome': n} for i, n in
                            modelo('tenants', 'Escola').objects.order_by('nome').values_list('id', 'nome')]
    return dados
