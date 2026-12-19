"""Fase 3: planos de aula (nome vindo da conta, atribuição, matemática vertical, Word e PDF)."""
import io

import pytest
from docx import Document
from rest_framework.test import APIClient

from apps.accounts.models import LogAuditoria, Usuario
from apps.disciplinas.models import Disciplina, DisciplinaCatalogo
from apps.escudo.services.latex_omml import latex_para_omml
from apps.planos import documentos, figuras, regras
from apps.planos.models import PlanoAula, PlanoAulaVersao
from apps.professores.models import AlocacaoDocente, Professor
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

URL = '/api/v1/planos-aula/'


@pytest.fixture
def ctx(db):
    plano = Plano.objects.create(nome='PLANO_AULAS', preco=1500, duracao_dias=30)
    escola = Escola.objects.create(nome='Escola Planos', nif_cnpj='99887722', email='planos@sige.mz', status='ATIVA',
                                   plano=plano, ano_letivo_ativo='2026', config_classes_exames={'11ª Classe': False})
    prof = Professor.objects.create(escola=escola, nome='Teste', apelido='Docente Planos', email='docente@planos.mz',
                                    especialidade='Matemática')
    conta = Usuario.objects.get(professor_id=prof.id)
    item = DisciplinaCatalogo.objects.create(escola=escola, nome='Matemática', tipo_plano='A', usa_matematica='SIM')
    turma = Turma.objects.create(escola=escola, nome='11ª A', grau_ano='11ª Classe', ano_letivo='2026')
    disc = Disciplina.objects.create(escola=escola, nome='Matemática', codigo='MAT-11', classe='11ª Classe',
                                     ano_letivo='2026', catalogo=item)
    AlocacaoDocente.objects.create(escola=escola, professor=prof, disciplina=disc, turma=turma)
    c = APIClient()
    c.force_authenticate(conta)
    return {'escola': escola, 'prof': prof, 'conta': conta, 'turma': turma, 'disc': disc, 'item': item, 'c': c}


def conteudo():
    momento = {'objectivos': 'Resolver $x^2 = 4$', 'metodo': 'Elaboração conjunta', 'professor': 'Orienta',
               'aluno': 'Resolvem', 'competencias': 'Raciocínio'}
    return {
        'momentos': [dict(momento) for _ in range(4)],
        'resumo': 'Uma inequação fraccionária:\n$$\\frac{x-1}{x+2} \\geq 0$$\n## 1. Condição de existência\n'
                  'O denominador nunca é zero.\n## 2. Sinal\nEstuda-se o sinal.\n::: Regra de ouro\nRecta real\n:::\n'
                  '| $x$ | $-2$ | $1$ |\n|---|---|---|\n| $x-1$ | $-$ | $0$ |',
        'objectivos_especificos': ['Identificar a inequação', 'Resolver a inequação', 'Interpretar o conjunto-solução'],
        'exemplos': [{'titulo': f'Caso {i}', 'dados': '$a = 2$', 'resolucao': '$$\\sqrt{a^2} = 2$$\n| $x$ | $1$ |\n| $x-1$ | $0$ |',
                      'quotidiano': i > 3}
                     for i in range(1, 6)],
        'pratica': ['Identifique', 'Explique', 'Aplique', 'Analise', 'Avalie', 'Crie'], 'desafio': 'Situação hipotética.',
        'problemas': ['Preço hipotético no mercado.', 'Consumo hipotético de água.'],
        'bilhete': ['Um', 'Dois', 'Três'], 'tpc': 'Resolver a ficha.',
        'gabarito': 'Conjunto-solução:\n$$S = \\left]-\\infty;\\, -2\\right[ \\cup \\left[1;\\, +\\infty\\right[$$',
        'nota_metodologica': 'Insistir no sinal.',
    }


def pedido(ctx, **extra):
    return {'disciplina_id': str(ctx['disc'].id), 'turma_id': str(ctx['turma'].id), 'unidade_tematica': 'Inequações',
            'tema': 'Inequações fraccionárias', 'objectivos_gerais': 'Resolver inequações fraccionárias.',
            'duracao': 90, 'numero_licao': 16, 'conteudo': conteudo(), **extra}


def criar(ctx, **extra):
    return ctx['c'].post(URL, pedido(ctx, **extra), format='json')


