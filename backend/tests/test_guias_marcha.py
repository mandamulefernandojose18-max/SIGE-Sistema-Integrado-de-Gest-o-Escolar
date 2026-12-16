"""Guias de Marcha: só a Secretaria emite; PDF com 1 a 6 guias por página e assinatura só da Chefe da Secretaria."""
import io

import pytest
from pypdf import PdfReader
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.tenants.models import Escola

URL = '/api/v1/escola-admin/guias-marcha'
PDF = f'{URL}/pdf?carimbo=nao'


@pytest.fixture
def cenario(db):
    a = Escola.objects.create(nome='Escola A Teste', nif_cnpj='NUIT_GM_A', email='a.gm@sige.mz', status='ATIVA',
                              distrito='Massinga', provincia='Inhambane')
    b = Escola.objects.create(nome='Escola B Teste', nif_cnpj='NUIT_GM_B', email='b.gm@sige.mz', status='ATIVA')

    def conta(role, escola, email, nome, **extra):
        u = Usuario.objects.create_user(email=email, password='SchoolPass2026!', role=role, nome=nome, escola=escola, **extra)
        c = APIClient()
        c.force_authenticate(u)
        return u, c

    chefe, c_chefe = conta('CHEFE_SECRETARIA', a, 'chefe.gm@sige.mz', 'Chefe Teste Um', genero='F', categoria='Técnico')
    secr, c_secr = conta('SECRETARIA', a, 'secr.gm@sige.mz', 'Tecnico Teste Dois', genero='M', funcao='Administrativo')
    _, c_dir = conta('DIRECTOR_ESCOLA', a, 'dir.gm@sige.mz', 'Director Teste Tres')
    outro, _ = conta('SECRETARIA', b, 'secr.b.gm@sige.mz', 'Funcionario Escola B')
    return {'a': a, 'chefe': chefe, 'secr': secr, 'outro': outro,
            'c_chefe': c_chefe, 'c_secr': c_secr, 'c_dir': c_dir}


def _ler(resposta):
    leitor = PdfReader(io.BytesIO(resposta.content))
    return leitor, ' '.join(p.extract_text() for p in leitor.pages)


@pytest.mark.django_db
class TestGuiasMarcha:
    def test_so_a_secretaria(self, cenario):
        assert cenario['c_dir'].get(URL).status_code == 403
        assert cenario['c_dir'].post(PDF, {'tipo': 'FERIAS', 'todos': True}, format='json').status_code == 403
        r = cenario['c_secr'].get(URL)
        assert r.status_code == 200 and r.data['chefe_nome'] == 'Chefe Teste Um'
        nomes = {f['nome'] for f in r.data['funcionarios']}
        assert 'Tecnico Teste Dois' in nomes and 'Funcionario Escola B' not in nomes

    @pytest.mark.parametrize('por_pagina,paginas', [(1, 3), (2, 2), (3, 1), (4, 1), (6, 1)])
    def test_guias_por_pagina(self, cenario, por_pagina, paginas):
        r = cenario['c_chefe'].post(PDF, {'tipo': 'FERIAS', 'todos': True, 'por_pagina': por_pagina,
                                          'destino': 'Cidade de Maxixe', 'data_partida': '2026-12-20',
                                          'data_regresso': '2027-01-20', 'numero_inicial': '7'}, format='json')
        assert r.status_code == 200, r.content[:300]
        leitor, texto = _ler(r)
        texto = ' '.join(texto.split())
        assert len(leitor.pages) == paginas
        assert texto.count('Guia de Marcha nº') == 3 and '/EAT/0007/' in texto and '/EAT/0009/' in texto
        assert texto.count('A Chefe da secretaria') == 3 and texto.count('=Técnico=') == 3
        assert 'Segue em gozo de licença anual, o senhor (a)' in texto and '20/12/2026' in texto
        assert 'O Director' not in texto

    def test_categoria_de_quem_assina_e_registada_na_direccao(self, cenario):
        c = cenario['c_dir']
        url = f"/api/v1/escola-admin/direccao/{cenario['chefe'].id}"
        r = c.patch(url, {'nome': 'Chefe Teste Um', 'cargo': 'CHEFE_SECRETARIA', 'categoria': 'Assistente Técnico'}, format='json')
        assert r.status_code == 200 and r.data['data']['categoria'] == 'Assistente Técnico'
        # um pedido sem o campo não apaga a categoria
        assert c.patch(url, {'nome': 'Chefe Teste Um', 'cargo': 'CHEFE_SECRETARIA'}, format='json').data['data']['categoria'] == 'Assistente Técnico'
        assert cenario['c_secr'].get(URL).data['chefe_categoria'] == 'Assistente Técnico'

    def test_funcionario_escolhido_e_isolamento(self, cenario):
        c = cenario['c_secr']
        r = c.post(PDF, {'tipo': 'ORIENTACAO', 'funcionarios': [str(cenario['secr'].id)]}, format='json')
        assert r.status_code == 200
        _, texto = _ler(r)
        assert 'Tecnico Teste Dois' in texto and 'Director Teste Tres' not in texto
        r = c.post(PDF, {'tipo': 'ORIENTACAO', 'funcionarios': [str(cenario['outro'].id)]}, format='json')
        assert r.status_code == 400

    def test_validacoes_e_carimbo(self, cenario):
        c = cenario['c_secr']
        for corpo in ({'todos': True}, {'tipo': 'OUTRO', 'todos': True}, {'tipo': 'FERIAS'},
                      {'tipo': 'FERIAS', 'todos': True, 'por_pagina': 5},
                      {'tipo': 'FERIAS', 'todos': True, 'data_partida': '2027-01-02', 'data_regresso': '2027-01-01'}):
            assert c.post(PDF, corpo, format='json').status_code == 400, corpo
        sem = c.post(f'{URL}/pdf', {'tipo': 'FERIAS', 'todos': True}, format='json')
        assert sem.status_code == 409 and sem.json()['requer_decisao_carimbo'] is True

    @pytest.mark.parametrize('nivel', ['IMAGEM', 'SELO'])
    @pytest.mark.parametrize('por_pagina', [1, 6])
    def test_com_carimbo(self, cenario, nivel, por_pagina):
        cenario['a'].carimbo_nivel = nivel
        cenario['a'].save()
        r = cenario['c_chefe'].post(f'{URL}/pdf?carimbo=sim', {'tipo': 'SERVICO', 'todos': True,
                                                              'por_pagina': por_pagina}, format='json')
        assert r.status_code == 200, r.content[:300]
        _, texto = _ler(r)
        assert ('SEL-' in texto) == (nivel == 'SELO')

    def test_texto_longo_cabe(self, cenario):
        longo = 'palavra muito comprida ' * 20
        r = cenario['c_secr'].post(PDF, {'tipo': 'OUTRO', 'finalidade': longo, 'observacoes': longo, 'destino': longo,
                                         'todos': True, 'por_pagina': 6}, format='json')
        assert r.status_code == 200 and len(PdfReader(io.BytesIO(r.content)).pages) == 1
