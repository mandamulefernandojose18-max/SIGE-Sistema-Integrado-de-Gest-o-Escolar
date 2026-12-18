"""Configuração do percurso por classe (ciclo, fecho de ciclo, classe seguinte) e regras do certificado.

`tem_exame` continua a ter uma só fonte: o Plano Curricular (`escola.config_classes_exames`).
Sem configuração: cada classe é o seu próprio ciclo, fecha-o se tiver exame, e a seguinte é a de número imediato.
"""
import re

from apps.disciplinas.plano import chave_classe, classe_tem_exame, classes_configuradas, mesma_classe

REGRAS_PADRAO = {
    'exigir': 'CADA_CLASSE',        # ou CLASSE_TERMINAL: só a última classe do ciclo onde a disciplina se lecciona
    'criterio': 'MAIS_RECENTE',     # ou NOTA_MAIS_ALTA, quando há duas aprovações na mesma disciplina
    'conta_recurso': True,          # aprovação por exame de recurso / época especial
    'conta_dispensa': True,         # disciplinas dispensadas ou com equivalência
}
OPCOES = {'exigir': ('CADA_CLASSE', 'CLASSE_TERMINAL'), 'criterio': ('MAIS_RECENTE', 'NOTA_MAIS_ALTA')}


def _guardado(escola):
    cfg = getattr(escola, 'config_percurso', None)
    return cfg if isinstance(cfg, dict) else {}


def ordem_classe(nome):
    m = re.search(r'\d+', str(nome or ''))
    return int(m.group(0)) if m else 999


def regras_certificado(escola):
    return {**REGRAS_PADRAO, **(_guardado(escola).get('certificado') or {})}


def nomes_de_classes(escola):
    """Classes reais da escola: Plano Curricular + turmas + configuração do percurso, sem repetir grafias."""
    from apps.turmas.models import Turma
    nomes = list(classes_configuradas(escola)) + list(_guardado(escola).get('classes') or {})
    nomes += list(Turma.objects.filter(escola=escola).exclude(grau_ano='').values_list('grau_ano', flat=True).distinct())
    vistos = {}
    for n in nomes:
        vistos.setdefault(chave_classe(n), str(n).strip())
    return sorted(vistos.values(), key=lambda n: (ordem_classe(n), n))


def config_classe(escola, classe):
    """{ciclo, fecha_ciclo, proxima_classe, tem_exame, definida} da classe (explícito ou por omissão)."""
    explicito = {}
    for nome, valor in (_guardado(escola).get('classes') or {}).items():
        if mesma_classe(nome, classe):
            explicito = valor or {}
            break
    tem_exame = classe_tem_exame(escola, classe)
    if not classes_configuradas(escola):
        tem_exame = ordem_classe(classe) in (10, 12)
    proxima = explicito.get('proxima_classe')
    if proxima is None:
        n = ordem_classe(classe)
        proxima = next((c for c in nomes_de_classes(escola) if ordem_classe(c) == n + 1), '')
    return {
        'classe': classe,
        'ciclo': (explicito.get('ciclo') or '').strip(),
        'fecha_ciclo': explicito.get('fecha_ciclo') if 'fecha_ciclo' in explicito else tem_exame,
        'fecha_ciclo_definido': 'fecha_ciclo' in explicito,
        'proxima_classe': proxima or '',
        'tem_exame': tem_exame,
        'definida': bool(explicito),
    }


def rotulo_ciclo(escola, classe):
    return config_classe(escola, classe)['ciclo'] or str(classe or '').strip()


def classes_do_ciclo(escola, classe):
    """Classes do mesmo ciclo até à classe indicada (inclusive). Sem ciclo configurado: só a própria classe."""
    ciclo = config_classe(escola, classe)['ciclo']
    if not ciclo:
        return [classe]
    anteriores = [c for c in nomes_de_classes(escola)
                  if config_classe(escola, c)['ciclo'].casefold() == ciclo.casefold()
                  and ordem_classe(c) < ordem_classe(classe)]
    return anteriores + [classe]


def guardar(escola, classes, certificado):
    """Valida e grava. Devolve a configuração anterior (para auditoria). ValueError com mensagem para o utilizador."""
    anterior = dict(_guardado(escola))
    existentes = nomes_de_classes(escola)

    def oficial(nome):
        return next((c for c in existentes if mesma_classe(c, nome)), None)

    novas = dict(anterior.get('classes') or {})
    for item in classes or []:
        classe = oficial(item.get('classe'))
        if not classe:
            raise ValueError(f"A classe «{item.get('classe')}» não existe nesta escola.")
        proxima = str(item.get('proxima_classe') or '').strip()
        if proxima:
            proxima = oficial(proxima)
            if not proxima:
                raise ValueError(f'A classe seguinte de «{classe}» não existe nesta escola.')
            if ordem_classe(proxima) <= ordem_classe(classe):
                raise ValueError(f'A classe seguinte de «{classe}» tem de ser posterior a ela.')
        novas[classe] = {'ciclo': str(item.get('ciclo') or '').strip()[:50],
                         'fecha_ciclo': bool(item.get('fecha_ciclo')), 'proxima_classe': proxima}
    regras = {**regras_certificado(escola)}
    for chave, valor in (certificado or {}).items():
        if chave not in REGRAS_PADRAO:
            raise ValueError(f'Regra desconhecida: {chave}.')
        if chave in OPCOES:
            if valor not in OPCOES[chave]:
                raise ValueError(f'Valor inválido em «{chave}».')
            regras[chave] = valor
        else:
            regras[chave] = bool(valor)
    escola.config_percurso = {**anterior, 'classes': novas, 'certificado': regras}   # mantém as chaves dos planos
    escola.save(update_fields=['config_percurso', 'updated_at'])
    return anterior
