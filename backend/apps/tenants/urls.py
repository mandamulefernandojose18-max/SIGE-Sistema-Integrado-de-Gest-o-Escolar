from django.urls import path, re_path, include
from common.routers import OptionalSlashRouter
from .views import (
    GeografiaView,
    SaaSMetricsView,
    PlanoViewSet,
    PacoteViewSet,
    EscolaViewSet,
    VerificarExpiracoesView,
    EscolaAdminInfoView,
    ToggleNotasView,
    PortalExportacaoView,
    ParametrosGeraisView,
    UsuariosCredenciaisView, UsuariosCredenciaisExportarView,
    MinhaEscolaComprovativoView,
    AnoLectivoViewSet,
    ClassesExamesConfigView
)

from .identidade_views import IdentidadeVisualView, IdentidadeImagemView, IdentidadePreviaView, IdentidadeMolduraView, IdentidadeCorTituloView
from .direccao_views import DireccaoEscolaView, DireccaoEscolaDetalheView
from .plano_views import MeuPlanoView, PedirMudancaPlanoView
from .administradores_views import AdministradoresView, AdministradorDetalheView
from .guias_marcha_views import GuiasMarchaView, GuiasMarchaPDFView
from .avisos import AvisoAtendidoView, AvisosSectorView
from .prontidao_views import ProntidaoView
from .folha_acessos import FolhaAcessosOpcoesView, FolhaAcessosPDFView
from .secretaria_views import FuncionariosSecretariaView,FuncionarioSecretariaDetalheView, FuncionariosSecretariaExportarView
from .catalogos_views import (
    OpcoesFichaView, CategoriasFuncionaisView, CategoriaFuncionalDetalheView, TiposDeficienciaView, TipoDeficienciaDetalheView,
)
from .saas_painel_views import SaasLogsAcessoView, SaasEscolasOpcoesView
from .saas_pagamentos_views import (
    SaasRegistarPagamentoDirectoView, SaasReconciliarSmsView, SaasComprovativoView, SaasWebhookSmsView,
    SaasWebhookTokensView, SaasWebhookTokenRevogarView,
)
from .saas_views import (
    SaasResumoView,
    SaasAlarmesView,
    SaasAdiarSuspensaoView,
    SaasAssinaturasListView,
    SaasAssinaturaDetalheView,
    SaasPagamentosPendentesView,
    SaasConfirmarPagamentoView,
    SaasRejeitarPagamentoView,
    SaasProrrogarDataLimiteView,
    SaasSuspenderReactivarManualView,
    SaasRotinaDiariaManualView,
    MinhaAssinaturaView,
    MinhaAssinaturaConfigurarView,
    RegistarPagamentoInstituicaoView,
    SaasCoordenadasPagamentoView,
    SaasCalcularAdiantamentoView,
    SaasPlanosDisponiveisView
)

router = OptionalSlashRouter()
router.register(r'escolas', EscolaViewSet, basename='saas_escola')
router.register(r'planos', PlanoViewSet, basename='saas_plano')
router.register(r'pacotes', PacoteViewSet, basename='saas_pacote')
router.register(r'anos-letivos', AnoLectivoViewSet, basename='saas_ano_letivo')

escola_router = OptionalSlashRouter()
escola_router.register(r'anos-letivos', AnoLectivoViewSet, basename='escola_ano_letivo')

