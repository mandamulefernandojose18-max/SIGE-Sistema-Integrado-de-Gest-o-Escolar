"""Código oficial de utilizador: ``codigo_escola.ordem`` (ex.: 03029924.1) e senha inicial por perfil."""
import datetime

import pytest

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.professores.models import Professor
from apps.tenants.models import Escola
from apps.turmas.models import Turma
from common.utils.codigo_utilizador import (
    codigo_aluno_valido, codigo_de_entrada, codigo_valido, montar_codigo, montar_codigo_aluno, partes_do_codigo,
    partes_do_codigo_aluno, proxima_sequencia,
)
from common.utils.geografia_mocambique import sincronizar_todos_codigos_oficiais
from common.utils.senha_inicial import senha_inicial_efectiva

pytestmark = pytest.mark.django_db


def _escola(nome='Escola Cod', nif='NIF_CODU', email='codu@sige.mz'):
    return Escola.objects.create(nome=nome, nif_cnpj=nif, email=email, status='ATIVA')


def _login(codigo, senha):
    from apps.accounts.serializers import LoginSerializer
    s = LoginSerializer(data={'codigo': codigo, 'password': senha})
    return s.validated_data['user'] if s.is_valid() else None


def test_formato_e_validacao():
    assert montar_codigo('03029924', 1) == '03029924.1'
    assert montar_codigo('0101S0001', 27) == '0101S0001.27'
    cod = '03029924.12'
    assert codigo_valido(cod) and codigo_valido(cod, '03029924')
    assert not codigo_valido(cod, '0202S0001')
    assert partes_do_codigo(cod) == {'escola': '03029924', 'seq': '12'}
    # formatos antigos e lixo não valem
    assert not codigo_valido('0101S0001-2026-00001-7')
    assert not codigo_valido('GD0101S0001.1')
    assert not codigo_valido('03029924.0') and not codigo_valido('03029924.01')
    assert not codigo_valido(None)


def test_codigo_longo_do_aluno_separado_por_pontos_com_luhn():
    cod = montar_codigo_aluno('03029924', 2026, 6)
    assert cod.startswith('03029924.2026.00006.') and len(cod.split('.')) == 4
    assert codigo_aluno_valido(cod, '03029924') and not codigo_aluno_valido(cod, '0202S0001')
    errado = cod[:-1] + str((int(cod[-1]) + 1) % 10)
    assert not codigo_aluno_valido(errado)
    assert codigo_de_entrada(cod) == '03029924.6'


def test_aluno_tem_codigo_longo_nos_documentos_e_curto_para_entrar():
    escola = _escola('Escola Dois', 'NIF_DOIS', 'dois@sige.mz')
    a = Aluno.objects.create(escola=escola, matricula='x', nome='Z', data_nascimento='2009-03-05', genero='F',
                             ano_ingresso='2026')
    assert codigo_aluno_valido(a.matricula, escola.codigo_escola)
    conta = Usuario.objects.get(aluno_id=a.id)
    assert conta.codigo_acesso == f'{escola.codigo_escola}.1'
    assert a.codigo_encarregado == f'EE{escola.codigo_escola}.1'
    for entrada in (conta.codigo_acesso, a.matricula):
        assert _login(entrada, senha_inicial_efectiva(conta)).pk == conta.pk


def test_aluno_professor_e_funcionario_partilham_a_mesma_ordem_da_escola():
    escola = _escola()
    aluno = Aluno.objects.create(escola=escola, matricula='x', nome='A', data_nascimento='2009-01-01',
                                 genero='M', ano_ingresso='2025')
    prof = Professor.objects.create(escola=escola, nome='P', email='p@codu.mz', especialidade='Matemática')
    func = Usuario.objects.create_user(email='sec@codu.mz', password='SchoolPass2026!', role='FINANCEIRO', escola=escola)

    codigos = [codigo_de_entrada(aluno.matricula), prof.codigo, func.codigo_acesso]
    assert all(codigo_valido(c, escola.codigo_escola) for c in codigos)
    ordens = [int(partes_do_codigo(c)['seq']) for c in codigos]
    assert ordens == [1, 2, 3]                       # ordem de cadastramento, sem zeros à esquerda
    assert aluno.matricula == montar_codigo_aluno(escola.codigo_escola, '2025', 1)
    assert proxima_sequencia(escola.codigo_escola) == 4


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


def test_aluno_entra_com_codigo_e_senha_inicial_aleatoria():
    escola = _escola('Escola Aluno', 'NIF_AL', 'al@sige.mz')
    aluno = Aluno.objects.create(escola=escola, matricula='x', nome='D', data_nascimento='2009-03-05', genero='M')
    conta = Usuario.objects.get(aluno_id=aluno.id)
    senha = senha_inicial_efectiva(conta)
    assert _login(aluno.matricula, senha).aluno_id == aluno.id
    assert _login(aluno.matricula, senha.lower().replace('-', '')) is not None    # maiúsculas e hífen não contam
    assert _login(aluno.matricula, 'ZZZZ-9999') is None
    assert _login(aluno.matricula, '05.03.2009') is None          # a data de nascimento já não é a senha
    assert _login(aluno.matricula, '05032009') is None
    assert _login(aluno.matricula, aluno.matricula) is None       # o código também não


