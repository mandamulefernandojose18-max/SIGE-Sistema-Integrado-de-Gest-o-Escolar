"""O Assistente conhece o backup horário para o Google Drive e a auditoria de segurança, mas só o diz ao Super Admin."""
import pytest

from apps.assistente.engine import classificar
from apps.assistente.guias_seguranca import GUIAS_SEGURANCA
from apps.assistente.modulos import modulos_do_perfil

CASOS_SUPERADMIN = [
    ('como funciona o backup para o google drive', 'guia_backup_gdrive_guia'),
    ('como restauro o backup', 'guia_backup_gdrive_guia'),
    ('perdi o servidor o que faco', 'guia_backup_gdrive_guia'),
    ('onde esta a auditoria de seguranca', 'guia_auditoria_seguranca_guia'),
]


@pytest.mark.parametrize('pergunta,esperado', CASOS_SUPERADMIN, ids=[p for p, _ in CASOS_SUPERADMIN])
def test_superadmin_recebe_os_guias_de_seguranca(pergunta, esperado):
    assert classificar(pergunta, role='SUPERADMIN')[0] == esperado


@pytest.mark.parametrize('role', ['DIRECTOR_ESCOLA', 'ADMIN_ESCOLA', 'PROFESSOR', 'SECRETARIA', 'ALUNO', 'FINANCEIRO'])
def test_outros_perfis_nao_recebem_os_guias_de_seguranca(role):
    for pergunta in ('como funciona o backup para o google drive', 'onde esta a auditoria de seguranca'):
        assert not classificar(pergunta, role=role)[0].endswith(('backup_gdrive_guia', 'auditoria_seguranca_guia'))


def test_guias_de_seguranca_apontam_para_um_modulo_do_super_admin():
    for g in GUIAS_SEGURANCA:
        assert g['destino'] in modulos_do_perfil('SUPERADMIN'), g['id']
        assert g['destino'] not in modulos_do_perfil('DIRECTOR_ESCOLA'), g['id']
