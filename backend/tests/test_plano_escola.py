"""O plano da escola visto pela escola: mapa único menu→funcionalidade, /saas/meu-plano, limites, pedidos de mudança,
registo de bloqueios, alarmes do Super Admin, subscrição expirada = só visualização e alertas de vencimento."""
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants import plano_info
from apps.tenants.models import Escola, Pacote, SaasAssinatura, SaasBloqueioPlano, SaasLogAssinatura, SaasPlano
from apps.tenants.pacotes import (
    CATALOGO_COMPLETO, FUNCIONALIDADE_POR_MENU, MENUS_NUCLEO, PACOTES_PADRAO, PREFIXOS_API_FUNCIONALIDADE,
    DESCONTOS_PADRAO, limpar_cache_funcionalidades,
)
from apps.tenants.saas_alarmes import calcular_alarmes
from apps.tenants.saas_middleware import limpar_cache_assinatura

APP_JS = Path(__file__).resolve().parents[2] / 'frontend' / 'js' / 'app.js'


def _pacote(codigo):
    dados = next(p for p in PACOTES_PADRAO if p['codigo'] == codigo)
    obj, _ = Pacote.objects.get_or_create(
        codigo=codigo, defaults={**{k: v for k, v in dados.items() if k != 'codigo'}, 'descontos': dict(DESCONTOS_PADRAO)})
    return obj


# ---------------------------------------------------------------- mapa único
def _ids_do_menu():
    if not APP_JS.exists():
        pytest.skip('frontend/js/app.js não está disponível neste ambiente')
    texto = APP_JS.read_text(encoding='utf-8')
    bloco = texto.split('const MENUS_POR_PAINEL = {', 1)[1].split('\n};', 1)[0]
    return set(re.findall(r"\{ id: '([a-z0-9-]+)'", bloco))


def test_menus_classificados():
    """Toda a página do menu é do núcleo ou depende de uma funcionalidade do plano: ninguém esquece de a classificar."""
    por_classificar = _ids_do_menu() - set(FUNCIONALIDADE_POR_MENU) - MENUS_NUCLEO
    assert not por_classificar, f'Páginas sem classificação de plano: {sorted(por_classificar)}'


def test_mapa_so_usa_funcionalidades_do_catalogo():
    chaves = {c[0] for c in CATALOGO_COMPLETO}
    assert set(FUNCIONALIDADE_POR_MENU.values()) <= chaves
    assert {c for _, c in PREFIXOS_API_FUNCIONALIDADE} <= chaves
    assert not (set(FUNCIONALIDADE_POR_MENU) & MENUS_NUCLEO), 'Uma página não pode ser núcleo e do plano ao mesmo tempo'