def test_professor_e_funcionario_entram_com_a_senha_inicial_e_nao_com_o_telefone():
    escola = _escola('Escola Tel', 'NIF_TEL', 'tel@sige.mz')
    prof = Professor.objects.create(escola=escola, nome='P', email='ptel@tel.mz', especialidade='Química',
                                    telefone='84 123 4567')
    conta = Usuario.objects.get(professor_id=prof.id)
    assert _login(prof.codigo, senha_inicial_efectiva(conta)).professor_id == prof.id
    assert _login(prof.codigo, '841234567') is None               # o telefone já não é a senha
    assert _login(prof.codigo, '+258 84 123 4567') is None
    assert _login(prof.codigo, prof.codigo) is None

    func = Usuario.objects.create_user(email='fin@tel.mz', role='FINANCEIRO', escola=escola, telefone='823456789')
    assert _login(func.codigo_acesso, '823456789') is None
    assert _login(func.codigo_acesso, senha_inicial_efectiva(func)).pk == func.pk


def test_funcionario_sem_senha_nao_fica_com_o_codigo_como_senha():
    escola = _escola('Escola SemTel', 'NIF_ST', 'st@sige.mz')
    func = Usuario.objects.create_user(email='sem@tel.mz', role='SECRETARIA', escola=escola)
    assert _login(func.codigo_acesso, func.codigo_acesso) is None
    assert _login(func.codigo_acesso, senha_inicial_efectiva(func)).pk == func.pk


def test_depois_de_mudar_a_senha_a_inicial_deixa_de_valer():
    escola = _escola('Escola Mud', 'NIF_MUD', 'mud@sige.mz')
    func = Usuario.objects.create_user(email='mud@mud.mz', role='FINANCEIRO', escola=escola, telefone='845550000')
    inicial = senha_inicial_efectiva(func)
    assert _login(func.codigo_acesso, inicial) is not None
    func.set_password('MinhaSenhaNova2026!')
    func.senha_redefinida = True
    func.save()
    func.refresh_from_db()
    assert func.senha_inicial_cifrada == ''                        # a cópia cifrada desaparece
    assert _login(func.codigo_acesso, inicial) is None
    assert _login(func.codigo_acesso, 'MinhaSenhaNova2026!') is not None


def test_recodificacao_converte_codigos_antigos_e_preserva_palavra_passe_redefinida():
    escola = _escola('Escola Rec', 'NIF_REC', 'rec@sige.mz')
    aluno = Aluno.objects.create(escola=escola, matricula='x', nome='C', data_nascimento='2009-01-01', genero='M')
    # simula dados antigos (formato anterior)
    Aluno.objects.filter(pk=aluno.pk).update(matricula='0101S0001-2026-00001-7')
    ua = Usuario.objects.get(aluno_id=aluno.id)
    Usuario.objects.filter(pk=ua.pk).update(codigo_acesso='0101S0001-2026-00001-7')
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
    assert codigo_aluno_valido(aluno.matricula, escola.codigo_escola)
    assert codigo_valido(prof.codigo, escola.codigo_escola)
    assert ua.codigo_acesso == codigo_de_entrada(aluno.matricula) and ua.check_password(senha_inicial_efectiva(ua)) and not ua.check_password('01.01.2009')   # senha inicial aleatória
    assert up.codigo_acesso == prof.codigo and up.check_password('MinhaSenhaNova2026!')  # senha redefinida mantém-se


def test_contas_da_direccao_usam_o_mesmo_formato_sem_prefixos():
    from apps.tenants.views import garantir_contas_institucionais_escola
    escola = _escola('Escola Pref', 'NIF_PREF', 'pref@sige.mz')
    gd, dp, sec = garantir_contas_institucionais_escola(escola)
    prof = Professor.objects.create(escola=escola, nome='P', email='pp@pref.mz', especialidade='Biologia')
    codigos = [gd.codigo_acesso, dp.codigo_acesso, sec.codigo_acesso, prof.codigo]
    assert all(codigo_valido(c, escola.codigo_escola) for c in codigos)
    assert all(c[0].isdigit() for c in codigos)
    ordens = [int(partes_do_codigo(c)['seq']) for c in codigos]
    assert ordens == sorted(set(ordens))


def test_director_de_turma_e_de_classe_usam_o_codigo_do_professor():
    escola = _escola('Escola DT', 'NIF_DT', 'dt@sige.mz')
    prof = Professor.objects.create(escola=escola, nome='P', email='pdt@dt.mz', especialidade='Física',
                                    telefone='842223344')
    t = Turma.objects.create(escola=escola, nome='Turma 1', grau_ano='10ª Classe', ano_letivo='2026', director_turma=prof, director_classe=prof,
                             dt_status_homologacao='HOMOLOGADO', dc_status_homologacao='HOMOLOGADO')
    assert t.codigo_director_turma == prof.codigo and t.codigo_director_classe == prof.codigo
    assert _login(prof.codigo, senha_inicial_efectiva(Usuario.objects.get(professor_id=prof.id))).professor_id == prof.id


def test_falha_ao_criar_a_conta_do_aluno_fica_registada(monkeypatch):
    from apps.alunos import models as modelos
    registos = []
    monkeypatch.setattr(modelos.logger, 'exception', lambda msg, *args: registos.append(msg % args))

    def rebenta(*args, **kwargs):
        raise RuntimeError('sem conta')

    monkeypatch.setattr(Usuario.objects, 'create_user', rebenta)
    escola = _escola('Escola Log', 'NIF_LOG', 'log@sige.mz')
    a = Aluno.objects.create(escola=escola, matricula='x', nome='L', data_nascimento='2009-01-01', genero='M')
    assert Aluno.objects.filter(pk=a.pk).exists()                       # a matrícula não se perde
    assert any('conta de acesso do aluno' in r and str(a.id) in r for r in registos)
