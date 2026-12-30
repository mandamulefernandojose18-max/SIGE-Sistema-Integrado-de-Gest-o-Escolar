"""Estado de configuração da escola por sector (Direcção, Sector Pedagógico, Secretaria e Finanças).

O sistema verifica, sobre os registos REAIS da escola (nunca dados de exemplo), se tudo o que cada sector precisa para
funcionar está configurado. Cada verificação devolve:

  estado       OK | PARCIAL | EM_FALTA | NAO_VERIFICADO
  obrigatoria  só as obrigatórias contam para «o sector está pronto»; as recomendadas aparecem como aviso
  quem/pela    quem pode resolver; para quem não pode, `aguarde` diz o que esperar e de quem (mesma regra de
               frontend/js/sigeima-dependencias.js: «Aguarde o cadastro de ... pela Secretaria.»)
  onde/passos  a página onde se resolve e as etapas numeradas
  bloqueado_por  etapas obrigatórias anteriores ainda incompletas (a ordem certa de trabalho)

Os exemplos de cada verificação são no máximo 5, para a página ter altura constante com n turmas/alunos/professores.
"""
import logging
from collections import OrderedDict
from functools import cached_property

from django.db.models import Count
from django.utils import timezone

logger = logging.getLogger(__name__)

OK, PARCIAL, EM_FALTA, NAO_VERIFICADO = 'OK', 'PARCIAL', 'EM_FALTA', 'NAO_VERIFICADO'
MAX_EXEMPLOS = 5

SECTORES = OrderedDict([
    ('direccao', 'Direcção da Escola'),
    ('pedagogico', 'Sector Pedagógico'),
    ('secretaria', 'Secretaria'),
    ('financas', 'Finanças'),
])

# Quem escreve cada tipo de registo (espelha FONTES de sigeima-dependencias.js)
QUEM_DIRECCAO = ('direccao',)
QUEM_DIRECCAO_PED = ('direccao', 'pedagogico')
QUEM_SECRETARIA = ('secretaria',)
QUEM_FINANCAS = ('financas',)
QUEM_DIR_FINANCAS = ('direccao', 'financas')
QUEM_SUPERADMIN = ('superadmin',)
PELA = {
    'direccao': 'pela Direcção da Escola',
    'direccao_ped': 'pela Direcção da Escola ou pelo Sector Pedagógico',
    'ped': 'pelo Sector Pedagógico',
    'secretaria': 'pela Secretaria',
    'financas': 'pelas Finanças',
    'direccao_fin': 'pela Direcção da Escola ou pelas Finanças',
    'super': 'pelo Super Administrador',
}

# Permissão do plano que dá acesso ao painel de cada sector (a Direcção nunca é bloqueada)
PAINEL_DO_SECTOR = {'pedagogico': 'painel_pedagogico', 'secretaria': 'painel_secretaria', 'financas': 'financas'}

PERFIL_PARA_SECTOR = {
    'SUPERADMIN': 'direccao', 'ADMIN_ESCOLA': 'direccao', 'DIRECTOR_ESCOLA': 'direccao',
    'DAP': 'pedagogico', 'CHEFE_SECRETARIA': 'secretaria', 'SECRETARIA': 'secretaria', 'FINANCEIRO': 'financas',
}


def sector_do_perfil(role):
    return PERFIL_PARA_SECTOR.get(role or '')


def _amostra(lista, n=MAX_EXEMPLOS):
    return [str(x) for x in list(lista)[:n]]


def _estado(total, falta):
    if falta <= 0:
        return OK
    return EM_FALTA if falta >= total else PARCIAL


def _it(titulo, estado, detalhe, *, quem, pela, onde, passos, aguardar='', obrigatoria=True,
        total=0, falta=0, exemplos=(), depende=()):
    return {
        'titulo': titulo, 'estado': estado, 'obrigatoria': obrigatoria, 'detalhe': detalhe,
        'total': total, 'em_falta': falta, 'exemplos': _amostra(exemplos),
        'quem': list(quem), 'pela': PELA[pela], 'aguardar': aguardar,
        'onde': {'view': onde[0], 'titulo': onde[1], 'aba': onde[2] if len(onde) > 2 else ''}, 'passos': list(passos), 'depende': list(depende),
    }


def _lista(nomes):
    nomes = list(nomes)
    if len(nomes) <= 1:
        return ''.join(nomes)
    return ', '.join(nomes[:-1]) + ' e ' + nomes[-1]


class Ctx:
    """Dados da escola lidos uma só vez e partilhados pelas verificações."""

    def __init__(self, escola):
        self.escola = escola
        self.ano = str(escola.ano_letivo_ativo or '').strip()

    @cached_property
    def turmas(self):
        from apps.turmas.models import Turma
        return list(Turma.objects.filter(escola=self.escola, ano_letivo=self.ano).order_by('grau_ano', 'nome'))

    @cached_property
    def classes(self):
        from apps.disciplinas import plano
        return plano.classes_configuradas(self.escola)

    @cached_property
    def disciplinas(self):
        from apps.disciplinas.models import Disciplina
        return list(Disciplina.objects.filter(escola=self.escola, ano_letivo=self.ano))

    @cached_property
    def disciplinas_por_classe(self):
        from apps.disciplinas.plano import chave_classe
        mapa = {}
        for d in self.disciplinas:
            mapa.setdefault(chave_classe(d.classe), []).append(d)
        return mapa

    @cached_property
    def chaves_com_turma(self):
        from apps.disciplinas.plano import chave_classe
        return {chave_classe(t.grau_ano) for t in self.turmas}

    def etiqueta_turma(self, t):
        return f'{t.grau_ano} · {t.nome}'

    def usuarios_activos(self, **filtros):
        from apps.accounts.models import Usuario
        return Usuario.objects.filter(escola=self.escola, ativo=True, is_active=True, **filtros)


# ============================================================================================== Direcção
def _identidade_escola(c):
    e = c.escola
    campos = [('Endereço', e.endereco), ('Telefone', e.telefone), ('NIF', e.nif_cnpj), ('Correio electrónico', e.email)]
    falta = [r for r, v in campos if not str(v or '').strip()]
    return _it('Dados oficiais da escola', _estado(len(campos), len(falta)),
               'Todos os dados oficiais estão preenchidos.' if not falta else f'Faltam: {_lista(falta)}.',
               quem=QUEM_DIRECCAO, pela='direccao', aguardar='o preenchimento dos dados oficiais da escola',
               onde=('escola', 'Definições & Logótipo'), total=len(campos), falta=len(falta), exemplos=falta,
               passos=['Abra «Definições & Logótipo».', 'Em «Dados da Instituição de Ensino» preencha os campos em falta.',
                       'Carregue em Guardar.'])


def _categoria(c):
    ok = bool((c.escola.categoria_escola or '').strip())
    return _it('Categoria da escola e classes autorizadas', OK if ok else EM_FALTA,
               'A categoria da escola está definida.' if ok else 'A categoria da escola (Primário, Básico, Secundário...) ainda não foi definida.',
               quem=QUEM_SUPERADMIN, pela='super', aguardar='a definição da categoria da escola',
               onde=('saas', 'Gestão de Escolas & Planos'), total=1, falta=0 if ok else 1,
               passos=['O Super Administrador abre «Gestão de Escolas & Planos».', 'Edita a escola.',
                       'Escolhe a categoria (Primário, Básico/1.º Ciclo, 2.º Ciclo, 1.º e 2.º Ciclos) e guarda.'])


