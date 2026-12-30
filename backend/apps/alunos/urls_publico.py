"""Rotas sem sessão do portal de auto-inscrição (/api/v1/public/)."""
from django.urls import re_path

from .inscricoes_online import (
    BoletimInscricaoView, EscolasAbertasView, EstadoInscricaoView, InscreverAlunoView, OfertaEscolaView, PagamentoInscricaoView,
)

urlpatterns = [
    re_path(r'^escolas/?$', EscolasAbertasView.as_view(), name='publico_escolas'),
    re_path(r'^escolas/(?P<pk>[0-9a-f-]{36})/oferta/?$', OfertaEscolaView.as_view(), name='publico_oferta'),
    re_path(r'^inscrever-aluno/?$', InscreverAlunoView.as_view(), name='publico_inscrever'),
    re_path(r'^inscricao-estado/?$', EstadoInscricaoView.as_view(), name='publico_inscricao_estado'),
    re_path(r'^inscricao-pagamento/?$', PagamentoInscricaoView.as_view(), name='publico_inscricao_pagamento'),
    re_path(r'^inscricao-boletim/?$', BoletimInscricaoView.as_view(), name='publico_inscricao_boletim'),
]
