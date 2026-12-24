"""Obriga a Síntese de cada portal a acompanhar as funcionalidades (skill `dashboard-portais`).

Os menus reais são lidos do `frontend/js/app.js` (executados em Node): página acrescentada, retirada ou mudada de
portal sem a respectiva entrada em `apps/dashboard/sintese.py` faz falhar estes testes, e o deploy não avança.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.alunos.models import Aluno
from apps.dashboard.sintese import INDICADORES, PAGINAS_DE_RESUMO, PAINEL_POR_ROLE, PORTAIS
from apps.professores.models import Professor
from apps.tenants.models import Escola, Plano, SaasAssinatura, SaasFatura, SaasPagamento, SaasPlano
from apps.turmas.models import Turma

FRONTEND = Path(__file__).resolve().parents[2] / 'frontend' / 'js'

_LER_MENUS = r"""
const fs = require('fs'), vm = require('vm');
const linhas = fs.readFileSync(process.argv[1], 'utf8').split(/\r?\n/);
// A declaração dos menus e todos os blocos de topo que os alteram, onde quer que estejam no ficheiro.
const blocos = [];
for (let i = 0; i < linhas.length; i++) {
  const declara = linhas[i].startsWith('const MENUS_POR_PAINEL');
  if (!declara && !linhas[i].startsWith('[')) continue;
  const fim = declara ? /^\};$/ : /^\}\)\)?;$/;
  let j = i;
  while (j < linhas.length && !fim.test(linhas[j])) j++;
  const bloco = linhas.slice(i, j + 1).join('\n');
  if (declara || bloco.includes('MENUS_POR_PAINEL')) { blocos.push(bloco); i = j; }
}
const codigo = blocos.join('\n');
const alteracoes = (t) => (t.match(/\bmenu\.(splice|push|unshift)\(/g) || []).length;
if (alteracoes(codigo) !== alteracoes(linhas.join('\n'))) {
  throw new Error('Há menus alterados fora dos blocos lidos por este teste (use um bloco de topo [...].forEach).');
}
const ctx = {};
vm.runInNewContext(codigo + '\n;this.M = MENUS_POR_PAINEL;', ctx);
process.stdout.write(JSON.stringify(Object.fromEntries(Object.entries(ctx.M).map(([p, l]) => [p, l.map(m => m.id)]))));
"""

def menus_do_frontend():
    node = shutil.which('node')
    assert node, 'O Node.js é necessário para ler os menus do frontend.'
    saida = subprocess.run([node, '-e', _LER_MENUS, str(FRONTEND / 'app.js')], capture_output=True, check=True)
    return json.loads(saida.stdout.decode('utf-8'))


def test_cada_portal_tem_a_sua_pagina_de_resumo():
    for painel, paginas in menus_do_frontend().items():
        assert PAGINAS_DE_RESUMO & set(paginas), f'{painel} não tem dashboard nem síntese no menu'


def test_a_sintese_acompanha_os_menus_de_todos_os_portais():
    menus = menus_do_frontend()
    assert set(menus) == set(PORTAIS), 'Portais diferentes entre app.js e sintese.PORTAIS'
    for painel, paginas in menus.items():
        esperadas = set(paginas) - PAGINAS_DE_RESUMO
        registadas = set(PORTAIS[painel])
        assert not esperadas - registadas, (
            f'{painel}: páginas sem lugar na síntese: {sorted(esperadas - registadas)}. '
            'Acrescente-as em apps/dashboard/sintese.py (skill dashboard-portais).')
        assert not registadas - esperadas, f'{painel}: a síntese tem páginas que já não existem: {sorted(registadas - esperadas)}'


def test_todas_as_paginas_tem_indicador():
    paginas = {p for lista in PORTAIS.values() for p in lista}
    assert not paginas - set(INDICADORES), f'Páginas sem indicador: {sorted(paginas - set(INDICADORES))}'
    assert not set(INDICADORES) - paginas, f'Indicadores sem página: {sorted(set(INDICADORES) - paginas)}'


def _escola(sufixo):
    plano = Plano.objects.create(nome=f'PLANO_SINTESE_{sufixo}', preco=2000, duracao_dias=30)
    return Escola.objects.create(nome=f'Escola {sufixo}', nif_cnpj=f'NIF_SINT_{sufixo}', email=f'{sufixo}@sige.mz',
                                 status='ATIVA', plano=plano, ano_letivo_ativo=2026)


def _sintese(user, query=''):
    return _pedir(user, f'/api/v1/dashboard/sintese/{query}')


def _pedir(user, url):
    cliente = APIClient()
    # token real (não force_authenticate): o pedido passa pelas barreiras de perfil e de plano, como em produção
    cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    return cliente.get(url)


@pytest.mark.django_db
@pytest.mark.parametrize('role', sorted(PAINEL_POR_ROLE))
def test_sintese_de_cada_perfil_sem_falhas(role):
    escola = None if role == 'SUPERADMIN' else _escola('A')
    extra = {}
    if role == 'PROFESSOR':
        extra['professor_id'] = Professor.objects.create(escola=escola, nome='Docente', apelido='Teste',
                                                         email='doc@sige.mz', especialidade='Matemática').id
    if role in ('ALUNO', 'ENCARREGADO'):
        extra['aluno_id'] = Aluno.objects.create(escola=escola, matricula='M1', nome='Aluno', apelido='Teste',
                                                 genero='F', data_nascimento='2010-01-01').id
    # o cadastro de professor cria a própria conta; usa-se essa
    user = Usuario.objects.filter(professor_id=extra.get('professor_id')).first() if role == 'PROFESSOR' else None
    if not user:
        user = Usuario.objects.create_user(email=f'{role.lower()}@sige.mz', password='Senha12345!', role=role,
                                           escola=escola, **extra)
    res = _sintese(user)
    assert res.status_code == 200, res.data
    dados = res.data['data']
    painel = PAINEL_POR_ROLE[role]
    assert dados['painel'] == painel
    assert dados['falhas'] == []
    assert set(dados['itens']) == set(PORTAIS[painel])


@pytest.mark.django_db
def test_superadmin_a_inspeccionar_e_isolamento_entre_escolas():
    a, b = _escola('A'), _escola('B')
    Aluno.objects.create(escola=b, matricula='M1', nome='Outro', apelido='Aluno', genero='M', data_nascimento='2010-01-01')
    director = Usuario.objects.create_user(email='dir@sige.mz', password='Senha12345!', role='DIRECTOR_ESCOLA', escola=a)
    res = _sintese(director, f'?escola_id={b.id}')
    assert res.data['data']['itens']['alunos'][0]['v'] == 0   # não vê os alunos da escola B

    admin = Usuario.objects.create_user(email='sa@sige.mz', password='Senha12345!', role='SUPERADMIN')
    res = _sintese(admin, f'?escola_id={b.id}')
    assert res.data['data']['painel'] == 'painel-escola'
    assert res.data['data']['falhas'] == []
    assert res.data['data']['itens']['alunos'][0]['v'] == 1


@pytest.mark.django_db
def test_graficos_com_dados_reais_e_financas_so_para_quem_pode():
    a = _escola('A')
    turma = Turma.objects.create(escola=a, nome='A', grau_ano='10ª Classe', ano_letivo='2026')
    Aluno.objects.create(escola=a, turma=turma, matricula='M1', nome='Aluna', apelido='Teste', genero='F',
                         data_nascimento='2010-01-01')
    director = Usuario.objects.create_user(email='dir@sige.mz', password='Senha12345!', role='DIRECTOR_ESCOLA', escola=a)
    graficos = {g['id']: g for g in _sintese(director).data['data']['graficos']}
    assert graficos['alunos_classe']['rotulos'] == ['10ª Classe']
    assert graficos['alunos_classe']['series'][0]['dados'] == [1]
    assert graficos['genero']['series'][0]['dados'] == [0, 1]
    assert 'financas_mes' in graficos

    dap = Usuario.objects.create_user(email='dap@sige.mz', password='Senha12345!', role='DAP', escola=a)
    ids = {g['id'] for g in _sintese(dap).data['data']['graficos']}
    assert not ids & {'financas_mes', 'receitas_despesas', 'pagamentos_estado'}


@pytest.mark.django_db
def test_superadmin_navega_por_instituicao():
    a, b = _escola('A'), _escola('B')
    Aluno.objects.create(escola=a, matricula='M1', nome='Aluna', apelido='Teste', genero='F', data_nascimento='2010-01-01')
    Usuario.objects.create_user(email='sec@sige.mz', password='Senha12345!', role='SECRETARIA', escola=a)
    plano = SaasPlano.objects.create(nome='PLANO_SAAS_SINT', preco_mensal=1000)
    ass = SaasAssinatura.objects.create(instituicao=a, plano=plano, proxima_fatura_em='2027-01-01')
    fatura = SaasFatura.objects.create(assinatura=ass, instituicao=a, numero_fatura='F-1', periodo_inicio='2026-11-01',
                                       periodo_fim='2026-11-30', valor=1000, valor_pago=400, data_abertura='2026-11-01',
                                       data_limite='2026-11-10', estado='paga_parcial')
    SaasPagamento.objects.create(fatura=fatura, instituicao=a, metodo='M-Pesa', referencia='R1', valor=400, estado='confirmado')

    admin = Usuario.objects.create_user(email='sa@sige.mz', password='Senha12345!', role='SUPERADMIN')
    assert {e['nome'] for e in _sintese(admin).data['data']['escolas']} == {'Escola A', 'Escola B'}
    dados = _pedir(admin, f'/api/v1/dashboard/escola/?id={a.id}').data['data']
    perfis = {u['perfil']: u['activos'] for u in dados['utilizadores']}
    assert perfis['Secretaria'] == 1 and dados['alunos_matriculados'] == 1
    assert dados['totais'] == {'facturado': 1000.0, 'pago': 400.0, 'divida': 600.0, 'faturas': 1}
    assert dados['pagamentos'][0]['referencia'] == 'R1'
    assert _pedir(admin, f'/api/v1/dashboard/escola/?id={b.id}').data['data']['totais']['faturas'] == 0
    assert _pedir(admin, '/api/v1/dashboard/escola/?id=nao-existe').status_code == 404

    director = Usuario.objects.create_user(email='dir@sige.mz', password='Senha12345!', role='DIRECTOR_ESCOLA', escola=a)
    assert _pedir(director, f'/api/v1/dashboard/escola/?id={b.id}').status_code == 403