def _nomes_direccao(c):
    e = c.escola
    campos = [('Director da Escola', e.director_nome), ('Director Adjunto Pedagógico', e.dap_nome),
              ('Chefe da Secretaria', e.chefe_secretaria_nome)]
    falta = [r for r, v in campos if not str(v or '').strip()]
    return _it('Nomes que assinam os documentos oficiais', _estado(len(campos), len(falta)),
               'Director, DAP e Chefe da Secretaria estão registados.' if not falta
               else f'Falta o nome de: {_lista(falta)}. Aparecem nas assinaturas de pautas, certificados e declarações.',
               quem=QUEM_DIRECCAO, pela='direccao', aguardar='o registo dos responsáveis da escola',
               onde=('escola', 'Definições & Logótipo'), total=len(campos), falta=len(falta), exemplos=falta,
               passos=['Abra «Definições & Logótipo».', 'Em «Direcção da Escola» registe quem ocupa cada cargo.',
                       'Carregue em Guardar.'])


def _contas_direccao(c):
    papeis = set(c.usuarios_activos().values_list('role', flat=True).distinct())
    exigidas = [('Director ou Administrador da Escola', {'DIRECTOR_ESCOLA', 'ADMIN_ESCOLA'}),
                ('Director Adjunto Pedagógico (DAP)', {'DAP'})]
    falta = [n for n, rs in exigidas if not (papeis & rs)]
    return _it('Contas da direcção com acesso', _estado(len(exigidas), len(falta)),
               'Director e DAP têm conta activa.' if not falta else f'Sem conta activa: {_lista(falta)}.',
               quem=QUEM_DIRECCAO, pela='direccao', aguardar='a criação das contas da direcção',
               onde=('usuarios-senhas', 'Utilizadores & Permissões'), total=len(exigidas), falta=len(falta), exemplos=falta,
               passos=['Abra «Definições & Logótipo» e registe o cargo em falta em «Direcção da Escola».',
                       'O sistema gera o código de acesso; abra «Utilizadores & Permissões» para o consultar.',
                       'Entregue o código e a palavra-passe temporária à pessoa; no primeiro acesso ela define a sua.'])


def _logotipo(c):
    e = c.escola
    ok = bool(e.logo_base64 or e.logo_url)
    return _it('Logótipo nos documentos', OK if ok else EM_FALTA,
               'O logótipo da escola está carregado.' if ok else 'Sem logótipo: os documentos saem só com o emblema nacional.',
               obrigatoria=False, quem=QUEM_DIRECCAO, pela='direccao', aguardar='o carregamento do logótipo',
               onde=('escola', 'Definições & Logótipo'), total=1, falta=0 if ok else 1,
               passos=['Abra «Definições & Logótipo».', 'Em Identidade visual carregue a imagem do logótipo.',
                       'Escolha onde aparece (cabeçalho e/ou marca de água) e guarde.'])


def _ano_lectivo(c):
    from apps.tenants.models import AnoLectivo
    existe = bool(c.ano) and AnoLectivo.objects.filter(escola=c.escola, ano=c.ano).exists()
    return _it('Ano lectivo activo', OK if existe else EM_FALTA,
               f'O ano lectivo {c.ano} está activo.' if existe else 'Não há ano lectivo activo registado para esta escola.',
               quem=QUEM_DIRECCAO, pela='direccao', aguardar='o registo do ano lectivo',
               onde=('escola', 'Definições & Logótipo'), total=1, falta=0 if existe else 1,
               passos=['Abra «Definições & Logótipo».', 'Em Anos Lectivos crie o ano em curso e marque-o como activo.'])


def _ano_lectivo_datas(c):
    from apps.tenants.models import AnoLectivo
    ano = AnoLectivo.objects.filter(escola=c.escola, ano=c.ano).first() if c.ano else None
    ok = bool(ano and ano.data_inicio and ano.data_fim)
    return _it('Datas de início e fim do ano lectivo', OK if ok else PARCIAL,
               'As datas do ano lectivo estão definidas.' if ok else 'O ano lectivo não tem data de início e/ou de fim.',
               obrigatoria=False, quem=QUEM_DIRECCAO, pela='direccao', aguardar='a definição das datas do ano lectivo',
               onde=('escola', 'Definições & Logótipo'), total=1, falta=0 if ok else 1, depende=['ano_lectivo'],
               passos=['Abra «Definições & Logótipo».', 'Em Anos Lectivos edite o ano activo.', 'Indique a data de início e a de fim e guarde.'])


def _assinatura(c):
    e = c.escola
    activa = e.status == 'ATIVA' and not e.bloqueada_manualmente
    return _it('Assinatura do sistema activa', OK if activa else EM_FALTA,
               'A assinatura está activa.' if activa else f'A escola está em estado «{e.status}»{" (bloqueada)" if e.bloqueada_manualmente else ""}: alguns módulos ficam só de leitura.',
               quem=QUEM_DIRECCAO, pela='direccao', aguardar='a regularização da assinatura',
               onde=('assinatura-escola', 'Assinatura do Sistema'), total=1, falta=0 if activa else 1,
               passos=['Abra «Assinatura do Sistema».', 'Veja a factura em aberto e registe o pagamento.',
                       'Aguarde a confirmação pelo Super Administrador.'])


def _propinas(c):
    from apps.pagamentos.models import PlanoPagamentoEscola
    n = PlanoPagamentoEscola.objects.filter(escola=c.escola, ativo=True).count()
    return _it('Plano de propinas da escola', OK if n else EM_FALTA,
               f'{n} plano(s) de propinas activo(s).' if n else 'Ainda não há plano de propinas: não é possível cobrar nem consultar propinas.',
               quem=QUEM_DIR_FINANCAS, pela='direccao_fin', aguardar='o cadastro do plano de propinas',
               onde=('pagamentos', 'Propinas & Mensalidades'), total=1, falta=0 if n else 1,
               passos=['Abra «Propinas & Mensalidades».', 'Abra a aba «Planos & Tabela de Propinas da Escola».',
                       'Crie o plano (nome, valor, periodicidade, dia de vencimento e multa) e guarde.'])


def _homologacoes(c):
    from apps.pedagogico import homologacao
    por = homologacao.resumo(c.escola)['por_sector']
    total = sum(por.values())
    partes = [f'{por.get("PEDAGOGICO", 0)} do Sector Pedagógico', f'{por.get("SECRETARIA", 0)} da Secretaria',
              f'{por.get("FINANCAS", 0)} das Finanças']
    return _it('Pedidos a aguardar homologação', OK if not total else PARCIAL,
               'Não há pedidos à espera do Director.' if not total else f'{total} pedido(s) à espera do Director: {_lista(partes)}.',
               obrigatoria=False, quem=QUEM_DIRECCAO, pela='direccao', aguardar='a homologação pelo Director',
               onde=('homologacao', 'Homologação'), total=total, falta=total,
               passos=['Abra «Homologação».', 'Escolha o sector.', 'Homologue ou rejeite cada pedido.'])


