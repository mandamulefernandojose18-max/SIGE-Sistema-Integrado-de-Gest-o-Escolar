'use strict';
// O plano da escola no frontend: páginas fora do plano, menu, avisos da Direcção e modo de exportação.
// Carrega do js/app.js só o bloco do plano e exercita-o com um DOM simulado (sem rede, sem dados de escolas).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const APP = fs.readFileSync(path.join(__dirname, '..', 'js', 'app.js'), 'utf8');
const INICIO = '// ===== O plano da escola manda';
const FIM = 'function aplicarPermissoesVisualizacao(';
const bloco = APP.slice(APP.indexOf(INICIO), APP.indexOf(FIM));

function criar({ role = 'ADMIN_ESCOLA', tenant = null, plano = null, tenantSeleccionado = null } = {}) {
  const elementos = {};
  const area = {
    prepend(el) { elementos[el.id] = el; },
    appendChild(el) { elementos[el.id] = el; },
  };
  const novo = (id) => ({ id, style: {}, className: '', innerHTML: '', setAttribute() {}, remove() { delete elementos[this.id]; } });
  const nav = {};
  const armazenamento = (dados) => ({
    getItem: (k) => (k in dados ? dados[k] : null), setItem: (k, v) => { dados[k] = String(v); }, removeItem: (k) => { delete dados[k]; },
  });
  const local = {}; if (tenantSeleccionado) local.sige_selected_tenant = tenantSeleccionado;
  const sessao = {};
  const classes = {};
  const ctx = {
    state: { user: { role }, token: 't', tenant, plano },
    localStorage: armazenamento(local), sessionStorage: armazenamento(sessao),
    document: {
      getElementById: (id) => elementos[id] || nav[id] || null,
      querySelector: (sel) => (sel === 'main.content-area' ? area : null),
      querySelectorAll: () => [],
      createElement: () => novo(''),
      body: { classList: { toggle(c, on) { classes[c] = !!on; } } },
      head: { appendChild(el) { elementos[el.id] = el; } },
    },
    escapeHtml: (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
    idsDeVistasConhecidas: () => new Set(['dashboard', 'impressao', 'crm', 'exames', 'alunos']),
    MENUS_POR_PAINEL: {}, MAPA_PAINEIS: {}, VIEW_INICIAL_POR_ROLE: {}, paginaDeCargoPermitida: () => true,
    renderizarSidebarPorNivel() {}, navegarPara() {}, mostrarToast() {}, apiFetch: async () => ({ success: false }),
    Date, JSON, Array, Object, String, Number, isNaN, Promise, setInterval() {},
    console,
  };
  ctx.document.createElement = () => { const e = novo(''); return new Proxy(e, { set(o, k, v) { o[k] = v; return true; } }); };
  vm.createContext(ctx);
  vm.runInContext(bloco, ctx);
  // `const`/`let` do bloco não ficam no contexto: expõe o necessário
  return { ctx, nav, elementos, sessao, classes, esconder: (id) => { nav[id] = nav[id] || novo(id); return nav[id]; } };
}

const MAPA = { crm: 'comunicacao', exames: 'exames', 'estatistica-pedagogica': 'estatisticas' };

test('o bloco do plano existe no app.js', () => {
  assert.ok(bloco.length > 1000, 'bloco do plano não encontrado');
  assert.ok(!/FUNCIONALIDADE_POR_MENU\s*=/.test(APP), 'o mapa página→funcionalidade não pode ter cópia no frontend (vem da API)');
});

test('página fora do plano: devolve a funcionalidade em falta; do núcleo e do plano passam', () => {
  const { ctx } = criar({ tenant: { funcionalidades: ['exames'], menu_funcionalidades: MAPA } });
  assert.equal(vm.runInContext("funcionalidadeEmFaltaNoPlano('crm')", ctx), 'comunicacao');
  assert.equal(vm.runInContext("funcionalidadeEmFaltaNoPlano('exames')", ctx), null);
  assert.equal(vm.runInContext("funcionalidadeEmFaltaNoPlano('caderneta')", ctx), null, 'núcleo MEC nunca é bloqueado');
});

test('sem lista de funcionalidades (sem plano) ou SuperAdmin sem escola: acesso total', () => {
  const semPlano = criar({ tenant: { menu_funcionalidades: MAPA } });
  assert.equal(vm.runInContext("funcionalidadeEmFaltaNoPlano('crm')", semPlano.ctx), null);
  const root = criar({ role: 'SUPERADMIN', tenant: { funcionalidades: [], menu_funcionalidades: MAPA } });
  assert.equal(vm.runInContext("funcionalidadeEmFaltaNoPlano('crm')", root.ctx), null);
  const inspeccao = criar({ role: 'SUPERADMIN', tenant: { funcionalidades: [], menu_funcionalidades: MAPA }, tenantSeleccionado: 'abc' });
  assert.equal(vm.runInContext("funcionalidadeEmFaltaNoPlano('crm')", inspeccao.ctx), 'comunicacao', 'a inspeccionar uma escola vale o plano dela');
});

test('o menu esconde só o que o plano não inclui', () => {
  const t = criar({ tenant: { funcionalidades: ['exames'], menu_funcionalidades: MAPA } });
  const crm = t.esconder('nav-crm'), exames = t.esconder('nav-exames');
  vm.runInContext('aplicarFuncionalidadesPacoteNoMenu()', t.ctx);
  assert.equal(crm.style.display, 'none');
  assert.notEqual(exames.style.display, 'none');
});

test('subscrição expirada = só visualização: a Central de Impressão fecha, as páginas de consulta ficam', () => {
  const t = criar({ tenant: { funcionalidades: ['exames'], menu_funcionalidades: MAPA }, plano: { modo_leitura: { motivo: 'expirada' } } });
  assert.equal(vm.runInContext("paginaSoParaFicheiros('impressao')", t.ctx), true);
  assert.equal(vm.runInContext("paginaSoParaFicheiros('alunos')", t.ctx), false);
  const imp = t.esconder('nav-impressao'), alunos = t.esconder('nav-alunos');
  vm.runInContext('aplicarFuncionalidadesPacoteNoMenu()', t.ctx);
  assert.equal(imp.style.display, 'none');
  assert.notEqual(alunos.style.display, 'none');
  const normal = criar({ tenant: { funcionalidades: [], menu_funcionalidades: MAPA }, plano: {} });
  assert.equal(vm.runInContext("paginaSoParaFicheiros('impressao')", normal.ctx), false);
});

test('só visualização esconde os botões de exportar, descarregar, imprimir e importar', () => {
  const t = criar({ tenant: { funcionalidades: [], menu_funcionalidades: MAPA }, plano: { modo_leitura: { motivo: 'expirada' } } });
  vm.runInContext('aplicarModoLeituraNaPagina()', t.ctx);
  assert.equal(t.classes['modo-so-leitura'], true);
  const css = t.elementos.sigeEstiloSoLeitura.textContent;
  for (const palavra of ['xportar', 'mportar', 'mprimir', 'escarregar', 'PDF', 'Excel', 'Word']) assert.ok(css.includes(`[onclick*="${palavra}"]`), palavra);
  assert.ok(/display:none !important/.test(css));
  // Voltando a ter subscrição válida, tudo reaparece.
  t.ctx.state.plano = { modo_leitura: null };
  vm.runInContext('aplicarModoLeituraNaPagina()', t.ctx);
  assert.equal(t.classes['modo-so-leitura'], false);
  assert.equal(t.elementos.sigeEstiloSoLeitura, undefined);
});

const dir = (plano) => criar({ role: 'DIRECTOR_ESCOLA', tenant: { funcionalidades: [], menu_funcionalidades: MAPA }, plano });

test('avisos: só a Direcção; o mais grave primeiro', () => {
  const t = dir({
    assinatura: { estado: 'activa', dias: 2, data: '2027-01-02' },
    limites: [{ chave: 'alunos', rotulo: 'Alunos', atual: 4, limite: 5, percentagem: 80, nivel: 'aviso' }],
  });
  const avisos = vm.runInContext('avisosDoPlano()', t.ctx);
  assert.equal(avisos.length, 2);
  assert.equal(avisos[0].tipo, 'danger');
  assert.match(avisos[0].texto, /vence em 2 dia\(s\)/);
  assert.equal(avisos[1].tipo, 'info');
  const prof = criar({ role: 'PROFESSOR', tenant: { funcionalidades: [], menu_funcionalidades: MAPA }, plano: t.ctx.state.plano });
  assert.deepEqual(Array.from(vm.runInContext('avisosDoPlano()', prof.ctx)), []);
});

test('avisos por estado da assinatura e por proximidade do vencimento', () => {
  const nivel = (assinatura) => vm.runInContext('avisosDoPlano()', dir({ assinatura, limites: [] }).ctx)[0]?.tipo ?? null;
  assert.equal(nivel({ estado: 'em_atraso', dias: -2, data: '2026-12-10' }), 'warning');
  assert.equal(nivel({ estado: 'activa', dias: 3, data: '2026-12-20' }), 'danger');
  assert.equal(nivel({ estado: 'activa', dias: 7, data: '2026-12-20' }), 'warning');
  assert.equal(nivel({ estado: 'activa', dias: 15, data: '2026-12-20' }), 'info');
  assert.equal(nivel({ estado: 'activa', dias: 16, data: '2026-12-20' }), null, 'a mais de 15 dias não há aviso');
});

test('limites: atingido é grave', () => {
  const t = dir({ limites: [{ chave: 'turmas', rotulo: 'Turmas', atual: 10, limite: 10, percentagem: 100, nivel: 'atingido' }] });
  const a = vm.runInContext('avisosDoPlano()', t.ctx)[0];
  assert.equal(a.tipo, 'danger');
  assert.match(a.texto, /Limite do plano atingido: Turmas 10 de 10/);
});

test('subscrição expirada: aviso vermelho para TODOS os perfis, sem botão para quem não é Direcção, e sobrepõe-se ao resto', () => {
  const plano = { modo_leitura: { motivo: 'expirada' }, assinatura: { estado: 'restrita', dias: -9, data: '2026-12-06' },
    limites: [{ chave: 'alunos', rotulo: 'Alunos', atual: 5, limite: 5, percentagem: 100, nivel: 'atingido' }] };
  const d = dir(plano);
  const avisos = vm.runInContext('avisosDoPlano()', d.ctx);
  assert.equal(avisos.length, 1);
  assert.equal(avisos[0].tipo, 'danger');
  assert.match(avisos[0].texto, /inactiva e só pode visualizar/);
  assert.match(avisos[0].texto, /importar nem exportar/);
  assert.equal(avisos[0].botao, 'Regularizar a subscrição');
  const prof = criar({ role: 'PROFESSOR', tenant: { funcionalidades: [], menu_funcionalidades: MAPA }, plano });
  const doProf = vm.runInContext('avisosDoPlano()', prof.ctx);
  assert.equal(doProf.length, 1);
  assert.equal(doProf[0].botao, null);
  assert.match(doProf[0].texto, /Peça à Direcção/);
  // a faixa não se pode fechar
  vm.runInContext('renderizarAvisosDoPlano()', prof.ctx);
  assert.ok(!/btn-close/.test(prof.elementos.sigeFaixaPlano.innerHTML));
  assert.ok(!/<button/.test(prof.elementos.sigeFaixaPlano.innerHTML), 'sem botão para quem não é Direcção');
});

test('faixa: aviso leve fecha-se por sessão; aviso grave nunca se fecha', () => {
  const leve = dir({ assinatura: { estado: 'activa', dias: 12, data: '2027-01-01' }, limites: [] });
  vm.runInContext('renderizarAvisosDoPlano()', leve.ctx);
  const faixa = leve.elementos.sigeFaixaPlano;
  assert.ok(faixa, 'faixa criada');
  assert.match(faixa.innerHTML, /vence em 12 dia\(s\)/);
  assert.match(faixa.innerHTML, /btn-close/);
  vm.runInContext("fecharAvisoDoPlano('ass-vence-12')", leve.ctx);
  assert.equal(leve.sessao.sige_plano_aviso_fechado, 'ass-vence-12');

  const grave = dir({ modo_leitura: { motivo: 'expirada' }, limites: [] });
  grave.sessao.sige_plano_aviso_fechado = 'so-visualizacao';
  vm.runInContext('renderizarAvisosDoPlano()', grave.ctx);
  const f2 = grave.elementos.sigeFaixaPlano;
  assert.ok(f2, 'o aviso grave aparece mesmo que tenha sido fechado antes');
  assert.ok(!/btn-close/.test(f2.innerHTML));
});

test('lista de escolas do Super Admin: a validade é a da facturação; sem ela, o fim do contrato antigo', () => {
  const saas = fs.readFileSync(path.join(__dirname, '..', 'js', 'modules', 'painel-superadmin', 'saas.js'), 'utf8');
  const codigo = saas.slice(saas.indexOf('function dataFimEscolaSaaS'), saas.indexOf('function badgeDiasRestantesSaaS'));
  assert.ok(codigo.includes('function textoDataFimEscolaSaaS'), 'funções da validade não encontradas');
  const ctx = vm.createContext({ Date, isNaN, String, Math });
  vm.runInContext(codigo, ctx);
  const dia = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const f = (e) => vm.runInContext('dataFimEscolaSaaS(' + JSON.stringify(e) + ')', ctx);
  const comFacturacao = { validade: { origem: 'saas', data: '2027-01-20' }, assinaturas: [{ data_fim: '2026-10-25T00:00:00Z' }] };
  assert.equal(dia(f(comFacturacao)), '2027-01-20', 'a facturação manda sobre o contrato antigo');
  assert.equal(dia(f({ validade: { origem: 'legado', data: '2026-10-25' } })), '2026-10-25');
  assert.equal(dia(f({ assinaturas: [{ data_fim: '2026-10-25T12:00:00Z' }] })), '2026-10-25');
  assert.equal(f({}), null);
  assert.equal(vm.runInContext('textoDataFimEscolaSaaS({})', ctx), '-');
});

test('o texto dos avisos é escapado (sem HTML injectado)', () => {
  const t = dir({ limites: [{ chave: 'a', rotulo: '<img src=x onerror=alert(1)>', atual: 9, limite: 10, percentagem: 90, nivel: 'critico' }] });
  vm.runInContext('renderizarAvisosDoPlano()', t.ctx);
  const html = t.elementos.sigeFaixaPlano.innerHTML;
  assert.ok(!html.includes('<img'), html);
  assert.ok(html.includes('&lt;img'));
});
