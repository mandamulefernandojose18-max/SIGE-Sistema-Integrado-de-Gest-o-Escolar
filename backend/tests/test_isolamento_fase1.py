"""Fase 1 do reforço de isolamento: SMS por turma, plano da escola, credenciais e conta sem escola."""
import json

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma

SENHA = 'IsoPassword123!'


def _cliente(email):
    c = APIClient()
    r = c.post('/api/v1/auth/login/', {'email': email, 'password': SENHA}, format='json')
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")
    return c


@pytest.mark.django_db
class TestIsolamentoFase1:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_ISO', preco=1500, duracao_dias=30)
        self.a = Escola.objects.create(nome='Escola A', nif_cnpj='NIF_ISO_A', email='a@iso.mz', status='ATIVA', plano=plano)
        self.plano = plano
        self.b = Escola.objects.create(nome='Escola B', nif_cnpj='NIF_ISO_B', email='b@iso.mz', status='ATIVA', plano=plano)
        Usuario.objects.create_user(email='dir@a.mz', password=SENHA, role='DIRECTOR_ESCOLA', escola=self.a)
        Usuario.objects.create_user(email='sec@a.mz', password=SENHA, role='SECRETARIA', escola=self.a)
        self.turma_b = Turma.objects.create(escola=self.b, nome='10ª B', grau_ano='10ª Classe', ano_letivo='2026')
        self.aluno_b = Aluno.objects.create(escola=self.b, turma=self.turma_b, matricula='B001', nome='Aluno',
                                            apelido='Da B', data_nascimento='2009-03-15', genero='F',
                                            contato_responsavel='841234567')

    def test_sms_por_turma_nao_chega_a_outra_escola(self):
        c = _cliente('dir@a.mz')
        r = c.post('/api/v1/ferramentas/sms/enviar/', data=json.dumps({
            'modo': 'TURMA', 'turma_id': str(self.turma_b.id), 'mensagem': 'Aviso'}), content_type='application/json')
        assert r.status_code == 400  # nenhum destinatário: a turma é de outra escola
        assert 'Aluno Da B' not in r.content.decode()

    def test_escola_nao_altera_o_proprio_plano(self):
        c = _cliente('dir@a.mz')
        outro = Plano.objects.create(nome='PLANO_OUTRO', preco=1, duracao_dias=30)
        r = c.put('/api/v1/escola-admin/info', {'nome': 'Escola A Renomeada', 'plano': str(outro.pk),
                                                 'status': 'SUSPENSA', 'bloqueada_manualmente': True}, format='json')
        assert r.status_code == 200
        self.a.refresh_from_db()
        assert self.a.nome == 'Escola A Renomeada'  # campos normais continuam editáveis
        assert self.a.plano_id == self.plano.pk
        assert self.a.status == 'ATIVA'
        assert self.a.bloqueada_manualmente is False

    def test_secretaria_nao_le_credenciais(self):
        assert _cliente('sec@a.mz').get('/api/v1/escola-admin/usuarios-credenciais').status_code == 403

    def test_direccao_le_credenciais(self):
        assert _cliente('dir@a.mz').get('/api/v1/escola-admin/usuarios-credenciais').status_code == 200

    def test_conta_sem_escola_nao_obtem_documentos(self):
        u = Usuario.objects.create_user(email='sem@escola.mz', password=SENHA, role='SECRETARIA')
        c = APIClient()
        c.force_authenticate(u)
        r = c.get(f'/api/v1/impressao/boletim/{self.aluno_b.id}/pdf')
        assert r.status_code == 403
