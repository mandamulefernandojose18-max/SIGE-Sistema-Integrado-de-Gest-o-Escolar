"""Fase 2: matrícula por ano lectivo e lançamento do resultado da classe.

Três camadas: o Aluno (identidade, código permanente), a Matrícula (uma por ano) e o percurso (resultados, nunca apagados).
"""
from django.db import IntegrityError, transaction
from django.db.models import Sum

from apps.accounts.audit import registrar_auditoria
from apps.alunos.models import Aluno
from apps.disciplinas.plano import mesma_classe
from apps.turmas.models import Turma

from . import aptidao, config
from .models import Matricula, ResultadoClasse


class Regra(Exception):
    """Operação recusada por uma regra do percurso; a mensagem é para o utilizador."""


def ano_activo(escola):
    return str(escola.ano_letivo_ativo or '2026')


def ano_seguinte(ano):
    try:
        return str(int(str(ano)[:4]) + 1)
    except ValueError:
        raise Regra(f'Ano lectivo inválido: {ano}.')


def _nome(user):
    return getattr(user, 'nome', None) or 'Secretaria'


def _auditar(user, matricula, acao, antes=None, depois=None, descricao=''):
    registrar_auditoria(usuario=user, escola=matricula.escola, entidade='MATRICULA', acao=acao, objeto_id=matricula.id,
                        antes=antes, depois=depois, descricao=descricao)


def resultado_vigente(matricula):
    return matricula.resultados.filter(substituido=False).first()


def activa(aluno, ano):
    return Matricula.objects.filter(aluno=aluno, ano_lectivo=ano, estado='ACTIVA').first()


def matricula_do_ano(escola, aluno, ano):
    """A matrícula activa; no ano em curso cria-a a partir do cadastro real do aluno (turma/classe) se faltar."""
    existente = activa(aluno, ano)
    if existente:
        return existente
    classe = aptidao.classe_do_aluno(aluno)
    turma = aluno.turma
    if not turma and str(aluno.ano_ingresso or '') > ano:
        return None                         # só entra num ano seguinte (inscrição antecipada)
    if ano != ano_activo(escola) or not classe or aluno.status != 'ATIVO' or (turma and str(turma.ano_letivo) != ano):
        return None
    return Matricula.objects.create(
        escola=escola, aluno=aluno, ano_lectivo=ano, classe=classe, classe_origem=classe, area=aluno.area or '',
        turma=turma, turma_nome=turma.nome if turma else '', criado_por='Cadastro do aluno')


@transaction.atomic
def renovar(escola, aluno, user):
    """Regra 1: classe sem exame permite renovação antecipada (provisória); classe de exame só após o resultado."""
    Aluno.objects.select_for_update().get(pk=aluno.pk)
    ano = ano_activo(escola)
    atual = matricula_do_ano(escola, aluno, ano)
    if not atual:
        raise Regra('O aluno não tem matrícula activa neste ano lectivo.')
    seguinte = activa(aluno, ano_seguinte(ano))
    if seguinte:
        return seguinte, False       # idempotente
    cfg = config.config_classe(escola, atual.classe)
    resultado = resultado_vigente(atual)
    if not resultado:
        if cfg['tem_exame']:
            raise Regra(f'A {atual.classe} tem exame: a renovação só se faz depois de lançado o resultado.')
        if not cfg['proxima_classe']:
            raise Regra(f'A {atual.classe} é a última classe do percurso: aguarde o resultado.')
        destino, tipo = cfg['proxima_classe'], 'PROVISORIA'
    else:
        destino = cfg['proxima_classe'] if resultado.positivo else atual.classe
        tipo = 'DEFINITIVA'
        if not destino:
            raise Regra('O aluno concluiu o percurso: não há nova matrícula.')
    nova = Matricula.objects.create(
        escola=escola, aluno=aluno, ano_lectivo=ano_seguinte(ano), classe=destino, classe_origem=atual.classe,
        area=atual.area, tipo=tipo, criado_por=_nome(user))
    _auditar(user, nova, 'RENOVACAO', depois={'classe': destino, 'tipo': tipo, 'ano': nova.ano_lectivo},
             descricao=f'Renovação de {aluno.nome_completo} para {nova.ano_lectivo}')
    return nova, True


