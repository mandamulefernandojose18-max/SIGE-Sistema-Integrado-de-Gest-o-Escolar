"""Fase 1: aptidão para o certificado.

Apto(a)  <=>  para toda a disciplina d exigida D existe pelo menos um registo «Aprovado», em QUALQUER ano lectivo.
O ano nunca é filtro: só entra no AnoConclusão e na apresentação. A verificação corre no momento do pedido.

H (histórico) = cadernetas (média dos 3 trimestres) + pautas de exame (prevalecem) + registos anteriores/equivalências.
D = plano curricular de cada classe do ciclo (ver `config.classes_do_ciclo`), para a Secção/Área do aluno.
"""
from types import SimpleNamespace

from apps.disciplinas.plano import chave_classe, mesma_classe

from . import config
from .models import ResultadoDisciplina


class _Disc:
    def __init__(self, nome, codigo=''):
        self.nome, self.codigo = nome, codigo


def _materia(nome, codigo=''):
    from apps.pautas.services import identificar_materia_canonica, normalizar_texto
    return identificar_materia_canonica(_Disc(nome, codigo)) or normalizar_texto(nome)


def _mesma_materia(a, b):
    return a == b or {a, b} == {'MAT', 'MATA'}


def historico_de_registos(aluno, escola):
    """Todos os registos (aluno, matéria, classe, ano, nota, situação) conhecidos, do mais antigo ao mais recente."""
    from apps.documentos.services.regras_medias import limite_positiva, media_final_trimestral
    from apps.notas.models import Nota, NotaExame

    registos = {}
    grupos = {}
    for n in Nota.objects.filter(aluno=aluno, escola=escola).select_related('disciplina', 'turma'):
        if not n.disciplina or not n.turma:
            continue
        avaliada = any((getattr(n, c) or 0) > 0 for c in
                       ('teste1', 'teste2', 'teste3', 'teste4', 'trabalho', 'avaliacao_trimestral', 'media_final'))
        if avaliada or n.anotacao:
            grupos.setdefault((n.turma_id, n.disciplina_id), (n.turma, n.disciplina, {}))[2][n.periodo] = n.media_final
    for chave, (turma, disc, periodos) in grupos.items():
        media = media_final_trimestral(*[periodos.get(p) for p in ('1_TRIMESTRE', '2_TRIMESTRE', '3_TRIMESTRE')])
        if media is None:
            continue
        registos[chave] = {'materia': _materia(disc.nome, disc.codigo), 'nome': disc.nome, 'classe': turma.grau_ano,
                           'ano': turma.ano_letivo, 'nota': media, 'tipo': 'FREQUENCIA',
                           'situacao': 'APROVADO' if media >= limite_positiva() else 'REPROVADO'}
    for e in NotaExame.objects.filter(aluno=aluno, escola=escola).select_related('disciplina', 'turma'):
        nota = e.nota_final if e.nota_final is not None else e.nota_frequencia
        if nota is None or not e.disciplina or not e.turma:
            continue
        nota = int(round(nota))
        registos[(e.turma_id, e.disciplina_id)] = {
            'materia': _materia(e.disciplina.nome, e.disciplina.codigo), 'nome': e.disciplina.nome,
            'classe': e.turma.grau_ano, 'ano': e.ano_letivo or e.turma.ano_letivo, 'nota': nota,
            'tipo': 'RECURSO' if e.exame_2epoca is not None else ('EXAME' if e.exame_1epoca is not None else 'FREQUENCIA'),
            'situacao': 'APROVADO' if nota >= limite_positiva() else 'REPROVADO'}
    lista = list(registos.values())
    for r in ResultadoDisciplina.objects.filter(aluno=aluno, escola=escola, anulado=False):
        lista.append({'materia': _materia(r.disciplina_nome), 'nome': r.disciplina_nome, 'classe': r.classe,
                      'ano': r.ano_lectivo, 'nota': r.nota, 'tipo': r.tipo_avaliacao, 'situacao': r.situacao})
    return sorted(lista, key=lambda x: (str(x['ano']), config.ordem_classe(x['classe'])))


def _plano_da_classe(aluno, escola, classe, atual):
    from apps.documentos import views as documentos
    alvo = aluno if atual else SimpleNamespace(classe=classe, area=aluno.area, turma=None, escola=escola)
    return documentos.obter_disciplinas_plano_curricular(alvo, escola)


