"""Categorias de escola, classes autorizadas e Directores Pedagógicos por ciclo (só o Super Admin define).

Quatro categorias oficiais:
  PRIMARIO        Ensino Primário                                1.ª–6.ª classe   (letra P)
  BASICO_1CICLO   Ensino Básico / 1.º Ciclo do Ens. Secundário   1.ª–9.ª classe   (letra B)
                  (há escolas básicas que começam na 1.ª classe; o Super Admin autoriza as que a escola tem)
  SEC_2CICLO      2.º Ciclo do Ensino Secundário                 10.ª–12.ª classe  (letra S)
  SEC_1E2CICLO    1.º e 2.º Ciclos do Ensino Secundário          7.ª–12.ª classe   (letra S)

Só a categoria SEC_1E2CICLO admite dois Directores Pedagógicos (um por ciclo); as restantes têm um só.
"""
import re

CATEGORIAS = {
    'PRIMARIO': {'rotulo': 'Ensino Primário', 'tipo': 'P', 'classes': list(range(1, 7))},
    'BASICO_1CICLO': {'rotulo': 'Ensino Básico / 1.º Ciclo do Ensino Secundário', 'tipo': 'B', 'classes': list(range(1, 10))},
    'SEC_2CICLO': {'rotulo': '2.º Ciclo do Ensino Secundário', 'tipo': 'S', 'classes': list(range(10, 13))},
    'SEC_1E2CICLO': {'rotulo': '1.º e 2.º Ciclos do Ensino Secundário', 'tipo': 'S', 'classes': list(range(7, 13))},
}
CICLOS = {1: list(range(7, 10)), 2: list(range(10, 13))}
TIPO_PARA_CATEGORIA = {'P': 'PRIMARIO', 'B': 'BASICO_1CICLO', 'S': 'SEC_1E2CICLO'}
REGIMES = ('CLASSES', 'NIVEIS')


def nome_classe(n):
    return f'{int(n)}ª Classe'


def numero_classe(nome):
    m = re.search(r'\d+', str(nome or ''))
    return int(m.group(0)) if m else None


def categoria_de_tipo(tipo):
    return TIPO_PARA_CATEGORIA.get((tipo or '').strip().upper(), 'SEC_1E2CICLO')


def catalogo():
    """Catálogo para o painel do Super Admin (categorias, classes permitidas e ciclos)."""
    return [{
        'codigo': cod,
        'rotulo': c['rotulo'],
        'tipo': c['tipo'],
        'classes': [nome_classe(n) for n in c['classes']],
        'permite_dois_directores': cod == 'SEC_1E2CICLO',
        'ciclos': ({'1': [nome_classe(n) for n in CICLOS[1]], '2': [nome_classe(n) for n in CICLOS[2]]}
                   if cod == 'SEC_1E2CICLO' else {}),
    } for cod, c in CATEGORIAS.items()]


def _lista(valor):
    if isinstance(valor, str):
        valor = [v for v in re.split(r'[;,]', valor) if v.strip()]
    return list(valor) if isinstance(valor, (list, tuple)) else []


