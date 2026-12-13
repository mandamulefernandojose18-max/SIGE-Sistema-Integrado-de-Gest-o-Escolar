"""Código oficial de utilizador: codigo_escola-ano-sequencial-Luhn (alunos, professores e funcionários)."""
import pytest

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.professores.models import Professor
from apps.tenants.models import Escola
from apps.turmas.models import Turma
from common.utils.codigo_utilizador import (
    codigo_valido, digito_luhn, montar_codigo, partes_do_codigo, proxima_sequencia,
)
from common.utils.geografia_mocambique import sincronizar_todos_codigos_oficiais

pytestmark = pytest.mark.django_db


def _escola(nome='Escola Cod', nif='NIF_CODU', email='codu@sige.mz'):
    return Escola.objects.create(nome=nome, nif_cnpj=nif, email=email, status='ATIVA')


def test_luhn_vector_classico():
    assert digito_luhn('7992739871') == '3'          # exemplo clássico da norma


def test_letras_do_codigo_da_escola_entram_como_na_norma_isin():
    # US0378331005: ISIN da Apple, dígito de controlo 5
    assert digito_luhn('US037833100') == '5'


def test_formato_e_validacao():
    cod = montar_codigo('0101S0001', 2026, 1)
    assert cod.startswith('0101S0001-2026-00001-') and len(cod.split('-')) == 4
    assert codigo_valido(cod) and codigo_valido(cod, '0101S0001')
    assert not codigo_valido(cod, '0202S0001')
    # qualquer dígito alterado é detectado (Luhn apanha todos os erros de um dígito)
    p = partes_do_codigo(cod)
    errado = f"{p['escola']}-{p['ano']}-{p['seq']}-{(int(p['dv']) + 1) % 10}"
    assert not codigo_valido(errado)
    assert not codigo_valido('0101S0001.12.01.2026.cg.01')
    assert not codigo_valido(None)


def test_aluno_professor_e_funcionario_partilham_a_mesma_sequencia_da_escola():
    escola = _escola()
    aluno = Aluno.objects.create(escola=escola, matricula='x', nome='A', data_nascimento='2009-01-01',
                                 genero='M', ano_ingresso='2025')
    prof = Professor.objects.create(escola=escola, nome='P', email='p@codu.mz', especialidade='Matemática')
    func = Usuario.objects.create_user(email='sec@codu.mz', password='SchoolPass2026!', role='FINANCEIRO', escola=escola)

    codigos = [aluno.matricula, prof.codigo, func.codigo_acesso]
    assert all(codigo_valido(c, escola.codigo_escola) for c in codigos)
    sequencias = [int(partes_do_codigo(c)['seq']) for c in codigos]
    assert len(set(sequencias)) == 3 and sequencias == sorted(sequencias)
    assert partes_do_codigo(aluno.matricula)['ano'] == '2025'      # ano do primeiro registo = ingresso
    assert proxima_sequencia(escola.codigo_escola) == max(sequencias) + 1


def test_codigo_do_aluno_e_permanente_ao_mudar_de_turma_ou_classe():
    escola = _escola('Escola Perm', 'NIF_PERM', 'perm@sige.mz')
    t1 = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026')
    t2 = Turma.objects.create(escola=escola, nome='Turma 2', grau_ano='11ª Classe', ano_letivo='2026')
    a = Aluno.objects.create(escola=escola, turma=t1, matricula='x', nome='B', data_nascimento='2009-01-01', genero='F')
    antes = a.matricula
    a.turma = t2
    a.save()
    a.refresh_from_db()
    assert a.matricula == antes


def test_codigos_nunca_se_repetem_entre_escolas_nem_na_mesma_escola():
    e1, e2 = _escola('E1', 'NIF_E1', 'e1@sige.mz'), _escola('E2', 'NIF_E2', 'e2@sige.mz')
    cods = []
    for e in (e1, e2):
        for i in range(3):
            cods.append(Aluno.objects.create(escola=e, matricula='x', nome=f'N{i}', data_nascimento='2009-01-01',
                                             genero='M').matricula)
    assert len(set(cods)) == len(cods)