def classe_do_aluno(aluno):
    return (aluno.turma.grau_ano if aluno.turma else aluno.classe) or ''


def avaliar(aluno, escola, classe=None):
    """Estado do certificado do ciclo que termina em `classe` (por omissão a classe actual do aluno)."""
    from apps.documentos.services.pdf_service import match_disciplina

    classe = classe or classe_do_aluno(aluno)
    regras = config.regras_certificado(escola)
    classes = config.classes_do_ciclo(escola, classe) if classe else []
    registos = historico_de_registos(aluno, escola)

    exigidas = []   # (matéria, nome, código, classe)
    for c in classes:
        atual = mesma_classe(c, classe_do_aluno(aluno))
        for item in _plano_da_classe(aluno, escola, c, atual):
            m = _materia(item['nome'], item.get('codigo', ''))
            exigidas.append((m, item['nome'], item.get('codigo', ''), c))
    if regras['exigir'] == 'CLASSE_TERMINAL':
        terminal = {}
        for e in exigidas:
            terminal[e[0]] = e      # as classes vêm por ordem: fica a última
        exigidas = list(terminal.values())

    def serve(r, materia, nome, c):
        mesma = _mesma_materia(r['materia'], materia) or match_disciplina(nome, r['nome'])
        if not mesma:
            return False
        if regras['exigir'] == 'CLASSE_TERMINAL':
            return mesma_classe(r['classe'], c)
        return chave_classe(r['classe']) == chave_classe(c)

    linhas, em_falta, anos = [], [], []
    for materia, nome, codigo, c in exigidas:
        meus = [r for r in registos if serve(r, materia, nome, c)]
        aprovacoes = [r for r in meus
                      if (r['situacao'] == 'APROVADO' and (regras['conta_recurso'] or r['tipo'] != 'RECURSO')
                          and (regras['conta_dispensa'] or r['tipo'] != 'EQUIVALENCIA'))
                      or (r['situacao'] == 'DISPENSADO' and regras['conta_dispensa'])]
        linha = {'nome': nome, 'disciplina': nome, 'codigo': codigo, 'classe': c,
                 't1': '-', 't2': '-', 't3': '-'}
        if not aprovacoes:
            reprovou = any(r['situacao'] == 'REPROVADO' for r in meus)
            em_falta.append({'disciplina': nome, 'classe': c, 'reprovada': reprovou,
                             'ultima_nota': next((r['nota'] for r in reversed(meus) if r['nota'] is not None), None)})
            linha.update(media_anual='-', mediaFinal='-', notaFinal='-', situacao='Reprovado' if reprovou else 'Pendente',
                         ano='')
        else:
            anos += [str(r['ano']) for r in aprovacoes]
            if regras['criterio'] == 'NOTA_MAIS_ALTA':
                melhor = max(aprovacoes, key=lambda r: (r['nota'] or 0, str(r['ano'])))
            else:
                melhor = aprovacoes[-1]
            nota = melhor['nota'] if melhor['nota'] is not None else '-'
            linha.update(media_anual=nota, mediaFinal=nota, notaFinal=nota, ano=melhor['ano'],
                         situacao='Dispensado' if melhor['situacao'] == 'DISPENSADO' else 'Aprovado')
        linhas.append(linha)

    disponivel = bool(exigidas) and not em_falta
    motivo = None
    if not disponivel:
        nomes = ', '.join(f"{f['disciplina']} ({f['classe']})" for f in em_falta) or 'sem plano curricular'
        if any(f['reprovada'] for f in em_falta):
            motivo = f'o aluno foi reprovado e não concluiu; disciplinas sem aprovação: {nomes}'
        else:
            motivo = f'ainda não há aprovação (avaliações pendentes) em: {nomes}'
    return {
        'estado': 'DISPONIVEL' if disponivel else 'BLOQUEADO',
        'classe': classe,
        'ciclo': config.rotulo_ciclo(escola, classe),
        'classes_do_ciclo': classes,
        'disciplinas': linhas,
        'em_falta': em_falta,
        'ano_conclusao': max(anos) if disponivel and anos else '',
        'motivo': motivo,
    }