def _doisfa(c):
    from apps.accounts.totp import PERFIS_2FA
    perfis = [p for p in PERFIS_2FA if p != 'SUPERADMIN']
    contas = c.usuarios_activos(role__in=perfis)
    total = contas.count()
    sem = list(contas.filter(totp_ativo=False).values_list('nome', flat=True)[:MAX_EXEMPLOS])
    falta = contas.filter(totp_ativo=False).count()
    return _it('Verificação em dois passos da direcção', OK if not falta else PARCIAL,
               'Todas as contas da direcção têm verificação em dois passos.' if not falta else f'{falta} de {total} conta(s) da direcção sem verificação em dois passos.',
               obrigatoria=False, quem=QUEM_DIRECCAO, pela='direccao', aguardar='a activação da verificação em dois passos',
               onde=('usuarios-senhas', 'Utilizadores & Permissões'), total=total, falta=falta, exemplos=sem,
               passos=['Cada titular entra no seu perfil.', 'Abre a segurança da conta e activa a verificação em dois passos.',
                       'Lê o código QR numa aplicação autenticadora e guarda os códigos de recuperação.'])


# ====================================================================================== Sector Pedagógico
def _plano_classes(c):
    n = len(c.classes)
    return _it('Classes no Plano Curricular', OK if n else EM_FALTA,
               f'{n} classe(s) cadastrada(s).' if n else 'Nenhuma classe cadastrada: turmas, matrículas, pautas e exames dependem do Plano Curricular.',
               quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro das Classes',
               onde=('plano-curricular', 'Plano Curricular', '1'), total=1, falta=0 if n else 1, exemplos=list(c.classes),
               depende=['categoria', 'catalogo_disciplinas'],
               passos=['Abra «Plano Curricular».', 'Passo 1: acrescente cada Classe/Nível da escola e marque se tem exame.'])


def _disciplinas(c):
    from apps.disciplinas.plano import chave_classe
    sem = [nome for nome in c.classes if not c.disciplinas_por_classe.get(chave_classe(nome))]
    total = len(c.classes)
    return _it('Disciplinas de cada classe', _estado(total, len(sem)) if total else EM_FALTA,
               'Todas as classes têm disciplinas.' if total and not sem else
               ('Sem classes: cadastre primeiro as classes.' if not total else f'Classes sem disciplinas: {_lista(sem[:MAX_EXEMPLOS])}{" e outras" if len(sem) > MAX_EXEMPLOS else ""}.'),
               quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro das Disciplinas',
               onde=('plano-curricular', 'Plano Curricular', '2'), total=total, falta=len(sem) if total else 1, exemplos=sem,
               depende=['plano_classes'],
               passos=['Abra «Plano Curricular».', 'Passo 2: escolha, do catálogo, as disciplinas de cada classe em falta.', 'Guarde.'])


def _catalogo_disciplinas(c):
    from apps.disciplinas.models import DisciplinaCatalogo
    n = DisciplinaCatalogo.objects.filter(escola=c.escola).count() or len(c.disciplinas)
    return _it('Catálogo de disciplinas de ensino', OK if n else EM_FALTA,
               f'{n} disciplina(s) no catálogo.' if n else 'O catálogo «Todas Disciplinas de Ensino» está vazio: é dele que se escolhem as disciplinas de cada classe.',
               quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro do catálogo de Disciplinas',
               onde=('plano-curricular', 'Plano Curricular', '0'), total=1, falta=0 if n else 1, depende=['categoria'],
               passos=['Abra «Plano Curricular».', 'Abra «Todas Disciplinas de Ensino».',
                       'Cadastre cada disciplina uma só vez (ou várias de uma vez, uma por linha).'])


def _classes_autorizadas(c):
    from apps.disciplinas.plano import chave_classe
    autorizadas = [str(x) for x in (c.escola.classes_autorizadas or [])]
    registadas = {chave_classe(n) for n in c.classes}
    sem = [n for n in autorizadas if chave_classe(n) not in registadas]
    return _it('Todas as classes autorizadas no Plano Curricular', _estado(len(autorizadas), len(sem)) if autorizadas else OK,
               'Todas as classes autorizadas estão cadastradas.' if not sem else
               f'Classes autorizadas ainda não cadastradas: {_lista(sem[:MAX_EXEMPLOS])}{" e outras" if len(sem) > MAX_EXEMPLOS else ""}.',
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro das Classes',
               onde=('plano-curricular', 'Plano Curricular', '1'), total=len(autorizadas), falta=len(sem), exemplos=sem,
               depende=['plano_classes'],
               passos=['Abra «Plano Curricular».', 'Passo 1: cadastre as classes que a escola lecciona e que ainda faltam.',
                       'Se a escola não lecciona alguma delas, carregue em «Saltar esta etapa».'])


def _areas_classes(c):
    from apps.disciplinas.models import AreaSeccao
    from apps.disciplinas.plano import chave_classe
    superiores = [n for n in c.classes if chave_classe(n) in {('C', '11'), ('C', '12')}]
    com_area = {chave_classe(a) for a in AreaSeccao.objects.filter(escola=c.escola).values_list('classe', flat=True)}
    sem = [n for n in superiores if chave_classe(n) not in com_area]
    return _it('Áreas/Secções das classes do 2.º ciclo', _estado(len(superiores), len(sem)) if superiores else OK,
               'Sem 11.ª/12.ª classes em falta.' if not sem else f'Sem Áreas/Secções: {_lista(sem)}.',
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro das Secções/Áreas',
               onde=('plano-curricular', 'Plano Curricular', '3'), total=len(superiores), falta=len(sem), exemplos=sem,
               depende=['disciplinas'],
               passos=['Abra «Plano Curricular».', 'Passo 3: escolha a classe e cadastre cada Área/Secção.'])


def _areas_disciplinas(c):
    from apps.disciplinas.models import AreaSeccao
    areas = list(AreaSeccao.objects.filter(escola=c.escola).annotate(n=Count('vinculos')))
    sem = [f'{a.classe} · {a.nome}' for a in areas if not a.n]
    if not areas:
        return _it('Secções/Áreas e suas disciplinas', OK, 'Nenhuma classe usa Secções/Áreas.',
                   quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro das Secções/Áreas',
                   onde=('plano-curricular', 'Plano Curricular', '4'), passos=[], depende=['disciplinas'])
    return _it('Secções/Áreas e suas disciplinas', _estado(len(areas), len(sem)),
               'Todas as Secções/Áreas têm disciplinas.' if not sem else f'{len(sem)} Secção(ões)/Área(s) sem disciplinas.',
               quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='o cadastro das disciplinas por Secção/Área',
               onde=('plano-curricular', 'Plano Curricular', '4'), total=len(areas), falta=len(sem), exemplos=sem, depende=['disciplinas'],
               passos=['Abra «Plano Curricular».', 'Passo 4: para cada Secção/Área indique as disciplinas e se têm exame.', 'Guarde.'])


def _exame_disciplinas(c):
    from apps.disciplinas.models import AreaSeccaoDisciplina
    from apps.disciplinas.plano import chave_classe
    com_exame = {nome for nome, tem in c.classes.items() if tem}
    chaves = {chave_classe(d.classe) for d in c.disciplinas if d.tem_exame}
    chaves |= {chave_classe(v.disciplina.classe) for v in
               AreaSeccaoDisciplina.objects.filter(escola=c.escola, tem_exame=True).select_related('disciplina')}
    sem = [n for n in com_exame if chave_classe(n) not in chaves]
    return _it('Disciplinas com exame nas classes de exame', _estado(len(com_exame), len(sem)) if com_exame else OK,
               'Sem classes de exame.' if not com_exame else
               ('Todas as classes de exame têm disciplinas com exame.' if not sem else f'Classes de exame sem disciplinas marcadas com exame: {_lista(sem)}.'),
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='direccao_ped', aguardar='a marcação das disciplinas com exame',
               onde=('plano-curricular', 'Plano Curricular', '4'), total=len(com_exame), falta=len(sem), exemplos=sem, depende=['disciplinas'],
               passos=['Abra «Plano Curricular».', 'Passo 3: se a classe ainda não tem Áreas/Secções, cadastre-as.',
                       'Passo 4: marque «Tem exame?» nas disciplinas que se examinam e guarde.',
                       'Sem marcação, aplica-se a matriz oficial de exames do MEC.'])


