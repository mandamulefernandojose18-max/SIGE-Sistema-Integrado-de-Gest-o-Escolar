"""A verificação de saúde devolve a versão real do sistema (lida de version.json), e não um valor fixo."""
import json
from pathlib import Path

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_devolve_a_versao_do_version_json():
    real = json.loads((Path(__file__).resolve().parents[2] / 'frontend' / 'version.json').read_text(encoding='utf-8-sig'))
    r = APIClient().get('/api/v1/health')
    assert r.status_code == 200
    d = r.json()
    assert d['status'] == 'ok' and d['version'] == real['version'] and d['build'] == real['build']
    assert d['version'] != '2.5.0'