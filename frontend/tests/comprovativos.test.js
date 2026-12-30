// SIGEIMA — envio e abertura de comprovativos de pagamento: têm de usar o token da sessão.
// Uso: node --test tests/comprovativos.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const RAIZ = path.join(__dirname, '..');
const ler = (nome) => fs.readFileSync(path.join(RAIZ, nome), 'utf8');

function listarJs(pasta) {
  return fs.readdirSync(path.join(RAIZ, pasta), { withFileTypes: true }).flatMap((e) => {
    const nome = `${pasta}/${e.name}`;
    if (e.isDirectory()) return e.name === 'libs' ? [] : listarJs(nome);
    return e.name.endsWith('.js') ? [nome] : [];
  });
}

test('nenhum módulo lê a chave de sessão que nunca é gravada', () => {
  for (const nome of listarJs('js')) {
    assert.ok(!ler(nome).includes('sige_access_token'), nome);
  }
});

// ---------------------------------------------------------------- envio pela escola
function prepararEnvio(apiFetch) {
  const avisos = [];
  const campos = {
    escolaPagFaturaId: { value: 'f1' },
    escolaPagMetodo: { value: 'M-Pesa' },
    escolaPagReferencia: { value: ' REF ' },
    escolaPagValor: { value: '10' },
    escolaPagComprovativo: { files: [] },
    btnSubmeterPagamentoEscola: { disabled: false },
    formRegistarPagamentoEscola: { reset() {} }
  };
  const contexto = {
    apiFetch,
    mostrarToast: (texto, tipo) => avisos.push({ texto, tipo }),
    document: { getElementById: (id) => campos[id] || null },
    bootstrap: { Modal: { getInstance: () => null } },
    FormData,
    console: { error() {}, warn() {} },
    fetch: () => { throw new Error('o envio tem de passar por apiFetch'); }
  };
  vm.runInNewContext(ler('js/modules/painel-escola/assinatura-escola.js'), contexto);
  const submeter = () => contexto.salvarPagamentoEscola({ preventDefault() {} });
  return { submeter, avisos, campos };
}

test('o comprovativo é enviado por apiFetch, como formulário', async () => {
  const pedidos = [];
  const { submeter, avisos, campos } = prepararEnvio(async (url, opcoes) => {
    pedidos.push({ url, opcoes });
    return url === '/saas/registar-pagamento/' ? { success: true } : null;
  });
  await submeter();
  const envio = pedidos[0];
  assert.equal(envio.url, '/saas/registar-pagamento/');
  assert.equal(envio.opcoes.method, 'POST');
  assert.ok(envio.opcoes.body instanceof FormData);
  assert.equal(envio.opcoes.body.get('referencia'), 'REF');
  assert.ok(envio.opcoes.timeout >= 180000);
  assert.equal(avisos[0].tipo, 'success');
  assert.equal(campos.btnSubmeterPagamentoEscola.disabled, false);
});

test('a recusa do servidor é mostrada tal como vem', async () => {
  const { submeter, avisos } = prepararEnvio(async () => { throw new Error('Esta referência já foi submetida.'); });
  await submeter();
  assert.deepEqual(avisos, [{ texto: 'Esta referência já foi submetida.', tipo: 'danger' }]);
});

test('sem resposta do servidor há um aviso próprio e o botão volta a funcionar', async () => {
  const { submeter, avisos, campos } = prepararEnvio(async () => { throw new TypeError('Failed to fetch'); });
  await submeter();
  assert.match(avisos[0].texto, /Sem resposta do servidor/);
  assert.equal(campos.btnSubmeterPagamentoEscola.disabled, false);
});

// ---------------------------------------------------------------- abertura pelo Super Admin
function prepararAbertura({ respostas, renova = true }) {
  const pedidos = [];
  const avisos = [];
  const janela = { location: { href: '' }, fechada: false, close() { this.fechada = true; } };
  const state = { token: 'antigo' };
  const contexto = {
    state,
    window: { open: () => janela },
    formatarUrlApi: (u) => u,
    renovarTokenAcesso: async () => { if (!renova) return null; state.token = 'novo'; return 'novo'; },
    fetch: async (url, opcoes) => { pedidos.push({ url, auth: opcoes.headers.Authorization }); return respostas.shift(); },
    mostrarToast: (texto) => avisos.push(texto),
    URL: { createObjectURL: () => 'blob:anexo', revokeObjectURL() {} },
    setTimeout: () => 0,
    document: { getElementById: () => null },
    console
  };
  vm.runInNewContext(ler('js/modules/painel-superadmin/pagamentos-saas.js'), contexto);
  return { abrir: () => contexto.window.abrirComprovativoSaas('p1'), pedidos, avisos, janela };
}

const pdf = () => new Response('%PDF-', { status: 200, headers: { 'Content-Type': 'application/pdf' } });
const negado = () => new Response('', { status: 401 });

test('o anexo é pedido com o token da sessão e aberto a partir de um blob', async () => {
  const { abrir, pedidos, avisos, janela } = prepararAbertura({ respostas: [pdf()] });
  await abrir();
  assert.deepEqual(pedidos, [{ url: '/api/v1/saas/pagamentos/p1/comprovativo/', auth: 'Bearer antigo' }]);
  assert.equal(janela.location.href, 'blob:anexo');
  assert.deepEqual(avisos, []);
});

test('token expirado: renova uma vez e volta a pedir', async () => {
  const { abrir, pedidos, janela } = prepararAbertura({ respostas: [negado(), pdf()] });
  await abrir();
  assert.deepEqual(pedidos.map((p) => p.auth), ['Bearer antigo', 'Bearer novo']);
  assert.equal(janela.location.href, 'blob:anexo');
});

test('sessão que não se renova: fecha a janela e explica', async () => {
  const { abrir, avisos, janela } = prepararAbertura({ respostas: [negado()], renova: false });
  await abrir();
  assert.equal(janela.fechada, true);
  assert.match(avisos[0], /Sessão expirada/);
});

test('um tipo de ficheiro inesperado continua a ser recusado', async () => {
  const html = new Response('<p>', { status: 200, headers: { 'Content-Type': 'text/html' } });
  const { abrir, avisos, janela } = prepararAbertura({ respostas: [html] });
  await abrir();
  assert.equal(janela.fechada, true);
  assert.match(avisos[0], /Tipo de anexo não permitido/);
});
