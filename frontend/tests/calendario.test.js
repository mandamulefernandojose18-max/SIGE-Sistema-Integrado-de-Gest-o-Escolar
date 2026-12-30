// SIGEIMA — descargas do calendário escolar: passam pelo descarregamento central, com a sessão actual.
// Uso: node --test tests/calendario.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const RAIZ = path.join(__dirname, '..');
const ler = (nome) => fs.readFileSync(path.join(RAIZ, nome), 'utf8');

function preparar({ resultado = true, role = 'ADMIN_ESCOLA', escolaEscolhida = null } = {}) {
  const descargas = [];
  const avisos = [];
  const contexto = {
    state: { user: { role }, tenant: { id: 'escola-1' }, token: 'sessao' },
    localStorage: { getItem: (k) => (k === 'sige_selected_tenant' ? escolaEscolhida : null) },
    downloadFicheiroBinario: async (url, nome) => { descargas.push([url, nome]); return resultado; },
    mostrarToast: (texto, tipo) => avisos.push(tipo),
    fetch: () => { throw new Error('as descargas passam por downloadFicheiroBinario'); },
    encodeURIComponent,
    window: {},
    document: { getElementById: () => null, addEventListener() {} },
    console
  };
  vm.runInNewContext(ler('js/modules/painel-escola/calendario.js'), contexto);
  const esperar = () => new Promise((r) => setImmediate(r));
  return { contexto, descargas, avisos, esperar };
}

test('documento oficial, anexo e modelo CSV usam os endereços certos', async () => {
  const { contexto, descargas, avisos, esperar } = preparar();
  contexto.descarregarDocumentoOficialCalendario('circular.pdf');
  contexto.descarregarAnexoEventoCalendario('ev1', 'anexo.docx');
  contexto.descarregarModeloCalendarioCSV();
  await esperar();
  assert.deepEqual(descargas, [
    ['/api/v1/documentos/calendario/download_documento_oficial/?escola_id=escola-1', 'circular.pdf'],
    ['/api/v1/documentos/calendario/ev1/download_anexo/', 'anexo.docx'],
    ['/api/v1/documentos/calendario/modelo_csv/', 'modelo_calendario_escolar_sigeima.csv']
  ]);
  assert.equal(avisos.filter((t) => t === 'success').length, 3);
});

test('o Super Admin descarrega o documento da escola que escolheu', async () => {
  const { contexto, descargas, esperar } = preparar({ role: 'SUPERADMIN', escolaEscolhida: 'escola-9' });
  contexto.descarregarDocumentoOficialCalendario('x.pdf');
  await esperar();
  assert.match(descargas[0][0], /escola_id=escola-9$/);
});

test('uma descarga falhada não anuncia sucesso', async () => {
  const { contexto, avisos, esperar } = preparar({ resultado: false });
  contexto.descarregarModeloCalendarioCSV();
  await esperar();
  assert.deepEqual(avisos, ['info']);
});

// Desenha a tabela com um evento e devolve cada botão: o código do onclick e os atributos data-*
async function desenharTabela(evento, role = 'DIRECTOR_ESCOLA') {
  const corpo = { innerHTML: '' };
  const { contexto } = preparar({ role });
  contexto.document.getElementById = (id) => (id === 'tabelaEventosCalendario' ? corpo : null);
  contexto.apiFetch = async () => [evento];
  contexto.escapeHtml = (s) => String(s).replace(/[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  await contexto.carregarEventosCalendario();
  const texto = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g,
    (_, n) => ({ amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" }[n]));
  return [...corpo.innerHTML.matchAll(/<button\b[^>]*>/g)].map((m) => {
    const atributos = Object.fromEntries([...m[0].matchAll(/([a-z-]+)="([^"]*)"/g)].map((a) => [a[1], texto(a[2])]));
    return { atributos, etiqueta: m[0] };
  });
}

const HOSTIL = 'Reunião d\'avaliação "final"\'); alert(1); (\'';

test('o botão de remover passa o título como texto, mesmo com aspas', async () => {
  const botoes = await desenharTabela({ id: 'ev1', titulo: HOSTIL, data_inicio: '2026-03-09', status_aprovacao: 'APROVADO_DIRECTOR' });
  const { atributos } = botoes.find((b) => (b.atributos.onclick || '').startsWith('eliminarEventoCalendario'));
  assert.equal(atributos.title, 'Remover');
  const chamadas = [];
  new Function('eliminarEventoCalendario', atributos.onclick)
    .call({ dataset: { titulo: atributos['data-titulo'] } }, (...a) => chamadas.push(a));
  assert.deepEqual(chamadas, [['ev1', HOSTIL]]);
});

test('o nome do anexo também nunca entra no código do botão', async () => {
  const botoes = await desenharTabela({ id: 'ev2', titulo: 'x', data_inicio: '2026-03-09', nome_documento: HOSTIL });
  const { atributos } = botoes.find((b) => (b.atributos.onclick || '').startsWith('descarregarAnexo'));
  assert.equal(atributos.onclick, "descarregarAnexoEventoCalendario('ev2', this.dataset.nome)");
  assert.equal(atributos['data-nome'], HOSTIL);
});

test('só a direcção vê o botão de remover', async () => {
  const botoes = await desenharTabela({ id: 'ev3', titulo: 'x', data_inicio: '2026-03-09' }, 'PROFESSOR');
  assert.ok(!botoes.some((b) => (b.atributos.onclick || '').startsWith('eliminarEventoCalendario')));
});

test('remover pede confirmação e só então envia o pedido', async () => {
  for (const confirma of [false, true]) {
    const { contexto } = preparar();
    const pedidos = [];
    contexto.confirm = () => confirma;
    contexto.apiFetch = async (url, opcoes) => { pedidos.push([url, opcoes && opcoes.method]); return []; };
    await contexto.eliminarEventoCalendario('ev1', 'x');
    assert.deepEqual(pedidos, confirma ? [['/api/v1/documentos/calendario/ev1/', 'DELETE']] : []);
  }
});

test('cada perfil vê apenas os botões que a API lhe permite', () => {
  const esperado = {
    SUPERADMIN: [true, true, true], ADMIN_ESCOLA: [true, true, true], DIRECTOR_ESCOLA: [true, true, true],
    DAP: [false, true, true], CHEFE_SECRETARIA: [false, false, true],
    SECRETARIA: [false, false, false], FINANCEIRO: [false, false, false], PROFESSOR: [false, false, false]
  };
  for (const [role, [aprovar, documento, propor]] of Object.entries(esperado)) {
    const { contexto } = preparar({ role });
    assert.deepEqual({ ...contexto.permissoesCalendario() }, { aprovar, documento, propor }, role);
    const escondidos = {};
    contexto.document.getElementById = (id) => (id.startsWith('btn')
      ? { classList: { toggle: (_, valor) => { escondidos[id] = valor; } } } : null);
    contexto.ajustarBotoesCalendario();
    assert.deepEqual(escondidos, { btnNovoEventoCalendario: !propor, btnCarregarDocCalendario: !propor }, role);
  }
});

test('nenhum módulo procura o token em chaves que não são gravadas', () => {
  const pasta = path.join(RAIZ, 'js', 'modules');
  for (const painel of fs.readdirSync(pasta)) {
    for (const ficheiro of fs.readdirSync(path.join(pasta, painel))) {
      assert.doesNotMatch(ler(`js/modules/${painel}/${ficheiro}`),
        /getItem\(\s*['"](token|access_token|accessToken|sige_access_token)['"]\s*\)/, `${painel}/${ficheiro}`);
    }
  }
});
