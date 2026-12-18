"""Termos de Exame: quem tem direito a termo, numeração no Livro de Termos e dados de cada termo.

As notas vêm da mesma consolidação da Pauta de Exames (dados reais); o termo nunca apresenta uma média ou um
resultado enquanto faltar lançar uma nota de exame."""
from django.db import transaction
from django.db.models import Max

from apps.alunos.models import Aluno
from apps.documentos.services.numero_extenso import _inteiro_para_extenso
from apps.pautas.services import consolidar_pauta_exames, turma_tem_exame
from apps.tenants.models import Escola

from .models import TermoExame

PENDENTES = ('Pendente', '2ª época')


class ErroTermo(ValueError):
    pass


def _numero(v):
    if v is None or v == '-':
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def extenso_valores(n):
    return f'{_inteiro_para_extenso(int(n))} valor{"" if int(n) == 1 else "es"}'


def _termo_do_aluno(linha, disciplinas):
    """Linhas de disciplinas e resultado de um candidato; None se não tiver exame a que seja admitido."""
    itens, admitido, pendente = [], False, False
    o = 'a' if str(linha['genero']).startswith('F') else 'o'
    for info in disciplinas:
        d = linha['disciplinas'].get(info['id'])
        if not d or d.get('nao_frequenta'):
            continue
        tem_exame = bool(d['tem_exame'])
        excluido = tem_exame and bool(d['excluido'])          # sem exame não há exclusão: há reprovação
        falta = tem_exame and not excluido and d['situacao_exame'] in PENDENTES
        admitido = admitido or (tem_exame and not excluido)
        pendente = pendente or falta
        if excluido:
            resultado = f'Excluíd{o}'
        elif falta:
            resultado = ''
        elif d['excluido']:
            resultado = f'Reprovad{o}'
        else:
            resultado = d['resultado']
        itens.append({
            'disciplina': d['nome'], 'tem_exame': tem_exame, 'excluido': excluido,
            'frequencia': _numero(d['frequencia']),
            'exame_1': _numero(d['exame_1epoca']) if tem_exame else None,
            'exame_2': _numero(d['exame_2epoca']) if tem_exame else None,
            'media': None if falta else _numero(d['media']),
            'resultado': resultado,
        })
    if not admitido:
        return None
    final = linha['resultado_final']
    return {
        'disciplinas': itens, 'pendente': pendente,
        'media_final': None if pendente else final['mf'],
        'resultado': '' if pendente else final['resultado'],
    }


def candidatos_da_turma(turma, ano):
    """(termos por candidato na ordem da pauta, total de alunos sem direito a termo)."""
    if not turma_tem_exame(turma):
        raise ErroTermo('Esta turma não é de uma classe com exame.')
    dados = consolidar_pauta_exames(turma, ano_letivo=ano)
    alunos = {str(a.id): a for a in Aluno.objects.filter(turma=turma, escola=turma.escola)}
    candidatos, sem_direito = [], 0
    for linha in dados['alunos']:
        termo = _termo_do_aluno(linha, dados['disciplinas'])
        aluno = alunos.get(linha['aluno_id'])
        if termo is None or aluno is None:
            sem_direito += 1
            continue
        candidatos.append({**termo, 'aluno': aluno, 'nome': linha['nome']})
    return candidatos, sem_direito


def numeros_existentes(escola, ano, alunos_ids):
    return {str(t.aluno_id): t.numero for t in
            TermoExame.objects.filter(escola=escola, ano_letivo=ano, aluno_id__in=alunos_ids)}


def referencia_no_livro(escola, aluno, ano, numeros=None):
    """(número do termo já emitido ou None, se a classe do aluno tem exame) para as declarações e certificados.

    O número da folha é o mesmo do termo. Consultar não atribui número: só a emissão do Termo o faz."""
    if numeros is None:
        numeros = numeros_existentes(escola, str(ano), [aluno.id])
    numero = numeros.get(str(aluno.id))
    return numero, numero is not None or turma_tem_exame(aluno.turma, escola)


def atribuir_numeros(escola, turma, ano, candidatos, emitido_por):
    """Dá o número seguinte do Livro de Termos a quem ainda não tem. Devolve (números por aluno, quantos novos)."""
    with transaction.atomic():
        Escola.objects.select_for_update().get(pk=escola.pk)        # duas emissões em simultâneo não repetem números
        numeros = numeros_existentes(escola, ano, [c['aluno'].id for c in candidatos])
        ultimo = TermoExame.objects.filter(escola=escola, ano_letivo=ano).aggregate(m=Max('numero'))['m'] or 0
        novos = 0
        for c in candidatos:
            chave = str(c['aluno'].id)
            if chave in numeros:
                continue
            ultimo += 1
            novos += 1
            TermoExame.objects.create(escola=escola, aluno=c['aluno'], turma=turma, ano_letivo=ano, numero=ultimo,
                                      aluno_nome=c['nome'], emitido_por=(emitido_por or '')[:255])
            numeros[chave] = ultimo
    return numeros, novos
