from django.urls import path, include
from common.routers import OptionalSlashRouter
from .views import CalendarioEscolarViewSet, ComunicadoEscolarViewSet

router = OptionalSlashRouter()
router.register(r'calendario', CalendarioEscolarViewSet, basename='documentos-calendario')
router.register(r'comunicados', ComunicadoEscolarViewSet, basename='documentos-comunicados')

from .views import (
    BoletimView,
    BoletimPDFView,
    BoletimDOCXView,
    BoletimXLSXView,
    DeclaracaoView,
    DeclaracaoPDFView,
    DeclaracaoDOCXView,
    DeclaracaoXLSXView,
    ClassesImpressaoView,
    CertificadoImpressaoView,
    CertificadoPDFView,
    CertificadoDOCXView,
    CertificadoXLSXView,
    LoteImpressaoView,
    AlunosDaTurmaView,
    LoteXLSXView,
    ExportarTabelaXLSXView,
    LotePDFView,
    LoteDOCXView,
    LoteZIPView,
    ReciboImpressaoView,
    ReciboPDFView,
    ReciboDOCXView,
    FichaAlunoView,
    FichaPDFView,
    FichaDOCXView,
)

from .views_folha_resposta import (
    FolhaRespostaContextoView,
    FolhaRespostaAlunosView,
    FolhaRespostaGerarView,
    FolhaRespostaExameView,
    FolhaRespostaVerificarView,
    FolhaRespostaRegraView,
)

from .views_modelos import (
    ModelosDocumentoView,
    ModeloDocumentoView,
    ModeloBaseView,
    ModeloPrevisualizacaoView,
    MatriculaPDFView,
)

