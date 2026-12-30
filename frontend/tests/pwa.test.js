// SIGEIMA — testes da aplicação instalável (PWA): manifesto, ícones, páginas e service worker só online.
// Uso: node --test tests/pwa.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { webcrypto } = require('crypto');

const RAIZ = path.join(__dirname, '..');
const ler = (nome) => fs.readFileSync(path.join(RAIZ, nome), 'utf8');
const manifesto = JSON.parse(ler('manifest.json'));

function dimensoesPng(nome) {
  const b = fs.readFileSync(path.join(RAIZ, nome));
  assert.equal(b.subarray(1, 4).toString('latin1'), 'PNG', `${nome} não é PNG`);
  return `${b.readUInt32BE(16)}x${b.readUInt32BE(20)}`;
}

test('manifesto tem os campos necessários para instalar', () => {
  assert.equal(manifesto.id, '/');
  assert.equal(manifesto.start_url, '/login');
  assert.equal(manifesto.scope, '/');
  assert.equal(manifesto.display, 'standalone');
  assert.ok(manifesto.name && manifesto.short_name);
});

test('todos os ícones existem e têm o tamanho declarado', () => {
  for (const icone of manifesto.icons) {
    assert.equal(dimensoesPng(icone.src.slice(1)), icone.sizes, icone.src);
  }
  for (const finalidade of ['any', 'maskable']) {
    for (const tamanho of ['192x192', '512x512']) {
      assert.ok(manifesto.icons.some((i) => i.purpose === finalidade && i.sizes === tamanho),
        `falta o ícone ${finalidade} ${tamanho}`);
    }
  }
  assert.equal(dimensoesPng('icons/apple-touch-icon.png'), '180x180');
});

test('as páginas declaram manifesto, ícone do iPhone e áreas seguras', () => {
  for (const pagina of ['index.html', 'login.html', 'painel.html', 'contacto.html', 'privacidade.html', 'termos.html']) {
    const html = ler(pagina);
    assert.match(html, /<link rel="manifest" href="\/manifest\.json">/, pagina);
    assert.match(html, /<link rel="apple-touch-icon" href="\/icons\/apple-touch-icon\.png">/, pagina);
    assert.match(html, /viewport-fit=cover/, pagina);
    assert.match(html, /\/css\/pwa\.css/, pagina);
  }
});

test('o módulo PWA é carregado antes do código de cada página principal', () => {
  const painel = ler('painel.html');
  assert.ok(painel.indexOf('/js/pwa.js') > 0);
  assert.ok(painel.indexOf('/js/pwa.js') < painel.indexOf('/js/app.js'));
  assert.match(ler('login.html'), /\/js\/pwa\.js/);
  assert.match(ler('index.html'), /\/js\/pwa\.js/);
});

test('cada <script src> é fechado logo a seguir (senão engole o script seguinte)', () => {
  for (const pagina of fs.readdirSync(RAIZ).filter((f) => f.endsWith('.html'))) {
    for (const m of ler(pagina).matchAll(/<script\b[^>]*\bsrc=[^>]*>(?!\s*<\/script>)/g)) {
      assert.fail(`${pagina}: etiqueta não fechada em ${m[0]}`);
    }
  }
});

// ---------------------------------------------------------------- aviso de nova versão
async function correrPwa({ build, noServidor, temBannerDoPainel = false }) {
  const acrescentados = [];
  const temporizadores = [];
  const ouvintes = {};
  const elemento = () => ({ setAttribute() {}, addEventListener() {}, append() {}, classList: { toggle() {} } });
  const documento = {
    readyState: 'complete',
    visibilityState: 'visible',
    body: { appendChild: (no) => acrescentados.push(no) },
    createElement: elemento,
    querySelector: () => ({ getAttribute: () => build }),
    querySelectorAll: () => [],
    getElementById: (id) => (id === 'sigeBannerActualizacaoPendente' && temBannerDoPainel ? {} :
      acrescentados.find((no) => no.id === id) || null),
    addEventListener: (tipo, fn) => { ouvintes[tipo] = fn; }
  };
  const navegador = { userAgent: '', onLine: true };
  const janela = { addEventListener() {}, isSecureContext: false, navigator: navegador };
  vm.runInNewContext(ler('js/pwa.js'), {
    window: janela,
    document: documento,
    navigator: navegador,
    fetch: async () => new Response(JSON.stringify({ build: noServidor })),
    Date, Promise, Number, encodeURIComponent,
    setTimeout: (fn) => temporizadores.push(fn),
    setInterval: (fn) => temporizadores.push(fn)
  });
  const verificar = async () => {
    ouvintes.visibilitychange();
    for (const fn of temporizadores) await fn();
    await new Promise((r) => setImmediate(r));
  };
  await verificar();
  await verificar();
  return acrescentados.filter((no) => no.id === 'sigeAvisoVersao').length;
}

