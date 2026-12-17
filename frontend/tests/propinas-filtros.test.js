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
assert.ok(ini > 0 && fim > ini && estadoIni > 0 && estadoIni < ini, 'blocos de filtros não encontrados em app.js');
const cgIni = APP.indexOf('const CG_TIPOS');
const cgFim = APP.indexOf('// [[CG-FIM]]');
assert.ok(cgIni > 0 && cgFim > cgIni, 'cgFiltrar não encontrado em app.js');
// estado + totais + filtros (tudo entre «estadoEfectivoPagamento» e o «Resumo financeiro») e o bloco de «Ver as cobranças»
const CODIGO = APP.slice(estadoIni, fim) + '\n' + APP.slice(cgIni, cgFim);

function ambiente() {
  const els = {};
  ['filtroTipoPagamentos', 'filtroRefPagamentos', 'filtroClassePagamentos', 'filtroTurmaPagamentos',
    'filtroBuscaPagamentos', 'filtroEstadoPagamentos'].forEach(id => { els[id] = { id, value: '', disabled: false, innerHTML: '' }; });
  const ctx = {
    window: {}, document: { getElementById: id => els[id] || null }, formatarMoedaTexto: v => String(v), PERFIS_GERAM_COBRANCAS: [], state: { user: {} },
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

const COM_VALOR = [
  pag({ mes_referencia: 'MATRIC-2026', classe: '10ª Classe', turma_id: 't10a', turma_nome: '10A', aluno_id: 'a1', aluno_nome: 'Ana Sitoe', valor: 500, status: 'PAGO', valor_pago: 500 }),
  pag({ mes_referencia: 'MATRIC-2026', classe: '10ª Classe', turma_id: 't10a', turma_nome: '10A', aluno_id: 'a2', aluno_nome: 'Carlos Muianga', valor: 500 }),
  pag({ mes_referencia: '2026-02', classe: '10ª Classe', turma_id: 't10a', turma_nome: '10A', aluno_id: 'a1', aluno_nome: 'Ana Sitoe', valor: 1000, data_vencimento: '2026-02-10' }),
  pag({ mes_referencia: '2026-03', classe: '10ª Classe', turma_id: 't10a', turma_nome: '10A', aluno_id: 'a1', aluno_nome: 'Ana Sitoe', valor: 1000 }),
  pag({ mes_referencia: 'EXAME-2026-1E', classe: '12ª Classe', turma_id: 't12a', turma_nome: '12A', aluno_id: 'a3', aluno_nome: 'Beto Cossa', valor: 300, status: 'CANCELADO' }),
];

test('relatório por tipo: um bloco por tipo, com cada referência e o total geral', () => {
  const { ctx } = ambiente();
  const rel = ctx.cgRelatorio(COM_VALOR);
  assert.deepStrictEqual(Array.from(rel.grupos, g => g.tipo), ['MATRICULA', 'MENSALIDADE', 'EXAME']);
  const mat = rel.grupos[0].total;
  assert.strictEqual(mat.n, 2);
  assert.strictEqual(mat.alunos, 2);
  assert.strictEqual(mat.facturado, 1000);
  assert.strictEqual(mat.pago, 500);
  assert.strictEqual(mat.pendente, 500);
  assert.strictEqual(mat.taxa, 50);
  const mens = rel.grupos[1];
  assert.deepStrictEqual(Array.from(mens.refs, r => r.ref), ['2026-02', '2026-03']);
  assert.strictEqual(mens.total.atraso, 1000, 'a de 2026-02 já venceu');
  assert.strictEqual(mens.total.pendente, 1000);
  assert.strictEqual(rel.grupos[2].total.n, 0, 'cancelada não conta');
  assert.strictEqual(rel.geral.n, 4);
  assert.strictEqual(rel.geral.facturado, 3000);
});

test('linhas do relatório: tipo, referências e TOTAL GERAL, com as colunas do cabeçalho', () => {
  const { ctx } = ambiente();
  const linhas = ctx.cgLinhasRelatorio(ctx.cgRelatorio(COM_VALOR));
  assert.ok(linhas.every(l => l.length === vm.runInContext('CG_CABECALHOS_RELATORIO.length', ctx)));
  assert.strictEqual(linhas[0][0], 'MATRÍCULAS');
  assert.ok(linhas.some(l => l[0] === 'Referência 2026-03'));
  assert.strictEqual(linhas[linhas.length - 1][0], 'TOTAL GERAL');
});

test('linhas da lista: todas as cobranças, ordenadas por classe, turma e aluno', () => {
  const { ctx } = ambiente();
  const linhas = ctx.cgLinhasLista(COM_VALOR);
  assert.strictEqual(linhas.length, 5);
  assert.ok(linhas.every(l => l.length === vm.runInContext('CG_CABECALHOS_LISTA.length', ctx)));
  assert.strictEqual(linhas[0][3], '10ª Classe');
  assert.strictEqual(linhas[4][3], '12ª Classe');
  assert.strictEqual(linhas[0][0], '1');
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

test('a janela desenha Lista e Relatório por tipo sem erros e liga a exportação', () => {
  const { ctx, els } = ambiente();
  const el = id => { els[id] = els[id] || { id, value: '', disabled: false, innerHTML: '', textContent: '', classList: { s: new Set(), toggle(c, on) { on ? this.s.add(c) : this.s.delete(c); } } }; return els[id]; };
  ['cgTipos', 'cgVistas', 'cgVistaLista', 'cgVistaRel', 'cgBtnPdf', 'cgBtnExcel', 'cgRef', 'cgClasse', 'cgTurma', 'cgTabela', 'cgResumo', 'cgRelCorpo'].forEach(el);
  ctx.window._cg = { lista: COM_VALOR, ano: '2026', tipo: '', ref: '', classe: '', turma: '', busca: '', limite: 100, vista: 'lista' };
  ctx.cgActualizar();
  assert.ok(els.cgTabela.innerHTML.includes('Ana Sitoe'));
  assert.ok(els.cgTipos.innerHTML.includes('Mensalidades') && els.cgTipos.innerHTML.includes('Inscrições de Exame'));
  assert.strictEqual(els.cgBtnPdf.disabled, false);
  assert.ok(els.cgVistaRel.classList.s.has('d-none'));
  ctx.cgDefinirVista('relatorio');
  assert.ok(!els.cgVistaRel.classList.s.has('d-none') && els.cgVistaLista.classList.s.has('d-none'));
  assert.ok(els.cgRelCorpo.innerHTML.includes('Matrículas') && els.cgRelCorpo.innerHTML.includes('TOTAL GERAL'));
  ctx.cgDefinirTipo('MENSALIDADE');
  assert.ok(!els.cgRelCorpo.innerHTML.includes('Matrículas') && els.cgRelCorpo.innerHTML.includes('2026-03'));
  // sem cobranças: estado vazio real e exportação desligada
  ctx.window._cg = { lista: [], ano: '2026', tipo: '', ref: '', classe: '', turma: '', busca: '', limite: 100, vista: 'lista' };
  ctx.cgActualizar();
  assert.strictEqual(els.cgBtnPdf.disabled, true);
  assert.ok(els.cgTabela.innerHTML.includes('Ainda não há cobranças'));
});