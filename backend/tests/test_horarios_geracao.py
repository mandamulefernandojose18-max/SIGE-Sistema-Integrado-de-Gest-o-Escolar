import base64
import io

import pytest
from openpyxl import load_workbook
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.disciplinas.models import Disciplina
from apps.professores.models import AlocacaoDocente, Professor
from apps.tenants.models import Escola, Plano
from apps.turmas import horarios_motor as motor
from apps.turmas.models import HorarioEscolar, Turma

API = '/api/v1/turmas/horarios/'
# Carga oficial do 1º ciclo (34 tempos): o caso que a grelha antiga de 30 vagas não comportava.
CARGA = {'Língua Portuguesa': 5, 'Matemática': 5, 'Língua Inglesa': 3, 'Física': 3, 'Química': 3, 'Biologia': 3,
         'Geografia': 3, 'História': 3, 'Educação Visual': 2, 'Educação Física': 2, 'Agropecuária': 2}


def _slots(tempos=7):
    return [motor.Slot(d, t, 420 + (t - 1) * 50, 465 + (t - 1) * 50) for d in range(1, 6) for t in range(1, tempos + 1)]


def _sem_choques(aulas):
    for chave in ('turma', 'professor'):
        vistos = set()
        for a in aulas:
            if a.slot is None or getattr(a, chave) is None:
                continue
            k = (getattr(a, chave), a.slot.dia, a.slot.inicio)
            assert k not in vistos, f'choque de {chave}'
            vistos.add(k)


def test_motor_coloca_tudo_sem_choques_com_professores_partilhados():
    turmas = [f't{i}' for i in range(6)]
    aulas = [motor.Aula(t, d, professor=f'p-{d}-{i // 3}', nucleo=d == 'Matemática')
             for i, t in enumerate(turmas) for d, n in CARGA.items() for _ in range(n)]
    falta = motor.gerar({t: _slots() for t in turmas}, aulas, segundos=20)
    assert not falta
    _sem_choques(aulas)


def test_motor_respeita_indisponibilidade_fixas_e_ocupacao_externa():
    s = _slots()
    fixa = motor.Aula('t1', 'A', professor='p', fixa=True, anterior=s[8])
    outras = [motor.Aula('t1', 'B', professor='p') for _ in range(4)]
    indisponivel = {('p', 1, x.inicio) for x in s if x.dia == 1}
    motor.gerar({'t1': s}, [fixa] + outras, [('p', '', x) for x in s if x.dia == 3], indisponivel, segundos=5)
    assert fixa.slot == s[8]
    assert all(a.slot and a.slot.dia not in (1, 3) for a in outras)
    _sem_choques([fixa] + outras)


def test_motor_diz_o_que_nao_coube():
    aulas = [motor.Aula('t1', f'd{i}') for i in range(8)]
    assert len(motor.gerar({'t1': _slots()[:5]}, aulas, segundos=3)) == 3


def _blocos_por_dia(aulas):
    """Tamanhos dos blocos seguidos de uma disciplina: [2, 2, 1]."""
    dias = {}
    for dia, tempo in aulas:
        dias.setdefault(dia, []).append(tempo)
    for tempos in dias.values():
        tempos.sort()
        assert tempos[-1] - tempos[0] == len(tempos) - 1, tempos  # seguidos, sem separar
    return sorted((len(t) for t in dias.values()), reverse=True)


def test_motor_respeita_duplas():
    slots = {'T': _slots()}
    aulas = [motor.Aula(turma='T', disciplina=d, professor=d, tamanho=n)
             for d, tamanhos in (('A', [2, 1]), ('B', [2, 2]), ('C', [2, 2, 1])) for n in tamanhos]
    assert motor.gerar(slots, aulas, segundos=5) == []
    for d, esperado in (('A', [2, 1]), ('B', [2, 2]), ('C', [2, 2, 1])):
        ocupados = [(a.slot.dia, t) for a in aulas if a.disciplina == d for t in motor.tempos_de(a.slot)]
        assert _blocos_por_dia(ocupados) == esperado, d
    _sem_choques(aulas)


