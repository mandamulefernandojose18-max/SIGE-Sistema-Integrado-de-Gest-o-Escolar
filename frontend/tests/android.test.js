// SIGEIMA — testes da aplicação Android (Google Play): detecção, áreas ocultas e coerência do pacote.
// Uso: node --test tests/android.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const RAIZ = path.join(__dirname, '..');
const ler = (nome) => fs.readFileSync(path.join(RAIZ, nome), 'utf8');
const doAndroid = (nome) => ler(path.join('..', 'android', nome));
const PACOTE = 'org.duckdns.sigesaas.app';

function armazem(inicial = {}) {
  const dados = { ...inicial };
  return { getItem: (c) => (c in dados ? dados[c] : null), setItem: (c, v) => { dados[c] = String(v); } };
}

function carregarPwa({ search = '', referrer = '', sessionStorage = armazem() } = {}) {
  const classes = new Set();
  const botao = { escondido: null, classList: { toggle(_, v) { botao.escondido = v; } } };
  const ouvintes = {};
  const navegador = { userAgent: '', onLine: true };
  const janela = {
    location: { search }, sessionStorage, isSecureContext: false, navigator: navegador,
    addEventListener: (tipo, fn) => { ouvintes[tipo] = fn; }
  };
  const documento = {
    referrer, readyState: 'complete', body: null,
    documentElement: { classList: { add: (c) => classes.add(c) } },
    querySelector: () => null, querySelectorAll: () => [botao], getElementById: () => null, addEventListener() {}
  };
  vm.runInNewContext(ler('js/pwa.js'), {
    window: janela, document: documento, navigator: navegador,
    Date, Promise, Number, String, encodeURIComponent, setTimeout() {}, setInterval() {}
  });
  ouvintes.beforeinstallprompt({ preventDefault() {} });
  return { app: janela.SIGE_PWA.emAppAndroid(), classes, botao };
}

test('a aplicação Android é reconhecida pelo endereço inicial', () => {
  const r = carregarPwa({ search: '?app=android' });
  assert.equal(r.app, true);
  assert.ok(r.classes.has('sige-app-android'));
  assert.equal(r.botao.escondido, true, 'dentro da aplicação não se oferece instalar');
});

test('a aplicação Android é reconhecida pela origem android-app://', () => {
  assert.equal(carregarPwa({ referrer: `android-app://${PACOTE}/` }).app, true);
  assert.equal(carregarPwa({ referrer: 'android-app://com.outra.aplicacao/' }).app, false);
});

test('a marca mantém-se nas páginas seguintes do mesmo separador', () => {
  const sessionStorage = armazem();
  carregarPwa({ search: '?app=android', sessionStorage });
  assert.equal(carregarPwa({ sessionStorage }).app, true);
});

test('no navegador normal nada muda', () => {
  const r = carregarPwa({ search: '?app=androide' });
  assert.equal(r.app, false);
  assert.equal(r.classes.size, 0);
  assert.equal(r.botao.escondido, false);
});

test('com o armazenamento bloqueado a detecção continua a funcionar', () => {
  const bloqueado = { getItem() { throw new Error('bloqueado'); }, setItem() { throw new Error('bloqueado'); } };
  assert.equal(carregarPwa({ search: '?app=android', sessionStorage: bloqueado }).app, true);
  assert.equal(carregarPwa({ sessionStorage: bloqueado }).app, false);
});

test('a assinatura do sistema fica fora da aplicação Android', () => {
  const css = ler('css/pwa.css');
  assert.match(css, /\.sige-app-android #nav-assinatura-escola/);
  assert.match(css, /\.sige-app-android \[onclick\*="'assinatura-escola'"\] \{ display: none !important; \}/);
  assert.match(ler('js/app.js'), /viewId === 'assinatura-escola' && window\.SIGE_PWA\?\.emAppAndroid\(\)/);
});

function avisosAoArrancar(funcao) {
  const acrescentados = [];
  const janela = { location: { search: '' }, isSecureContext: false, navigator: {}, addEventListener() {} };
  const contexto = {
    window: janela, navigator: { userAgent: '', onLine: true },
    document: {
      referrer: '', readyState: 'complete', body: { appendChild: (no) => acrescentados.push(no) },
      createElement: () => ({ setAttribute() {} }),
      querySelector: () => null, querySelectorAll: () => [], getElementById: () => null, addEventListener() {}
    },
    Date, Promise, Number, String, encodeURIComponent, setTimeout() {}, setInterval() {}
  };
  if (funcao) contexto.Function = funcao;
  vm.runInNewContext(ler('js/pwa.js'), contexto);
  return acrescentados.filter((no) => no.id === 'sigeAvisoNavegador').length;
}

test('um navegador antigo recebe uma explicação; um actual não', () => {
  const falha = (nome) => function () { const e = new Error(nome); e.name = nome; throw e; };
  assert.equal(avisosAoArrancar(falha('SyntaxError')), 1);
  assert.equal(avisosAoArrancar(falha('EvalError')), 0);
  assert.equal(avisosAoArrancar(), 0);
});

test('o módulo PWA é legível pelos navegadores antigos que tem de avisar', () => {
  const codigo = ler('js/pwa.js').replace(/\/\/.*$/gm, '').replace(/'[^'\n]*'/g, "''");
  assert.doesNotMatch(codigo, /=>|\?\.|\?\?|`|\b(const|let|class|async|await)\b\s/);
});

test('o pacote aceita desde o Android 5.0', () => {
  assert.match(doAndroid('app/build.gradle'), /minSdk 21\b/);
  assert.doesNotMatch(doAndroid('app/src/main/AndroidManifest.xml'), /uses-feature|screenOrientation/);
});

test('o pacote Android usa o mesmo identificador e o domínio oficial', () => {
  assert.ok(ler('js/pwa.js').includes(`'${PACOTE}'`));
  assert.ok(doAndroid('app/build.gradle').includes(`applicationId '${PACOTE}'`));
  assert.ok(doAndroid('gerar_assetlinks.py').includes(`PACOTE = '${PACOTE}'`));
  const textos = doAndroid('app/src/main/res/values/strings.xml');
  assert.ok(textos.includes('https://sigeima.duckdns.org/login?app=android'));
  assert.ok(textos.includes(`${PACOTE}.fileprovider`));
  // Nenhum endereço IP no pacote
  assert.doesNotMatch(textos, /\b\d{1,3}(\.\d{1,3}){3}\b/);
});

test('o pacote aponta para Android 16 e não leva chaves', () => {
  const gradle = doAndroid('app/build.gradle');
  assert.match(gradle, /targetSdk 36/);
  assert.match(gradle, /System\.getenv\('ANDROID_KEYSTORE_PASSWORD'\)/);
  for (const padrao of ['*.jks', '*.keystore', '*.p12', '*.base64.txt']) {
    assert.ok(doAndroid('.gitignore').includes(padrao), padrao);
  }
});