def _turmas(c):
    n = len(c.turmas)
    return _it('Turmas do ano lectivo', OK if n else EM_FALTA,
               f'{n} turma(s) no ano {c.ano}.' if n else f'Ainda não há turmas no ano {c.ano}.',
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='o cadastro das Turmas',
               onde=('turmas', 'Turmas'), total=1, falta=0 if n else 1, depende=['plano_classes', 'disciplinas'],
               passos=['Abra «Turmas».', 'Escolha o ano lectivo e carregue em Buscar.',
                       'Crie as turmas (uma a uma ou em lote): classe, secção/área, turno e capacidade.'])


def _turmas_por_classe(c):
    from apps.disciplinas.plano import chave_classe
    if not c.turmas:
        sem = list(c.classes)
    else:
        sem = [n for n in c.classes if chave_classe(n) not in c.chaves_com_turma]
    total = len(c.classes)
    return _it('Turmas em cada classe cadastrada', _estado(total, len(sem)) if total else OK,
               'Todas as classes têm turmas.' if not sem else f'Classes sem turmas: {_lista(sem[:MAX_EXEMPLOS])}{" e outras" if len(sem) > MAX_EXEMPLOS else ""}.',
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='o cadastro das Turmas',
               onde=('turmas', 'Turmas'), total=total, falta=len(sem), exemplos=sem, depende=['turmas'],
               passos=['Abra «Turmas».', 'Crie turmas para cada classe em falta.'])


def _professores(c):
    from apps.professores.models import Professor
    n = Professor.objects.filter(escola=c.escola, ativo=True).count()
    return _it('Professores cadastrados', OK if n else EM_FALTA,
               f'{n} professor(es) activo(s).' if n else 'Ainda não há professores cadastrados.',
               quem=QUEM_SECRETARIA, pela='secretaria', aguardar='o cadastro dos Professores',
               onde=('cadastro-professores', 'Cadastro de Todos os Professores'), total=1, falta=0 if n else 1,
               passos=['Abra «Cadastro de Todos os Professores».', 'Registe cada professor com a ficha pessoal completa.',
                       'O sistema gera o código de acesso do professor.'])


def _alocacao_turmas(c):
    from apps.professores.models import AlocacaoDocente
    com = set(AlocacaoDocente.objects.filter(escola=c.escola, turma__ano_letivo=c.ano).values_list('turma_id', flat=True))
    sem = [c.etiqueta_turma(t) for t in c.turmas if t.id not in com]
    total = len(c.turmas)
    return _it('Turmas com professores atribuídos', _estado(total, len(sem)) if total else EM_FALTA,
               'Todas as turmas têm professores atribuídos.' if total and not sem else
               ('Sem turmas: crie primeiro as turmas.' if not total else f'{len(sem)} de {total} turma(s) sem nenhum professor atribuído.'),
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a atribuição de Turmas e Disciplinas aos professores',
               onde=('professores', 'Atribuição & Docentes'), total=total, falta=len(sem) if total else 1, exemplos=sem,
               depende=['turmas', 'professores'],
               passos=['Abra «Atribuição & Docentes».', 'Escolha o professor, a classe, a turma e a disciplina.',
                       'Guarde: o sistema cria as cadernetas dos 3 trimestres.'])


def _alocacao_disciplinas(c):
    from apps.disciplinas.plano import SEM_AREA, chave_classe
    from apps.professores.models import AlocacaoDocente
    alocadas = {(chave_classe(a.disciplina.classe), a.disciplina.nome.casefold()) for a in
                AlocacaoDocente.objects.filter(escola=c.escola, turma__ano_letivo=c.ano).select_related('disciplina')}
    areas_turma = {}
    for t in c.turmas:
        areas_turma.setdefault(chave_classe(t.grau_ano), set()).add((t.area or '').strip().lower())
    sem = []
    for d in c.disciplinas:
        k = chave_classe(d.classe)
        if k not in areas_turma:
            continue
        area = (d.area or '').strip().lower()
        if area not in SEM_AREA and area not in areas_turma[k]:
            continue
        if (k, d.nome.casefold()) not in alocadas:
            sem.append(f'{d.classe} · {d.nome}')
    total = sum(1 for d in c.disciplinas if chave_classe(d.classe) in areas_turma)
    return _it('Disciplinas com professor', _estado(total, len(sem)) if total else EM_FALTA,
               'Todas as disciplinas das classes com turmas têm professor.' if total and not sem else
               ('Sem turmas: crie primeiro as turmas.' if not total else f'{len(sem)} disciplina(s) de classes com turmas ainda sem professor.'),
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a atribuição das Disciplinas aos professores',
               onde=('professores', 'Atribuição & Docentes'), total=total, falta=len(sem) if total else 1, exemplos=sem,
               depende=['turmas', 'professores'],
               passos=['Abra «Atribuição & Docentes».', 'Atribua um professor a cada disciplina em falta, em cada turma da classe.'])


def _director_turma(c):
    total = len(c.turmas)
    sem = [t for t in c.turmas if not t.director_turma_id]
    pend = [t for t in c.turmas if t.director_turma_id and t.dt_status_homologacao != 'HOMOLOGADO']
    falta = len(sem) + len(pend)
    partes = []
    if sem:
        partes.append(f'{len(sem)} sem Director de Turma nomeado')
    if pend:
        partes.append(f'{len(pend)} à espera de homologação do Director da Escola')
    return _it('Directores de Turma nomeados e homologados', _estado(total, falta) if total else EM_FALTA,
               'Todas as turmas têm Director de Turma homologado.' if total and not falta else
               ('Sem turmas: crie primeiro as turmas.' if not total else f'{_lista(partes)}.'),
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a nomeação dos Directores de Turma',
               onde=('coordenadores-pedagogicos', 'Coordenadores de Classes, Turmas e Disciplinas'),
               total=total, falta=falta if total else 1, exemplos=[c.etiqueta_turma(t) for t in sem + pend],
               depende=['turmas', 'alocacao_turmas'],
               passos=['O Sector Pedagógico abre «Coordenadores de Classes, Turmas e Disciplinas».', 'Nomeia o Director de cada turma.',
                       'O Director da Escola abre «Homologação» e homologa as nomeações.'])


def _director_classe(c):
    grupos = {}
    for t in c.turmas:
        ok = bool(t.director_classe_id and t.dc_status_homologacao == 'HOMOLOGADO')
        grupos[t.grau_ano] = grupos.get(t.grau_ano, False) or ok
    sem = [g for g, ok in grupos.items() if not ok]
    total = len(grupos)
    return _it('Directores de Classe nomeados e homologados', _estado(total, len(sem)) if total else OK,
               'Todas as classes têm Director de Classe homologado.' if not sem else f'Classes sem Director de Classe homologado: {_lista(sem[:MAX_EXEMPLOS])}{" e outras" if len(sem) > MAX_EXEMPLOS else ""}.',
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a nomeação dos Directores de Classe',
               onde=('coordenadores-pedagogicos', 'Coordenadores de Classes, Turmas e Disciplinas'),
               total=total, falta=len(sem), exemplos=sem, depende=['turmas'],
               passos=['O Sector Pedagógico abre «Coordenadores de Classes, Turmas e Disciplinas».', 'Nomeia o Director de cada classe.',
                       'O Director da Escola homologa em «Homologação».'])