saas_admin_urls = [
    path('logs-acesso', SaasLogsAcessoView.as_view(), name='saas_logs_acesso_no_slash'),
    path('logs-acesso/', SaasLogsAcessoView.as_view(), name='saas_logs_acesso'),
    path('administradores', AdministradoresView.as_view(), name='saas_administradores_no_slash'),
    path('administradores/', AdministradoresView.as_view(), name='saas_administradores'),
    path('administradores/<uuid:pk>', AdministradorDetalheView.as_view(), name='saas_administrador_det_no_slash'),
    path('administradores/<uuid:pk>/', AdministradorDetalheView.as_view(), name='saas_administrador_det'),
    path('escolas-opcoes', SaasEscolasOpcoesView.as_view(), name='saas_escolas_opcoes_no_slash'),
    path('escolas-opcoes/', SaasEscolasOpcoesView.as_view(), name='saas_escolas_opcoes'),
    path('metrics', SaaSMetricsView.as_view(), name='saas_metrics_no_slash'),
    path('metrics/', SaaSMetricsView.as_view(), name='saas_metrics'),
    path('verificar-expiracoes', VerificarExpiracoesView.as_view(), name='saas_verificar_expiracoes_no_slash'),
    path('verificar-expiracoes/', VerificarExpiracoesView.as_view(), name='saas_verificar_expiracoes'),
    path('minha-escola/comprovativo-contrato', MinhaEscolaComprovativoView.as_view(), name='saas_minha_escola_comprovativo_no_slash'),
    path('minha-escola/comprovativo-contrato/', MinhaEscolaComprovativoView.as_view(), name='saas_minha_escola_comprovativo'),
    path('', include(router.urls)),
]