def validar_configuracao(categoria, regime, classes, directores):
    """Valida e normaliza a configuração académica. Devolve ``(dados, erro)``."""
    if categoria not in CATEGORIAS:
        return None, 'Indique a categoria da escola (Primário, Básico/1.º Ciclo, 2.º Ciclo ou 1.º e 2.º Ciclos).'
    regime = (regime or 'CLASSES').upper()
    if regime not in REGIMES:
        return None, "O regime curricular deve ser 'CLASSES' ou 'NIVEIS'."
    permitidas = CATEGORIAS[categoria]['classes']

    if regime == 'NIVEIS':
        autorizadas = []
    else:
        nums = sorted({numero_classe(c) for c in _lista(classes)} - {None})
        if not nums:
            return None, 'Autorize pelo menos uma classe para esta escola.'
        fora = [n for n in nums if n not in permitidas]
        if fora:
            return None, ('A categoria «%s» só admite as classes %s.ª a %s.ª; fora do âmbito: %s.'
                          % (CATEGORIAS[categoria]['rotulo'], permitidas[0], permitidas[-1],
                             ', '.join(f'{n}.ª' for n in fora)))
        autorizadas = [nome_classe(n) for n in nums]

    daps = []
    entradas = [d for d in _lista(directores) if isinstance(d, dict)]
    if categoria != 'SEC_1E2CICLO':
        entradas = entradas[:1]
        for d in entradas:
            daps.append({'ciclo': None, 'nome': str(d.get('nome') or '').strip(), 'classes': list(autorizadas)})
    else:
        if len(entradas) > 2:
            return None, 'Uma escola do 1.º e 2.º Ciclos admite no máximo 2 Directores Pedagógicos (um por ciclo).'
        vistos, atribuidas = set(), set()
        for d in entradas:
            try:
                ciclo = int(d.get('ciclo'))
            except (TypeError, ValueError):
                return None, 'Indique o ciclo (1.º ou 2.º) de cada Director Pedagógico.'
            if ciclo not in CICLOS:
                return None, 'O ciclo do Director Pedagógico deve ser 1 ou 2.'
            if ciclo in vistos:
                return None, f'Só pode haver um Director Pedagógico para o {ciclo}.º Ciclo.'
            vistos.add(ciclo)
            nome = str(d.get('nome') or '').strip()
            if regime == 'NIVEIS':
                cls = []
            else:
                nums = sorted({numero_classe(c) for c in _lista(d.get('classes'))} - {None})
                if not nums:  # sem escolha: coordena todas as classes autorizadas do seu ciclo
                    nums = [n for n in CICLOS[ciclo] if nome_classe(n) in autorizadas]
                invalidas = [n for n in nums if n not in CICLOS[ciclo] or nome_classe(n) not in autorizadas]
                if invalidas:
                    return None, ('O Director Pedagógico do %d.º Ciclo só pode coordenar classes autorizadas do seu ciclo '
                                  '(%s.ª a %s.ª).' % (ciclo, CICLOS[ciclo][0], CICLOS[ciclo][-1]))
                repetidas = atribuidas & set(nums)
                if repetidas:
                    return None, 'A mesma classe não pode ter dois Directores Pedagógicos (%s.ª).' % sorted(repetidas)[0]
                atribuidas |= set(nums)
                cls = [nome_classe(n) for n in nums]
            daps.append({'ciclo': ciclo, 'nome': nome, 'classes': cls})
        daps.sort(key=lambda x: x['ciclo'])
    return {
        'categoria_escola': categoria,
        'tipo_escola': CATEGORIAS[categoria]['tipo'],
        'regime_curricular': regime,
        'classes_autorizadas': autorizadas,
        'directores_pedagogicos': daps,
    }, None


def classes_a_retirar(escola, autorizadas):
    """Nomes de classes já configuradas na escola que deixam de estar autorizadas."""
    aut = {numero_classe(a) for a in autorizadas}
    return [k for k in (escola.config_classes_exames or {}) if numero_classe(k) not in aut]


def sincronizar_classes_escola(escola):
    """Faz coincidir a lista de classes da escola com as autorizadas (regime por classes)."""
    from apps.disciplinas import plano as plano_curricular
    cfg = dict(escola.config_classes_exames or {})
    if escola.regime_curricular == 'CLASSES' and escola.classes_autorizadas:
        aut = {numero_classe(a) for a in escola.classes_autorizadas}
        cfg = {k: v for k, v in cfg.items() if numero_classe(k) in aut}
        existentes = {numero_classe(k) for k in cfg}
        for n in sorted(aut - existentes):
            cfg[nome_classe(n)] = n in (10, 12)
    escola.config_classes_exames = cfg
    escola.save(update_fields=['config_classes_exames', 'updated_at'])
    plano_curricular.normalizar_exames(escola)