def _delegados(c):
    from apps.pedagogico.models import DelegadoDisciplina
    nomes = {}
    for d in c.disciplinas:
        nomes.setdefault(d.nome.strip().casefold(), d.nome.strip())
    com = {str(x or '').strip().casefold() for x in
           DelegadoDisciplina.objects.filter(escola=c.escola, ano_letivo=c.ano).values_list('disciplina_nome', flat=True)}
    sem = [v for k, v in sorted(nomes.items()) if k not in com]
    return _it('Delegados de disciplina', _estado(len(nomes), len(sem)) if nomes else OK,
               'Sem disciplinas ainda.' if not nomes else
               ('Todas as disciplinas têm delegado.' if not sem else f'{len(sem)} disciplina(s) sem delegado.'),
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a nomeação dos Delegados de Disciplina',
               onde=('coordenadores-pedagogicos', 'Coordenadores de Classes, Turmas e Disciplinas'),
               total=len(nomes), falta=len(sem), exemplos=sem, depende=['professores', 'disciplinas'],
               passos=['Abra «Coordenadores de Classes, Turmas e Disciplinas».', 'Nomeie o delegado de cada disciplina.'])


def _horarios(c):
    from apps.turmas.models import HorarioEscolar
    estados = {}
    for tid, st in HorarioEscolar.objects.filter(escola=c.escola, turma__ano_letivo=c.ano).values_list('turma_id', 'status_aprovacao').distinct():
        estados.setdefault(tid, set()).add(st)
    sem = [t for t in c.turmas if 'APROVADO' not in estados.get(t.id, set())]
    rascunho = sum(1 for t in sem if t.id in estados)
    total = len(c.turmas)
    return _it('Horários lectivos aprovados', _estado(total, len(sem)) if total else EM_FALTA,
               'Todas as turmas têm horário aprovado.' if total and not sem else
               ('Sem turmas: crie primeiro as turmas.' if not total else
                f'{len(sem)} de {total} turma(s) sem horário aprovado' + (f' ({rascunho} em rascunho à espera do Director).' if rascunho else '.')),
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a elaboração dos Horários',
               onde=('horarios', 'Horários Lectivos'), total=total, falta=len(sem) if total else 1,
               exemplos=[c.etiqueta_turma(t) for t in sem], depende=['alocacao_turmas'],
               passos=['O Sector Pedagógico abre «Horários Lectivos» e elabora o horário de cada turma.',
                       'O Director da Escola abre «Homologação» e aprova os horários em rascunho.'])


def _calendario(c):
    from apps.documentos.models import CalendarioEscolar, DocumentoCalendarioOficial
    eventos = CalendarioEscolar.objects.filter(escola=c.escola)
    if c.ano.isdigit():
        eventos = eventos.filter(data_inicio__year=int(c.ano))
    aprovados = eventos.filter(status_aprovacao='APROVADO_DIRECTOR').count()
    propostos = eventos.filter(status_aprovacao='PROPOSTO_DAP').count()
    doc = DocumentoCalendarioOficial.objects.filter(escola=c.escola, ano_lectivo=c.ano).exists()
    ok = bool(aprovados or doc)
    estado = OK if ok else (PARCIAL if propostos else EM_FALTA)
    return _it('Calendário escolar do ano', estado,
               'O calendário do ano está publicado.' if ok else
               (f'{propostos} evento(s) proposto(s) à espera do Director.' if propostos else f'Ainda não há calendário escolar para {c.ano}.'),
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='o cadastro do Calendário Escolar',
               onde=('calendario', 'Calendário Escolar'), total=1, falta=0 if ok else 1,
               passos=['Abra «Calendário Escolar».', 'Registe os eventos do ano (trimestres, avaliações, feriados) ou publique o calendário oficial.',
                       'O Director da Escola homologa os eventos propostos em «Homologação».'])


def _prazos_notas(c):
    from apps.notas.prazos_service import obter_configuracao_prazos
    cfg = obter_configuracao_prazos(c.escola)
    modo = cfg['modo']
    falta = []
    if modo == 'AUTOMATICO':
        if not c.escola.data_base_automatica:
            falta.append('data base do 1.º trimestre')
    elif modo != 'SEMPRE':
        for chave, rotulo in (('1_TRIMESTRE', '1.º trimestre'), ('2_TRIMESTRE', '2.º trimestre'), ('3_TRIMESTRE', '3.º trimestre')):
            t = cfg[chave]
            if not t['sempre'] and not (t['inicio'] and t['fim']):
                falta.append(rotulo)
    return _it('Prazos de lançamento de notas', _estado(3, len(falta)) if modo == 'MANUAL' else (OK if not falta else PARCIAL),
               'Os prazos de lançamento de notas estão definidos.' if not falta else f'Sem prazo definido: {_lista(falta)}. Sem prazo, os professores ficam sem poder lançar notas nesse trimestre.',
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a definição dos prazos de lançamento de notas',
               onde=('desbloqueio', 'Desbloqueio de Trimestre'), total=3, falta=len(falta), exemplos=falta,
               passos=['Abra «Desbloqueio de Trimestre».', 'Escolha o modo: manual (datas por trimestre), automático (data base e duração) ou sempre aberto.',
                       'Preencha as datas de cada trimestre e guarde.'])


def _regras_definidas(c, tipo):
    from apps.disciplinas.plano import chave_classe
    from apps.pedagogico.models import RegraPedagogica
    return {chave_classe(r) if tipo != 'JURI' else r for r in
            RegraPedagogica.objects.filter(escola=c.escola, ano_letivo=c.ano, tipo=tipo).values_list('classe', flat=True)}


def _regra_por_classe(c, tipo, titulo, com_exame, obrigatoria_sem_classes, aba_texto):
    from apps.disciplinas.plano import chave_classe
    alvo = [n for n, tem in c.classes.items() if bool(tem) == com_exame]
    definidas = _regras_definidas(c, tipo)
    sem = [n for n in alvo if chave_classe(n) not in definidas]
    if not c.classes:
        estado = EM_FALTA if obrigatoria_sem_classes else OK
        detalhe = 'Sem classes: cadastre primeiro o Plano Curricular.' if obrigatoria_sem_classes else 'Sem classes de exame.'
    else:
        estado = _estado(len(alvo), len(sem)) if alvo else OK
        detalhe = ('Sem classes a que se aplique.' if not alvo else
                   'Todas as classes têm a regra definida.' if not sem else
                   f'Sem regra definida: {_lista(sem[:MAX_EXEMPLOS])}{" e outras" if len(sem) > MAX_EXEMPLOS else ""}.')
    if sem and tipo in ('APROVACAO', 'TRANSICAO'):
        detalhe += ' Enquanto não definir, aplica-se o padrão oficial do MEC (nota mínima 10).'
    return _it(titulo, estado, detalhe, quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a definição das Regras Pedagógicas',
               onde=('regras-pedagogicas', 'Definições de Regras Pedagógicas', tipo), total=len(alvo), falta=len(sem),
               exemplos=sem, depende=['plano_classes', 'disciplinas'],
               passos=['Abra «Definições de Regras Pedagógicas».', 'Escolha o ano lectivo e carregue em Buscar.',
                       f'No separador «{aba_texto}» escolha cada classe em falta, preencha a regra e guarde.'])