class TestNomeEAtribuicao:
    def test_nome_forjado_e_ignorado_e_registado(self, ctx):
        r = criar(ctx, professor='Outra Pessoa', nome='Outra Pessoa')
        assert r.status_code == 201, r.data
        pk = r.data['data']['id']
        assert ctx['c'].post(f'{URL}{pk}/emitir/').status_code == 201
        assert PlanoAulaVersao.objects.get().professor_nome == regras.normalizar_nome(ctx['conta'].nome)
        assert LogAuditoria.objects.filter(entidade='PLANO_AULA').exists()

    def test_professor_de_outra_conta_e_campo_desconhecido(self, ctx):
        outro = Professor.objects.create(escola=ctx['escola'], nome='Outro', apelido='Docente', email='outro@planos.mz',
                                         especialidade='Física')
        assert criar(ctx, professor_id=str(outro.id)).status_code == 403
        assert criar(ctx, coisa='x').status_code == 400
        assert not PlanoAula.objects.exists()

    @pytest.mark.parametrize('nome', ['Docente', 'T. D.', 'Prof 123', 'docente@planos.mz', ''])
    def test_nome_incompleto_bloqueia_a_emissao(self, ctx, nome):
        pk = criar(ctx).data['data']['id']
        Usuario.objects.filter(pk=ctx['conta'].pk).update(nome=nome)
        ctx['conta'].refresh_from_db()
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 422 and r.data['erro'] == 'PERFIL_NOME_INCOMPLETO'
        assert not PlanoAulaVersao.objects.exists()

    def test_atribuicao(self, ctx):
        ctx['item'].activa = False
        ctx['item'].save()
        assert criar(ctx).status_code == 403
        ctx['item'].activa, ctx['item'].classes = True, ['12ª Classe']
        ctx['item'].save()
        assert criar(ctx).status_code == 403
        ctx['item'].classes, ctx['item'].tipo_plano = [], ''       # sem configuração não bloqueia: deduz-se do nome
        ctx['item'].save()
        assert regras.atributos(ctx['escola'], ctx['disc']).tipo_plano == 'A'
        assert criar(ctx).status_code == 201
        AlocacaoDocente.objects.all().delete()
        assert criar(ctx).status_code == 403

    def test_duracao_e_idempotencia(self, ctx):
        assert criar(ctx, duracao=200).status_code == 400 and criar(ctx, duracao=60).status_code == 400
        a = criar(ctx, chave_idempotencia='k1').data['data']['id']
        b = criar(ctx, chave_idempotencia='k1').data['data']['id']
        assert a == b and PlanoAula.objects.count() == 1

    def test_so_o_professor_cria_e_a_direccao_so_consulta(self, ctx):
        pk = criar(ctx).data['data']['id']
        ctx['c'].post(f'{URL}{pk}/emitir/')
        dap = Usuario.objects.create_user(email='dap@planos.mz', password='TestPassword123!', role='DAP', escola=ctx['escola'])
        c = APIClient()
        c.force_authenticate(dap)
        assert c.get(URL).data['data']['total'] == 1
        assert c.get(f'{URL}{pk}/versoes/1/pdf/?carimbo=nao').status_code == 200
        assert c.post(URL, pedido(ctx), format='json').status_code == 403
        outra = Escola.objects.create(nome='Outra P', nif_cnpj='12', email='op@sige.mz', status='ATIVA',
                                      plano=ctx['escola'].plano, ano_letivo_ativo='2026')
        dir2 = Usuario.objects.create_user(email='dir@outra.mz', password='TestPassword123!', role='DAP', escola=outra)
        c.force_authenticate(dir2)
        assert c.get(f'{URL}{pk}/').status_code == 404