urlpatterns = [
    # Modelos de documentos (automático ou importado em Word/PDF) e Boletim de Matrícula
    path('modelos', ModelosDocumentoView.as_view(), name='impressao_modelos_no_slash'),
    path('modelos/', ModelosDocumentoView.as_view(), name='impressao_modelos'),
    path('modelos/<str:tipo>', ModeloDocumentoView.as_view(), name='impressao_modelo_no_slash'),
    path('modelos/<str:tipo>/', ModeloDocumentoView.as_view(), name='impressao_modelo'),
    path('modelos/<str:tipo>/base', ModeloBaseView.as_view(), name='impressao_modelo_base_no_slash'),
    path('modelos/<str:tipo>/base/', ModeloBaseView.as_view(), name='impressao_modelo_base'),
    path('modelos/<str:tipo>/previsualizar', ModeloPrevisualizacaoView.as_view(), name='impressao_modelo_previa_no_slash'),
    path('modelos/<str:tipo>/previsualizar/', ModeloPrevisualizacaoView.as_view(), name='impressao_modelo_previa'),
    path('matricula/<uuid:aluno_id>/pdf', MatriculaPDFView.as_view(), name='impressao_matricula_pdf_no_slash'),
    path('matricula/<uuid:aluno_id>/pdf/', MatriculaPDFView.as_view(), name='impressao_matricula_pdf'),

    # Classes da escola (com marca de exame) para o filtro Classe/Geral da Central de Impressão
    path('classes', ClassesImpressaoView.as_view(), name='impressao_classes_no_slash'),
    path('classes/', ClassesImpressaoView.as_view(), name='impressao_classes'),
    # Folha de Resposta Personalizada (PDF/Excel: aluno, turma, classe ou em branco)
    path('folha-resposta/contexto', FolhaRespostaContextoView.as_view(), name='folha_resposta_contexto_no_slash'),
    path('folha-resposta/contexto/', FolhaRespostaContextoView.as_view(), name='folha_resposta_contexto'),
    path('folha-resposta/alunos', FolhaRespostaAlunosView.as_view(), name='folha_resposta_alunos_no_slash'),
    path('folha-resposta/alunos/', FolhaRespostaAlunosView.as_view(), name='folha_resposta_alunos'),
    path('folha-resposta/verificar', FolhaRespostaVerificarView.as_view(), name='folha_resposta_verificar_no_slash'),
    path('folha-resposta/verificar/', FolhaRespostaVerificarView.as_view(), name='folha_resposta_verificar'),
    path('folha-resposta/gerar', FolhaRespostaGerarView.as_view(), name='folha_resposta_gerar_no_slash'),
    path('folha-resposta/gerar/', FolhaRespostaGerarView.as_view(), name='folha_resposta_gerar'),
    path('folha-resposta/regra/', FolhaRespostaRegraView.as_view(), name='folha_resposta_regra'),
    path('folha-resposta/exame', FolhaRespostaExameView.as_view(), name='folha_resposta_exame_no_slash'),
    path('folha-resposta/exame/', FolhaRespostaExameView.as_view(), name='folha_resposta_exame'),

    # Lote de Impressão (Boletins, Declarações e Certificados da turma inteira)
    path('turma/<uuid:turma_id>/alunos/', AlunosDaTurmaView.as_view(), name='impressao_turma_alunos'),
    path('lote/turma/<uuid:turma_id>', LoteImpressaoView.as_view(), name='impressao_lote_no_slash'),
    path('lote/turma/<uuid:turma_id>/', LoteImpressaoView.as_view(), name='impressao_lote'),
    path('lote/turma/<uuid:turma_id>/xlsx', LoteXLSXView.as_view(), name='impressao_lote_xlsx_no_slash'),
    path('lote/turma/<uuid:turma_id>/xlsx/', LoteXLSXView.as_view(), name='impressao_lote_xlsx'),
    path('lote/turma/<uuid:turma_id>/pdf', LotePDFView.as_view(), name='impressao_lote_pdf_no_slash'),
    path('lote/turma/<uuid:turma_id>/pdf/', LotePDFView.as_view(), name='impressao_lote_pdf'),
    path('lote/turma/<uuid:turma_id>/docx', LoteDOCXView.as_view(), name='impressao_lote_docx_no_slash'),
    path('lote/turma/<uuid:turma_id>/docx/', LoteDOCXView.as_view(), name='impressao_lote_docx'),
    path('exportar-tabela/xlsx', ExportarTabelaXLSXView.as_view(), name='exportar_tabela_xlsx_no_slash'),
    path('exportar-tabela/xlsx/', ExportarTabelaXLSXView.as_view(), name='exportar_tabela_xlsx'),
    path('lote/turma/<uuid:turma_id>/zip', LoteZIPView.as_view(), name='impressao_lote_zip_no_slash'),
    path('lote/turma/<uuid:turma_id>/zip/', LoteZIPView.as_view(), name='impressao_lote_zip'),


    # Boletim
    path('boletim/<uuid:aluno_id>', BoletimView.as_view(), name='impressao_boletim_no_slash'),
    path('boletim/<uuid:aluno_id>/', BoletimView.as_view(), name='impressao_boletim'),
    path('boletim/<uuid:aluno_id>/pdf', BoletimPDFView.as_view(), name='impressao_boletim_pdf_no_slash'),
    path('boletim/<uuid:aluno_id>/pdf/', BoletimPDFView.as_view(), name='impressao_boletim_pdf'),
    path('boletim/<uuid:aluno_id>/docx', BoletimDOCXView.as_view(), name='impressao_boletim_docx_no_slash'),
    path('boletim/<uuid:aluno_id>/docx/', BoletimDOCXView.as_view(), name='impressao_boletim_docx'),
    path('boletim/<uuid:aluno_id>/xlsx', BoletimXLSXView.as_view(), name='impressao_boletim_xlsx_no_slash'),
    path('boletim/<uuid:aluno_id>/xlsx/', BoletimXLSXView.as_view(), name='impressao_boletim_xlsx'),
    path('boletim/<uuid:aluno_id>/json', BoletimView.as_view(), name='impressao_boletim_json_no_slash'),
    path('boletim/<uuid:aluno_id>/json/', BoletimView.as_view(), name='impressao_boletim_json'),

    # Declaração
    path('declaracao/<uuid:aluno_id>', DeclaracaoView.as_view(), name='impressao_declaracao_no_slash'),
    path('declaracao/<uuid:aluno_id>/', DeclaracaoView.as_view(), name='impressao_declaracao'),
    path('declaracao/<uuid:aluno_id>/pdf', DeclaracaoPDFView.as_view(), name='impressao_declaracao_pdf_no_slash'),
    path('declaracao/<uuid:aluno_id>/pdf/', DeclaracaoPDFView.as_view(), name='impressao_declaracao_pdf'),
    path('declaracao/<uuid:aluno_id>/docx', DeclaracaoDOCXView.as_view(), name='impressao_declaracao_docx_no_slash'),
    path('declaracao/<uuid:aluno_id>/docx/', DeclaracaoDOCXView.as_view(), name='impressao_declaracao_docx'),
    path('declaracao/<uuid:aluno_id>/xlsx', DeclaracaoXLSXView.as_view(), name='impressao_declaracao_xlsx_no_slash'),
    path('declaracao/<uuid:aluno_id>/xlsx/', DeclaracaoXLSXView.as_view(), name='impressao_declaracao_xlsx'),
    path('declaracao/<uuid:aluno_id>/json', DeclaracaoView.as_view(), name='impressao_declaracao_json_no_slash'),
    path('declaracao/<uuid:aluno_id>/json/', DeclaracaoView.as_view(), name='impressao_declaracao_json'),

    # Certificado
    path('certificado/<uuid:aluno_id>', CertificadoImpressaoView.as_view(), name='impressao_cert_no_slash'),
    path('certificado/<uuid:aluno_id>/', CertificadoImpressaoView.as_view(), name='impressao_cert'),
    path('certificado/<uuid:aluno_id>/pdf', CertificadoPDFView.as_view(), name='impressao_cert_pdf_no_slash'),
    path('certificado/<uuid:aluno_id>/pdf/', CertificadoPDFView.as_view(), name='impressao_cert_pdf'),
    path('certificado/<uuid:aluno_id>/docx', CertificadoDOCXView.as_view(), name='impressao_cert_docx_no_slash'),
    path('certificado/<uuid:aluno_id>/docx/', CertificadoDOCXView.as_view(), name='impressao_cert_docx'),
    path('certificado/<uuid:aluno_id>/xlsx', CertificadoXLSXView.as_view(), name='impressao_cert_xlsx_no_slash'),
    path('certificado/<uuid:aluno_id>/xlsx/', CertificadoXLSXView.as_view(), name='impressao_cert_xlsx'),

    # Recibo
    path('recibo/<uuid:pagamento_id>', ReciboImpressaoView.as_view(), name='impressao_recibo_no_slash'),
    path('recibo/<uuid:pagamento_id>/', ReciboImpressaoView.as_view(), name='impressao_recibo'),
    path('recibo/<uuid:pagamento_id>/pdf', ReciboPDFView.as_view(), name='impressao_recibo_pdf_no_slash'),
    path('recibo/<uuid:pagamento_id>/pdf/', ReciboPDFView.as_view(), name='impressao_recibo_pdf'),
    path('recibo/<uuid:pagamento_id>/docx', ReciboDOCXView.as_view(), name='impressao_recibo_docx_no_slash'),
    path('recibo/<uuid:pagamento_id>/docx/', ReciboDOCXView.as_view(), name='impressao_recibo_docx'),

    # Ficha do Aluno
    path('ficha/<uuid:aluno_id>', FichaAlunoView.as_view(), name='impressao_ficha_no_slash'),
    path('ficha/<uuid:aluno_id>/', FichaAlunoView.as_view(), name='impressao_ficha'),
    path('ficha/<uuid:aluno_id>/pdf', FichaPDFView.as_view(), name='impressao_ficha_pdf_no_slash'),
    path('ficha/<uuid:aluno_id>/pdf/', FichaPDFView.as_view(), name='impressao_ficha_pdf'),
    path('ficha/<uuid:aluno_id>/docx', FichaDOCXView.as_view(), name='impressao_ficha_docx_no_slash'),
    path('ficha/<uuid:aluno_id>/docx/', FichaDOCXView.as_view(), name='impressao_ficha_docx'),
    path('', include(router.urls)),
]