def _regras_aprovacao(c):
    return _regra_por_classe(c, 'APROVACAO', 'Regras de aprovação (classes com exame)', True, True, 'Aprovação')


def _regras_transicao(c):
    return _regra_por_classe(c, 'TRANSICAO', 'Regras de transição (classes sem exame)', False, True, 'Transição')


def _regras_admissao(c):
    return _regra_por_classe(c, 'ADMISSAO_EXAME', 'Regras de admissão ao exame', True, False, 'Admissão ao exame')


def _regras_juri(c):
    from apps.pedagogico import regras as reg
    ciclos = sorted({reg.ciclo_da_classe(n) for n, tem in c.classes.items() if tem} & set(reg.CICLOS))
    definidas = _regras_definidas(c, 'JURI')
    sem = [reg.CICLOS[k] for k in ciclos if k not in definidas]
    return _it('Formação de júri por ciclo', _estado(len(ciclos), len(sem)) if ciclos else OK,
               'Sem ciclos com classes de exame.' if not ciclos else
               ('Todos os ciclos têm a regra de júri definida.' if not sem else f'Sem regra de júri: {_lista(sem)}.'),
               quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='a definição das Regras Pedagógicas',
               onde=('regras-pedagogicas', 'Definições de Regras Pedagógicas', 'JURI'), total=len(ciclos), falta=len(sem),
               exemplos=sem, depende=['plano_classes'],
               passos=['Abra «Definições de Regras Pedagógicas».', 'No separador «Formação de júri» escolha o ciclo.',
                       'Indique os alunos e os vogais por júri e guarde.'])


def _exames(c):
    from apps.disciplinas.plano import chave_classe
    from apps.notas.models import CalendarioExame, JuriExame
    com_exame = [n for n, tem in c.classes.items() if tem and chave_classe(n) in c.chaves_com_turma]
    cal = {chave_classe(x) for x in CalendarioExame.objects.filter(escola=c.escola, ano_letivo=c.ano).values_list('classe', flat=True)}
    juris = {chave_classe(x) for x in JuriExame.objects.filter(escola=c.escola, ano_letivo=c.ano).values_list('classe', flat=True)}
    sem = [n for n in com_exame if chave_classe(n) not in cal or chave_classe(n) not in juris]
    return _it('Calendário e júris dos exames', _estado(len(com_exame), len(sem)) if com_exame else OK,
               'Sem classes de exame com turmas.' if not com_exame else
               ('Calendário e júris estão definidos em todas as classes de exame.' if not sem else f'Classes de exame sem calendário e/ou júris: {_lista(sem)}.'),
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='ped', aguardar='o calendário e os júris dos exames',
               onde=('calendario-exames', 'Calendário e Júris dos Exames'), total=len(com_exame), falta=len(sem), exemplos=sem,
               depende=['turmas', 'exame_disciplinas'],
               passos=['Abra «Calendário e Júris dos Exames».', 'Escolha o ano lectivo e a classe.',
                       'Marque a data, hora e duração de cada exame e gere os júris.'])


# =========================================================================================== Secretaria
def _chefe_secretaria(c):
    ok = c.usuarios_activos(role='CHEFE_SECRETARIA').exists()
    return _it('Chefe da Secretaria com conta', OK if ok else EM_FALTA,
               'A Chefe da Secretaria tem conta activa.' if ok else 'Não há Chefe da Secretaria com conta activa: as guias de marcha e documentos precisam da sua assinatura.',
               quem=QUEM_DIRECCAO, pela='direccao', aguardar='o registo da Chefe da Secretaria',
               onde=('funcionarios-secretaria', 'Funcionários da Secretaria'), total=1, falta=0 if ok else 1,
               passos=['A Direcção abre «Funcionários da Secretaria».', 'Regista o funcionário com a função de Chefe da Secretaria.',
                       'Entrega o código de acesso e a palavra-passe temporária.'])


def _funcionarios(c):
    n = c.usuarios_activos(role__in=['SECRETARIA', 'CHEFE_SECRETARIA']).count()
    return _it('Funcionários da Secretaria', OK if n else EM_FALTA,
               f'{n} funcionário(s) activo(s).' if n else 'Ainda não há funcionários da Secretaria.',
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='direccao', aguardar='o registo dos Funcionários da Secretaria',
               onde=('funcionarios-secretaria', 'Funcionários da Secretaria'), total=1, falta=0 if n else 1,
               passos=['Abra «Funcionários da Secretaria».', 'Registe cada funcionário com a ficha pessoal.'])


def _funcionarios_ficha(c):
    contas = c.usuarios_activos(role__in=['SECRETARIA', 'CHEFE_SECRETARIA'])
    total = contas.count()
    sem = contas.filter(categoria='')
    falta = sem.count()
    return _it('Categoria funcional dos funcionários', OK if not falta else (_estado(total, falta)),
               'Todos os funcionários têm categoria.' if not falta else f'{falta} de {total} funcionário(s) sem categoria; a categoria aparece nas guias de marcha.',
               obrigatoria=False, quem=QUEM_DIRECCAO_PED, pela='direccao', aguardar='o preenchimento da categoria dos funcionários',
               onde=('funcionarios-secretaria', 'Funcionários da Secretaria'), total=total, falta=falta,
               exemplos=list(sem.values_list('nome', flat=True)[:MAX_EXEMPLOS]), depende=['funcionarios'],
               passos=['Abra «Funcionários da Secretaria».', 'Edite cada funcionário e escolha a categoria funcional.'])


def _carimbo(c):
    e = c.escola
    falta = []
    if e.carimbo_origem == 'CARREGADO' and not e.carimbo_imagem_base64:
        falta.append('imagem do carimbo (escolheu «carregado» mas não há imagem)')
    return _it('Carimbo digital dos documentos', OK if not falta else EM_FALTA,
               'O carimbo está configurado.' if not falta else f'Falta: {_lista(falta)}.',
               obrigatoria=False, quem=QUEM_DIRECCAO, pela='direccao', aguardar='a configuração do carimbo digital',
               onde=('escola', 'Definições & Logótipo'), total=1, falta=len(falta),
               passos=['Abra «Definições & Logótipo».', 'Em «Carimbo digital da escola» carregue a imagem ou escolha «gerado pelo sistema».', 'Guarde.'])


def _professores_ficha(c):
    from django.db.models import Q
    from apps.professores.models import Professor
    base = Professor.objects.filter(escola=c.escola, ativo=True)
    total = base.count()
    inc = base.filter(Q(numero_documento__isnull=True) | Q(numero_documento='') | Q(nuit__isnull=True) | Q(nuit='') | Q(data_nascimento__isnull=True))
    falta = inc.count()
    return _it('Ficha completa dos professores', OK if not falta else _estado(total, falta),
               'Todos os professores têm documento, NUIT e data de nascimento.' if not falta else f'{falta} de {total} professor(es) sem documento, NUIT ou data de nascimento.',
               obrigatoria=False, quem=QUEM_SECRETARIA, pela='secretaria', aguardar='o preenchimento das fichas dos Professores',
               onde=('cadastro-professores', 'Cadastro de Todos os Professores'), total=total, falta=falta,
               exemplos=[f'{p.nome} {p.apelido or ""}'.strip() for p in inc[:MAX_EXEMPLOS]], depende=['professores'],
               passos=['Abra «Cadastro de Todos os Professores».', 'Edite cada professor indicado e complete documento, NUIT e data de nascimento.'])