class TestDocumentos:
    def test_emitir_descarregar_e_segunda_via(self, ctx):
        pk = criar(ctx).data['data']['id']
        assert ctx['c'].post(f'{URL}{pk}/emitir/').status_code == 201
        assert ctx['c'].post(f'{URL}{pk}/emitir/').status_code == 200               # nada mudou: mesma versão
        pdf = ctx['c'].get(f'{URL}{pk}/versoes/1/pdf/?carimbo=nao')
        docx = ctx['c'].get(f'{URL}{pk}/versoes/1/docx/?carimbo=nao')
        assert pdf.content[:5] == b'%PDF-' and 'Inequa' in pdf['Content-Disposition']
        xml = Document(io.BytesIO(docx.content)).element.xml
        assert '<m:f>' in xml and '<m:rad>' in xml                                  # equações nativas e verticais
        assert '\\frac' not in xml and '$' not in xml
        assert ctx['conta'].nome.split()[-1] in xml
        for formato in ('pdf', 'docx'):
            assert ctx['c'].get(f'{URL}{pk}/versoes/1/{formato}/').status_code == 409      # pergunta do carimbo
            assert ctx['c'].get(f'{URL}{pk}/versoes/1/{formato}/?carimbo=sim').status_code == 200

    def test_matematica_em_linha_impede_a_emissao(self, ctx):
        c = conteudo()
        c['tpc'] = 'Calcule 1/2 de x^2 em m/s.'
        pk = criar(ctx, conteudo=c).data['data']['id']
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 422 and len(r.data['detalhes']) >= 3

    def test_falha_num_ficheiro_nao_grava_versao(self, ctx, monkeypatch):
        pk = criar(ctx).data['data']['id']

        def falhar(*a):
            raise RuntimeError('pdf')
        monkeypatch.setattr(documentos, 'gerar_pdf', falhar)
        with pytest.raises(RuntimeError):
            ctx['c'].post(f'{URL}{pk}/emitir/')
        assert not PlanoAulaVersao.objects.exists()

    @pytest.mark.parametrize('duracao,minutos', [(90, [10, 45, 25, 10]), (45, [5, 23, 12, 5])])
    def test_quatro_momentos_por_omissao(self, duracao, minutos):
        momentos = regras.conteudo_vazio(duracao)['momentos']
        assert [m['funcao'] for m in momentos] == ['Introdução e Motivação', 'Mediação e Assimilação',
                                                    'Domínio e Consolidação', 'Controle e Avaliação']
        assert [m['tempo'] for m in momentos] == minutos
        for n in range(1, regras.MAX_MOMENTOS + 1):
            assert sum(regras.tempos(duracao, n)) == duracao

    def test_os_quatro_momentos_sao_obrigatorios_e_o_professor_so_acrescenta(self):
        nomes = [n for n, _ in regras.MOMENTOS]
        so_um = regras.sanear_conteudo({'momentos': [{'funcao': 'Outra', 'tempo': 5}]}, 90)['momentos']
        assert [m['funcao'] for m in so_um] == ['Outra'] + nomes
        trocados = [{'funcao': n, 'tempo': 10} for n in reversed(nomes)]
        trocados.insert(2, {'funcao': 'Revisão', 'tempo': 5})
        saida = [m['funcao'] for m in regras.sanear_conteudo({'momentos': trocados}, 90)['momentos']]
        assert [f for f in saida if f in nomes] == nomes and 'Revisão' in saida
        muitos = [{'funcao': f'Extra {i}', 'tempo': 1} for i in range(20)]
        assert len(regras.sanear_conteudo({'momentos': muitos}, 90)['momentos']) == regras.MAX_MOMENTOS

    def test_funcao_acrescentada_sai_nos_documentos(self, ctx):
        c = conteudo()
        nomes = [n for n, _ in regras.MOMENTOS]
        c['momentos'] = [{**c['momentos'][0], 'funcao': n, 'tempo': 10} for n in nomes]
        c['momentos'].insert(3, {**c['momentos'][0], 'funcao': 'Trabalho em grupo', 'tempo': 5})
        pk = criar(ctx, conteudo=c, duracao=45).data['data']['id']
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 201, r.data
        momentos = PlanoAulaVersao.objects.get().dados['conteudo']['momentos']
        assert [m['funcao'] for m in momentos] == nomes[:3] + ['Trabalho em grupo'] + nomes[3:]
        docx = ctx['c'].get(f'{URL}{pk}/versoes/1/docx/?carimbo=nao')
        xml = Document(io.BytesIO(docx.content)).element.xml
        assert 'Trabalho em grupo' in xml and 'Objectivos específicos' in xml

    def test_sem_objectivos_especificos_nao_se_emite(self, ctx):
        c = conteudo()
        c['objectivos_especificos'] = c['objectivos_especificos'][:2]
        pk = criar(ctx, conteudo=c).data['data']['id']
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 422 and any('Objectivo específico 3' in d for d in r.data['detalhes'])

    def test_exige_problemas_do_quotidiano_e_respeita_o_limite_de_paginas(self, ctx):
        c = conteudo()
        for e in c['exemplos']:
            e['quotidiano'] = False
        pk = criar(ctx, conteudo=c).data['data']['id']
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 422 and any('quotidiano' in d for d in r.data['detalhes'])
        curto = ctx['c'].put(f'{URL}{pk}/', {'conteudo': {**conteudo(), 'max_paginas': 1}}, format='json')
        assert curto.status_code == 200, curto.data
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 422 and r.data['detalhes'][0].endswith('reduza os textos ou aumente o limite.')
        assert not PlanoAulaVersao.objects.exists()
        ctx['c'].put(f'{URL}{pk}/', {'conteudo': {**conteudo(), 'max_paginas': 30}}, format='json')
        assert ctx['c'].post(f'{URL}{pk}/emitir/').status_code == 201

    def test_limites_e_cabecalho_em_duas_colunas(self):
        vazio = regras.sanear_conteudo({'pratica': ['um'] * 40, 'problemas': [], 'exemplos': [{}]}, 90)
        assert len(vazio['pratica']) == 15 and len(vazio['problemas']) == 1 and len(vazio['exemplos']) == 4
        linhas = documentos.linhas_de_campos([('Escola', 'A'), ('Data', 'B'), ('Tema', 'C')])
        assert [(a[0], b and b[0]) for a, b in linhas] == [('Escola', 'Data'), ('Tema', None)]
        assert documentos._numerar(['- Identificar', '', '2) Resolver']) == '1. Identificar\n2. Resolver'

    def test_o_documento_segue_o_modelo(self, ctx):
        pk = criar(ctx).data['data']['id']
        assert ctx['c'].post(f'{URL}{pk}/emitir/').status_code == 201
        d = Document(io.BytesIO(ctx['c'].get(f'{URL}{pk}/versoes/1/docx/?carimbo=nao').content))
        secao = d.sections[0]
        assert secao.page_height > secao.page_width                        # folha ao alto
        xml = d.element.xml
        ordem = ['Plano de Aula', '0–10 min', 'Resumo Teórico e Dedução Científica', 'Exemplos Resolvidos no Quadro',
                 'Prática Autónoma', 'Desafio STEM', 'Bilhete de Saída', 'Trabalho para Casa', 'Gabarito do Professor',
                 'Nota Metodológica']
        posicoes = [xml.index(t) for t in ordem]
        assert posicoes == sorted(posicoes)
        assert any(t.rows[1].cells[1].tables for t in d.tables if t.rows[0].cells[0].text == 'Dados')   # quadro na célula
        assert 'PAGE' in secao.footer._element.xml

    @pytest.mark.parametrize('texto', ['metade 1/2', '3x/4', 'derivada dy/dx', 'razão AB/CD', 'área m^2', 'v em km/h'])
    def test_nada_de_matematica_em_linha(self, texto):
        assert regras.matematica_linear(texto), texto

    def test_texto_dentro_da_equacao_guarda_os_espacos(self):
        assert '> ou </m:t>' in latex_para_omml('x \\text{ ou } y')

    def test_minutos_que_nao_somam_impedem_a_emissao(self, ctx):
        c = conteudo()
        c['momentos'][0]['tempo'] = 30
        pk = criar(ctx, conteudo=c).data['data']['id']
        r = ctx['c'].post(f'{URL}{pk}/emitir/')
        assert r.status_code == 422 and any('somam' in d for d in r.data['detalhes'])

    def test_saneamento_nao_apaga_inequacoes(self):
        texto = 'Se $0<b$ e $y>0$, então <script>x</script> <b>ok</b>'
        assert regras.limpar_texto(texto, 500) == 'Se $0<b$ e $y>0$, então x ok'

    def test_nome_do_ficheiro(self):
        from datetime import datetime
        n = regras.nome_ficheiro('A/B: "teste"?', datetime(2026, 12, 19, 8, 5), 'pdf')
        assert n == 'AB teste_-_2026-12-19_08h05.pdf'


