"""Numeração dos documentos de cobrança: REC-AAAA-NNNNN (recibo, só depois de pago) e GC-AAAA-NNNNN (guia de cobrança)."""
import re
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from tests.contas_teste import configurar_formas
from apps.accounts.models import Usuario
from apps.tenants.models import Escola
from apps.turmas.models import Turma
from apps.alunos.models import Aluno
from apps.pagamentos.models import Pagamento
from apps.pagamentos.numeracao import reservar_numeros, proximo_numero, numero_do_documento

ANO = timezone.now().year
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-')


def nova_escola(sufixo):
    escola = Escola.objects.create(nome=f'Escola {sufixo}', nif_cnpj=f'NIF_{sufixo}', email=f'{sufixo.lower()}@sige.edu.mz',
                                   status='ATIVA', ano_letivo_ativo=str(ANO))
    configurar_formas(escola)
    return escola


@pytest.mark.django_db
class TestNumeracaoDocumentos:
    def setup_method(self):
        self.escola = nova_escola('A')
        self.outra = nova_escola('B')
        self.turma = Turma.objects.create(escola=self.escola, nome='10A', grau_ano='10ª Classe', ano_letivo=str(ANO))
        self.alunos = [Aluno.objects.create(escola=self.escola, turma=self.turma, matricula=f'M{i}', nome=f'Aluno {i}',
                                            data_nascimento='2009-01-01', genero='M') for i in range(3)]
        Usuario.objects.create_user(email='admin.a@sige.edu.mz', password='PassA123!', role='ADMIN_ESCOLA', escola=self.escola)
        self.client = APIClient()
        r = self.client.post('/api/v1/auth/login/', {'email': 'admin.a@sige.edu.mz', 'password': 'PassA123!'}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")

    def cobranca(self, aluno, ref, **extra):
        return Pagamento.objects.create(escola=self.escola, aluno=aluno, descricao=f'Propina {ref}', mes_referencia=ref,
                                        valor=1500, status='PENDENTE', data_vencimento=timezone.now(), **extra)

    def liquidar(self, pag):
        return self.client.post(f'/api/v1/pagamentos/{pag.id}/liquidar/', {'valor_pago': 1500, 'metodo_pagamento': 'NUMERARIO'}, format='json')

    def test_recibos_seguidos_por_escola_e_ano_sem_repetir(self):
        pagos = []
        for i, ref in enumerate(('2026-01', '2026-02', '2026-03')):
            p = self.cobranca(self.alunos[0], ref)
            assert self.liquidar(p).status_code == 200
            p.refresh_from_db()
            pagos.append(p.recibo_numero)
        assert pagos == [f'REC-{ANO}-00001', f'REC-{ANO}-00002', f'REC-{ANO}-00003']

    def test_cada_escola_numera_de_1_em_diante(self):
        assert proximo_numero(self.escola, 'REC') == f'REC-{ANO}-00001'
        assert proximo_numero(self.escola, 'REC') == f'REC-{ANO}-00002'
        assert proximo_numero(self.outra, 'REC') == f'REC-{ANO}-00001'
        assert proximo_numero(self.escola, 'REC', ano=2099) == 'REC-2099-00001'

    def test_continua_depois_dos_numeros_ja_emitidos(self):
        antigo = self.cobranca(self.alunos[1], '2026-01')
        Pagamento.objects.filter(pk=antigo.pk).update(status='PAGO', recibo_numero=f'REC-{ANO}-00041', valor_pago=1500)
        assert proximo_numero(self.escola, 'REC') == f'REC-{ANO}-00042'

    def test_reserva_em_bloco_devolve_numeros_seguidos(self):
        assert reservar_numeros(self.escola, 'GC', 3) == [f'GC-{ANO}-00001', f'GC-{ANO}-00002', f'GC-{ANO}-00003']
        assert reservar_numeros(self.escola, 'GC', 2) == [f'GC-{ANO}-00004', f'GC-{ANO}-00005']
        assert reservar_numeros(self.escola, 'GC', 0) == []

    def test_geracao_em_lote_da_a_cada_cobranca_a_sua_guia(self):
        res = self.client.post('/api/v1/pagamentos/gerar-turma/', {'mes_referencia': f'MATRIC-{ANO}', 'valor': 500,
                               'data_vencimento': f'{ANO}-12-20', 'descricao': 'Taxa de Matrícula'}, format='json')
        assert res.status_code == 200, res.data
        guias = sorted(Pagamento.objects.filter(escola=self.escola).values_list('guia_numero', flat=True))
        assert guias == [f'GC-{ANO}-0000{i}' for i in (1, 2, 3)]
        assert not Pagamento.objects.filter(escola=self.escola).exclude(recibo_numero__isnull=True).exists(), 'por pagar: sem recibo'

    def test_cobranca_individual_nasce_com_guia(self):
        res = self.client.post('/api/v1/pagamentos/', {'aluno_id': str(self.alunos[0].id), 'descricao': 'Propina', 'mes_referencia': '2026-05',
                               'valor': 1500, 'data_vencimento': f'{ANO}-05-10T00:00:00Z'}, format='json')
        assert res.status_code == 201, res.data
        assert res.data['data']['guia_numero'] == f'GC-{ANO}-00001'

    def test_numeros_nao_se_alteram_pela_api(self):
        p = self.cobranca(self.alunos[0], '2026-06')
        garantida = numero_do_documento(p)[1]
        res = self.client.patch(f'/api/v1/pagamentos/{p.id}/', {'recibo_numero': 'REC-FALSO', 'guia_numero': 'GC-FALSA'}, format='json')
        p.refresh_from_db()
        assert p.recibo_numero in (None, '') and p.guia_numero == garantida, res.data

    def test_cobranca_antiga_sem_guia_recebe_uma_estavel(self):
        p = self.cobranca(self.alunos[0], '2026-07')
        assert p.guia_numero == ''
        rotulo, numero = numero_do_documento(p)
        assert rotulo == 'Guia de cobrança' and numero == f'GC-{ANO}-00001'
        p2 = Pagamento.objects.get(pk=p.pk)
        assert numero_do_documento(p2) == (rotulo, numero), 'não muda de cada vez que se imprime'

    def test_documento_por_pagar_mostra_guia_e_nunca_o_identificador(self):
        p = self.cobranca(self.alunos[0], '2026-08')
        d = self.client.get(f'/api/v1/impressao/recibo/{p.id}/').json()['data']
        assert d['numero'].startswith('GC-') and d['rotulo_numero'] == 'Guia de cobrança'
        assert d['pagamento']['guia_numero'] == d['numero'] and d['pagamento']['recibo_numero'] == ''
        assert not UUID.search(d['numero'])

    def test_documento_pago_mostra_recibo(self):
        p = self.cobranca(self.alunos[0], '2026-09')
        assert self.liquidar(p).status_code == 200
        d = self.client.get(f'/api/v1/impressao/recibo/{p.id}/').json()['data']
        assert d['numero'] == f'REC-{ANO}-00001' and d['rotulo_numero'] == 'Recibo'
        assert d['pagamento']['recibo_numero'] == d['numero'] and d['pagamento']['guia_numero'] == ''

    def test_pdf_e_word_por_pagar_dizem_guia_de_cobranca(self):
        import io
        import docx
        from apps.documentos.services.docx_service import gerar_recibo_docx
        p = self.cobranca(self.alunos[0], '2026-10')
        d = docx.Document(io.BytesIO(gerar_recibo_docx(p, self.escola)))
        texto = ' '.join([x.text for x in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])
        assert 'GUIA DE COBRANÇA (NÃO PAGO)' in texto and f'GC-{ANO}-' in texto and 'Nº da Guia:' in texto
        assert not UUID.search(texto) and 'REC-' not in texto

    def test_liquidacao_que_falha_nao_gasta_numero(self):
        p = self.cobranca(self.alunos[0], '2026-11')
        assert self.client.post(f'/api/v1/pagamentos/{p.id}/liquidar/', {'valor_pago': -5, 'metodo_pagamento': 'NUMERARIO'}, format='json').status_code == 400
        assert proximo_numero(self.escola, 'REC') == f'REC-{ANO}-00001'