def _professores_contas(c):
    from apps.professores.models import Professor
    com_conta = set(c.usuarios_activos(role='PROFESSOR').values_list('professor_id', flat=True))
    profs = list(Professor.objects.filter(escola=c.escola, ativo=True).only('id', 'nome', 'apelido'))
    sem = [p for p in profs if p.id not in com_conta]
    return _it('Conta de acesso dos professores', OK if not sem else _estado(len(profs), len(sem)),
               'Todos os professores têm conta de acesso.' if not sem else f'{len(sem)} de {len(profs)} professor(es) sem conta de acesso activa.',
               obrigatoria=False, quem=('direccao', 'secretaria'), pela='secretaria', aguardar='a activação das contas dos Professores',
               onde=('cadastro-professores', 'Cadastro de Todos os Professores'), total=len(profs), falta=len(sem),
               exemplos=[f'{p.nome} {p.apelido or ""}'.strip() for p in sem], depende=['professores'],
               passos=['A conta é criada ao cadastrar o professor; sem conta activa ele não consegue entrar nem lançar notas.',
                       'Abra «Cadastro de Todos os Professores» e grave de novo a ficha do professor indicado para recriar a conta.',
                       'Se a conta estiver desactivada, a Direcção reactiva-a em «Utilizadores & Permissões».'])


def _alunos(c):
    from apps.alunos.models import Aluno
    n = Aluno.objects.filter(escola=c.escola, status='ATIVO').count()
    return _it('Alunos matriculados', OK if n else EM_FALTA,
               f'{n} aluno(s) activo(s).' if n else 'Ainda não há alunos matriculados.',
               quem=('direccao', 'secretaria'), pela='secretaria', aguardar='a matrícula dos Alunos',
               onde=('alunos', 'Alunos & Matrículas'), total=1, falta=0 if n else 1, depende=['plano_classes', 'turmas'],
               passos=['Abra «Alunos & Matrículas».', 'Registe cada aluno (ficha biográfica, filiação e encarregado).',
                       'Escolha a classe e a turma; o aluno herda a secção/área da turma.'])


def _alunos_sem_turma(c):
    from apps.alunos.models import Aluno
    base = Aluno.objects.filter(escola=c.escola, status='ATIVO')
    total = base.count()
    sem = base.filter(turma__isnull=True)
    falta = sem.count()
    return _it('Alunos com turma', _estado(total, falta) if total else EM_FALTA,
               'Todos os alunos activos têm turma.' if total and not falta else
               ('Sem alunos: matricule primeiro.' if not total else f'{falta} de {total} aluno(s) activo(s) sem turma.'),
               quem=('direccao', 'secretaria'), pela='secretaria', aguardar='a colocação dos Alunos em turma',
               onde=('turmas', 'Turmas & Listas de Alunos'), total=total, falta=falta if total else 1,
               exemplos=[f'{a.nome} {a.apelido or ""}'.strip() for a in sem.only('nome', 'apelido')[:MAX_EXEMPLOS]],
               depende=['alunos', 'turmas'],
               passos=['Abra «Turmas».', 'Use a Formação Automática para distribuir os alunos sem turma (por ordem alfabética ou equilibrando o género).',
                       'Ou edite o aluno em «Alunos & Matrículas» e escolha a turma.'])


def _alunos_encarregado(c):
    from django.db.models import Q
    from apps.alunos.models import Aluno
    base = Aluno.objects.filter(escola=c.escola, status='ATIVO')
    total = base.count()
    sem = base.filter(Q(contato_responsavel__isnull=True) | Q(contato_responsavel=''))
    falta = sem.count()
    return _it('Contacto do encarregado de educação', OK if not falta else _estado(total, falta),
               'Todos os alunos têm contacto do encarregado.' if not falta else f'{falta} de {total} aluno(s) sem contacto do encarregado (as mensagens SMS e os comunicados não chegam).',
               obrigatoria=False, quem=('direccao', 'secretaria'), pela='secretaria', aguardar='o preenchimento dos contactos dos encarregados',
               onde=('alunos', 'Alunos & Matrículas'), total=total, falta=falta,
               exemplos=[f'{a.nome} {a.apelido or ""}'.strip() for a in sem.only('nome', 'apelido')[:MAX_EXEMPLOS]], depende=['alunos'],
               passos=['Abra «Alunos & Matrículas».', 'Filtre pela classe e turma e edite cada aluno indicado.', 'Preencha o nome e o contacto do encarregado.'])


def _inscricoes(c):
    e = c.escola
    if not e.inscricoes_abertas:
        return _it('Inscrições online', OK, 'As inscrições online estão fechadas (nada a configurar).', obrigatoria=False,
                   quem=QUEM_DIRECCAO, pela='direccao', aguardar='a configuração das inscrições',
                   onde=('inscricoes-online', 'Inscrições Online'), passos=[])
    ok = bool(e.inscricoes_inicio and e.inscricoes_fim)
    return _it('Inscrições online', OK if ok else PARCIAL,
               'As inscrições online têm período definido.' if ok else 'As inscrições online estão abertas sem data de início e/ou de fim.',
               obrigatoria=False, quem=QUEM_DIRECCAO, pela='direccao', aguardar='a definição do período de inscrições',
               onde=('inscricoes-online', 'Inscrições Online'), total=1, falta=0 if ok else 1,
               passos=['Abra «Inscrições Online».', 'Em Período de inscrições defina o início, o fim e a taxa e guarde.'])


# =========================================================================================== Finanças
def _cobrancas(c):
    from apps.pagamentos.models import Pagamento
    base = Pagamento.objects.filter(escola=c.escola)
    if c.ano.isdigit():
        base = base.filter(data_vencimento__year=int(c.ano))
    n = base.count()
    return _it('Cobranças do ano geradas', OK if n else EM_FALTA,
               f'{n} cobrança(s) no ano {c.ano}.' if n else f'Ainda não há cobranças geradas em {c.ano}.',
               obrigatoria=False, quem=QUEM_DIR_FINANCAS, pela='financas', aguardar='a geração das cobranças',
               onde=('alunos', 'Alunos & Matrículas'), total=1, falta=0 if n else 1, depende=['propinas', 'alunos'],
               passos=['Abra a página de Matrículas.', 'Use o botão de gerar cobranças (matrículas, mensalidades ou exames).',
                       'Confirme em «Ver as cobranças geradas».'])


def _gateway(c):
    from apps.ferramentas.models import ConfiguracaoGateway
    cfg = ConfiguracaoGateway.objects.filter(escola=c.escola).first()
    ok = bool(cfg and cfg.modo_sms != 'SANDBOX')
    return _it('Envio de SMS / WhatsApp aos encarregados', OK if ok else PARCIAL,
               'O envio de mensagens está configurado.' if ok else 'O envio de SMS ainda está em modo de simulação: as mensagens não saem.',
               obrigatoria=False, quem=QUEM_FINANCAS, pela='financas', aguardar='a configuração do envio de mensagens',
               onde=('prompt-gateway', 'Gateway SMS & Pagamentos'), total=1, falta=0 if ok else 1,
               passos=['Abra «Gateway SMS & Pagamentos».', 'Escolha o modo de envio (telemóvel Android da escola, só WhatsApp ou provedor).',
                       'Guarde.'])


