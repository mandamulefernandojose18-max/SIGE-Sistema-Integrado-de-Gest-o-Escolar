// Propinas & Mensalidades: filtros em cascata (Tipo → Referência, Classe → Turma), pesquisa, estado e cobranças geradas.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const APP = fs.readFileSync(path.join(__dirname, '..', 'js', 'app.js'), 'utf8');
const ini = APP.indexOf('const PAG_JANELA');
const fim = APP.indexOf('// Linhas do «Resumo financeiro»');
const estadoIni = APP.indexOf('function estadoEfectivoPagamento');
const estadoFim = APP.indexOf('function calcularTotaisPagamentos');
assert.ok(ini > 0 && fim > ini && estadoIni > 0 && estadoFim > estadoIni, 'blocos de filtros não encontrados em app.js');
const cgIni = APP.indexOf('function cgFiltrar');
const cgFim = APP.indexOf('async function modalVerCobrancasGeradas');
assert.ok(cgIni > 0 && cgFim > cgIni, 'cgFiltrar não encontrado em app.js');
const CODIGO = APP.slice(estadoIni, estadoFim) + '\n' + APP.slice(ini, fim) + '\n' + APP.slice(cgIni, cgFim);

function ambiente() {
  const els = {};
  ['filtroTipoPagamentos', 'filtroRefPagamentos', 'filtroClassePagamentos', 'filtroTurmaPagamentos',
    'filtroBuscaPagamentos', 'filtroEstadoPagamentos'].forEach(id => { els[id] = { id, value: '', disabled: false, innerHTML: '' }; });
  const ctx = {
    window: {}, document: { getElementById: id => els[id] || null },
    escapeHtml: v => String(v ?? ''), console,
  };
  vm.createContext(ctx);
  vm.runInContext(CODIGO, ctx);
  // As <option> não existem no DOM falso: guarda as opções para que `value` seja aceite como no browser
  return { ctx, els };
}

const pag = (extra) => ({ id: Math.random().toString(36), status: 'PENDENTE', data_vencimento: '2099-01-01', ...extra });
const DADOS = [
  pag({ mes_referencia: 'MATRIC-2026', tipo: 'MATRICULA', classe: '10ª Classe', turma_id: 't10a', turma_nome: '10A', aluno_nome: 'Ana Sitoe', aluno_matricula: 'M1' }),
  pag({ mes_referencia: '2026-03', tipo: 'MENSALIDADE', classe: '10ª Classe', turma_id: 't10a', turma_nome: '10A', aluno_nome: 'Ana Sitoe', aluno_matricula: 'M1' }),
  pag({ mes_referencia: '2026-03', tipo: 'MENSALIDADE', classe: '12ª Classe', turma_id: 't12a', turma_nome: '12A', aluno_nome: 'Beto Cossa', aluno_matricula: 'M2', status: 'PAGO' }),
  pag({ mes_referencia: 'EXAME-2026-1E', tipo: 'EXAME', classe: '12ª Classe', turma_id: 't12a', turma_nome: '12A', aluno_nome: 'Beto Cossa', aluno_matricula: 'M2' }),
];

test('o tipo vem da referência quando a API não o traz', () => {
  const { ctx } = ambiente();
  assert.strictEqual(ctx.pagTipoDe({ mes_referencia: 'MATRIC-2026' }), 'MATRICULA');
  assert.strictEqual(ctx.pagTipoDe({ mes_referencia: 'EXAME-2026-2E' }), 'EXAME');
  assert.strictEqual(ctx.pagTipoDe({ mes_referencia: '2026-11' }), 'MENSALIDADE');
  assert.strictEqual(ctx.pagTipoDe({ mes_referencia: 'Propina extra' }), 'OUTRO');
});

test('sem filtros aparecem todas as cobranças', () => {
  const { ctx } = ambiente();
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 4);
});

test('Tipo e Referência filtram em cascata', () => {
  const { ctx, els } = ambiente();
  ctx.pagamentosPrepararFiltros(DADOS, false);
  assert.ok(els.filtroTipoPagamentos.innerHTML.includes('Matrículas') && els.filtroTipoPagamentos.innerHTML.includes('Mensalidades'));
  els.filtroTipoPagamentos.value = 'MENSALIDADE';
  ctx.pagamentosPrepararFiltros(DADOS, false);
  assert.ok(!els.filtroRefPagamentos.innerHTML.includes('MATRIC-2026'), 'só referências do tipo escolhido');
  assert.ok(els.filtroRefPagamentos.innerHTML.includes('2026-03'));
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 2);
});

test('Classe limita as turmas e a turma limita as cobranças', () => {
  const { ctx, els } = ambiente();
  els.filtroClassePagamentos.value = '12ª Classe';
  ctx.pagamentosPrepararFiltros(DADOS, false);
  assert.ok(els.filtroTurmaPagamentos.innerHTML.includes('12A') && !els.filtroTurmaPagamentos.innerHTML.includes('10A'));
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 2);
  els.filtroTurmaPagamentos.value = 't12a';
  els.filtroEstadoPagamentos.value = 'PAGO';
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 1);
});

test('a pesquisa encontra por nome ou matrícula', () => {
  const { ctx, els } = ambiente();
  els.filtroBuscaPagamentos.value = 'cossa';
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 2);
  els.filtroBuscaPagamentos.value = 'm1';
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 2);
  els.filtroBuscaPagamentos.value = 'inexistente';
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 0);
});

test('«Ver as cobranças geradas»: filtra por tipo, referência, classe, turma e pesquisa', () => {
  const { ctx } = ambiente();
  assert.strictEqual(ctx.cgFiltrar(DADOS, {}).length, 4, 'Todas');
  assert.strictEqual(ctx.cgFiltrar(DADOS, { tipo: 'MATRICULA' }).length, 1);
  assert.strictEqual(ctx.cgFiltrar(DADOS, { tipo: 'MENSALIDADE' }).length, 2);
  assert.strictEqual(ctx.cgFiltrar(DADOS, { tipo: 'EXAME' }).length, 1);
  assert.strictEqual(ctx.cgFiltrar(DADOS, { tipo: 'MENSALIDADE', ref: '2026-03', classe: '12ª Classe' }).length, 1);
  assert.strictEqual(ctx.cgFiltrar(DADOS, { turma: 't10a' }).length, 2);
  assert.strictEqual(ctx.cgFiltrar(DADOS, { busca: ' COSSA ' }).length, 2);
  assert.strictEqual(ctx.cgFiltrar(DADOS, { tipo: 'EXAME', busca: 'ana' }).length, 0);
});

test('vindo de «Gerar», abre já na referência gerada (e só uma vez)', () => {
  const { ctx, els } = ambiente();
  ctx.window._sigeFiltroPagamentosInicial = { tipo: 'EXAME', ref: 'EXAME-2026-1E', classe: '12ª Classe', turmaId: '' };
  ctx.pagamentosPrepararFiltros(DADOS, true);
  assert.strictEqual(els.filtroTipoPagamentos.value, 'EXAME');
  assert.strictEqual(els.filtroRefPagamentos.value, 'EXAME-2026-1E');
  assert.strictEqual(ctx.window._sigeFiltroPagamentosInicial, null);
  assert.strictEqual(ctx.pagamentosAplicarFiltros(DADOS).length, 1);
});
