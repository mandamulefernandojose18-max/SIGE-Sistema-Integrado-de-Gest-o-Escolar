"""Guardar uma turma não apaga a Secção / Área que cada aluno já tem."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.tenants.models import Escola
from apps.turmas.models import Turma


@pytest.mark.django_db
def test_guardar_turma_mantem_a_area_dos_alunos():
    escola = Escola.objects.create(nome='Escola Area', nif_cnpj='NIF_AREA', email='area@sige.mz', status='ATIVA')
    u = Usuario.objects.create_user(email='adm.area@sige.mz', password='SchoolPass2026!', role='ADMIN_ESCOLA', nome='Adm', escola=escola)
    c = APIClient()
    c.force_authenticate(u)
    turma = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='11ª Classe', ano_letivo='2026', area='Geral')
    aluno = Aluno.objects.create(escola=escola, turma=turma, matricula='x', nome='Joao', apelido='Silva', genero='M',
                                 data_nascimento='2009-01-01', ano_ingresso='2026', classe='11ª Classe',
                                 area='Ciências com Biologia')
    url = f'/api/v1/escola-admin/turmas/{turma.id}'

    r = c.put(url, {'capacidade_maxima': 40, 'area': 'Geral'}, format='json')
    assert r.status_code == 200, r.data
    aluno.refresh_from_db()
    assert aluno.area == 'Ciências com Biologia'          # turma geral não apaga a área do aluno

    r = c.put(url, {'area': 'Letras com História'}, format='json')
    assert r.status_code == 200, r.data
    aluno.refresh_from_db()
    assert aluno.area == 'Letras com História'            # mudar a área da turma para uma específica continua a aplicar-se
