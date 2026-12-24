"""2.º Ciclo (10.ª a 12.ª classe): Secção -> Área -> Categoria -> disciplinas (tronco comum + categoria).

Cada categoria é gravada no Plano Curricular como uma Área/Secção chamada «<Área> - <Categoria>»,
por isso turmas, matrículas e pautas continuam a usar o mesmo campo «área». As disciplinas que valem
são sempre as que a escola gravou; a estrutura abaixo só sugere o que vem marcado.
"""
import unicodedata

from django.db import transaction

from . import plano

TRONCO_COMUM = ['Língua Portuguesa', 'Língua Inglesa', 'Matemática', 'Introdução à Filosofia',
                'Tecnologias de Informação e Comunicação', 'Educação Física']
TRONCO_OPCIONAIS = ['Noções de Empreendedorismo', 'Agropecuária']

_DGD = 'Desenho e Geometria Descritiva'

SECCOES = [
    {'seccao': 'A', 'area': 'Área de Comunicação e Ciências Sociais', 'categorias': [
        {'codigo': 'A1', 'titulo': 'Letras Simples', 'disciplinas': ['História', 'Geografia', 'Língua Francesa'],
         'alternativas': ['Línguas Moçambicanas']},
        {'codigo': 'A2', 'titulo': 'Letras com Biologia', 'disciplinas': ['História', 'Geografia', 'Biologia']},
    ]},
    {'seccao': 'B', 'area': 'Área de Matemática e Ciências Naturais', 'categorias': [
        {'codigo': 'B1', 'titulo': 'Ciências com Biologia / Biofísica', 'disciplinas': ['Biologia', 'Física', 'Química']},
        {'codigo': 'B2', 'titulo': 'Ciências com Geografia / Geofísica', 'disciplinas': ['Geografia', 'Física', 'Química']},
        {'codigo': 'B3', 'titulo': 'Ciências com Biologia e Geografia / Biogeografia', 'disciplinas': ['Biologia', 'Geografia', 'Química']},
        {'codigo': 'B4', 'titulo': 'Ciências com Desenho', 'disciplinas': [_DGD, 'Física', 'Química']},
    ]},
    {'seccao': 'C', 'area': 'Área de Artes Visuais e Cénicas', 'categorias': [
        {'codigo': 'C1', 'titulo': 'Vertente Técnica e Arquitectónica', 'disciplinas': [_DGD, 'Educação Visual', 'Física']},
        {'codigo': 'C2', 'titulo': 'Vertente Artística e Histórica', 'disciplinas': ['História', 'Educação Visual', 'Artes Cénicas']},
    ]},
]

_CODIGOS = {
    'Língua Portuguesa': 'LP', 'Língua Inglesa': 'ING', 'Matemática': 'MAT', 'Introdução à Filosofia': 'FILO',
    'Tecnologias de Informação e Comunicação': 'TIC', 'Educação Física': 'EF', 'Noções de Empreendedorismo': 'EMP',
    'Agropecuária': 'AGRO', 'História': 'HIS', 'Geografia': 'GEO', 'Língua Francesa': 'FRAN',
    'Línguas Moçambicanas': 'LMOC', 'Biologia': 'BIO', 'Física': 'FIS', 'Química': 'QUI', _DGD: 'DGD',
    'Educação Visual': 'EV', 'Artes Cénicas': 'ARTC',
}


def _normal(texto):
    s = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode('ascii')
    return ' '.join(s.lower().split())


def e_2ciclo(classe):
    tipo, numero = plano.chave_classe(classe)
    return tipo == 'C' and numero in ('10', '11', '12')


def nome_area(seccao, categoria):
    return f"{seccao['area']} - {categoria['codigo']}"


_POR_NOME = {_normal(nome_area(s, c)): (s, c) for s in SECCOES for c in s['categorias']}


def categoria_de(area):
    """(secção, categoria) quando o nome é o de uma categoria do 2.º Ciclo; senão None."""
    return _POR_NOME.get(_normal(area))


def categoria_por_codigo(codigo):
    codigo = str(codigo or '').strip().upper()
    return next(((s, c) for s in SECCOES for c in s['categorias'] if c['codigo'] == codigo), None)


