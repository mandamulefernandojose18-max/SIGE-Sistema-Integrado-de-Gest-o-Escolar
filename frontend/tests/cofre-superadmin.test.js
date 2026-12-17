// Cofre do Super Admin: Escola → Sector/Portal → pesquisa, sem lista aberta, e exportação com o mesmo filtro.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const CODIGO = fs.readFileSync(path.join(__dirname, '..', 'js', 'modules', 'painel-superadmin', 'usuarios-senhas.js'), 'utf8');

function ambiente({ escolas = [{ id: 'e1', codigo: '0101S001', nome: 'Escola Um' }] } = {}) {
  const els = {};
  const criar = (id, extra = {}) => {
    let html = '';
    els[id] = {
      id, value: '', disabled: false, textContent: '', selectedOptions: [{ textContent: '' }],
      get innerHTML() { return html; },
      set innerHTML(v) { html = v; this.value = ''; },
      ...extra,
    };
  };
  ['filtroEscolaCofre', 'filtroSectorCofre', 'filtroUsuarioCofre', 'cofreExportarPdf', 'cofreExportarXlsx',
    'tabelaCofreUsuariosCorpo', 'cofrePaginacaoInfo', 'cofrePagAnterior', 'cofrePagSeguinte'].forEach(id => criar(id));
  const chamadas = [];
  const descargas = [];
  const win = {};
  const ctx = {
    window: win,
    document: { getElementById: (id) => els[id] || null },
    apiFetch: async (url) => {
      chamadas.push(url);
      if (url.includes('escolas-opcoes')) return { success: true, data: escolas };
      return { success: true, data: [], meta: { total: 0, pagina: 1, paginas: 1 } };
    },
    downloadFicheiroBinario: async (url, nome) => { descargas.push([url, nome]); return true; },
    escapeHtml: (v) => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])),
    cacheUsuariosCofre: [],
    URLSearchParams, setTimeout, clearTimeout, console,
  };
  vm.createContext(ctx);
  vm.runInContext(CODIGO, ctx);
  return { els, win, chamadas, descargas, ctx };
}

const opcoes = (html) => [...html.matchAll(/<option value="([^"]*)">([^<]*)<\/option>/g)].map((m) => [m[1], m[2]]);
const pedidosCofre = (chamadas) => chamadas.filter(u => u.includes('usuarios-credenciais'));

test('sem escola nem pesquisa não se pede nem se mostra ninguém', async () => {
  const { els, win, chamadas } = ambiente();
  await win.carregarCofreUsuarios();
  assert.strictEqual(pedidosCofre(chamadas).length, 0);
  assert.ok(els.tabelaCofreUsuariosCorpo.innerHTML.includes('Seleccione a escola'));
  assert.strictEqual(els.cofreExportarPdf.disabled, true);
  assert.strictEqual(els.cofreExportarXlsx.disabled, true);
  els.filtroUsuarioCofre.value = 'ab';                     // pesquisa curta demais
  await win.carregarCofreUsuarios();
  assert.strictEqual(pedidosCofre(chamadas).length, 0);
});

test('o sector/portal depende da escola e tem os sete grupos', async () => {
  const { els, win } = ambiente();
  win.cofreMudouEscola();                                  // sem escola: bloqueado e a orientar
  assert.strictEqual(els.filtroSectorCofre.disabled, true);
  assert.ok(els.filtroSectorCofre.innerHTML.includes('Seleccione primeiro a escola'));
  els.filtroEscolaCofre.value = 'e1';
  win.cofreMudouEscola();
  assert.strictEqual(els.filtroSectorCofre.disabled, false);
  assert.deepStrictEqual(opcoes(els.filtroSectorCofre.innerHTML).map(o => o[1]), [
    'Todos os sectores e portais', 'Direcção', 'Sector Pedagógico', 'Secretaria', 'Finanças',
    'Portal do Professor', 'Portal do Aluno', 'Portal do Encarregado']);
  assert.strictEqual(els.cofreExportarPdf.disabled, false);
});

test('com escola e sector o pedido leva os dois filtros', async () => {
  const { els, win, chamadas } = ambiente();
  els.filtroEscolaCofre.value = 'e1';
  win.cofreMudouEscola();
  els.filtroSectorCofre.value = 'professores';
  await win.carregarCofreUsuarios();
  const pedido = pedidosCofre(chamadas).pop();
  assert.match(pedido, /escola=e1/);
  assert.match(pedido, /sector=professores/);
  assert.match(pedido, /tamanho=25/);
});

test('pesquisar com 3 letras funciona sem escola', async () => {
  const { els, win, chamadas } = ambiente();
  els.filtroUsuarioCofre.value = 'abc';
  await win.carregarCofreUsuarios();
  assert.match(pedidosCofre(chamadas).pop(), /q=abc/);
});

test('exportar usa o mesmo filtro e só com escola escolhida', async () => {
  const { els, win, descargas } = ambiente();
  await win.exportarCofreSuperAdmin('pdf');
  assert.strictEqual(descargas.length, 0);                 // sem escola não exporta
  els.filtroEscolaCofre.value = 'e1';
  win.cofreMudouEscola();
  els.filtroSectorCofre.value = 'alunos';
  await win.exportarCofreSuperAdmin('xlsx');
  assert.strictEqual(descargas.length, 1);
  assert.match(descargas[0][0], /usuarios-credenciais\/exportar\?/);
  assert.match(descargas[0][0], /escola=e1/);
  assert.match(descargas[0][0], /sector=alunos/);
  assert.match(descargas[0][0], /formato=xlsx/);
  assert.match(descargas[0][1], /\.xlsx$/);
});