def destino_da_matricula(escola, classe, positivo):
    """Regra 2: negativo -> mesma classe; positivo -> seguinte (no fim de ciclo certifica e continua, se houver)."""
    if not positivo:
        return classe
    return config.config_classe(escola, classe)['proxima_classe'] or ''


@transaction.atomic
def lancar_resultado(escola, aluno, resultado, user, ano=None):
    """Passos 1 a 7 numa só transacção: validar, gravar, calcular destino, tratar matrícula, certificado, auditoria."""
    Aluno.objects.select_for_update().get(pk=aluno.pk)
    ano = str(ano or ano_activo(escola))
    matricula = matricula_do_ano(escola, aluno, ano)
    if not matricula:
        raise Regra(f'O aluno não tem matrícula activa em {ano}.')
    if matricula.tipo == 'PROVISORIA':
        raise Regra(f'A matrícula de {ano} ainda é provisória: lance primeiro o resultado do ano anterior.')
    cfg = config.config_classe(escola, matricula.classe)
    validos = ('APROVADO', 'REPROVADO') if cfg['tem_exame'] else ('TRANSITA', 'NAO_TRANSITA')
    if resultado not in validos:
        rotulos = dict(ResultadoClasse.RESULTADOS)
        raise Regra(f"A {matricula.classe} {'tem' if cfg['tem_exame'] else 'não tem'} exame: o resultado é "
                    f"«{rotulos[validos[0]]}» ou «{rotulos[validos[1]]}».")
    atrasada = (Matricula.objects.filter(aluno=aluno, estado='ACTIVA', tipo='DEFINITIVA', ano_lectivo__lt=ano)
                .exclude(resultados__substituido=False).first())
    if atrasada:
        raise Regra(f'Falta lançar o resultado de {atrasada.ano_lectivo} ({atrasada.classe}).')

    anterior = resultado_vigente(matricula)
    if anterior and anterior.resultado == resultado:
        return _resumo(escola, aluno, matricula, anterior, activa(aluno, ano_seguinte(ano)), repetido=True)
    if anterior:
        anterior.substituido = True
        anterior.save(update_fields=['substituido'])
    try:
        novo = ResultadoClasse.objects.create(escola=escola, matricula=matricula, resultado=resultado,
                                              lancado_por=_nome(user))
    except IntegrityError:
        raise Regra('Este resultado está a ser lançado por outra pessoa. Actualize e confirme.')

    destino = destino_da_matricula(escola, matricula.classe, novo.positivo)
    prox_ano = ano_seguinte(ano)
    seguinte = activa(aluno, prox_ano)
    if seguinte and resultado_vigente(seguinte):
        raise Regra(f'Já há resultado lançado em {prox_ano}: não é possível corrigir {ano} sem o anular primeiro.')

    def criar():
        return Matricula.objects.create(
            escola=escola, aluno=aluno, ano_lectivo=prox_ano, classe=destino, classe_origem=matricula.classe,
            area=matricula.area, criado_por=_nome(user))

    if not destino:                          # fim de percurso
        if seguinte:
            seguinte.estado = 'CANCELADA'
            seguinte.save(update_fields=['estado', 'updated_at'])
            seguinte = None
    elif seguinte is None:
        # Classe de exame: a matrícula abre-se agora. Sem exame só existe se o aluno a pediu (provisória)
        # ou se é a correcção de uma que já existia.
        if cfg['tem_exame'] or Matricula.objects.filter(aluno=aluno, ano_lectivo=prox_ano).exists():
            seguinte = criar()
    elif seguinte.tipo == 'PROVISORIA':
        if not mesma_classe(seguinte.classe, destino):
            seguinte.turma, seguinte.turma_nome = None, ''
        seguinte.classe, seguinte.tipo = destino, 'DEFINITIVA'
        seguinte.save()
    elif not mesma_classe(seguinte.classe, destino):      # correcção: nada se apaga
        seguinte.estado = 'SUBSTITUIDA'
        seguinte.save(update_fields=['estado', 'updated_at'])
        seguinte = criar()

    _auditar(user, matricula, 'RESULTADO_CORRIGIDO' if anterior else 'RESULTADO_LANCADO',
             antes={'resultado': anterior.resultado} if anterior else None,
             depois={'resultado': resultado, 'destino': destino, 'matricula_seguinte': str(seguinte.id) if seguinte else None},
             descricao=f'Resultado de {aluno.nome_completo} em {ano}: {novo.get_resultado_display()}')
    return _resumo(escola, aluno, matricula, novo, seguinte, corrigido=bool(anterior))