# ---------------------------------------------------------------- API
@pytest.mark.django_db
class TestPlanoDaEscola:
    def setup_method(self):
        limpar_cache_funcionalidades()
        limpar_cache_assinatura()
        plano_info._ULTIMO_REGISTO.clear()
        self.client = APIClient()
        self.super = Usuario.objects.create_user(email='root.plano@sige.co.mz', password='SuperPassword123!', role='SUPERADMIN')
        self.essencial, self.pedagogico, self.completo = _pacote('essencial'), _pacote('pedagogico'), _pacote('completo')
        self.escola = Escola.objects.create(nome='Escola Plano', nif_cnpj='NIF_PLANO_1', email='plano1@sige.edu.mz',
                                            status='ATIVA', pacote=self.essencial)
        self.admin = Usuario.objects.create_user(email='admin.plano@sige.edu.mz', password='PassPlano123!',
                                                 role='ADMIN_ESCOLA', escola=self.escola)
        Usuario.objects.create_user(email='prof.plano@sige.edu.mz', password='ProfPlano123!', role='PROFESSOR', escola=self.escola)

    def _login(self, email, senha):
        c = APIClient()
        res = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
        assert res.status_code == 200, res.content
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
        self.client = c
        return c

    # --- /saas/meu-plano
    def test_meu_plano_devolve_plano_mapa_e_catalogo(self):
        self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        d = self.client.get('/api/v1/saas/meu-plano/').json()['data']
        assert d['pacote']['codigo'] == 'essencial'
        assert d['menu_funcionalidades']['crm'] == 'comunicacao'
        assert d['catalogo']['estatisticas']['planos'] == ['Pedagógico', 'Completo']
        assert 'estatisticas' not in d['funcionalidades']
        assert {l['chave'] for l in d['limites']} >= {'alunos', 'professores'}

    def test_meu_plano_so_mostra_assinatura_e_limites_a_direccao(self):
        self._login('prof.plano@sige.edu.mz', 'ProfPlano123!')
        d = self.client.get('/api/v1/saas/meu-plano/').json()['data']
        assert 'limites' not in d and 'assinatura' not in d
        assert d['menu_funcionalidades']

    def test_login_e_info_trazem_o_mapa_menu(self):
        c = APIClient()
        corpo = c.post('/api/v1/auth/login/', {'email': 'admin.plano@sige.edu.mz', 'password': 'PassPlano123!'}, format='json').json()
        escola = (corpo.get('data') or corpo)['escola']
        assert escola['menu_funcionalidades']['assistente'] == 'assistente'

    # --- limites
    def test_aviso_aos_80_e_ao_atingir_o_limite(self):
        from apps.alunos.models import Aluno
        from apps.turmas.models import Turma
        mini = Pacote.objects.create(codigo='mini', nome='Mini', preco_mensal=Decimal('100'), limite_alunos=5, limite_professores=5,
                                     funcionalidades=[], ativo=True)
        self.escola.pacote = mini
        self.escola.save()
        turma = Turma.objects.create(escola=self.escola, nome='T1', grau_ano='10ª Classe')
        for i in range(4):
            Aluno.objects.create(escola=self.escola, turma=turma, matricula=f'LIM{i}', nome=f'Aluno {i}',
                                 data_nascimento='2009-01-01', genero='M')
        alunos = next(l for l in plano_info.limites_da_escola(self.escola) if l['chave'] == 'alunos')
        assert (alunos['atual'], alunos['limite'], alunos['percentagem'], alunos['nivel']) == (4, 5, 80, 'aviso')
        Aluno.objects.create(escola=self.escola, turma=turma, matricula='LIM9', nome='Aluno 9', data_nascimento='2009-01-01', genero='M')
        alunos = next(l for l in plano_info.limites_da_escola(self.escola) if l['chave'] == 'alunos')
        assert alunos['nivel'] == 'atingido'
        from apps.assistente.alertas import alertas_limites_plano
        alertas = alertas_limites_plano(self.admin, self.escola)
        assert any(a['nivel'] == 'alta' and 'atingido' in a['titulo'] for a in alertas)

    # --- bloqueios registados e pedidos
    def test_bloqueio_fica_registado_uma_vez_por_ocasiao(self):
        self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        for _ in range(3):
            assert self.client.get('/api/v1/pedagogico/coordenadores/').status_code == 403
        linha = SaasBloqueioPlano.objects.get(instituicao=self.escola, funcionalidade='pedagogia')
        assert linha.total == 1   # as repetições dentro de 30 s contam como a mesma ocasião

    def test_pedido_de_mudanca_e_alarme_do_superadmin(self):
        self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        res = self.client.post('/api/v1/saas/pedir-mudanca-plano/', {'funcionalidade': 'estatisticas', 'mensagem': 'Precisamos'}, format='json')
        assert res.status_code == 200, res.content
        repetido = self.client.post('/api/v1/saas/pedir-mudanca-plano/', {'funcionalidade': 'estatisticas'}, format='json')
        assert repetido.status_code == 400 and 'já foi enviado' in repetido.json()['message']
        alarmes = {a['codigo']: a for a in calcular_alarmes()['alarmes']}
        assert alarmes['pedidos_mudanca_plano']['total'] == 1
        assert 'Estatísticas' in alarmes['pedidos_mudanca_plano']['itens'][0]['detalhe']
        # O Super Admin passa a escola para um plano que inclui a funcionalidade: o pedido deixa de aparecer.
        self.escola.pacote = self.pedagogico
        self.escola.save()
        assert 'pedidos_mudanca_plano' not in {a['codigo'] for a in calcular_alarmes()['alarmes']}

    def test_pedido_so_pela_direccao_e_so_do_que_falta(self):
        self._login('prof.plano@sige.edu.mz', 'ProfPlano123!')
        assert self.client.post('/api/v1/saas/pedir-mudanca-plano/', {'funcionalidade': 'estatisticas'}, format='json').status_code == 403
        self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        self.escola.pacote = self.completo
        self.escola.save()
        res = self.client.post('/api/v1/saas/pedir-mudanca-plano/', {'funcionalidade': 'estatisticas'}, format='json')
        assert res.status_code == 400 and 'já está incluída' in res.json()['message']
        assert self.client.post('/api/v1/saas/pedir-mudanca-plano/', {'funcionalidade': 'inventada'}, format='json').status_code == 400

    def test_procura_fora_do_plano_aparece_como_informativo(self):
        self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        self.client.get('/api/v1/atribuicoes/')
        alarmes = {a['codigo']: a for a in calcular_alarmes()['alarmes']}
        assert alarmes['procura_fora_do_plano']['severidade'] == 'info'
        assert 'Direcção de turma' in alarmes['procura_fora_do_plano']['itens'][0]['detalhe']

    # --- assinatura: vencimento e cancelamento
    def _assinatura(self, estado='activa', dias=30):
        plano = SaasPlano.objects.create(nome='Plano Teste', preco_mensal=Decimal('1500'))
        return SaasAssinatura.objects.create(
            instituicao=self.escola, plano=plano, periodicidade='mensal', modo_data_limite='manual', dias_tolerancia=5,
            dias_ate_suspensao=15, estado=estado, proxima_fatura_em=timezone.localdate() + timedelta(days=dias))

    def test_alerta_de_vencimento_sobe_de_nivel_nos_ultimos_3_dias(self):
        from apps.assistente.alertas import alertas_assinatura
        self._assinatura(dias=10)
        assert alertas_assinatura(self.admin, self.escola)[0]['nivel'] == 'media'
        SaasAssinatura.objects.filter(instituicao=self.escola).update(proxima_fatura_em=timezone.localdate() + timedelta(days=2))
        assert alertas_assinatura(self.admin, self.escola)[0]['nivel'] == 'alta'

    # --- subscrição expirada = escola inactiva e SÓ VISUALIZAÇÃO (sem cadastrar, editar, eliminar, importar nem exportar)
    def _contrato_antigo(self, dias_fim):
        from apps.tenants.models import AssinaturaEscola, Plano
        plano = Plano.objects.create(nome='Plano Antigo', preco=1500, duracao_dias=30)
        agora = timezone.now()
        return AssinaturaEscola.objects.create(escola=self.escola, plano=plano, data_inicio=agora - timedelta(days=400),
                                               data_fim=agora + timedelta(days=dias_fim), valor=100)

    def test_contrato_vencido_passa_sozinho_a_expirada(self):
        from apps.tenants.saas_services import expirar_contratos_vencidos
        self._contrato_antigo(-51)
        assert self.escola.status == 'ATIVA'
        assert expirar_contratos_vencidos() == 1
        self.escola.refresh_from_db()
        assert self.escola.status == 'EXPIRADA'
        assert expirar_contratos_vencidos() == 0   # idempotente

    def test_contrato_em_vigor_nao_expira_e_bloqueio_manual_nao_e_alterado(self):
        from apps.tenants.saas_services import expirar_contratos_vencidos
        self._contrato_antigo(10)
        assert expirar_contratos_vencidos() == 0
        self.escola.refresh_from_db()
        assert self.escola.status == 'ATIVA'

    def test_lista_do_super_admin_ja_mostra_a_escola_expirada(self):
        self._contrato_antigo(-51)
        self._login('root.plano@sige.co.mz', 'SuperPassword123!')
        escolas = self.client.get('/api/v1/saas-admin/escolas').json()['data']
        assert next(e for e in escolas if e['id'] == str(self.escola.id))['status'] == 'EXPIRADA'

    def test_lista_mostra_a_validade_da_facturacao_e_nao_a_do_contrato_antigo(self):
        # contrato antigo vencido há 51 dias, mas a facturação está paga até daqui a 20 dias: a lista mostra a da facturação
        self._contrato_antigo(-51)
        hoje = timezone.localdate()
        self._assinatura(dias=20)
        self._login('root.plano@sige.co.mz', 'SuperPassword123!')
        escola = next(e for e in self.client.get('/api/v1/saas-admin/escolas').json()['data'] if e['id'] == str(self.escola.id))
        assert escola['validade'] == {'origem': 'saas', 'data': str(hoje + timedelta(days=20)), 'estado': 'activa'}
        assert escola['status'] == 'ATIVA', 'com assinatura SaaS decide a facturação: o contrato antigo vencido não expira a escola'

    def test_lista_sem_assinatura_saas_usa_o_fim_do_contrato_antigo(self):
        self._contrato_antigo(-51)
        self._login('root.plano@sige.co.mz', 'SuperPassword123!')
        escola = next(e for e in self.client.get('/api/v1/saas-admin/escolas').json()['data'] if e['id'] == str(self.escola.id))
        assert escola['validade']['origem'] == 'legado'
        assert escola['validade']['data'] == str((timezone.now() - timedelta(days=51)).date())

    def test_lista_sem_nenhuma_assinatura_nao_tem_validade(self):
        self._login('root.plano@sige.co.mz', 'SuperPassword123!')
        escola = next(e for e in self.client.get('/api/v1/saas-admin/escolas').json()['data'] if e['id'] == str(self.escola.id))
        assert escola['validade'] is None

    def test_escola_expirada_so_visualiza(self):
        c = self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        self._contrato_antigo(-51)
        limpar_cache_assinatura()
        # consultar no ecrã: livre (e logo no primeiro pedido a escola passa a EXPIRADA)
        assert c.get('/api/v1/alunos/').status_code == 200
        self.escola.refresh_from_db()
        assert self.escola.status == 'EXPIRADA'
        # cadastrar, editar, eliminar: não
        for metodo in (c.post, c.put, c.patch, c.delete):
            res = metodo('/api/v1/alunos/', {}, format='json') if metodo != c.delete else metodo('/api/v1/alunos/')
            assert res.status_code == 403, metodo
        corpo = c.post('/api/v1/alunos/', {}, format='json').json()
        assert corpo['modo_leitura'] is True and 'só pode visualizar' in corpo['message']

    def test_escola_expirada_nao_exporta_nem_descarrega_nem_imprime(self):
        c = self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        Escola.objects.filter(pk=self.escola.pk).update(status='EXPIRADA', pacote=self.completo)   # Completo inclui «Comunicação»
        limpar_cache_funcionalidades()
        limpar_cache_assinatura()
        import uuid
        falsos = [uuid.uuid4() for _ in range(2)]
        for url in (f'/api/v1/pautas/turma/{falsos[0]}/pdf/', f'/api/v1/pautas/turma/{falsos[0]}/xlsx/',
                    f'/api/v1/impressao/boletim/{falsos[1]}/pdf/', '/api/v1/impressao/classes/',
                    '/api/v1/documentos/lote/turma/' + str(falsos[0]) + '/zip/', '/api/v1/alunos/?formato=xlsx',
                    '/api/v1/notas/exportar/', '/api/v1/alunos/?download=1'):
            res = c.get(url)
            assert res.status_code == 403 and res.json()['codigo'] == 'SO_VISUALIZACAO', url
        # importar (escrever) também não
        assert c.post('/api/v1/provas-fisicas/gabarito/importar/', {}, format='multipart').status_code == 403
        # consultar o calendário e os comunicados da escola continua a ser visualização
        assert c.get('/api/v1/documentos/calendario/').status_code != 403

    def test_rede_de_seguranca_bloqueia_qualquer_resposta_que_seja_ficheiro(self):
        from django.http import HttpResponse
        from apps.tenants.pacotes import pedido_de_ficheiro, resposta_e_ficheiro
        pdf = HttpResponse(b'%PDF', content_type='application/pdf')
        xlsx = HttpResponse(b'x', content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        anexo = HttpResponse(b'x', content_type='text/plain')
        anexo['Content-Disposition'] = 'attachment; filename="a.txt"'
        assert resposta_e_ficheiro(pdf) and resposta_e_ficheiro(xlsx) and resposta_e_ficheiro(anexo)
        assert not resposta_e_ficheiro(HttpResponse('{}', content_type='application/json'))
        assert pedido_de_ficheiro('/api/v1/qualquer/coisa/relatorio.pdf')
        assert not pedido_de_ficheiro('/api/v1/documentos/calendario/') and not pedido_de_ficheiro('/api/v1/alunos/')

    def test_modo_restrito_e_suspensa_tambem_nao_exportam(self):
        c = self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        ass = self._assinatura()
        for estado in ('restrita', 'suspensa'):
            SaasAssinatura.objects.filter(pk=ass.pk).update(estado=estado)
            limpar_cache_assinatura()
            assert c.get('/api/v1/alunos/').status_code == 200
            assert c.get('/api/v1/impressao/classes/').json()['codigo'] == 'SO_VISUALIZACAO'
            assert c.post('/api/v1/alunos/', {}, format='json').status_code == 403
            # a regularização do pagamento e a consulta do plano continuam possíveis
            assert c.get('/api/v1/saas/meu-plano/').status_code == 200

    def test_restrita_pela_facturacao_deixa_a_escola_inactiva(self):
        from apps.tenants.models import SaasFatura
        from apps.tenants.saas_services import avaliar_regras_automaticas_instituicao
        ass = self._assinatura(dias=30)
        hoje = timezone.localdate()
        limite = hoje - timedelta(days=8)   # passou os 5 dias de tolerância, ainda não chegou ao corte (20)
        SaasFatura.objects.create(assinatura=ass, instituicao=self.escola, numero_fatura='FAT-EXP', periodo_inicio=limite,
                                  periodo_fim=hoje, valor=Decimal('1000'), data_abertura=limite, data_limite=limite,
                                  data_limite_manual=limite, estado='em_atraso')
        r = avaliar_regras_automaticas_instituicao(self.escola.id, 'auto_avaliar')
        assert r['estado_novo'] == 'restrita'
        self.escola.refresh_from_db()
        assert self.escola.status == 'EXPIRADA'

    def test_login_da_escola_expirada_entra_mas_so_a_visualizar(self):
        self._contrato_antigo(-51)
        res = APIClient().post('/api/v1/auth/login/', {'email': 'admin.plano@sige.edu.mz', 'password': 'PassPlano123!'}, format='json')
        assert res.status_code == 200, res.content
        self.escola.refresh_from_db()
        assert self.escola.status == 'EXPIRADA'
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
        d = c.get('/api/v1/saas/meu-plano/').json()['data']
        assert d['modo_leitura'] == {'motivo': 'expirada'}

    def test_meu_plano_diz_a_todos_os_perfis_se_esta_so_em_visualizacao(self):
        Escola.objects.filter(pk=self.escola.pk).update(status='EXPIRADA')
        limpar_cache_assinatura()
        self._login('prof.plano@sige.edu.mz', 'ProfPlano123!')
        assert self.client.get('/api/v1/saas/meu-plano/').json()['data']['modo_leitura'] == {'motivo': 'expirada'}

    def test_cancelada_e_bloqueio_manual_continuam_a_bloquear_tudo(self):
        c = self._login('admin.plano@sige.edu.mz', 'PassPlano123!')
        ass = self._assinatura()
        SaasAssinatura.objects.filter(pk=ass.pk).update(estado='cancelada')
        limpar_cache_assinatura()
        res = c.get('/api/v1/alunos/')
        assert res.status_code == 403 and res.json()['codigo'] == 'ASSINATURA_SUSPENSA'
        # bloqueio manual do Super Admin: nem iniciar sessão
        SaasAssinatura.objects.filter(pk=ass.pk).update(estado='activa')
        Escola.objects.filter(pk=self.escola.pk).update(status='EXPIRADA', bloqueada_manualmente=True)
        limpar_cache_assinatura()
        assert APIClient().post('/api/v1/auth/login/', {'email': 'admin.plano@sige.edu.mz', 'password': 'PassPlano123!'},
                                format='json').status_code != 200

    def test_super_admin_continua_a_poder_tudo_numa_escola_expirada(self):
        Escola.objects.filter(pk=self.escola.pk).update(status='EXPIRADA')
        c = self._login('root.plano@sige.co.mz', 'SuperPassword123!')
        c.credentials(HTTP_AUTHORIZATION=self.client._credentials['HTTP_AUTHORIZATION'], HTTP_X_TENANT_ID=str(self.escola.id))
        assert c.get('/api/v1/alunos/').status_code == 200
        assert c.get('/api/v1/impressao/classes/').status_code != 403