escola_admin_urls = [
    path('info', EscolaAdminInfoView.as_view(), name='escola_admin_info_no_slash'),
    path('info/', EscolaAdminInfoView.as_view(), name='escola_admin_info'),
    path('identidade-visual', IdentidadeVisualView.as_view(), name='escola_identidade_no_slash'),
    path('identidade-visual/', IdentidadeVisualView.as_view(), name='escola_identidade'),
    path('identidade-visual/moldura', IdentidadeMolduraView.as_view(), name='escola_identidade_moldura_no_slash'),
    path('identidade-visual/moldura/', IdentidadeMolduraView.as_view(), name='escola_identidade_moldura'),
    path('identidade-visual/cor-titulo', IdentidadeCorTituloView.as_view(), name='escola_identidade_cor_titulo_no_slash'),
    path('identidade-visual/cor-titulo/', IdentidadeCorTituloView.as_view(), name='escola_identidade_cor_titulo'),
    path('identidade-visual/previa', IdentidadePreviaView.as_view(), name='escola_identidade_previa_no_slash'),
    path('identidade-visual/previa/', IdentidadePreviaView.as_view(), name='escola_identidade_previa'),
    path('identidade-visual/<slug:pk>', IdentidadeImagemView.as_view(), name='escola_identidade_img_no_slash'),
    path('identidade-visual/<slug:pk>/', IdentidadeImagemView.as_view(), name='escola_identidade_img'),
    path('portal-exportacao', PortalExportacaoView.as_view(), name='escola_portal_exportacao_no_slash'),
    path('portal-exportacao/', PortalExportacaoView.as_view(), name='escola_portal_exportacao'),
    path('parametros-gerais', ParametrosGeraisView.as_view(), name='escola_parametros_gerais_no_slash'),
    path('parametros-gerais/', ParametrosGeraisView.as_view(), name='escola_parametros_gerais'),
    path('toggle-notas', ToggleNotasView.as_view(), name='escola_toggle_notas_no_slash'),
    path('toggle-notas/', ToggleNotasView.as_view(), name='escola_toggle_notas'),
    path('usuarios-credenciais', UsuariosCredenciaisView.as_view(), name='escola_usuarios_credenciais_no_slash'),
    path('usuarios-credenciais/', UsuariosCredenciaisView.as_view(), name='escola_usuarios_credenciais'),
    path('usuarios-credenciais/exportar', UsuariosCredenciaisExportarView.as_view(), name='escola_usuarios_credenciais_exportar_no_slash'),
    path('usuarios-credenciais/exportar/', UsuariosCredenciaisExportarView.as_view(), name='escola_usuarios_credenciais_exportar'),
    path('folha-acessos/turmas', FolhaAcessosOpcoesView.as_view(), name='escola_folha_acessos_turmas_no_slash'),
    path('folha-acessos/turmas/', FolhaAcessosOpcoesView.as_view(), name='escola_folha_acessos_turmas'),
    path('folha-acessos/pdf', FolhaAcessosPDFView.as_view(), name='escola_folha_acessos_pdf_no_slash'),
    path('folha-acessos/pdf/', FolhaAcessosPDFView.as_view(), name='escola_folha_acessos_pdf'),
    path('guias-marcha', GuiasMarchaView.as_view(), name='escola_guias_marcha_no_slash'),
    path('guias-marcha/', GuiasMarchaView.as_view(), name='escola_guias_marcha'),
    path('guias-marcha/pdf', GuiasMarchaPDFView.as_view(), name='escola_guias_marcha_pdf_no_slash'),
    path('guias-marcha/pdf/', GuiasMarchaPDFView.as_view(), name='escola_guias_marcha_pdf'),
    path('funcionarios-secretaria', FuncionariosSecretariaView.as_view(), name='escola_func_secretaria_no_slash'),
    path('funcionarios-secretaria/', FuncionariosSecretariaView.as_view(), name='escola_func_secretaria'),
    path('funcionarios-secretaria/exportar', FuncionariosSecretariaExportarView.as_view(), name='escola_func_secretaria_exportar_no_slash'),
    path('funcionarios-secretaria/exportar/', FuncionariosSecretariaExportarView.as_view(), name='escola_func_secretaria_exportar'),
    path('funcionarios-secretaria/<uuid:pk>', FuncionarioSecretariaDetalheView.as_view(), name='escola_func_secretaria_det_no_slash'),
    path('funcionarios-secretaria/<uuid:pk>/', FuncionarioSecretariaDetalheView.as_view(), name='escola_func_secretaria_det'),
    path('direccao', DireccaoEscolaView.as_view(), name='escola_direccao_no_slash'),
    path('direccao/', DireccaoEscolaView.as_view(), name='escola_direccao'),
    path('direccao/<uuid:pk>', DireccaoEscolaDetalheView.as_view(), name='escola_direccao_det_no_slash'),
    path('direccao/<uuid:pk>/', DireccaoEscolaDetalheView.as_view(), name='escola_direccao_det'),
    path('opcoes-ficha', OpcoesFichaView.as_view(), name='escola_opcoes_ficha_no_slash'),
    path('opcoes-ficha/', OpcoesFichaView.as_view(), name='escola_opcoes_ficha'),
    path('categorias-funcionais', CategoriasFuncionaisView.as_view(), name='escola_categorias_no_slash'),
    path('categorias-funcionais/', CategoriasFuncionaisView.as_view(), name='escola_categorias'),
    path('categorias-funcionais/<uuid:pk>', CategoriaFuncionalDetalheView.as_view(), name='escola_categoria_det_no_slash'),
    path('categorias-funcionais/<uuid:pk>/', CategoriaFuncionalDetalheView.as_view(), name='escola_categoria_det'),
    path('tipos-deficiencia', TiposDeficienciaView.as_view(), name='escola_deficiencias_no_slash'),
    path('tipos-deficiencia/', TiposDeficienciaView.as_view(), name='escola_deficiencias'),
    path('tipos-deficiencia/<uuid:pk>', TipoDeficienciaDetalheView.as_view(), name='escola_deficiencia_det_no_slash'),
    path('tipos-deficiencia/<uuid:pk>/', TipoDeficienciaDetalheView.as_view(), name='escola_deficiencia_det'),
    path('prontidao', ProntidaoView.as_view(), name='escola_prontidao_no_slash'),
    path('prontidao/', ProntidaoView.as_view(), name='escola_prontidao'),
    path('classes-exames', ClassesExamesConfigView.as_view(), name='escola_classes_exames_no_slash'),
    path('classes-exames/', ClassesExamesConfigView.as_view(), name='escola_classes_exames'),
    path('', include(escola_router.urls)),
]

