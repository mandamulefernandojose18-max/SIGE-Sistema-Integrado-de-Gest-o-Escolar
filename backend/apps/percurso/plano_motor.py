"""Plano de Alunos e Turmas: previsão do ano seguinte por classe, género e Secção / Área.

Fluxo de cada classe d no ano seguinte:
    previstos(d) = transitam da classe anterior + repetem em d + novos ingressos em d
Os pedidos de inscrição online do ano previsto (pendentes ou aprovados) são o mínimo de novos ingressos: não se somam à
estimativa pelo histórico, para ninguém contar duas vezes, e ficam na Secção / Área que o candidato escolheu.
Quem já tem resultado lançado conta pelo resultado; os restantes pela taxa da classe (resultados lançados dos últimos
3 anos -> cadernetas do ano -> média da escola -> 100 %, assinalado «Sem histórico»). Só entram registos reais; as
taxas, os novos ingressos, a repartição por área e a lotação podem ser ajustados pela Direcção.
"""
import math
from collections import defaultdict

from apps.alunos import area as areas_aluno
from apps.alunos.estatistica_inicio_ano import ciclo_da_classe
from apps.alunos.models import Aluno, PedidoInscricao
from apps.disciplinas import plano
from apps.turmas.models import Turma

from . import config
from .models import Matricula, ResultadoClasse

SEXOS = ('M', 'F')
SEM_AREA = 'Ensino Geral'
LOTACAO_PADRAO = 50
MINIMO_AMOSTRA = 5            # abaixo disto a taxa não é representativa
FONTES = {
    'RESULTADOS': 'Resultados lançados', 'CADERNETAS': 'Cadernetas', 'ESCOLA': 'Média da escola',
    'SEM_HISTORICO': 'Sem histórico', 'DIRECCAO': 'Definida pela Direcção',
}
# (variação dos novos ingressos, variação da taxa de aprovação em pontos percentuais)
CENARIOS = {'PRUDENTE': ('Prudente', 0.90, -5), 'ESPERADO': ('Esperado', 1.0, 0), 'ELEVADO': ('Elevado', 1.10, 5)}


def _sexo(genero):
    return 'F' if str(genero or '').strip().upper().startswith('F') else 'M'


def _inteiro(x):
    return int(math.floor(x + 0.5))


def _numero(valor, minimo, maximo):
    """Número dentro do intervalo, ou None quando o campo vem vazio ou inválido."""
    if valor is None or valor == '':
        return None
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(n):
        return None
    return min(max(n, minimo), maximo)


def limpar_parametros(bruto):
    """Só as chaves conhecidas, dentro dos limites (é o que se grava)."""
    bruto = bruto if isinstance(bruto, dict) else {}
    saida = {'classes': {}}
    lotacao = _numero(bruto.get('lotacao'), 10, 200)
    turnos = _numero(bruto.get('turnos'), 1, 3)
    if lotacao is not None:
        saida['lotacao'] = int(lotacao)
    if turnos is not None:
        saida['turnos'] = int(turnos)
    classes = bruto.get('classes') if isinstance(bruto.get('classes'), dict) else {}
    for nome, valores in list(classes.items())[:60]:
        if not isinstance(valores, dict):
            continue
        item = {}
        for chave, minimo, maximo in (('lotacao', 10, 200), ('aprovacao', 0, 100), ('abandono', 0, 100),
                                      ('novos_m', 0, 20000), ('novos_f', 0, 20000)):
            n = _numero(valores.get(chave), minimo, maximo)
            if n is not None:
                item[chave] = int(n) if chave in ('lotacao', 'novos_m', 'novos_f') else round(n, 1)
        quotas = valores.get('areas') if isinstance(valores.get('areas'), dict) else {}
        quotas = {str(a)[:50]: _numero(q, 0, 100) for a, q in list(quotas.items())[:20]}
        quotas = {a: round(q, 1) for a, q in quotas.items() if q is not None}
        if sum(quotas.values()) > 0:
            item['areas'] = quotas
        if item:
            saida['classes'][str(nome)[:50]] = item
    return saida