# ===================================================================================== catálogo geral
# (id, sectores onde aparece, função). A ordem é a ordem de trabalho em cada sector.
CATALOGO = [
    ('identidade_escola', ('direccao',), _identidade_escola),
    ('categoria', ('direccao', 'pedagogico'), _categoria),
    ('nomes_direccao', ('direccao', 'secretaria'), _nomes_direccao),
    ('contas_direccao', ('direccao',), _contas_direccao),
    ('ano_lectivo', ('direccao', 'pedagogico'), _ano_lectivo),
    ('ano_lectivo_datas', ('direccao',), _ano_lectivo_datas),
    ('logotipo', ('direccao', 'secretaria'), _logotipo),
    ('assinatura', ('direccao',), _assinatura),
    ('propinas', ('direccao', 'financas', 'secretaria'), _propinas),
    ('prazos_notas', ('direccao', 'pedagogico'), _prazos_notas),
    ('homologacoes', ('direccao',), _homologacoes),
    ('doisfa', ('direccao',), _doisfa),
    # Plano Curricular por completo (passos 0 a 4 da página)
    ('catalogo_disciplinas', ('pedagogico',), _catalogo_disciplinas),
    ('plano_classes', ('pedagogico', 'secretaria'), _plano_classes),
    ('classes_autorizadas', ('pedagogico',), _classes_autorizadas),
    ('disciplinas', ('pedagogico',), _disciplinas),
    ('areas_classes', ('pedagogico',), _areas_classes),
    ('areas_disciplinas', ('pedagogico',), _areas_disciplinas),
    ('exame_disciplinas', ('pedagogico',), _exame_disciplinas),
    # Definições de Regras Pedagógicas
    ('regras_aprovacao', ('pedagogico',), _regras_aprovacao),
    ('regras_transicao', ('pedagogico',), _regras_transicao),
    ('regras_admissao', ('pedagogico',), _regras_admissao),
    ('regras_juri', ('pedagogico',), _regras_juri),
    # Turmas, docentes e funcionamento do ano
    ('turmas', ('pedagogico', 'secretaria'), _turmas),
    ('turmas_por_classe', ('pedagogico',), _turmas_por_classe),
    ('professores', ('pedagogico', 'secretaria'), _professores),
    ('alocacao_turmas', ('pedagogico',), _alocacao_turmas),
    ('alocacao_disciplinas', ('pedagogico',), _alocacao_disciplinas),
    ('director_turma', ('pedagogico',), _director_turma),
    ('director_classe', ('pedagogico',), _director_classe),
    ('delegados', ('pedagogico',), _delegados),
    ('horarios', ('pedagogico',), _horarios),
    ('calendario', ('pedagogico',), _calendario),
    ('exames', ('pedagogico',), _exames),
    ('chefe_secretaria', ('secretaria',), _chefe_secretaria),
    ('funcionarios', ('secretaria',), _funcionarios),
    ('funcionarios_ficha', ('secretaria',), _funcionarios_ficha),
    ('carimbo', ('secretaria',), _carimbo),
    ('professores_ficha', ('secretaria',), _professores_ficha),
    ('professores_contas', ('secretaria',), _professores_contas),
    ('alunos', ('secretaria',), _alunos),
    ('alunos_sem_turma', ('secretaria',), _alunos_sem_turma),
    ('alunos_encarregado', ('secretaria',), _alunos_encarregado),
    ('inscricoes', ('secretaria',), _inscricoes),
    # Finanças
    ('cobrancas', ('financas',), _cobrancas),
    ('gateway', ('financas',), _gateway),
]


def _calcular(escola):
    ctx = Ctx(escola)
    itens = OrderedDict()
    for ident, _sectores, fn in CATALOGO:
        try:
            item = fn(ctx)
        except Exception:  # uma verificação que falha nunca dá a escola como pronta
            logger.exception('Prontidão: falhou a verificação %s', ident)
            item = _it(ident, NAO_VERIFICADO, 'Não foi possível verificar esta etapa agora. Tente actualizar.',
                       quem=QUEM_DIRECCAO, pela='direccao', onde=('dashboard', 'Painel'), passos=[])
        item['id'] = ident
        itens[ident] = item
    return itens


def _pode_resolver(item, sector, role):
    if role == 'SUPERADMIN':
        return True
    return sector in item['quem'] or (sector == 'direccao' and 'direccao' in item['quem'])


def _aplicavel(item, incluidas):
    """Uma etapa só conta se a página onde se resolve está no plano da escola (None = plano com acesso total)."""
    from .pacotes import FUNCIONALIDADE_POR_MENU
    funcionalidade = FUNCIONALIDADE_POR_MENU.get(item['onde']['view'])
    return incluidas is None or not funcionalidade or funcionalidade in incluidas


def avaliar(escola, role, sector=None):
    """Estado de configuração dos sectores a que o perfil `role` tem acesso (a Direcção vê os três).

    Respeita o plano da escola: sectores cujo painel está fora do plano e etapas de páginas fora do plano não aparecem.
    """
    from .pacotes import funcionalidades_da_escola
    meu = sector_do_perfil(role)
    if not meu:
        return None
    incluidas = funcionalidades_da_escola(escola)
    permitidos = [s for s in (SECTORES if meu == 'direccao' else [meu])
                  if s == 'direccao' or incluidas is None or PAINEL_DO_SECTOR[s] in incluidas]
    if not permitidos:
        return None
    pedidos = [sector] if sector in permitidos else permitidos
    itens = _calcular(escola)
    activos = {ident for ident, it in itens.items() if _aplicavel(it, incluidas)}

    saida = []
    for sid in pedidos:
        lista = []
        for ident, sectores, _fn in CATALOGO:
            if sid not in sectores or ident not in activos:
                continue
            base = dict(itens[ident])
            base['etapa'] = len(lista) + 1
            base['bloqueado_por'] = [itens[d]['titulo'] for d in base['depende']
                                     if d in activos and itens[d]['obrigatoria'] and itens[d]['estado'] != OK]
            base['pode_resolver'] = _pode_resolver(base, meu, role)
            base['aguarde'] = '' if base['pode_resolver'] or base['estado'] == OK else f'Aguarde {base["aguardar"]} {base["pela"]}.'
            lista.append(base)
        obrigatorias = [i for i in lista if i['obrigatoria']]
        pendentes = [i for i in obrigatorias if i['estado'] != OK]
        recomendadas = [i for i in lista if not i['obrigatoria'] and i['estado'] != OK]
        proximo = next((i for i in pendentes if not i['bloqueado_por']), pendentes[0] if pendentes else None)
        saida.append({
            'id': sid, 'nome': SECTORES[sid], 'pronto': not pendentes,
            'total': len(obrigatorias), 'concluidas': len(obrigatorias) - len(pendentes), 'pendentes': len(pendentes),
            'recomendacoes': len(recomendadas),
            'percentagem': 100 if not obrigatorias else round(100 * (len(obrigatorias) - len(pendentes)) / len(obrigatorias)),
            'proximo_passo': ({'id': proximo['id'], 'titulo': proximo['titulo'], 'etapa': proximo['etapa']} if proximo else None),
            'itens': lista,
        })
    return {
        'escola': escola.nome, 'ano_letivo': str(escola.ano_letivo_ativo or ''),
        'gerado_em': timezone.now().isoformat(), 'o_meu_sector': meu,
        'pronto': all(s['pronto'] for s in saida), 'sectores': saida,
    }