def test_recodificacao_converte_codigos_antigos_e_preserva_palavra_passe_redefinida():
    escola = _escola('Escola Rec', 'NIF_REC', 'rec@sige.mz')
    aluno = Aluno.objects.create(escola=escola, matricula='x', nome='C', data_nascimento='2009-01-01', genero='M')
    # simula dados antigos (formato anterior)
    Aluno.objects.filter(pk=aluno.pk).update(matricula='0101S0001.12.01.2026.cg.01')
    ua = Usuario.objects.get(aluno_id=aluno.id)
    Usuario.objects.filter(pk=ua.pk).update(codigo_acesso='0101S0001.12.01.2026.cg.01')
    prof = Professor.objects.create(escola=escola, nome='P', email='pr@rec.mz', especialidade='Física')
    Professor.objects.filter(pk=prof.pk).update(codigo='PR0101S0001.001')
    up = Usuario.objects.get(professor_id=prof.id)
    up.set_password('MinhaSenhaNova2026!')
    Usuario.objects.filter(pk=up.pk).update(codigo_acesso='PR0101S0001.001', senha_redefinida=True, password=up.password)

    sincronizar_todos_codigos_oficiais()
    sincronizar_todos_codigos_oficiais()   # idempotente

    aluno.refresh_from_db()
    prof.refresh_from_db()
    ua.refresh_from_db()
    up.refresh_from_db()
    assert codigo_valido(aluno.matricula, escola.codigo_escola)
    assert codigo_valido(prof.codigo, escola.codigo_escola)
    assert ua.codigo_acesso == aluno.matricula and ua.check_password(aluno.matricula)   # senha inicial segue o código
    assert up.codigo_acesso == prof.codigo and up.check_password('MinhaSenhaNova2026!')  # senha redefinida mantém-se


def test_login_com_o_novo_codigo_de_aluno_e_professor(client):
    escola = _escola('Escola Login', 'NIF_LOG', 'log@sige.mz')
    aluno = Aluno.objects.create(escola=escola, matricula='x', nome='D', data_nascimento='2009-01-01', genero='M')
    prof = Professor.objects.create(escola=escola, nome='P', email='plog@log.mz', especialidade='Química')
    from apps.accounts.serializers import LoginSerializer
    for cod in (aluno.matricula, prof.codigo):
        s = LoginSerializer(data={'codigo': cod, 'password': cod})
        assert s.is_valid(), s.errors
        assert s.validated_data['user'].codigo_acesso == cod


def test_prefixos_so_para_director_pedagogico_e_secretaria():
    from apps.tenants.views import garantir_contas_institucionais_escola
    escola = _escola('Escola Pref', 'NIF_PREF', 'pref@sige.mz')
    gd, dp, sec = garantir_contas_institucionais_escola(escola)
    assert gd.codigo_acesso.startswith('GD') and dp.codigo_acesso.startswith('DP') and sec.codigo_acesso.startswith('SECR')
    for u, pref in ((gd, 'GD'), (dp, 'DP'), (sec, 'SECR')):
        assert codigo_valido(u.codigo_acesso, escola.codigo_escola, pref)
        assert not codigo_valido(u.codigo_acesso, escola.codigo_escola)       # sem o prefixo certo não vale como código comum
    prof = Professor.objects.create(escola=escola, nome='P', email='pp@pref.mz', especialidade='Biologia')
    assert prof.codigo[0].isdigit()
    # sequencial partilhado por todos os perfis, com ou sem prefixo
    seqs = [int(partes_do_codigo(c)['seq']) for c in (gd.codigo_acesso, dp.codigo_acesso, sec.codigo_acesso, prof.codigo)]
    assert seqs == sorted(set(seqs))


def test_director_de_turma_e_de_classe_usam_o_codigo_do_professor():
    escola = _escola('Escola DT', 'NIF_DT', 'dt@sige.mz')
    prof = Professor.objects.create(escola=escola, nome='P', email='pdt@dt.mz', especialidade='Física')
    t = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026', director_turma=prof, director_classe=prof,
                             dt_status_homologacao='HOMOLOGADO', dc_status_homologacao='HOMOLOGADO')
    assert t.codigo_director_turma == prof.codigo and t.codigo_director_classe == prof.codigo
    from apps.accounts.serializers import LoginSerializer
    s = LoginSerializer(data={'codigo': prof.codigo, 'password': prof.codigo})
    assert s.is_valid(), s.errors
    assert s.validated_data['user'].professor_id == prof.id