def anos_disponiveis(escola):
    anos = set(Turma.objects.filter(escola=escola).values_list('ano_letivo', flat=True))
    anos |= set(Matricula.objects.filter(escola=escola).values_list('ano_lectivo', flat=True))
    anos.add(str(escola.ano_letivo_ativo or ''))
    return sorted((str(a) for a in anos if str(a).isdigit() and len(str(a)) == 4), reverse=True)


# --------------------------------------------------------------------------- recolha
class Base:
    """Fotografia do ano base: lida uma vez e reutilizada pelos três cenários."""

    def __init__(self, escola, ano):
        self.escola, self.ano = escola, str(ano)
        self.classes = config.nomes_de_classes(escola)
        self._por_chave = {plano.chave_classe(c): c for c in self.classes}
        self.proxima = {c: self.oficial(config.config_classe(escola, c)['proxima_classe']) or '' for c in self.classes}
        self.turmas = list(Turma.objects.filter(escola=escola, ano_letivo=self.ano))
        self.areas_plano = {c: [a.nome for a in sorted(plano.areas_da_classe(escola, c), key=lambda a: (a.ordem, a.nome))]
                            for c in self.classes}
        self.alunos, self.saidas, self.sem_classe = [], defaultdict(int), 0
        self._ler_alunos()
        self.inscritos = defaultdict(lambda: defaultdict(int))     # (classe, sexo) -> {área: pedidos}
        self.por_decidir = 0
        self._ler_inscricoes()
        self.tem_historico = (Matricula.objects.filter(escola=escola, ano_lectivo__lt=self.ano).exists()
                              or Aluno.objects.filter(escola=escola, ano_ingresso__lt=self.ano).exists())
        self._ler_taxas()

    def oficial(self, nome):
        return self._por_chave.get(plano.chave_classe(nome))

    def _ler_alunos(self):
        escola, ano = self.escola, self.ano
        resultados = dict(ResultadoClasse.objects.filter(
            escola=escola, substituido=False, matricula__estado='ACTIVA', matricula__ano_lectivo=ano,
        ).values_list('matricula__aluno_id', 'resultado'))
        campos = ('id', 'genero', 'status', 'repetente', 'classe', 'area', 'ano_ingresso',
                  'turma__grau_ano', 'turma__area', 'turma__ano_letivo')
        matriculas = {m['aluno_id']: m for m in Matricula.objects.filter(
            escola=escola, ano_lectivo=ano, estado='ACTIVA', tipo='DEFINITIVA').values('aluno_id', 'classe', 'area')}
        linhas = {a['id']: a for a in Aluno.objects.filter(escola=escola, turma__ano_letivo=ano).values(*campos)}
        for a in Aluno.objects.filter(escola=escola, turma__isnull=True, ano_ingresso=ano).values(*campos):
            linhas.setdefault(a['id'], a)
        for a in Aluno.objects.filter(escola=escola, id__in=[i for i in matriculas if i not in linhas]).values(*campos):
            linhas[a['id']] = a

        for ident, a in linhas.items():
            m = matriculas.get(ident) or {}
            na_turma = str(a['turma__ano_letivo'] or '') == ano
            classe = self.oficial(m.get('classe') or (a['turma__grau_ano'] if na_turma else a['classe']))
            if not classe:
                self.sem_classe += 1
                continue
            if str(a['status'] or '').upper() != 'ATIVO':
                self.saidas[classe] += 1
                continue
            area = next((x for x in (m.get('area'), a['area'], a['turma__area'] if na_turma else '')
                         if x and areas_aluno.especifica(x)), '')
            res = resultados.get(ident)
            self.alunos.append({
                'id': ident, 'classe': classe, 'area': str(area).strip(), 'sexo': _sexo(a['genero']),
                'resultado': None if not res else res in ResultadoClasse.POSITIVOS,
                'novo': str(a['ano_ingresso'] or '') == ano and not a['repetente'],
            })

    def _ler_inscricoes(self):
        """Pedidos do portal público para o ano previsto (o ano seguinte ao de partida)."""
        pedidos = PedidoInscricao.objects.filter(
            escola=self.escola, ano_letivo=str(int(self.ano) + 1), estado__in=('PENDENTE', 'APROVADO'),
        ).values_list('estado', 'classe', 'area', 'genero', 'numero_documento', 'aluno__status')
        matriculados = {str(d).strip().upper() for d in Aluno.objects.filter(
            escola=self.escola, id__in=[a['id'] for a in self.alunos]).values_list('numero_documento', flat=True) if d}
        for estado, classe, area, genero, documento, status in pedidos:
            nome = self.oficial(classe)
            if not nome:
                continue
            if estado == 'APROVADO' and str(status or '').upper() != 'ATIVO':
                continue                    # o aluno criado pelo pedido saiu ou foi apagado
            if estado == 'PENDENTE':
                if str(documento or '').strip().upper() in matriculados:
                    continue                # já está contado como aluno do ano de partida
                self.por_decidir += 1
            self.inscritos[(nome, _sexo(genero))][str(area or '').strip()] += 1

    def _ler_taxas(self):
        """self.taxas[(classe, sexo)] = (taxa de aprovação 0..1, fonte)."""
        from apps.documentos.services.regras_medias import limite_positiva
        from apps.notas.models import Nota

        desde = str(int(self.ano) - 2)
        lancados = defaultdict(lambda: [0, 0])              # (classe, sexo|'') -> [positivos, total]
        for classe, genero, res in ResultadoClasse.objects.filter(
                escola=self.escola, substituido=False, matricula__estado='ACTIVA',
                matricula__ano_lectivo__gte=desde, matricula__ano_lectivo__lte=self.ano,
        ).values_list('matricula__classe', 'matricula__aluno__genero', 'resultado'):
            nome = self.oficial(classe)
            for chave in ((nome, _sexo(genero)), (nome, ''), ('', '')):
                lancados[chave][0] += res in ResultadoClasse.POSITIVOS
                lancados[chave][1] += 1

        medias = defaultdict(list)
        for aluno_id, nota in Nota.objects.filter(
                escola=self.escola, turma__ano_letivo=self.ano, media_final__gt=0).values_list('aluno_id', 'media_final'):
            medias[aluno_id].append(float(nota))
        cadernetas = defaultdict(lambda: [0, 0])
        limite = limite_positiva()
        for a in self.alunos:
            notas = medias.get(a['id'])
            if not notas:
                continue
            positivo = sum(notas) / len(notas) >= limite
            for chave in ((a['classe'], a['sexo']), (a['classe'], '')):
                cadernetas[chave][0] += positivo
                cadernetas[chave][1] += 1

        self.taxas = {}
        for classe in self.classes:
            for sexo in SEXOS:
                for origem, chaves, fonte in (
                        (lancados, ((classe, sexo), (classe, '')), 'RESULTADOS'),
                        (cadernetas, ((classe, sexo), (classe, '')), 'CADERNETAS'),
                        (lancados, (('', ''),), 'ESCOLA')):
                    achada = next((origem[k] for k in chaves if k in origem and origem[k][1] >= MINIMO_AMOSTRA), None)
                    if achada:
                        self.taxas[(classe, sexo)] = (achada[0] / achada[1], fonte)
                        break
                else:
                    self.taxas[(classe, sexo)] = (1.0, 'SEM_HISTORICO')

    def e_entrada(self, classe):
        """Nenhuma classe da escola transita para esta."""
        return classe not in self.proxima.values()