def chave(nome, codigo=''):
    """Reconhece a mesma matéria com nomes diferentes («Inglês», «TIC», «DGD»)."""
    from apps.alunos.inscricao import chave_materia
    n = _normal(nome)
    if n.startswith('tecnologias de informacao'):
        return 'TIC'
    if n.startswith('desenho geometrico'):
        return 'DGD'
    return chave_materia(nome, codigo)


_CHAVES_TRONCO = None


def e_tronco_comum(disciplina):
    global _CHAVES_TRONCO
    if _CHAVES_TRONCO is None:
        _CHAVES_TRONCO = {chave(n) for n in TRONCO_COMUM + TRONCO_OPCIONAIS}
    return chave(disciplina.nome, disciplina.codigo) in _CHAVES_TRONCO


def ordem_area(area):
    """Ordem das turmas do 2.º Ciclo: categorias A1, A2, B1... primeiro; depois outras áreas por nome; sem área no fim."""
    par = categoria_de(area)
    if par:
        return (0, par[1]['codigo'])
    nome = _normal(area)
    return (2, '') if nome in plano.SEM_AREA else (1, nome)


def sem_area_para_turma(escola, classe, area):
    """Aluno do 2.º Ciclo sem Secção / Área numa classe que a exige: não se enturma enquanto não a tiver."""
    from apps.alunos.area import especifica, exige_area
    return e_2ciclo(classe) and not especifica(area) and exige_area(escola, classe)


def disciplinas_da_area(escola, classe, area):
    """Disciplinas gravadas na categoria; None quando não é uma categoria do 2.º Ciclo ou ainda está vazia."""
    if not escola or not e_2ciclo(classe) or not categoria_de(area):
        return None
    alvo = _normal(area)
    encontradas = [v.disciplina
                   for a in plano.areas_da_classe(escola, classe) if _normal(a.nome) == alvo
                   for v in a.vinculos.select_related('disciplina')]
    return encontradas or None


def situacao(escola, classe):
    """Estrutura do 2.º Ciclo com o que a escola já gravou nesta classe."""
    areas = {_normal(a.nome): a for a in plano.areas_da_classe(escola, classe)}
    discs = plano.disciplinas_da_classe(escola, classe)
    por_chave = {}
    for d in discs:
        por_chave.setdefault(chave(d.nome, d.codigo), d)
    nomes = TRONCO_COMUM + TRONCO_OPCIONAIS + [n for s in SECCOES for c in s['categorias']
                                               for n in c['disciplinas'] + c.get('alternativas', [])]
    seccoes = []
    for s in SECCOES:
        categorias = []
        for c in s['categorias']:
            area = areas.get(_normal(nome_area(s, c)))
            gravadas, extras = [], []
            if area:
                nomes_cat = TRONCO_COMUM + TRONCO_OPCIONAIS + c['disciplinas'] + c.get('alternativas', [])
                mapa = {chave(n): n for n in nomes_cat}
                for v in area.vinculos.select_related('disciplina'):
                    d = v.disciplina
                    nome = mapa.get(chave(d.nome, d.codigo))
                    if nome:
                        gravadas.append(nome)
                    else:
                        extras.append({'id': str(d.id), 'nome': d.nome, 'carga': d.carga_horaria})
            categorias.append({
                'codigo': c['codigo'], 'titulo': c['titulo'], 'nome_area': nome_area(s, c),
                'disciplinas': c['disciplinas'], 'alternativas': c.get('alternativas', []),
                'area_id': str(area.id) if area else None, 'gravadas': gravadas, 'extras': extras,
            })
        seccoes.append({'seccao': s['seccao'], 'area': s['area'], 'categorias': categorias})
    return {
        'tronco_comum': TRONCO_COMUM, 'tronco_opcionais': TRONCO_OPCIONAIS, 'seccoes': seccoes,
        'na_classe': sorted({n for n in nomes if chave(n) in por_chave}),
        # A carga é da disciplina na classe: vale para todas as categorias que a leccionam
        'cargas': {n: por_chave[chave(n)].carga_horaria for n in nomes if chave(n) in por_chave},
    }


class Invalido(ValueError):
    pass


def _codigo_livre(escola, base, ano):
    from .models import Disciplina
    codigo, k = base, 2
    while Disciplina.objects.filter(escola=escola, codigo=codigo, ano_letivo=ano).exists():
        codigo, k = f'{base}-{k}', k + 1
    return codigo