saas_pagamentos_urls = [
    path('resumo', SaasResumoView.as_view(), name='saas_resumo_no_slash'),
    path('resumo/', SaasResumoView.as_view(), name='saas_resumo'),
    path('alarmes', SaasAlarmesView.as_view(), name='saas_alarmes_no_slash'),
    path('alarmes/', SaasAlarmesView.as_view(), name='saas_alarmes'),
    path('instituicoes/<uuid:pk>/adiar-suspensao', SaasAdiarSuspensaoView.as_view(), name='saas_adiar_suspensao_no_slash'),
    path('instituicoes/<uuid:pk>/adiar-suspensao/', SaasAdiarSuspensaoView.as_view(), name='saas_adiar_suspensao'),
    path('assinaturas', SaasAssinaturasListView.as_view(), name='saas_assinaturas_list_no_slash'),
    path('assinaturas/', SaasAssinaturasListView.as_view(), name='saas_assinaturas_list'),
    path('assinaturas/<uuid:pk>', SaasAssinaturaDetalheView.as_view(), name='saas_assinatura_detalhe_no_slash'),
    path('assinaturas/<uuid:pk>/', SaasAssinaturaDetalheView.as_view(), name='saas_assinatura_detalhe'),
    path('assinaturas/<uuid:pk>/configurar', SaasAssinaturaDetalheView.as_view(), name='saas_assinatura_config_no_slash'),
    path('assinaturas/<uuid:pk>/configurar/', SaasAssinaturaDetalheView.as_view(), name='saas_assinatura_config'),
    path('pagamentos/registar-directo', SaasRegistarPagamentoDirectoView.as_view(), name='saas_pagamento_directo_no_slash'),
    path('pagamentos/registar-directo/', SaasRegistarPagamentoDirectoView.as_view(), name='saas_pagamento_directo'),
    path('pagamentos/reconciliar-sms', SaasReconciliarSmsView.as_view(), name='saas_reconciliar_sms_no_slash'),
    path('pagamentos/reconciliar-sms/', SaasReconciliarSmsView.as_view(), name='saas_reconciliar_sms'),
    path('pagamentos/<uuid:pk>/comprovativo', SaasComprovativoView.as_view(), name='saas_comprovativo_no_slash'),
    path('pagamentos/<uuid:pk>/comprovativo/', SaasComprovativoView.as_view(), name='saas_comprovativo'),
    path('webhook/sms', SaasWebhookSmsView.as_view(), name='saas_webhook_sms_no_slash'),
    path('webhook/sms/', SaasWebhookSmsView.as_view(), name='saas_webhook_sms'),
    path('webhook/tokens', SaasWebhookTokensView.as_view(), name='saas_webhook_tokens_no_slash'),
    path('webhook/tokens/', SaasWebhookTokensView.as_view(), name='saas_webhook_tokens'),
    path('webhook/tokens/<uuid:pk>/revogar', SaasWebhookTokenRevogarView.as_view(), name='saas_webhook_token_revogar_no_slash'),
    path('webhook/tokens/<uuid:pk>/revogar/', SaasWebhookTokenRevogarView.as_view(), name='saas_webhook_token_revogar'),
    path('pagamentos/pendentes', SaasPagamentosPendentesView.as_view(), name='saas_pagamentos_pendentes_no_slash'),
    path('pagamentos/pendentes/', SaasPagamentosPendentesView.as_view(), name='saas_pagamentos_pendentes'),
    path('pagamentos/<uuid:pk>/confirmar', SaasConfirmarPagamentoView.as_view(), name='saas_pagamento_confirmar_no_slash'),
    path('pagamentos/<uuid:pk>/confirmar/', SaasConfirmarPagamentoView.as_view(), name='saas_pagamento_confirmar'),
    path('pagamentos/<uuid:pk>/rejeitar', SaasRejeitarPagamentoView.as_view(), name='saas_pagamento_rejeitar_no_slash'),
    path('pagamentos/<uuid:pk>/rejeitar/', SaasRejeitarPagamentoView.as_view(), name='saas_pagamento_rejeitar'),
    path('faturas/<uuid:pk>/prorrogar', SaasProrrogarDataLimiteView.as_view(), name='saas_fatura_prorrogar_no_slash'),
    path('faturas/<uuid:pk>/prorrogar/', SaasProrrogarDataLimiteView.as_view(), name='saas_fatura_prorrogar'),
    path('instituicoes/<uuid:pk>/suspender-reactivar', SaasSuspenderReactivarManualView.as_view(), name='saas_suspender_reactivar_no_slash'),
    path('instituicoes/<uuid:pk>/suspender-reactivar/', SaasSuspenderReactivarManualView.as_view(), name='saas_suspender_reactivar'),
    path('rotina-diaria', SaasRotinaDiariaManualView.as_view(), name='saas_rotina_diaria_no_slash'),
    path('rotina-diaria/', SaasRotinaDiariaManualView.as_view(), name='saas_rotina_diaria'),
    path('meu-plano', MeuPlanoView.as_view(), name='saas_meu_plano_no_slash'),
    path('meu-plano/', MeuPlanoView.as_view(), name='saas_meu_plano'),
    path('pedir-mudanca-plano', PedirMudancaPlanoView.as_view(), name='saas_pedir_mudanca_plano_no_slash'),
    path('pedir-mudanca-plano/', PedirMudancaPlanoView.as_view(), name='saas_pedir_mudanca_plano'),
    path('minha-assinatura', MinhaAssinaturaView.as_view(), name='saas_minha_assinatura_no_slash'),
    path('minha-assinatura/', MinhaAssinaturaView.as_view(), name='saas_minha_assinatura'),
    path('minha-assinatura/configurar', MinhaAssinaturaConfigurarView.as_view(), name='saas_minha_assinatura_config_no_slash'),
    path('minha-assinatura/configurar/', MinhaAssinaturaConfigurarView.as_view(), name='saas_minha_assinatura_config'),
    path('calcular-adiantamento', SaasCalcularAdiantamentoView.as_view(), name='saas_calcular_adiantamento_no_slash'),
    path('calcular-adiantamento/', SaasCalcularAdiantamentoView.as_view(), name='saas_calcular_adiantamento'),
    path('planos-disponiveis', SaasPlanosDisponiveisView.as_view(), name='saas_planos_disponiveis_no_slash'),
    path('planos-disponiveis/', SaasPlanosDisponiveisView.as_view(), name='saas_planos_disponiveis'),
    path('registar-pagamento', RegistarPagamentoInstituicaoView.as_view(), name='saas_registar_pagamento_no_slash'),
    path('registar-pagamento/', RegistarPagamentoInstituicaoView.as_view(), name='saas_registar_pagamento'),
    path('coordenadas', SaasCoordenadasPagamentoView.as_view(), name='saas_coordenadas_no_slash'),
    path('coordenadas/', SaasCoordenadasPagamentoView.as_view(), name='saas_coordenadas'),
]

urlpatterns = [
    path('geografia', GeografiaView.as_view(), name='geografia_no_slash'),
    path('geografia/', GeografiaView.as_view(), name='geografia'),
    path('avisos-sector', AvisosSectorView.as_view(), name='avisos_sector_no_slash'),
    path('avisos-sector/', AvisosSectorView.as_view(), name='avisos_sector'),
    path('avisos-sector/<uuid:pk>/atendido/', AvisoAtendidoView.as_view(), name='avisos_sector_atendido'),
    re_path(r'^saas-admin/?', include(saas_admin_urls)),
    re_path(r'^escola-admin/?', include(escola_admin_urls)),
    re_path(r'^saas/?', include(saas_pagamentos_urls)),
    path('', include(router.urls)),
]