# --------------------------------------------------------------------------- previsão
def _areas_do_destino(base, classe):
    if ciclo_da_classe(classe) != 2:
        return []
    nomes = base.areas_plano.get(classe) or []
    if nomes:
        return nomes
    return sorted({a['area'] for a in base.alunos if a['classe'] == classe and a['area']})


def _quotas(base, classe, areas, sexo, definidas):
    """Repartição por área de quem chega sem área (da 9ª para a 10ª e novos ingressos). Soma 1."""
    normal = {a.strip().lower(): a for a in areas}
    pesos = defaultdict(float)
    for nome, q in (definidas or {}).items():
        area = normal.get(str(nome).strip().lower())
        if area:
            pesos[area] += q
    if not sum(pesos.values()):
        for filtro in (sexo, None):          # a distribuição real actual, do mesmo género se houver
            for a in base.alunos:
                area = normal.get(a['area'].lower())
                if a['classe'] == classe and area and (filtro is None or a['sexo'] == filtro):
                    pesos[area] += 1
            if pesos:
                break
    total = sum(pesos.values())
    if not total:
        return {a: 1 / len(areas) for a in areas}
    return {a: pesos.get(a, 0) / total for a in areas}


def _projectar(base, parametros, factor_novos=1.0, delta_aprovacao=0):
    ajustes = parametros.get('classes') or {}
    lotacao_geral = parametros.get('lotacao') or LOTACAO_PADRAO
    por_classe = defaultdict(list)
    for a in base.alunos:
        por_classe[a['classe']].append(a)

    def taxa(classe, sexo):
        definida = (ajustes.get(classe) or {}).get('aprovacao')
        valor, fonte = base.taxas[(classe, sexo)]
        if definida is not None:
            valor, fonte = definida / 100, 'DIRECCAO'
        return min(max(valor + delta_aprovacao / 100, 0.0), 1.0), fonte

    def abandono(classe):
        definido = (ajustes.get(classe) or {}).get('abandono')
        if definido is not None:
            return definido / 100
        total = len(por_classe[classe]) + base.saidas.get(classe, 0)
        return base.saidas.get(classe, 0) / total if total else 0.0

    areas = {c: _areas_do_destino(base, c) for c in base.classes}
    cel = defaultdict(float)                  # (classe, área, sexo, origem) -> alunos
    concluintes = {'M': 0.0, 'F': 0.0}

    def juntar(destino, area, sexo, origem, n):
        if not n:
            return
        if not areas[destino]:
            cel[(destino, '', sexo, origem)] += n
            return
        igual = next((x for x in areas[destino] if x.lower() == area.lower()), None)
        if igual:
            cel[(destino, igual, sexo, origem)] += n
            return
        definidas = (ajustes.get(destino) or {}).get('areas')
        for x, q in _quotas(base, destino, areas[destino], sexo, definidas).items():
            cel[(destino, x, sexo, origem)] += n * q

    for a in base.alunos:
        classe, sexo = a['classe'], a['sexo']
        passa = taxa(classe, sexo)[0] if a['resultado'] is None else float(a['resultado'])
        fica = 1 - abandono(classe)
        seguinte = base.proxima.get(classe)
        if seguinte:
            juntar(seguinte, a['area'], sexo, 'transitam', passa * fica)
        else:
            concluintes[sexo] += passa
        juntar(classe, a['area'], sexo, 'repetem', (1 - passa) * fica)

    novos_usados, online = {}, {}
    for classe in base.classes:
        for sexo in SEXOS:
            definido = (ajustes.get(classe) or {}).get(f'novos_{sexo.lower()}')
            if definido is None:
                # Sem anos anteriores no sistema todos parecem «novos»: só a classe de entrada tem ingresso.
                conta = base.tem_historico or base.e_entrada(classe)
                definido = sum(1 for a in por_classe[classe] if a['novo'] and a['sexo'] == sexo) if conta else 0
            pedidos = base.inscritos.get((classe, sexo)) or {}
            inscritos = sum(pedidos.values())
            n = _inteiro(definido * factor_novos)
            if (ajustes.get(classe) or {}).get(f'novos_{sexo.lower()}') is None:
                n = max(n, inscritos)           # sem valor da Direcção, os pedidos são o mínimo
            novos_usados[(classe, sexo)], online[(classe, sexo)] = n, inscritos
            # primeiro os candidatos, na área que pediram; o resto reparte-se pelas percentagens
            parte = min(1.0, n / inscritos) if inscritos else 0
            for area, quantos in pedidos.items():
                juntar(classe, area, sexo, 'novos', quantos * parte)
            juntar(classe, '', sexo, 'novos', n - min(n, inscritos))

    linhas = []
    for classe in base.classes:
        ajuste = ajustes.get(classe) or {}
        lotacao = ajuste.get('lotacao') or lotacao_geral
        turmas_classe = [t for t in base.turmas if base.oficial(t.grau_ano) == classe]
        grupos = []
        for area in (areas[classe] or ['']):
            n = {s: _inteiro(sum(cel.get((classe, area, s, o), 0) for o in ('transitam', 'repetem', 'novos'))) for s in SEXOS}
            total = n['M'] + n['F']
            existentes = [t for t in turmas_classe
                          if not area or str(t.area or '').strip().lower() == area.strip().lower()]
            turmas = math.ceil(total / lotacao) if total else 0
            grupos.append({
                'area': area or SEM_AREA, 'm': n['M'], 'f': n['F'], 'total': total, 'turmas': turmas,
                'por_turma': math.ceil(total / turmas) if turmas else 0,
                'turmas_actuais': len(existentes), 'diferenca_turmas': turmas - len(existentes),
            })
        actuais = por_classe[classe]
        fontes = {taxa(classe, s)[1] for s in SEXOS}
        fonte = next((f for f in ('SEM_HISTORICO', 'ESCOLA', 'CADERNETAS', 'RESULTADOS', 'DIRECCAO') if f in fontes))
        total_actual = len(actuais)
        aprovacao = (sum(taxa(classe, a['sexo'])[0] if a['resultado'] is None else float(a['resultado']) for a in actuais)
                     / total_actual) if total_actual else sum(taxa(classe, s)[0] for s in SEXOS) / 2
        total = sum(g['total'] for g in grupos)
        linhas.append({
            'classe': classe, 'ciclo': ciclo_da_classe(classe), 'com_areas': bool(areas[classe]),
            'actual_m': sum(1 for a in actuais if a['sexo'] == 'M'), 'actual_f': sum(1 for a in actuais if a['sexo'] == 'F'),
            'actual': total_actual,
            'transitam': _inteiro(sum(v for k, v in cel.items() if k[0] == classe and k[3] == 'transitam')),
            'repetem': _inteiro(sum(v for k, v in cel.items() if k[0] == classe and k[3] == 'repetem')),
            'novos_m': novos_usados[(classe, 'M')], 'novos_f': novos_usados[(classe, 'F')],
            'inscritos': online[(classe, 'M')] + online[(classe, 'F')],
            'aprovacao': round(aprovacao * 100, 1), 'abandono': round(abandono(classe) * 100, 1),
            'fonte': fonte, 'fonte_nome': FONTES[fonte], 'lotacao': lotacao,
            'm': sum(g['m'] for g in grupos), 'f': sum(g['f'] for g in grupos), 'total': total,
            'turmas': sum(g['turmas'] for g in grupos), 'turmas_actuais': len(turmas_classe),
            'areas': grupos,
        })
    # classes sem ninguém, hoje ou no ano seguinte, não entram no plano
    linhas = [ln for ln in linhas if ln['actual'] or ln['total'] or ln['turmas_actuais']]
    return linhas, {s: _inteiro(concluintes[s]) for s in SEXOS}


