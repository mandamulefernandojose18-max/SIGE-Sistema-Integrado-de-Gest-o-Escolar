// Capta os ecrãs de cada portal (PC e telemóvel) para os manuais.
// Usa o frontend real com uma API local que responde sempre vazio: não entra em nenhum servidor,
// não lê nem grava dados e não precisa de palavra-passe. Uso:  node docs/manuais/capturar_ecras.js [portal]
'use strict';
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');

const FRONT = path.resolve(__dirname, '..', '..', 'frontend');
const SAIDA = path.join(__dirname, 'ecras');
const PORTA = 5391;
const PORTA_CDP = 9391;
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

const PORTAIS = {
  professor: ['PROFESSOR', 'Professor', 'sintese'],
  direccao: ['DIRECTOR_ESCOLA', 'Director da Escola', 'dashboard'],
  pedagogico: ['DAP', 'Director Pedagógico', 'sintese'],
  secretaria: ['CHEFE_SECRETARIA', 'Chefe da Secretaria', 'dashboard'],
  aluno: ['ALUNO', 'Aluno', 'sintese'],
  financeiro: ['FINANCEIRO', 'Finanças', 'dashboard'],
  superadmin: ['SUPERADMIN', 'Super Administrador', 'sintese'],
};

const TIPOS = { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css', '.json': 'application/json',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.woff': 'font/woff', '.woff2': 'font/woff2' };

function servidor() {
  return http.createServer((req, res) => {
    let p = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (p.startsWith('/api/') || p.startsWith('/health')) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      // Única resposta com conteúdo: o ano lectivo em curso, para o aluno poder clicar em Buscar.
      const ano = new Date().getFullYear();
      let data = p.includes('/alunos/me/anos') ? [{ ano }] : [];
      if (p.includes('/dashboard/sintese')) data = { ano_letivo: ano, itens: {}, graficos: [] };
      return res.end(JSON.stringify({ success: true, data, results: [], count: 0 }));
    }
    p = p.replace(/^\/(?:saas|admin|direcao|pedagogico|secretaria|professor|aluno|encarregado|financeiro)(?=\/img\/)/, '');
    if (p === '/login') p = '/login.html';
    else if (/^\/(saas|admin|direcao|pedagogico|secretaria|professor|aluno|encarregado|financeiro)(\/[a-z0-9-]+)?\/?$/.test(p)) p = '/painel.html';
    const f = path.join(FRONT, p);
    if (!f.startsWith(FRONT) || !fs.existsSync(f) || !fs.statSync(f).isFile()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'Content-Type': (TIPOS[path.extname(f)] || 'application/octet-stream') + '; charset=utf-8' });
    fs.createReadStream(f).pipe(res);
  });
}

const esperar = ms => new Promise(r => setTimeout(r, ms));

async function ligar() {
  for (let i = 0; i < 60; i++) {
    try {
      const alvos = await (await fetch(`http://localhost:${PORTA_CDP}/json`)).json();
      const pagina = alvos.find(a => a.type === 'page');
      if (pagina) return pagina.webSocketDebuggerUrl;
    } catch (_) { /* o navegador ainda está a arrancar */ }
    await esperar(250);
  }
  throw new Error('O navegador não respondeu.');
}