test('login e início avisam, uma só vez, quando há uma nova versão', async () => {
  assert.equal(await correrPwa({ build: 'a1', noServidor: 'b2' }), 1);
});

test('sem versão nova não há aviso', async () => {
  assert.equal(await correrPwa({ build: 'a1', noServidor: 'a1' }), 0);
});

test('no painel o aviso não é duplicado (é o do app.js)', async () => {
  assert.equal(await correrPwa({ build: 'a1', noServidor: 'b2', temBannerDoPainel: true }), 0);
});

test('version.json e as páginas do repositório têm o mesmo build', () => {
  const { build } = JSON.parse(ler('version.json'));
  for (const pagina of ['index.html', 'login.html', 'painel.html']) {
    assert.ok(ler(pagina).includes(`<meta name="sige-build" content="${build}">`), pagina);
  }
});

// ---------------------------------------------------------------- service worker
function carregarServiceWorker({ rede, chaves = [] }) {
  const ouvintes = {};
  const apagadas = [];
  const contexto = {
    URL, Response, Uint8Array, Array, Promise,
    fetch: rede,
    caches: {
      keys: async () => chaves,
      delete: async (c) => { apagadas.push(c); return true; },
      // Qualquer tentativa de guardar em cache faz falhar o teste
      open: () => { throw new Error('o service worker não pode usar a cache'); },
      match: () => { throw new Error('o service worker não pode usar a cache'); }
    },
    self: {
      location: { origin: 'https://sigeima.duckdns.org' },
      crypto: webcrypto,
      registration: {},
      clients: { claim: async () => {} },
      skipWaiting: () => {},
      addEventListener: (tipo, fn) => { ouvintes[tipo] = fn; }
    }
  };
  vm.runInNewContext(ler('service-worker.js'), contexto);
  return { ouvintes, apagadas };
}

function pedir(ouvintes, caminho, { mode = 'navigate', method = 'GET', origem = 'https://sigeima.duckdns.org' } = {}) {
  let resposta = null;
  ouvintes.fetch({
    request: { url: origem + caminho, mode, method },
    respondWith: (p) => { resposta = p; }
  });
  return resposta;
}

const semRede = async () => { throw new TypeError('Failed to fetch'); };

test('a activação apaga as caches deixadas pelas versões anteriores', async () => {
  const { ouvintes, apagadas } = carregarServiceWorker({ rede: semRede, chaves: ['sige-cache-antiga', 'sige-cache-v3'] });
  let espera;
  ouvintes.activate({ waitUntil: (p) => { espera = p; } });
  await espera;
  assert.deepEqual(apagadas, ['sige-cache-antiga', 'sige-cache-v3']);
});

test('API, ficheiros, escritas, recursos e outros domínios não são interceptados', () => {
  const { ouvintes } = carregarServiceWorker({ rede: semRede });
  assert.equal(pedir(ouvintes, '/api/v1/notas/', { mode: 'cors' }), null);
  assert.equal(pedir(ouvintes, '/api/v1/impressao/recibo/1/pdf'), null);
  assert.equal(pedir(ouvintes, '/media/ficheiro.pdf'), null);
  assert.equal(pedir(ouvintes, '/ferramentas/prompt-gateway'), null);
  assert.equal(pedir(ouvintes, '/login', { method: 'POST' }), null);
  assert.equal(pedir(ouvintes, '/js/app.js', { mode: 'no-cors' }), null);
  assert.equal(pedir(ouvintes, '/', { origem: 'https://exemplo.org' }), null);
});

test('com ligação, a página vem sempre da rede', async () => {
  const daRede = new Response('da rede', { status: 200 });
  const { ouvintes } = carregarServiceWorker({ rede: async () => daRede });
  assert.equal(await pedir(ouvintes, '/professor/dashboard'), daRede);
});

test('sem ligação, mostra apenas o aviso (503, sem cache e com CSP restrita)', async () => {
  const { ouvintes } = carregarServiceWorker({ rede: semRede });
  const resposta = await pedir(ouvintes, '/professor/dashboard');
  assert.equal(resposta.status, 503);
  assert.equal(resposta.headers.get('Cache-Control'), 'no-store');
  const csp = resposta.headers.get('Content-Security-Policy');
  assert.match(csp, /default-src 'none'/);
  assert.doesNotMatch(csp, /unsafe-inline/);
  const html = await resposta.text();
  assert.match(html, /funciona apenas online/);
  const nonce = /script-src 'nonce-([0-9a-f]{32})'/.exec(csp)[1];
  assert.ok(html.includes(`<script nonce="${nonce}">`));
});

test('os scripts de deploy actualizam a versão do service worker', () => {
  assert.match(ler('service-worker.js'), /^const SW_VERSAO = .*;$/m);
  for (const script of ['deploy-separated.sh', 'deploy-vm.sh']) {
    assert.match(fs.readFileSync(path.join(RAIZ, '..', 'scripts', script), 'utf8'), /const SW_VERSAO = /, script);
  }
});