def _somas(linhas):
    return {k: sum(ln[k] for ln in linhas)
            for k in ('actual', 'actual_m', 'actual_f', 'm', 'f', 'total', 'turmas', 'turmas_actuais',
                      'transitam', 'repetem', 'novos_m', 'novos_f', 'inscritos')}


def _recursos(base, totais, turnos):
    """Salas e professores necessários, a partir do que a escola tem registado no ano base."""
    from apps.professores.models import AlocacaoDocente

    salas = {str(t.sala).strip().lower() for t in base.turmas if str(t.sala or '').strip()}
    docentes = AlocacaoDocente.objects.filter(
        escola=base.escola, turma__ano_letivo=base.ano).values('professor_id').distinct().count()
    previstos = math.ceil(docentes * totais['turmas'] / len(base.turmas)) if docentes and base.turmas else 0
    return {
        'turnos': turnos, 'salas_necessarias': math.ceil(totais['turmas'] / turnos), 'salas_registadas': len(salas),
        'docentes_actuais': docentes, 'docentes_previstos': previstos,
    }


def _sugestoes(base, linhas, recursos):
    saida = []
    for ln in linhas:
        for g in ln['areas']:
            alvo = f"{ln['classe']} · {g['area']}" if ln['com_areas'] else ln['classe']
            d = g['diferenca_turmas']
            if d > 0:
                saida.append({'tom': 'warning', 'texto': f'{alvo}: criar {d} turma(s).'})
            elif d < 0:
                saida.append({'tom': 'info', 'texto': f'{alvo}: {-d} turma(s) a mais.'})
    falta = recursos['salas_necessarias'] - recursos['salas_registadas']
    if recursos['salas_registadas'] and falta > 0:
        saida.append({'tom': 'danger', 'texto': f"Faltam {falta} sala(s) para {recursos['turnos']} turno(s)."})
    novos = recursos['docentes_previstos'] - recursos['docentes_actuais']
    if recursos['docentes_actuais'] and novos > 0:
        saida.append({'tom': 'warning', 'texto': f'Prever mais {novos} professor(es).'})
    sem_historico = [ln['classe'] for ln in linhas if ln['fonte'] == 'SEM_HISTORICO' and ln['actual']]
    if sem_historico:
        saida.append({'tom': 'danger', 'texto': f"Sem histórico, ajuste a aprovação: {', '.join(sem_historico)}."})
    ids = {ln['classe'] for ln in linhas if ln['com_areas']}
    sem_area = sum(1 for a in base.alunos if a['classe'] in ids and not a['area'])
    if sem_area:
        saida.append({'tom': 'warning', 'texto': f'{sem_area} aluno(s) sem Secção / Área.'})
    if base.por_decidir:
        saida.append({'tom': 'info', 'texto': f'{base.por_decidir} pedido(s) de inscrição online por decidir.'})
    if base.sem_classe:
        saida.append({'tom': 'warning', 'texto': f'{base.sem_classe} aluno(s) sem classe: fora da previsão.'})
    return saida


def prever(escola, ano, parametros=None):
    parametros = limpar_parametros(parametros)
    base = Base(escola, ano)
    turnos = parametros.get('turnos') or min(max(len({t.turno for t in base.turmas}), 1), 3)
    linhas, concluintes = _projectar(base, parametros)
    totais = _somas(linhas)
    recursos = _recursos(base, totais, turnos)
    cenarios = []
    for chave, (nome, factor, delta) in CENARIOS.items():
        outras = linhas if chave == 'ESPERADO' else _projectar(base, parametros, factor, delta)[0]
        t = _somas(outras)
        cenarios.append({'chave': chave, 'nome': nome, 'm': t['m'], 'f': t['f'], 'total': t['total'], 'turmas': t['turmas'],
                         'salas': math.ceil(t['turmas'] / turnos)})
    return {
        'ano_base': str(ano), 'ano_destino': str(int(ano) + 1), 'lotacao': parametros.get('lotacao') or LOTACAO_PADRAO,
        'classes': linhas, 'totais': totais, 'concluintes': concluintes, 'recursos': recursos,
        'cenarios': cenarios, 'sugestoes': _sugestoes(base, linhas, recursos),
    }
