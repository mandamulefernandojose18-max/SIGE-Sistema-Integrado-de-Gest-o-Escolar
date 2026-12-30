import pytest
from rest_framework.test import APIClient
from django.utils import timezone
from apps.accounts.models import Usuario
from apps.tenants.models import Escola, Plano
from apps.turmas.models import Turma
from apps.alunos.models import Aluno
from apps.pagamentos.models import Pagamento
from apps.documentos.services.pdf_service import gerar_recibo_pdf
from apps.documentos.services.docx_service import gerar_recibo_docx
import io
import docx


@pytest.mark.django_db
class TestRecibosPagamentoStatus:
    def setup_method(self):
        self.client = APIClient()
        self.saas_plano = Plano.objects.create(nome='SAAS_PLANO_TESTE_RECIBO', preco=5000, duracao_dias=30)
        self.escola = Escola.objects.create(
            nome='Escola Secundária de Massinga',
            nif_cnpj='NUIT-99887766',
            provincia='Inhambane',
            distrito='Massinga',
            telefone='+258 84 123 4567',
            email='secretaria@massinga.edu.mz',
            status='ATIVA',
            plano=self.saas_plano
        )
        self.admin = Usuario.objects.create_user(
            email='admin.recibos@sige.mz', password='PassRec123!', role='ADMIN_ESCOLA', escola=self.escola
        )
        self.client.force_authenticate(user=self.admin)
        self.turma = Turma.objects.create(
            escola=self.escola,
            nome='10ª A',
            grau_ano='10ª',
            turno='DIURNO',
            sala='Sala 04'
        )
        self.aluno = Aluno.objects.create(
            escola=self.escola,
            turma=self.turma,
            matricula='MAT-2026-001',
            nome='Fernando',
            apelido='Mandamule',
            data_nascimento='2009-05-15',
            genero='M'
        )

        # 1. Pagamento NÃO PAGO (Pendente)
        self.pagamento_nao_pago = Pagamento.objects.create(
            escola=self.escola,
            aluno=self.aluno,
            descricao='Propina do Mês de Março 2026',
            mes_referencia='2026-03',
            valor=1500,
            valor_pago=0,
            status='PENDENTE',
            data_vencimento=timezone.now() + timezone.timedelta(days=10)
        )

        # 2. Pagamento PAGO (Liquidado)
        self.pagamento_pago = Pagamento.objects.create(
            escola=self.escola,
            aluno=self.aluno,
            descricao='Propina do Mês de Fevereiro 2026',
            mes_referencia='2026-02',
            valor=1500,
            valor_pago=1500,
            status='PAGO',
            metodo_pagamento='MPESA',
            data_vencimento=timezone.now() - timezone.timedelta(days=30),
            data_pagamento=timezone.now(),
            recibo_numero='REC-2026-00001'
        )

    def test_recibo_nao_pago_pdf(self):
        import re
        pdf_bytes = gerar_recibo_pdf(self.pagamento_nao_pago, self.escola)
        assert pdf_bytes is not None
        assert pdf_bytes.startswith(b'%PDF')
        num_paginas = len(re.findall(rb'/Type\s*/Page\b', pdf_bytes))
        assert num_paginas == 1, f"Recibo não pago deve ter exatamente 1 página (obtido: {num_paginas})"
        assert len(pdf_bytes) > 2000

    def test_recibo_pago_pdf(self):
        import re
        pdf_bytes = gerar_recibo_pdf(self.pagamento_pago, self.escola)
        assert pdf_bytes is not None
        assert pdf_bytes.startswith(b'%PDF')
        num_paginas = len(re.findall(rb'/Type\s*/Page\b', pdf_bytes))
        assert num_paginas == 1, f"Recibo pago deve ter exatamente 1 página (obtido: {num_paginas})"
        assert len(pdf_bytes) > 2000

    def test_recibo_com_dados_compridos_cabe_sempre_numa_so_pagina(self):
        """Descrição, nomes e designação da escola compridos não podem empurrar o recibo para uma 2.ª página."""
        import re
        self.escola.nome = 'Escola Secundária Geral Comunitária de Muito Longo Nome da Cidade de Massinga e Arredores'
        self.escola.save()
        aluno = Aluno.objects.create(
            escola=self.escola, turma=self.turma, matricula='MAT-2026-777', nome='Fernando José Manuel',
            apelido='Mandamule Cossa Sitoe Muianga', data_nascimento='2009-05-15', genero='M')
        descricoes = ['Taxa de Matrícula 2026 - 12ª Classe ' + 'descrição longa ' * 12, 'x' * 250]
        for i, desc in enumerate(descricoes):
            for estado, extra in (('PENDENTE', {}), ('PAGO', {'valor_pago': 123456789, 'data_pagamento': timezone.now(),
                                                              'metodo_pagamento': 'TRANSFERENCIA', 'recibo_numero': 'REC-2026-00042'})):
                pag = Pagamento.objects.create(
                    escola=self.escola, aluno=aluno, descricao=desc[:255], mes_referencia=f'2026-{i + 1:02d}-{estado[:2]}'[:20],
                    valor=123456789, status=estado, data_vencimento=timezone.now(), **extra)
                pdf = gerar_recibo_pdf(pag, self.escola)
                paginas = len(re.findall(rb'/Type\s*/Page\b', pdf))
                assert paginas == 1, f'{estado} / descrição {len(desc)} caracteres: {paginas} páginas'

    def test_recibo_normal_mantem_o_aspecto_padrao_sem_reduzir(self):
        """Com dados normais o recibo continua no modo padrão (12 pt): o modo denso só entra quando não couber."""
        from apps.documentos.services import pdf_service as ps
        els = ps.elementos_recibo_numa_pagina(self.pagamento_nao_pago, self.escola)
        assert any(type(e).__name__ == 'Paragraph' for e in els), 'modo padrão (Paragraph com 12 pt)'

    def test_recibo_nao_pago_docx(self):
        docx_bytes = gerar_recibo_docx(self.pagamento_nao_pago, self.escola)
        doc = docx.Document(io.BytesIO(docx_bytes))
        full_text = "\n".join([p.text for p in doc.paragraphs])
        for t in doc.tables:
            for row in t.rows:
                for cell in row.cells:
                    full_text += " " + cell.text

        assert "NÃO PAGO" in full_text
        assert "Aguardando Liquidação" in full_text
        assert "MASSINGA" in full_text.upper()
        assert "FERNANDO MANDAMULE" in full_text.upper()
        assert "Mil e quinhentos meticais" in full_text

    def test_recibo_pago_docx(self):
        docx_bytes = gerar_recibo_docx(self.pagamento_pago, self.escola)
        doc = docx.Document(io.BytesIO(docx_bytes))
        full_text = "\n".join([p.text for p in doc.paragraphs])
        for t in doc.tables:
            for row in t.rows:
                for cell in row.cells:
                    full_text += " " + cell.text

        assert "PAGO" in full_text
        assert "1500 MZN" in full_text
        assert "Mil e quinhentos meticais" in full_text
        assert "MPESA" in full_text

    def test_recibo_impressao_view_nao_pago(self):
        resp = self.client.get(f'/api/v1/impressao/recibo/{self.pagamento_nao_pago.id}/')
        assert resp.status_code == 200
        data = resp.json()['data']
        assert data['is_pago'] is False
        assert data['status'] == 'NÃO PAGO'
        assert data['status_badge'] == 'danger'
        assert data['valor_extenso'] == 'Mil e quinhentos meticais'
        assert data['pagamento']['valor_pago'] == '0.00'
        assert data['escola']['nome'] == 'Escola Secundária de Massinga'
        assert data['aluno']['matricula'] == self.aluno.matricula

    def test_recibo_impressao_view_pago(self):
        resp = self.client.get(f'/api/v1/impressao/recibo/{self.pagamento_pago.id}/')
        assert resp.status_code == 200
        data = resp.json()['data']
        assert data['is_pago'] is True
        assert data['status'] == 'PAGO'
        assert data['status_badge'] == 'success'
        assert float(data['pagamento']['valor_pago']) == 1500.0
        assert data['valor_extenso'] == 'Mil e quinhentos meticais'
        assert 'Mil e quinhentos meticais' in data['pagamento']['valor_com_extenso']
        assert data['pagamento']['metodo_pagamento'] == 'MPESA'
        assert data['pagamento']['metodo_pagamento'] == 'MPESA'

    def test_recibo_pdf_endpoint(self):
        resp_nao_pago = self.client.get(f'/api/v1/impressao/recibo/{self.pagamento_nao_pago.id}/pdf?carimbo=nao')
        assert resp_nao_pago.status_code == 200
        assert resp_nao_pago['Content-Type'] == 'application/pdf'
        assert resp_nao_pago.content.startswith(b'%PDF')

        resp_pago = self.client.get(f'/api/v1/impressao/recibo/{self.pagamento_pago.id}/pdf?carimbo=nao')
        assert resp_pago.status_code == 200
        assert resp_pago['Content-Type'] == 'application/pdf'
        assert resp_pago.content.startswith(b'%PDF')

    def test_aluno_me_pagamentos_e_recibo_pdf(self):
        """Valida que o aluno acede aos seus pagamentos por período e descarrega o recibo em PDF"""
        user_aluno = Usuario.objects.create_user(
            email='aluno.recibo@massinga.edu.mz',
            password='SenhaSegura123!',
            nome='Fernando Mandamule',
            role='ALUNO',
            aluno_id=self.aluno.id,
            escola=self.escola,
            codigo_acesso='ALU-2026-9988'
        )
        self.client.force_authenticate(user=user_aluno)

        # 1. Consulta de pagamentos do aluno (sem filtro de ano)
        res_pagamentos = self.client.get('/api/v1/alunos/me/pagamentos')
        assert res_pagamentos.status_code == 200
        dados = res_pagamentos.json()
        assert dados['success'] is True
        assert len(dados['data']) == 2

        # 2. Consulta filtrando pelo período/ano letivo
        res_ano = self.client.get('/api/v1/alunos/me/pagamentos?ano=2026')
        assert res_ano.status_code == 200
        assert res_ano.json()['success'] is True
        assert len(res_ano.json()['data']) == 2

        # 3. Identifica o pagamento efetuado e descarrega o recibo exclusivamente em PDF
        pag_pago = next(p for p in dados['data'] if p['status'] == 'PAGO')
        assert pag_pago['id'] == str(self.pagamento_pago.id)

        assert self.client.get(f"/api/v1/impressao/recibo/{pag_pago['id']}/pdf").status_code == 403  # sem autorização
        self.escola.portal_exportacao_pdf = True
        self.escola.portal_exportacao_documentos = ['RECIBOS']
        self.escola.save()
        res_pdf = self.client.get(f"/api/v1/impressao/recibo/{pag_pago['id']}/pdf")
        assert res_pdf.status_code == 200
        assert res_pdf['Content-Type'] == 'application/pdf'
        assert res_pdf.content.startswith(b'%PDF')
        assert 'filename="Recibo' in res_pdf.headers.get('Content-Disposition', '')

        # No portal do aluno não há duplicado: mesmo pedindo, sai uma só via numa só página
        import pymupdf
        res_dup = self.client.get(f"/api/v1/impressao/recibo/{pag_pago['id']}/pdf?duplicado=1")
        assert res_dup.status_code == 200 and 'Duplicado' not in res_dup.headers.get('Content-Disposition', '')
        doc = pymupdf.open(stream=res_dup.content, filetype='pdf')
        assert len(doc) == 1
        assert doc[0].get_text().count('RECIBO DE PAGAMENTO OFICIAL') == 1

    def _pdf(self, caminho):
        import pymupdf
        resp = self.client.get(caminho)
        assert resp.status_code == 200, resp.content[:300]
        return resp, pymupdf.open(stream=resp.content, filetype='pdf')

    @pytest.mark.parametrize('carimbo', ['nao', 'sim'])
    def test_recibo_em_duplicado_duas_vias_iguais_numa_so_pagina(self, carimbo):
        self.escola.nome = 'Escola Secundária Geral Comunitária de Muito Longo Nome da Cidade de Massinga e Arredores'
        self.escola.save()
        self.pagamento_pago.descricao = ('Taxa de Matrícula 2026 - 12ª Classe ' + 'descrição longa ' * 12)[:255]
        self.pagamento_pago.save()
        resp, doc = self._pdf(f'/api/v1/impressao/recibo/{self.pagamento_pago.id}/pdf?duplicado=1&carimbo={carimbo}')
        assert len(doc) == 1
        pagina = doc[0]
        assert round(pagina.rect.width) == 595 and round(pagina.rect.height) == 842
        meio = pagina.rect.height / 2

        def linhas(topo, fundo):
            texto = pagina.get_text('text', clip=(0, topo, pagina.rect.width, fundo))
            return ' '.join(texto.split())

        cima, baixo = linhas(0, meio), linhas(meio, pagina.rect.height)
        assert cima == baixo
        assert 'RECIBO DE PAGAMENTO OFICIAL' in cima and 'Assinatura e Carimbo Oficial' in cima
        assert 'Recibo em Duplicado' in resp['Content-Disposition']

    def test_recibo_nao_repete_a_escola_na_tabela_nem_diz_sincronizado(self):
        for caminho in ('pdf?carimbo=nao', 'pdf?duplicado=1&carimbo=nao'):
            _, doc = self._pdf(f'/api/v1/impressao/recibo/{self.pagamento_pago.id}/{caminho}')
            texto = ' '.join(doc[0].get_text().split())
            assert 'Sincronizado' not in texto and 'Instituição de Ensino' not in texto
            assert 'Localização / Província' not in texto
            assert 'ESCOLA SECUNDÁRIA DE MASSINGA' in texto   # continua no cabeçalho
        palavra = docx.Document(io.BytesIO(gerar_recibo_docx(self.pagamento_pago, self.escola)))
        celulas = ' '.join(c.text for t in palavra.tables for r in t.rows for c in r.cells)
        assert 'Instituição de Ensino' not in celulas

    def test_recibo_sai_sem_moldura_salvo_se_a_escola_a_marcar(self, monkeypatch):
        from apps.documentos.services import pdf_service as ps
        from apps.documentos.services.pdf_service import gerar_lote_pdf
        desenhadas = []
        original = ps.desenhar_moldura_losangos
        monkeypatch.setattr(ps, 'desenhar_moldura_losangos', lambda *a: desenhadas.append(1) or original(*a))
        url = f'/api/v1/impressao/recibo/{self.pagamento_pago.id}/pdf?carimbo=nao'
        self._pdf(url)
        self._pdf(url + '&duplicado=1')
        gerar_lote_pdf(self.turma, self.escola, 'RECIBO', [{'_aluno_obj': self.aluno, '_pagamento_obj': self.pagamento_pago,
                                                            'aluno': {'nomeCompleto': 'Fernando Mandamule'}}])
        assert desenhadas == []
        self.escola.identidade_visual = {'moldura': {'recibo': True}}
        self.escola.save()
        self._pdf(url)
        assert desenhadas

    def test_forma_de_pagamento_nunca_e_inventada(self):
        from apps.pagamentos.metodos import metodo_oficial
        assert [metodo_oficial(v) for v in ('M-Pesa', 'e-Mola', 'Cartão POS', 'Depósito', 'Numerário')] == \
            ['MPESA', 'EMOLA', 'POS', 'TRANSFERENCIA', 'NUMERARIO']
        assert [metodo_oficial(v) for v in ('', None, 'Bitcoin', 'NUMERARIO_OU_POS')] == [None] * 4
        from apps.pagamentos.metodos import carteira_movel
        assert carteira_movel('M-Pesa', '') == 'MPESA' and carteira_movel('', 'Recebeu por e-Mola no posto') == 'EMOLA'
        assert carteira_movel('BancoX', 'Depósito no posto') is None
        url = f'/api/v1/pagamentos/{self.pagamento_nao_pago.id}/liquidar/'
        for corpo in ({}, {'metodo_pagamento': ''}, {'metodo_pagamento': 'NUMERARIO_OU_POS'}):
            assert self.client.post(url, corpo, format='json').status_code == 400, corpo
        self.pagamento_nao_pago.refresh_from_db()
        assert self.pagamento_nao_pago.status == 'PENDENTE'
        self.pagamento_pago.metodo_pagamento = None
        self.pagamento_pago.save()
        _, texto = self._pdf(f'/api/v1/impressao/recibo/{self.pagamento_pago.id}/pdf?carimbo=nao')
        texto = ' '.join(''.join(p.get_text() for p in texto).split())
        assert 'MPESA' not in texto and 'Forma de Pagamento' in texto