def _resumo(escola, aluno, matricula, resultado, seguinte, repetido=False, corrigido=False):
    from apps.certificados.emissao import emitido_vigente
    cfg = config.config_classe(escola, matricula.classe)
    certificado = None
    alertas = []
    if resultado.positivo and cfg['fecha_ciclo']:
        estado = aptidao.avaliar(aluno, escola, matricula.classe)
        certificado = {'estado': estado['estado'], 'em_falta': estado['em_falta'], 'ciclo': estado['ciclo']}
    elif corrigido and emitido_vigente(escola, aluno, config.rotulo_ciclo(escola, matricula.classe)):
        alertas.append('Há um certificado emitido para este ciclo e o resultado passou a negativo: avalie a anulação.')
    if resultado.positivo and not cfg['proxima_classe']:
        alertas.append('Fim do percurso: o aluno é Concluinte; não se cria nova matrícula.')
    return {'matricula': serializar(matricula), 'matricula_seguinte': serializar(seguinte) if seguinte else None,
            'certificado': certificado, 'alertas': alertas, 'repetido': repetido, 'corrigido': corrigido}


def serializar(m):
    r = resultado_vigente(m)
    return {
        'id': str(m.id), 'aluno_id': str(m.aluno_id), 'ano_lectivo': m.ano_lectivo, 'classe': m.classe, 'area': m.area,
        'turma_id': str(m.turma_id) if m.turma_id else '', 'turma': m.turma_nome, 'tipo': m.tipo,
        'tipo_nome': m.get_tipo_display(), 'estado': m.estado, 'estado_nome': m.get_estado_display(),
        'resultado': r.resultado if r else '', 'resultado_nome': r.get_resultado_display() if r else '',
    }


@transaction.atomic
def colocar_em_turma(escola, matricula, turma, user):
    if matricula.estado != 'ACTIVA' or matricula.tipo != 'DEFINITIVA':
        raise Regra('Só uma matrícula definitiva activa recebe turma.')
    if turma.escola_id != escola.id or not mesma_classe(turma.grau_ano, matricula.classe):
        raise Regra(f'A turma tem de ser da {matricula.classe}.')
    if str(turma.ano_letivo) != matricula.ano_lectivo:
        raise Regra(f'A turma tem de ser do ano lectivo {matricula.ano_lectivo}.')
    Turma.objects.select_for_update().get(pk=turma.pk)
    ocupadas = set(Matricula.objects.filter(turma=turma, estado='ACTIVA').values_list('aluno_id', flat=True))
    ocupadas |= set(Aluno.objects.filter(turma=turma, status='ATIVO').values_list('id', flat=True))
    if matricula.aluno_id not in ocupadas and len(ocupadas) >= turma.capacidade_maxima:
        raise Regra(f'A turma {turma.nome} está cheia ({turma.capacidade_maxima} lugares).')
    antes = {'turma': matricula.turma_nome}
    matricula.turma, matricula.turma_nome = turma, turma.nome
    matricula.save(update_fields=['turma', 'turma_nome', 'updated_at'])
    if matricula.ano_lectivo == ano_activo(escola):
        aluno = matricula.aluno
        aluno.turma = turma
        aluno.save()
    _auditar(user, matricula, 'COLOCACAO_TURMA', antes=antes, depois={'turma': turma.nome},
             descricao=f'Colocação na turma {turma.nome}')
    return matricula