def test_motor_separa_a_dupla_so_quando_nao_cabe():
    base = _slots()
    soltos = [s for s in base if s.tempo in (1, 3)]  # não há dois tempos seguidos
    aulas = [motor.Aula(turma='T', disciplina='A', professor='p', tamanho=2)]
    assert motor.gerar({'T': soltos}, aulas, segundos=2) == []
    assert len(aulas) == 2 and all(a.separada and a.slot for a in aulas)


def _logo_png():
    b = io.BytesIO()
    Image.new('RGB', (20, 20), (30, 58, 138)).save(b, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()


def _cliente(email, senha):
    c = APIClient()
    res = c.post('/api/v1/auth/login/', {'email': email, 'password': senha}, format='json')
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['token']}")
    return c


@pytest.mark.django_db
class TestHorariosApi:
    def setup_method(self):
        plano = Plano.objects.create(nome='PLANO_HOR', preco=2000, duracao_dias=30)
        self.escola = Escola.objects.create(nome='Escola H', nif_cnpj='NIF_HOR', email='h@sige.mz', status='ATIVA',
                                            plano=plano, ano_letivo_ativo='2026', usar_emblema_nacional=False,
                                            logo_base64=_logo_png())
        self.turmas = [Turma.objects.create(escola=self.escola, nome=f'Turma {i}', grau_ano='7ª Classe', ano_letivo='2026',
                                            sala=f'S{i}') for i in (1, 2)]
        self.profs = {}
        for i, (nome, n) in enumerate(CARGA.items()):
            d = Disciplina.objects.create(escola=self.escola, nome=nome, codigo=f'D{i}', classe='7ª Classe',
                                          ano_letivo='2026', carga_horaria=n)
            p = Professor.objects.create(escola=self.escola, nome=f'Prof{i}', apelido='X', email=f'p{i}@sige.mz',
                                         especialidade=nome, carga_horaria_semanal=24)
            self.profs[nome] = p
            for t in self.turmas:
                AlocacaoDocente.objects.create(escola=self.escola, professor=p, disciplina=d, turma=t)
        for email, papel in (('dap@h.mz', 'DAP'), ('dir@h.mz', 'DIRECTOR_ESCOLA'), ('sec@h.mz', 'SECRETARIA'),
                             ('fin@h.mz', 'FINANCEIRO')):
            Usuario.objects.create_user(email=email, password='Senha123!', role=papel, escola=self.escola)
        self.aluno = Aluno.objects.create(escola=self.escola, nome='Aluno', apelido='Um', turma=self.turmas[0],
                                          classe='7ª Classe', data_nascimento='2012-01-01', genero='M')
        Usuario.objects.create_user(email='al@h.mz', password='Senha123!', role='ALUNO', escola=self.escola, aluno_id=self.aluno.id)
        self.dap, self.dir, self.sec, self.fin, self.al = (
            _cliente(e, 'Senha123!') for e in ('dap@h.mz', 'dir@h.mz', 'sec@h.mz', 'fin@h.mz', 'al@h.mz'))
        prof = self.profs['Matemática']
        u = Usuario.objects.get(professor_id=prof.id)
        u.set_password('Senha123!')
        u.senha_redefinida = True
        u.save()
        self.prof = _cliente(u.email, 'Senha123!')

    def _novidades(self, c):
        return c.get(API + 'novidades/').data['data']['total']

    def test_ciclo_completo(self):
        v = self.dap.post(API + 'verificar/', {}, format='json').data['data']
        assert v['tempos'] == 68 and not [p for p in v['problemas'] if p['bloqueia']]

        r = self.dap.post(API + 'gerar/', {}, format='json')
        assert r.status_code == 200, r.data
        assert r.data['data']['colocadas'] == 68 and not r.data['data']['por_colocar']

        # rascunho: ninguém fora da gestão o vê, nem é avisado
        assert self.al.get(API + 'grelha/').data['data']['quadros'][0]['aulas'] == 0
        assert self.al.get(API).data.get('count', 0) == 0 if isinstance(self.al.get(API).data, dict) else not self.al.get(API).data
        assert self._novidades(self.al) == 0 and self._novidades(self.prof) == 0

        # só o Director publica
        assert self.dap.post(API + 'publicar/', {}, format='json').status_code == 403
        assert self.sec.post(API + 'gerar/', {}, format='json').status_code == 403
        r = self.dir.post(API + 'publicar/', {}, format='json')
        assert r.status_code == 200, r.data

        for c in (self.al, self.prof, self.sec, self.dap, self.dir):
            assert self._novidades(c) == 1
        # cada um ouve falar do que é seu, não do número de turmas da escola
        assert self.al.get(API + 'novidades/').data['data']['itens'][0]['descricao'] == 'O horário da turma foi actualizado.'
        assert self.prof.get(API + 'novidades/').data['data']['itens'][0]['descricao'] == 'O seu horário foi actualizado.'
        assert self.al.post(API + 'visto/', {}, format='json').status_code == 200
        assert self._novidades(self.al) == 0

        assert self.al.get(API + 'grelha/').data['data']['quadros'][0]['aulas'] == 34
        meu = self.prof.get(API + 'grelha/?professor_id=' + str(self.profs['Física'].id)).data['data']
        assert meu['quadros'][0]['aulas'] == 10 and 'Prof1' in meu['titulo']  # sempre o seu
        assert self.al.get(API + f'grelha/?turma_id={self.turmas[1].id}').status_code == 403
        assert self.fin.get(API + 'exportar/?ambito=geral').status_code == 403

    def test_exportacoes(self):
        self.dap.post(API + 'gerar/', {}, format='json')
        self.dir.post(API + 'publicar/', {}, format='json')
        t = self.turmas[0].id
        # o pessoal responde «com ou sem carimbo» (regra geral do sistema); o aluno nunca é perguntado
        assert self.sec.get(API + f'exportar/?turma_id={t}').status_code == 409
        for c, q in ((self.al, ''), (self.prof, '?carimbo=nao'), (self.sec, f'?turma_id={t}&carimbo=sim'),
                     (self.dir, '?ambito=geral&carimbo=nao')):
            r = c.get(API + 'exportar/' + q)
            assert r.status_code == 200 and r.content.startswith(b'%PDF'), (q, r.status_code, r.content[:300])
        assert self.al.get(API + 'exportar/?formato=xlsx').status_code == 403
        r = self.sec.get(API + 'exportar/?formato=xlsx&ambito=geral&carimbo=nao')
        assert r.status_code == 200
        ws = load_workbook(io.BytesIO(r.content)).active
        texto = ' '.join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
        assert 'Turma 1' in texto and 'Turma 2' in texto and 'Matemática' in texto

    def test_actualizar_mantem_e_aula_fixa_nao_se_move(self):
        self.dap.post(API + 'gerar/', {}, format='json')
        self.dir.post(API + 'publicar/', {}, format='json')
        for c in (self.al, self.prof):
            c.post(API + 'visto/', {}, format='json')
        r = self.dap.post(API + 'gerar/', {'actualizar': True}, format='json').data['data']
        assert r['mantidas'] == 68
        # sem alterações, publicar não incomoda ninguém
        self.dir.post(API + 'publicar/', {}, format='json')
        assert self._novidades(self.al) == 0

        aula = HorarioEscolar.objects.filter(turma=self.turmas[0]).first()
        assert self.dap.post(API + 'fixar/', {'aula_id': str(aula.id)}, format='json').status_code == 200
        self.dap.post(API + 'gerar/', {}, format='json')
        assert HorarioEscolar.objects.filter(turma=self.turmas[0], status_aprovacao='RASCUNHO', fixo=True,
                                             disciplina=aula.disciplina, dia_semana=aula.dia_semana, tempo=aula.tempo).exists()

    def test_mover_recusa_choque_de_professor(self):
        self.dap.post(API + 'gerar/', {}, format='json')
        t1, t2 = self.turmas
        alvo = HorarioEscolar.objects.filter(turma=t2).first()
        origem = next(h for h in HorarioEscolar.objects.filter(turma=t1, professor=alvo.professor)
                      if (h.dia_semana, h.tempo) != (alvo.dia_semana, alvo.tempo))
        r = self.dap.post(API + 'mover/', {'aula_id': str(origem.id), 'dia': alvo.dia_semana, 'tempo': alvo.tempo}, format='json')
        assert r.status_code == 400, r.data

    def test_disciplina_sem_carga_semanal_valida_e_assinalada(self):
        Disciplina.objects.filter(escola=self.escola, nome='História').update(carga_horaria=60)
        v = self.dap.post(API + 'verificar/', {}, format='json').data['data']
        assert any(p['bloqueia'] and 'História' in p['texto'] for p in v['problemas'])

    def test_dap_nao_altera_o_aprovado_directamente(self):
        self.dap.post(API + 'gerar/', {}, format='json')
        self.dir.post(API + 'publicar/', {}, format='json')
        aula = HorarioEscolar.objects.filter(turma=self.turmas[0]).first()
        assert self.dap.delete(f'{API}{aula.id}/').status_code in (200, 204)
        vigente = HorarioEscolar.objects.filter(turma=self.turmas[0], status_aprovacao='APROVADO')
        assert vigente.count() == 34
        assert HorarioEscolar.objects.filter(turma=self.turmas[0], status_aprovacao='RASCUNHO').count() == 33

    def _padrao(self, turma, nome):
        aulas = HorarioEscolar.objects.filter(turma=turma, disciplina__nome=nome, status_aprovacao='RASCUNHO')
        return _blocos_por_dia([(h.dia_semana, h.tempo) for h in aulas])

    def test_duplas_por_omissao_e_configuraveis(self):
        self.dap.post(API + 'gerar/', {}, format='json')
        for d in Disciplina.objects.filter(escola=self.escola):
            n = d.carga_horaria
            assert self._padrao(self.turmas[0], d.nome) == [2] * (n // 2) + [1] * (n % 2), (d.nome, n)
        # Actualizar mantém as duplas onde estavam
        r = self.dap.post(API + 'gerar/', {'actualizar': True}, format='json').data['data']
        assert r['mantidas'] == r['colocadas'] == 68

        assert self.sec.post(API + 'blocos/', {'disciplina': 'matemática', 'distribuicao': 'SIMPLES'}, format='json').status_code == 403
        r = self.dap.post(API + 'blocos/', {'disciplina': 'matemática', 'distribuicao': 'SIMPLES'}, format='json')
        assert r.status_code == 200 and r.data['data']['regras'][0]['distribuicao'] == 'SIMPLES'
        self.dap.post(API + 'gerar/', {}, format='json')
        assert set(self._padrao(self.turmas[0], 'Matemática')) == {1}
        r = self.dap.post(API + 'blocos/', {'disciplina': 'matemática', 'distribuicao': ''}, format='json')
        assert r.data['data']['regras'] == []

    def test_carga_horaria_dos_professores(self):
        self.dap.post(API + 'gerar/', {}, format='json')
        q = 'exportar/?ambito=carga&versao=rascunho&carimbo=nao'
        assert self.dap.get(API + q).content.startswith(b'%PDF')
        assert self.sec.get(API + q).status_code == 403
        r = self.dir.get(API + q + '&formato=xlsx')
        assert r.status_code == 200
        ws = load_workbook(io.BytesIO(r.content)).active
        linhas = [[c.value for c in row] for row in ws.iter_rows()]
        fisica = [l for l in linhas if len(l) > 5 and l[1] == 'Física']
        assert fisica and all(l[4] == l[5] > 0 and l[2] and l[3] for l in fisica)  # previsto = colocado
        assert sum(l[5] for l in linhas if len(l) > 5 and l[1] == 'TOTAL') == 68

    def test_aula_criada_a_mao_nasce_em_rascunho(self):
        d = Disciplina.objects.get(escola=self.escola, nome='Matemática')
        r = self.dap.post(API, {'turma': str(self.turmas[0].id), 'disciplina': str(d.id), 'dia_semana': 1, 'tempo': 1,
                                'hora_inicio': '07:00', 'hora_fim': '07:45', 'status_aprovacao': 'APROVADO'}, format='json')
        assert r.status_code == 201, r.data
        assert HorarioEscolar.objects.get().status_aprovacao == 'RASCUNHO'