class TestFiguras:
    @pytest.mark.parametrize('disciplina,tema,chaves', [
        ('Matemática', 'Inequações fraccionárias', ['hiperbole', 'fluxo_inequacao', 'quadro_sinais', 'recta_solucao']),
        ('Física', 'Capacitores e Associação de Resistores',
         ['resistores_serie', 'resistores_paralelo', 'resistores_misto', 'capacitores']),
        ('Matemática', 'Função quadrática', ['parabola', 'passos']), ('Biologia', 'Fotossíntese', ['fotossintese', 'mapa']),
        ('Química', 'Equações químicas', ['mapa', 'passos']), ('História', 'A Idade Média', ['mapa', 'percurso_estudo']),
        ('Educação Visual', 'Qualquer tema', ['mapa', 'percurso_estudo']),
    ])
    def test_figuras_escolhidas_pelo_tema_e_pela_disciplina(self, disciplina, tema, chaves):
        assert figuras.escolher(disciplina, tema) == chaves

    def test_todas_as_figuras_tem_explicacao_e_imagem(self):
        for chave in [*figuras.DESENHOS, *figuras.COM_RAMOS]:
            titulo, detalhes, desenho = figuras.figura(chave, 'Tema de ensaio', ['Um', 'Dois', 'Três'])
            assert titulo and len(detalhes) >= 3, chave
            assert figuras.png(desenho).startswith(b'\x89PNG'), chave

    def test_o_documento_emitido_leva_as_figuras(self, ctx):
        pk = criar(ctx).data['data']['id']
        assert ctx['c'].post(f'{URL}{pk}/emitir/').status_code == 201
        assert PlanoAulaVersao.objects.get().dados['figuras'][0] == 'hiperbole'
        d = Document(io.BytesIO(ctx['c'].get(f'{URL}{pk}/versoes/1/docx/?carimbo=nao').content))
        assert len(d.inline_shapes) >= 5 and 'Fig. 4' in d.element.xml      # logótipo e quatro figuras