function cliente(url) {
  const ws = new WebSocket(url);
  let n = 0;
  const pendentes = new Map();
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && pendentes.has(m.id)) { pendentes.get(m.id)(m); pendentes.delete(m.id); }
  };
  const enviar = (method, params = {}) => new Promise(r => { const id = ++n; pendentes.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
  return new Promise(r => { ws.onopen = () => r({ enviar, fechar: () => ws.close() }); });
}

async function captar(c, chave, [role, nome, view], modo) {
  const movel = modo !== 'pc';
  await c.enviar('Emulation.setDeviceMetricsOverride', movel
    ? { width: 390, height: 780, deviceScaleFactor: 2, mobile: true }
    : { width: 1366, height: 800, deviceScaleFactor: 1.5, mobile: false });
  const slug = { PROFESSOR: 'professor', DIRECTOR_ESCOLA: 'direcao', DAP: 'pedagogico', CHEFE_SECRETARIA: 'secretaria',
    ALUNO: 'aluno', FINANCEIRO: 'financeiro', SUPERADMIN: 'saas' }[role];
  const utilizador = { nome, role, email: '', senha_redefinida: true, escola_id: role === 'SUPERADMIN' ? null : 'simulacao' };
  const escola = role === 'SUPERADMIN' ? null : { id: 'simulacao', nome: 'A sua escola', status: 'ATIVA' };
  const { result } = await c.enviar('Page.addScriptToEvaluateOnNewDocument', {
    source: `localStorage.setItem('sige_ecra_escala', '100'); sessionStorage.setItem('sige_handoff', JSON.stringify({ token: 'simulacao', user: ${JSON.stringify(utilizador)}, escola: ${JSON.stringify(escola)}, t: Date.now() }));`,
  });
  await c.enviar('Page.navigate', { url: `http://localhost:${PORTA}/${slug}/${view}` });
  await esperar(6000);
  // Fecha avisos e janelas que só existem por a API estar vazia.
  await c.enviar('Runtime.evaluate', { expression: `document.querySelectorAll('.modal.show,.modal-backdrop,.toast,#toastContainer,.alert-dismissible').forEach(e=>e.remove());document.body.classList.remove('modal-open');window.scrollTo(0,0)` });
  // Escolhe o ano lectivo e clica em Buscar, como faz o utilizador.
  await c.enviar('Runtime.evaluate', { expression: `(()=>{const v=[...document.querySelectorAll('.sige-select-ano-lectivo')].find(e=>e.offsetParent);if(!v)return;v.value=String(new Date().getFullYear());v.dispatchEvent(new Event('change',{bubbles:true}));v.parentElement.querySelector('.btn-sige-buscar-ano')?.click()})()` });
  await esperar(3000);
  await c.enviar('Runtime.evaluate', { expression: `document.querySelectorAll('.modal.show,.modal-backdrop,.toast,#toastContainer').forEach(e=>e.remove());document.body.classList.remove('modal-open');window.scrollTo(0,0)` });
  // No telemóvel o menu abre pelo botão.
  if (modo === 'menu') await c.enviar('Runtime.evaluate', { expression: 'alternarSidebarMobile()' });
  // Sem registos, os cartões do Dashboard mostram o estado vazio (e não um aviso de indicador indisponível).
  await c.enviar('Runtime.evaluate', { expression: `(()=>{const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while((n=w.nextNode()))if(n.nodeValue.includes('Indicador indisponível'))n.nodeValue='Sem registos.'})()` });
  await esperar(1500);
  if (modo === 'pc') {   // lista real do menu, usada nas tabelas dos roteiros
    const r = await c.enviar('Runtime.evaluate', { expression: 'JSON.stringify(MENUS_POR_PAINEL[MAPA_PAINEIS[state.user.role]])', returnByValue: true });
    fs.writeFileSync(path.join(SAIDA, chave + '_menu.json'), r.result.result.value);
  }
  const foto = await c.enviar('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(SAIDA, `${chave}_${modo}.png`), Buffer.from(foto.result.data, 'base64'));
  await c.enviar('Page.removeScriptToEvaluateOnNewDocument', { identifier: result.identifier });
  await c.enviar('Page.navigate', { url: 'about:blank' });
}

(async () => {
  fs.mkdirSync(SAIDA, { recursive: true });
  const srv = servidor().listen(PORTA, 'localhost');
  const perfil = fs.mkdtempSync(path.join(os.tmpdir(), 'sige-ecras-'));
  const edge = spawn(EDGE, ['--headless=new', `--remote-debugging-port=${PORTA_CDP}`, `--user-data-dir=${perfil}`, '--hide-scrollbars', 'about:blank']);
  try {
    const c = await cliente(await ligar());
    await c.enviar('Page.enable');
    for (const [chave, dados] of Object.entries(PORTAIS)) {
      if (process.argv[2] && process.argv[2] !== chave) continue;
      for (const modo of ['pc', 'movel', 'menu']) await captar(c, chave, dados, modo);
      console.log('captado:', chave);
    }
    await c.enviar('Browser.close');
    c.fechar();
  } finally {
    edge.kill();
    srv.close();
  }
})();
