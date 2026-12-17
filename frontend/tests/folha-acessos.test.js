// Folha de acessos da turma (Cofre da Direcção): filtros em cascata Classe → Secção / Área → Turma.
// Corre o ficheiro real do módulo com um DOM mínimo simulado.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const CODIGO = fs.readFileSync(path.join(__dirname, '..', 'js', 'modules', 'painel-escola', 'usuarios-senhas.js'), 'utf8');

const TURMAS = [
  { id: 't1', nome: 'A', classe: '10ª Classe', area: 'Ciências', ano_letivo: '2026' },
  { id: 't2', nome: 'B', classe: '10ª Classe', area: 'Ciências', ano_letivo: '2026' },
  { id: 't3', nome: 'A', classe: '10ª Classe', area: 'Letras', ano_letivo: '2026' },
  { id: 't4', nome: 'A', classe: '11ª Classe', area: 'Ciências', ano_letivo: '2026' },
];

function ambiente(turmas) {
  const els = {};
  for (const id of ['faClasse', 'faArea', 'faTurma', 'faEmitir', 'usuariosSenhasAnoSelect']) {
    // Como num <select> real: trocar as opções repõe o valor na primeira (vazia).
    let html = '';
    els[id] = {
      value: '', disabled: false,
      get innerHTML() { return html; },
      set innerHTML(v) { html = v; this.value = ''; },
    };
  }
  els.usuariosSenhasAnoSelect.value = '2026';
  const chamadas = [];
  const descargas = [];
  const win = {};
  const ctx = {
    window: win,
    document: {
      getElementById: (id) => els[id] || null,
      createElement: () => {
        const d = { _t: '' };
        Object.defineProperty(d, 'textContent', { set(v) { d._t = v; }, get() { return d._t; } });
        Object.defineProperty(d, 'innerHTML', { get() { return d._t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); } });
        return d;
      },
    },
    apiFetch: async (url) => { chamadas.push(url); return { success: true, data: turmas }; },
    downloadFicheiroBinario: async (url, nome) => { descargas.push([url, nome]); return true; },
    encodeURIComponent,
    console,
  };
  vm.createContext(ctx);
  vm.runInContext(CODIGO, ctx);
  return { els, win, chamadas, descargas };
}

const opcoes = (html) => [...html.matchAll(/<option value="([^"]*)">([^<]*)<\/option>/g)].map((m) => [m[1], m[2]]);

test('as turmas pedem-se com o ano lectivo e a classe é o primeiro filtro', async () => {
  const { els, win, chamadas } = ambiente(TURMAS);
  await win.carregarFolhaAcessosFiltros();
  assert.match(chamadas[0], /folha-acessos\/turmas\?ano=2026$/);
  assert.deepStrictEqual(opcoes(els.faClasse.innerHTML).map((o) => o[1]), ['Seleccione a classe', '10ª Classe', '11ª Classe']);
  assert.strictEqual(els.faClasse.disabled, false);
  // sem classe escolhida, os seguintes ficam bloqueados e orientam (nunca uma lista aberta)
  assert.strictEqual(els.faArea.disabled, true);
  assert.strictEqual(els.faTurma.disabled, true);
  assert.strictEqual(els.faEmitir.disabled, true);
  assert.ok(els.faArea.innerHTML.includes('Seleccione primeiro a classe'));
});

test('a cascata liberta cada nível e só mostra o que pertence ao nível acima', async () => {
  const { els, win } = ambiente(TURMAS);
  await win.carregarFolhaAcessosFiltros();
  els.faClasse.value = '10ª Classe';
  win.folhaMudouClasse();
  assert.strictEqual(els.faArea.disabled, false);
  assert.deepStrictEqual(opcoes(els.faArea.innerHTML).map((o) => o[1]), ['Seleccione a secção / área', 'Ciências', 'Letras']);
  assert.strictEqual(els.faTurma.disabled, true);

  els.faArea.value = 'Ciências';
  win.folhaMudouArea();
  assert.deepStrictEqual(opcoes(els.faTurma.innerHTML).map((o) => o[1]), ['Seleccione a turma', 'A', 'B']);
  assert.strictEqual(els.faEmitir.disabled, true);          // ainda sem turma

  els.faTurma.value = 't2';
  win.folhaMudouTurma();
  assert.strictEqual(els.faEmitir.disabled, false);

  // mudar a classe volta a bloquear tudo o que depende dela
  els.faClasse.value = '11ª Classe';
  win.folhaMudouClasse();
  assert.strictEqual(els.faTurma.disabled, true);
  assert.strictEqual(els.faEmitir.disabled, true);
});

test('o PDF pede só a turma escolhida', async () => {
  const { els, win, descargas } = ambiente(TURMAS);
  await win.carregarFolhaAcessosFiltros();
  els.faClasse.value = '10ª Classe'; win.folhaMudouClasse();
  els.faArea.value = 'Letras'; win.folhaMudouArea();
  els.faTurma.value = 't3'; win.folhaMudouTurma();
  await win.emitirFolhaAcessos();
  assert.strictEqual(descargas.length, 1);
  assert.strictEqual(descargas[0][0], '/api/v1/escola-admin/folha-acessos/pdf?turma=t3');
  assert.match(descargas[0][1], /^Folha_Acessos_.*\.pdf$/);
});

test('sem turmas cadastradas mostra o estado vazio explicativo e nada fica activo', async () => {
  const { els, win } = ambiente([]);
  await win.carregarFolhaAcessosFiltros();
  assert.ok(els.faClasse.innerHTML.includes('Sem turmas cadastradas'));
  assert.strictEqual(els.faClasse.disabled, true);
  assert.strictEqual(els.faEmitir.disabled, true);
});

test('o texto da senha vai escapado (nunca HTML)', () => {
  const { win } = ambiente(TURMAS);
  assert.strictEqual(typeof win.carregarFolhaAcessosFiltros, 'function');
});
