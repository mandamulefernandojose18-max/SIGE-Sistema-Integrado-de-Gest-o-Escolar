// SIGE — Service Worker EXCLUSIVAMENTE ONLINE.
//
// Regras (não alterar sem decisão explícita sobre modo offline):
//   1. Nada é guardado em cache: nem páginas, nem scripts, nem respostas da API. O dispositivo nunca
//      fica com notas, alunos ou outros dados institucionais guardados pelo service worker.
//   2. API, ficheiros, scripts e pedidos de escrita (POST/PUT/PATCH/DELETE) passam directamente para a
//      rede, sem intercepção: não há filas nem repetição de pedidos.
//   3. Só a abertura de páginas é acompanhada: sem ligação, mostra um aviso gerado aqui mesmo.
const SW_VERSAO = 'sige-online-v1';

// Caminhos que o service worker nunca acompanha, mesmo quando abertos como página
const SEM_INTERCEPCAO = /^\/(?:api|ferramentas|ia|media|health|static)\//;

self.addEventListener('message', (event) => {
  if (event.data && (event.data.action === 'skipWaiting' || event.data === 'skipWaiting')) {
    self.skipWaiting();
  }
});

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    // Apaga tudo o que as versões anteriores guardaram no dispositivo
    const chaves = await caches.keys();
    await Promise.all(chaves.map((chave) => caches.delete(chave)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const pedido = event.request;
  if (pedido.mode !== 'navigate' || pedido.method !== 'GET') return;

  const url = new URL(pedido.url);
  if (url.origin !== self.location.origin || SEM_INTERCEPCAO.test(url.pathname)) return;

  event.respondWith(fetch(pedido).catch(() => respostaSemLigacao()));
});

function respostaSemLigacao() {
  const nonce = Array.from(self.crypto.getRandomValues(new Uint8Array(16)),
    (b) => b.toString(16).padStart(2, '0')).join('');
  const html = `<!DOCTYPE html>
<html lang="pt-PT">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#0b2a27">
<title>Sem ligação — SIGE</title>
<style nonce="${nonce}">
  *{box-sizing:border-box}
  body{margin:0;min-height:100vh;min-height:100dvh;display:flex;align-items:center;justify-content:center;text-align:center;
    padding:max(24px,env(safe-area-inset-top)) max(20px,env(safe-area-inset-right)) max(24px,env(safe-area-inset-bottom)) max(20px,env(safe-area-inset-left));
    font-family:system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;color:#e7f3f0;background:radial-gradient(circle at 50% 20%,#0f4a44,#0a2f2b 60%,#051a18)}
  main{max-width:420px}
  .selo{width:84px;height:84px;margin:0 auto 20px;border-radius:22px;display:grid;place-items:center;background:#f59e0b;color:#1f1300;font-size:44px;font-weight:800}
  h1{font-size:1.4rem;margin:0 0 10px}
  p{margin:0 0 12px;line-height:1.55;color:#b9d6d0}
  a{display:inline-block;margin-top:10px;padding:13px 28px;border-radius:12px;background:#d97706;color:#fff;font-weight:700;text-decoration:none}
  a:focus-visible{outline:3px solid #38bdf8;outline-offset:2px}
</style>
</head>
<body>
<main>
  <div class="selo" aria-hidden="true">!</div>
  <h1>Sem ligação à internet</h1>
  <p>O SIGE funciona apenas online. Verifique os dados móveis ou o Wi-Fi e volte a tentar.</p>
  <p>O que já foi gravado continua guardado no servidor.</p>
  <a href="">Tentar novamente</a>
</main>
<script nonce="${nonce}">addEventListener('online', function () { location.reload(); });</script>
</body>
</html>`;
  return new Response(html, {
    status: 503,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      'Content-Security-Policy': `default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`
    }
  });
}