def pendentes(escola, ano=None, classe=''):
    """Alunos do ano sem resultado lançado, para a secretaria resolver antes de abrir as matrículas."""
    ano = str(ano or ano_activo(escola))
    com_resultado = set(ResultadoClasse.objects.filter(escola=escola, substituido=False, matricula__ano_lectivo=ano,
                                                       matricula__estado='ACTIVA').values_list('matricula__aluno_id', flat=True))
    linhas = {}
    for m in Matricula.objects.filter(escola=escola, ano_lectivo=ano, estado='ACTIVA').select_related('aluno'):
        linhas[m.aluno_id] = (m.aluno, m.classe, m.turma_nome, m.tipo)
    for a in Aluno.objects.filter(escola=escola, status='ATIVO', turma__ano_letivo=ano).select_related('turma'):
        linhas.setdefault(a.id, (a, a.turma.grau_ano, a.turma.nome, 'DEFINITIVA'))
    out = [{'aluno_id': str(i), 'codigo': a.matricula, 'nome': a.nome_completo, 'classe': c, 'turma': t, 'tipo': tp}
           for i, (a, c, t, tp) in linhas.items()
           if i not in com_resultado and (not classe or mesma_classe(c, classe))]
    return sorted(out, key=lambda x: (config.ordem_classe(x['classe']), x['turma'], x['nome']))


def vagas(escola, ano):
    """Vagas por classe no ano indicado. A provisória reserva lugar na classe actual e na prevista."""
    turmas = Turma.objects.filter(escola=escola)
    do_ano = turmas.filter(ano_letivo=ano)
    base = do_ano if do_ano.exists() else turmas.filter(ano_letivo=ano_activo(escola))
    resumo = []
    matriculas = list(Matricula.objects.filter(escola=escola, ano_lectivo=ano, estado='ACTIVA'))
    for classe in config.nomes_de_classes(escola):
        capacidade = sum(base.filter(grau_ano=g).aggregate(s=Sum('capacidade_maxima'))['s'] or 0
                         for g in set(base.values_list('grau_ano', flat=True)) if mesma_classe(g, classe))
        definitivas = sum(1 for m in matriculas if m.tipo == 'DEFINITIVA' and mesma_classe(m.classe, classe))
        reservadas = sum(1 for m in matriculas if m.tipo == 'PROVISORIA'
                         and (mesma_classe(m.classe, classe) or mesma_classe(m.classe_origem, classe)))
        resumo.append({'classe': classe, 'capacidade': capacidade, 'definitivas': definitivas, 'reservadas': reservadas,
                       'disponiveis': capacidade - definitivas - reservadas})
    return resumo


def historico(escola, aluno):
    """Ano a ano: classe, turma, estado da matrícula e resultado (matrículas + anos anteriores das cadernetas)."""
    anos = [serializar(m) for m in Matricula.objects.filter(aluno=aluno, escola=escola)]
    conhecidos = {a['ano_lectivo'] for a in anos}
    from apps.notas.models import Nota
    vistos = set()
    for turma_nome, classe, ano in Nota.objects.filter(aluno=aluno, escola=escola).values_list(
            'turma__nome', 'turma__grau_ano', 'turma__ano_letivo'):
        if ano and ano not in conhecidos and (ano, classe, turma_nome) not in vistos:
            vistos.add((ano, classe, turma_nome))
            anos.append({'ano_lectivo': ano, 'classe': classe, 'turma': turma_nome, 'tipo_nome': 'Cadernetas',
                         'estado_nome': '', 'resultado_nome': ''})
    ultimo = Matricula.objects.filter(aluno=aluno, escola=escola, estado='ACTIVA', resultados__substituido=False) \
        .order_by('-ano_lectivo').first()
    concluinte = bool(ultimo and resultado_vigente(ultimo).positivo
                      and not config.config_classe(escola, ultimo.classe)['proxima_classe'])
    return {'aluno': {'id': str(aluno.id), 'codigo': aluno.matricula, 'nome': aluno.nome_completo,
                      'situacao': 'Concluinte' if concluinte else aluno.status},
            'anos': sorted(anos, key=lambda a: (a['ano_lectivo'], config.ordem_classe(a['classe'])))}