def _carga(valor, nome):
    """Carga semanal indicada para uma disciplina: None se vazia; inteiro de 1 a 99."""
    if valor is None or str(valor).strip() == '':
        return None
    try:
        horas = int(str(valor).strip())
    except ValueError:
        horas = 0
    if not 1 <= horas <= 99:
        raise Invalido(f'A carga horária semanal de «{nome}» tem de ser um número inteiro de 1 a 99.')
    return horas


def guardar(escola, classe, codigo_categoria, nomes, extras=(), carga_horaria=None, cargas=None):
    """Cria/actualiza a Área/Secção da categoria com as disciplinas escolhidas (cria as que faltam na classe)."""
    from .models import AreaSeccao, AreaSeccaoDisciplina, Disciplina, DisciplinaCatalogo

    par = categoria_por_codigo(codigo_categoria)
    if not par:
        raise Invalido('Categoria desconhecida.')
    seccao, categoria = par
    permitidas = TRONCO_COMUM + TRONCO_OPCIONAIS + categoria['disciplinas'] + categoria.get('alternativas', [])
    if any(n not in permitidas for n in nomes):
        raise Invalido(f"Há disciplinas que não pertencem à categoria {categoria['codigo']}.")
    nomes = list(dict.fromkeys(nomes))

    da_classe = plano.disciplinas_da_classe(escola, classe)
    por_chave = {}
    for d in da_classe:
        por_chave.setdefault(chave(d.nome, d.codigo), d)
    por_id = {str(d.id): d for d in da_classe}
    if any(str(i) not in por_id for i in extras):
        raise Invalido('Só podem ser escolhidas disciplinas cadastradas nesta Classe.')
    if not nomes and not extras:
        raise Invalido('Seleccione as disciplinas.')

    cargas = cargas or {}
    horas = {n: _carga(cargas.get(n), n) for n in nomes}
    horas_extras = {str(i): _carga(cargas.get(f'id:{i}'), por_id[str(i)].nome) for i in extras}
    novas = [n for n in nomes if chave(n) not in por_chave]
    for n in novas:
        horas[n] = horas[n] or _carga(carga_horaria, n)  # valor único, se não vier o da disciplina
        if not horas[n]:
            raise Invalido(f'Indique a carga horária semanal de «{n}».')

    nome = nome_area(seccao, categoria)
    ano = str(getattr(escola, 'ano_letivo_ativo', '') or '2026')
    numero = plano.chave_classe(classe)[1]
    with transaction.atomic():
        catalogo = {}
        for c in DisciplinaCatalogo.objects.filter(escola=escola):
            catalogo.setdefault(chave(c.nome), c)
        escolhidas = []
        for n in nomes:
            d = por_chave.get(chave(n))
            if d is None:
                item = catalogo.get(chave(n))
                if item is None:
                    item = catalogo[chave(n)] = DisciplinaCatalogo.objects.create(escola=escola, nome=n)
                d = Disciplina.objects.create(
                    escola=escola, catalogo=item, nome=item.nome, classe=classe, ano_letivo=ano,
                    codigo=_codigo_livre(escola, f'{_CODIGOS[n]}{numero}', ano), carga_horaria=horas[n])
                por_chave[chave(n)] = d
            elif horas[n] and d.carga_horaria != horas[n]:
                d.carga_horaria = horas[n]
                d.save()
            escolhidas.append(d)
        for i, valor in horas_extras.items():
            d = por_id[i]
            if valor and d.carga_horaria != valor:
                d.carga_horaria = valor
                d.save()
            escolhidas.append(d)
        finais = {d.id: d for d in escolhidas}

        area = next((a for a in plano.areas_da_classe(escola, classe) if _normal(a.nome) == _normal(nome)), None)
        if area is None:
            ordem = [c['codigo'] for s in SECCOES for c in s['categorias']].index(categoria['codigo'])
            area = AreaSeccao.objects.create(escola=escola, classe=classe, nome=nome, ordem=ordem)
        antigas = {v.disciplina_id: v for v in area.vinculos.select_related('disciplina')}
        for did, v in antigas.items():
            if did not in finais:
                v.delete()
        for did, d in finais.items():
            if did not in antigas:
                AreaSeccaoDisciplina.objects.create(escola=escola, area=area, disciplina=d)
        for did in set(antigas) | set(finais):
            plano.sincronizar_disciplina(finais.get(did) or antigas[did].disciplina)
    return area, len(novas)
