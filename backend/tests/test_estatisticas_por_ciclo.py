"""Mapas estatísticos por ciclo (1.º, 2.º) e geral (engloba os 2 Ciclos): 03/03 da escola e Aproveitamento Pedagógico."""
import datetime
import io

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.tenants.models import Escola
from apps.turmas.models import Turma

pytestmark = pytest.mark.django_db
ANO = '2026'


def _logo_png():
    import base64
    from PIL import Image
    b = io.BytesIO()
    Image.new('RGB', (20, 20), (30, 58, 138)).save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


def _escola(nuit):
    return Escola.objects.create(nome=f'Escola {nuit}', nif_cnpj=nuit, email=f'{nuit.lower()}@sige.mz', status='ATIVA',
                                 usar_emblema_nacional=False, logo_base64=_logo_png())


def _turma(escola, nome, classe, area='Geral'):
    return Turma.objects.create(escola=escola, nome=nome, grau_ano=classe, area=area, ano_letivo=ANO)


_seq = {'n': 0}


def _aluno(escola, turma, genero):
    _seq['n'] += 1
    return Aluno.objects.create(escola=escola, turma=turma, classe=turma.grau_ano, nome=f'Aluno {_seq["n"]}',
                                matricula=f'C{_seq["n"]:05d}', data_nascimento=datetime.date(2010, 1, 1), genero=genero)


def _cliente(escola):
    user = Usuario.objects.create_user(email=f'dir.{escola.nif_cnpj.lower()}@sige.mz', password='x', role='ADMIN_ESCOLA',
                                       escola=escola)
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def duas_ciclos():
    esc = _escola('NUIT_C2')
    t8 = _turma(esc, 'A', '8ª Classe')
    t11 = _turma(esc, 'A', '11ª Classe', area='Ciências')
    _aluno(esc, t8, 'M'); _aluno(esc, t8, 'F')
    _aluno(esc, t11, 'F')
    return esc, _cliente(esc)


@pytest.fixture
def so_um_ciclo():
    esc = _escola('NUIT_C1')
    _turma(esc, 'A', '8ª Classe')
    return esc, _cliente(esc)


class TestAproveitamentoPorCiclo:
    URL = '/api/v1/pautas/estatisticas-gerais'

    def _get(self, c, **q):
        qs = '&'.join(f'{k}={v}' for k, v in q.items())
        res = c.get(f'{self.URL}?anoLetivo={ANO}&{qs}')
        assert res.status_code == 200, res.content
        return res.json()['data']

    def test_geral_engloba_os_dois_ciclos(self, duas_ciclos):
        _, c = duas_ciclos
        d = self._get(c)
        assert d['ciclo'] == 'GERAL' and d['ciclosDisponiveis'] == [1, 2]
        assert {t['grau_ano'] for t in d['porTurma']} == {'8ª Classe', '11ª Classe'}
        assert d['geralEscola']['inscritos']['total'] == 3
        assert 'Geral' in d['cicloRotulo']

    def test_cada_ciclo_so_traz_as_suas_classes(self, duas_ciclos):
        _, c = duas_ciclos
        d1, d2 = self._get(c, ciclo=1), self._get(c, ciclo=2)
        assert [t['grau_ano'] for t in d1['porTurma']] == ['8ª Classe'] and d1['geralEscola']['inscritos']['total'] == 2
        assert [t['grau_ano'] for t in d2['porTurma']] == ['11ª Classe'] and d2['geralEscola']['inscritos']['total'] == 1
        assert d1['cicloRotulo'] == '1.º Ciclo' and d2['cicloRotulo'] == '2.º Ciclo'
        # a soma dos ciclos é o geral
        geral = self._get(c)['geralEscola']['inscritos']['total']
        assert d1['geralEscola']['inscritos']['total'] + d2['geralEscola']['inscritos']['total'] == geral

    def test_escola_de_um_so_ciclo_nao_mostra_rotulo_de_ciclo(self, so_um_ciclo):
        _, c = so_um_ciclo
        d = self._get(c)
        assert d['ciclosDisponiveis'] == [1] and d['cicloRotulo'] == ''

    def test_pdf_e_excel_por_ciclo(self, duas_ciclos):
        _, c = duas_ciclos
        for fmt, tipo in (('pdf', b'%PDF'), ('xlsx', b'PK')):
            res = c.get(f'{self.URL}/{fmt}?anoLetivo={ANO}&ciclo=2&carimbo=nao')
            assert res.status_code == 200 and res.content.startswith(tipo)
            assert 'Ciclo2' in res['Content-Disposition']
        res = c.get(f'{self.URL}/xlsx?anoLetivo={ANO}&ciclo=2&carimbo=nao')
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(res.content)).active
        assert '2.º CICLO' in ws['A2'].value


class TestInicioAnoEscolaPorCiclo:
    URL = '/api/v1/alunos/estatistica-inicio-ano/escola'

    def _get(self, c, **q):
        qs = '&'.join(f'{k}={v}' for k, v in q.items())
        res = c.get(f'{self.URL}?ano={ANO}&{qs}')
        assert res.status_code == 200, res.content
        return res.json()['data']

    def test_por_omissao_traz_1_2_e_geral(self, duas_ciclos):
        _, c = duas_ciclos
        d = self._get(c)
        assert [g['chave'] for g in d['grupos']] == ['CICLO1', 'CICLO2', 'GERAL']
        assert d['ciclosDisponiveis'] == [1, 2]
        por = {g['chave']: g['mapa']['matriculados']['t'] for g in d['grupos']}
        assert por == {'CICLO1': 2, 'CICLO2': 1, 'GERAL': 3}

    @pytest.mark.parametrize('pedido,chave', [('CICLO1', 'CICLO1'), ('1', 'CICLO1'), ('CICLO2', 'CICLO2'), ('GERAL', 'GERAL')])
    def test_um_so_mapa(self, duas_ciclos, pedido, chave):
        _, c = duas_ciclos
        d = self._get(c, ciclo=pedido)
        assert [g['chave'] for g in d['grupos']] == [chave] and len(d['paginas']) == 1

    def test_pdf_de_um_ciclo(self, duas_ciclos):
        _, c = duas_ciclos
        res = c.get(f'{self.URL}/pdf?ano={ANO}&ciclo=CICLO1&carimbo=nao')
        assert res.status_code == 200 and res.content.startswith(b'%PDF')
        assert '1_Ciclo' in res['Content-Disposition']
