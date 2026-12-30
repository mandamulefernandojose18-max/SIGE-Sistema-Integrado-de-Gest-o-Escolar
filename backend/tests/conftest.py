import pytest
from django.core.cache import cache
from rest_framework.throttling import ScopedRateThrottle


@pytest.fixture(autouse=True)
def _sem_troca_obrigatoria_de_senha(settings):
    """Em produção a troca da senha inicial é obrigatória; nos testes gerais os utilizadores criados (senha_redefinida=False
    por omissão) não ficam bloqueados. A regra é testada à parte, com override_settings(EXIGIR_TROCA_PRIMEIRO_ACESSO=True)."""
    settings.EXIGIR_TROCA_PRIMEIRO_ACESSO = False


@pytest.fixture(autouse=True)
def _isolar_limites_de_requisicoes(monkeypatch):
    """Cada teste começa com contadores limpos e limites folgados (o limite real é testado à parte)."""
    cache.clear()
    monkeypatch.setattr(
        ScopedRateThrottle,
        'THROTTLE_RATES',
        {'login': '10000/min', 'verificacao': '10000/min', 'contacto': '10000/min', 'inscricao': '10000/min'},
    )
    yield
    cache.clear()