class TestSuperAdmin:
    """O Super Administrador não é professor: escolhe a escola e cria com o nome da própria conta."""

    @staticmethod
    def cliente(ctx):
        conta = Usuario.objects.create_user(email='super@planos.mz', password='TestPassword123!', role='SUPERADMIN',
                                            nome='Administradora Geral do Sistema')
        c = APIClient()
        c.force_authenticate(conta)
        c.credentials(HTTP_X_TENANT_ID=str(ctx['escola'].id))
        return c, conta

    def test_opcoes_vem_do_cadastro_da_escola_com_turma_opcional(self, ctx):
        AlocacaoDocente.objects.all().delete()                     # não depende de haver professor atribuído
        c, conta = self.cliente(ctx)
        d = c.get(f'{URL}opcoes/').data['data']
        assert d['professor'] == conta.nome
        assert {(a['classe'], a['turma_id'], a['disciplina']) for a in d['atribuicoes']} == {
            ('11ª Classe', 'sem', 'Matemática'), ('11ª Classe', str(ctx['turma'].id), 'Matemática')}

    def test_cria_sem_turma_emite_e_descarrega(self, ctx):
        c, conta = self.cliente(ctx)
        r = c.post(URL, pedido(ctx, turma_id='sem', chave_idempotencia='sa1'), format='json')
        assert r.status_code == 201, r.data
        pk = r.data['data']['id']
        assert r.data['data']['meu'] is True and r.data['data']['classe'] == '11ª Classe'
        assert c.post(URL, pedido(ctx, turma_id='sem', chave_idempotencia='sa1'), format='json').data['data']['id'] == pk
        assert c.put(f'{URL}{pk}/', {**{k: v for k, v in pedido(ctx).items() if k not in ('turma_id', 'disciplina_id')},
                                     'tema': 'Outro tema'}, format='json').status_code == 200
        assert c.post(f'{URL}{pk}/emitir/').status_code == 201
        assert PlanoAulaVersao.objects.get().professor_nome == conta.nome
        sem_cabecalho = APIClient()
        sem_cabecalho.force_authenticate(conta)
        r = sem_cabecalho.get(f"{URL}{pk}/versoes/1/docx/?escola_id={ctx['escola'].id}&carimbo=nao")
        assert r.status_code == 200 and conta.nome in Document(io.BytesIO(r.content)).element.xml

    def test_plano_de_um_professor_so_se_consulta(self, ctx):
        pk = criar(ctx).data['data']['id']
        c, _ = self.cliente(ctx)
        assert c.get(f'{URL}{pk}/').data['data']['meu'] is False
        assert c.post(f'{URL}{pk}/emitir/').status_code == 404
        assert c.put(f'{URL}{pk}/', {'tema': 'x'}, format='json').status_code == 404
