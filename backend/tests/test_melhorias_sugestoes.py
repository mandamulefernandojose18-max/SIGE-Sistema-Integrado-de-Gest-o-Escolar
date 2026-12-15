"""Melhorias pedidas no documento «Sugestões de melhoria SIGe»: médias, recibo, tabelas Excel, rodapé."""
import io
import pytest
from rest_framework.test import APIClient
from openpyxl import load_workbook

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from apps.documentos.services.regras_medias import (
    media_final_trimestral, media_global_completa,
)
from apps.documentos.services.emissao import texto_documento_processado


def test_media_final_so_com_tres_trimestres():
    assert media_final_trimestral(10, 12, None) is None
    assert media_final_trimestral(None, None, None) is None
    assert media_final_trimestral(10, 12, 14) == 12


def test_media_global_so_com_todas_as_disciplinas():
    assert media_global_completa([12, None]) is None
    assert media_global_completa([]) is None
    assert media_global_completa([12, 14]) == 13


def test_rodape_processado_por_computador_com_segundos():
    import re
    assert re.search(r'Documento processado por computador em \d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}$',
                     texto_documento_processado())


@pytest.mark.django_db
class TestEndpointsMelhorias:
    def setup_method(self):
        self.client = APIClient()
        plano = Plano.objects.create(nome='PLANO_MELH', preco=1500, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola Secundária de Teste Real', nif_cnpj='99887766',
                                            email='melh@escola.mz', status='ATIVA', plano=plano)
        Usuario.objects.create_user(email='admin.melh@escola.mz', password='MelhPass123!', role='ADMIN_ESCOLA', escola=self.escola)
        self.turma = Turma.objects.create(escola=self.escola, nome='10ª A', grau_ano='10ª Classe', ano_letivo='2026')
        self.aluno = Aluno.objects.create(escola=self.escola, turma=self.turma, matricula='2026777',
                                          nome='Aluno Sem Pagamento', data_nascimento='2009-03-15', genero='M')
        r = self.client.post('/api/v1/auth/login/', {'email': 'admin.melh@escola.mz', 'password': 'MelhPass123!'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")

    def test_exportar_tabela_xlsx_abre_e_usa_nome_real_da_escola(self):
        res = self.client.post('/api/v1/impressao/exportar-tabela/xlsx/', {
            'titulo': 'Mapa Geral das Turmas', 'cabecalhos': ['Turma', 'Alunos'], 'linhas': [['10ª A', 30]],
        }, format='json')
        assert res.status_code == 200
        wb = load_workbook(io.BytesIO(res.content))
        textos = ' '.join(str(c.value) for row in wb.active.iter_rows() for c in row if c.value is not None)
        assert 'ESCOLA SECUNDÁRIA DE TESTE REAL' in textos.upper()
        assert 'Documento processado por computador' in textos
        assert 'ESCOLA SECUNDÁRIA GERAL' not in textos.upper()

    def test_exportar_tabela_xlsx_exige_autenticacao(self):
        assert APIClient().post('/api/v1/impressao/exportar-tabela/xlsx/', {}, format='json').status_code in (401, 403)

    def test_recibo_sem_pagamento_nao_gera_boletim(self):
        res = self.client.get(f'/api/v1/impressao/recibo/{self.aluno.id}/pdf/')
        assert res.status_code in (404, 400)
        assert res.get('Content-Type', '') != 'application/pdf'


def test_novas_funcionalidades_bloqueaveis_por_plano():
    from apps.tenants.pacotes import funcionalidade_para_caminho, CHAVES_FUNCIONALIDADES
    assert funcionalidade_para_caminho('/api/v1/notas/provas-fisicas/') == 'correcao_provas'
    assert funcionalidade_para_caminho('/api/v1/documentos/folha-resposta/exame/') == 'folha_resposta'
    assert funcionalidade_para_caminho('/api/v1/assistente/chat/') == 'assistente'
    assert {'correcao_provas', 'folha_resposta', 'assistente'} <= set(CHAVES_FUNCIONALIDADES)



@pytest.mark.django_db
def test_painel_bloqueado_pelo_plano_so_afecta_o_perfil_sem_permissao():
    from apps.tenants.models import Pacote
    plano = Plano.objects.create(nome='PLANO_PAINEIS', preco=1500, duracao_dias=30)
    pacote = Pacote.objects.create(codigo='sem-professor', nome='Sem professor', preco_mensal=900, limite_alunos=100,
                                   limite_professores=10, funcionalidades=['painel_secretaria'])
    escola = Escola.objects.create(nome='Escola Paineis', nif_cnpj='55443322', email='pain@escola.mz',
                                   status='ATIVA', plano=plano, pacote=pacote)
    Usuario.objects.create_user(email='prof@escola.mz', password='ProfPass123!', role='PROFESSOR', escola=escola)
    Usuario.objects.create_user(email='dir@escola.mz', password='DirPass123!', role='ADMIN_ESCOLA', escola=escola)
    Usuario.objects.create_user(email='sec@escola.mz', password='SecPass123!', role='SECRETARIA', escola=escola)
    Usuario.objects.create_user(email='fin@escola.mz', password='FinPass123!', role='FINANCEIRO', escola=escola)

    def entrar(email, senha):
        c = APIClient()
        r = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
        assert r.status_code == 200
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")
        return c

    # Os painéis da Secretaria, do Pedagógico e do Professor estão SEMPRE incluídos (a escola nunca perde o acesso);
    # só o painel Financeiro (funcionalidade «financas») e o do Aluno («portal_aluno») dependem do plano.
    fin = entrar('fin@escola.mz', 'FinPass123!')
    res = fin.get('/api/v1/turmas/')
    assert res.status_code == 403 and res.json()['codigo'] == 'PAINEL_NAO_INCLUIDO'
    assert entrar('prof@escola.mz', 'ProfPass123!').get('/api/v1/turmas/').status_code != 403
    assert entrar('dir@escola.mz', 'DirPass123!').get('/api/v1/turmas/').status_code != 403
    assert entrar('sec@escola.mz', 'SecPass123!').get('/api/v1/turmas/').status_code != 403
