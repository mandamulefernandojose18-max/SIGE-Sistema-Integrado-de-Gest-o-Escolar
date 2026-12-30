/**
 * SIGEIMA — «Notificar»: quem fica bloqueado por um cadastro de outro sector avisa-o; o sector vê logo ao entrar.
 * Qualquer elemento com data-sige-notificar="<assunto>" envia o aviso.
 */
(function () {
  'use strict';
  const URL_AVISOS = '/api/v1/avisos-sector/';
  const RECEBEM = ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA', 'FINANCEIRO'];
  let avisos = [];
  let ultima = 0;
  let espera = null;

  const utilizador = () => (typeof state !== 'undefined' && state.token && state.user) || null;
  const botaoHtml = (assunto) => `<button type="button" class="btn btn-sm btn-warning fw-bold" data-sige-notificar="${escapeHtml(assunto)}"><i class="bi bi-bell me-1"></i>Notificar</button>`;

  async function notificar(assunto, botao) {
    botao.disabled = true;
    try {
      const r = await apiFetch(URL_AVISOS, { method: 'POST', body: JSON.stringify({ assunto }) });
      if (!r?.success) throw new Error(r?.message || '');
      mostrarNotificacao(r.message, 'success');
      botao.textContent = 'Notificado';
    } catch (e) {
      botao.disabled = false;
      mostrarNotificacao(e.message || 'Não foi possível notificar.', 'danger');
    }
  }

  function lista() {
    if (!avisos.length) return '<div id="sigeListaAvisos" class="alert alert-light border text-muted mb-0">Sem notificações por atender.</div>';
    return `<div id="sigeListaAvisos" style="max-height:60vh;overflow-y:auto">${avisos.map((a) => `
      <div class="border rounded p-2 mb-2">
        <div class="fw-bold">${escapeHtml(a.titulo)}</div>
        <div class="small text-muted mb-2">${escapeHtml(a.de)} (${escapeHtml(a.de_sector)}) · ${escapeHtml(a.criado_em)}${utilizador()?.role === 'SUPERADMIN' ? ' · ' + escapeHtml(a.escola) : ''}</div>
        <button type="button" class="btn btn-sm btn-primary me-1" data-aviso-abrir="${escapeHtml(a.pagina)}">Abrir página</button>
        <button type="button" class="btn btn-sm btn-outline-success" data-aviso-atendido="${escapeHtml(a.id)}">Marcar como atendido</button>
      </div>`).join('')}</div>`;
  }

  function abrir() { abrirModal('Notificações de outros utilizadores', lista()); }

  // Faixa no topo enquanto houver pedidos; janela ao entrar e sempre que chega um novo.
  function desenhar() {
    let faixa = document.getElementById('sigeFaixaAvisos');
    if (!avisos.length) { faixa?.remove(); return; }
    if (!faixa) {
      const alvo = document.getElementById('conteudo-modulo') || document.querySelector('main.content-area');
      if (!alvo) return;
      faixa = document.createElement('div');
      faixa.id = 'sigeFaixaAvisos';
      faixa.setAttribute('role', 'alert');
      faixa.className = 'alert alert-warning border-warning d-flex align-items-center justify-content-between flex-wrap gap-2 py-2 px-3 mb-3 shadow-sm';
      if (alvo.parentElement) alvo.parentElement.insertBefore(faixa, alvo); else alvo.prepend(faixa);
    }
    faixa.innerHTML = `<span><i class="bi bi-bell-fill me-2"></i><strong>${avisos.length} notificação(ões) por atender</strong> <span class="small d-block d-md-inline">(${escapeHtml(avisos[0].titulo)} — ${escapeHtml(avisos[0].de)})</span></span>
      <button type="button" class="btn btn-sm btn-warning fw-bold" data-aviso-ver="1"><i class="bi bi-eye me-1"></i>Ver</button>`;
    // Espera um pouco: as janelas de entrada do sistema usam a mesma caixa e têm a vez primeiro.
    clearTimeout(espera);
    if (avisos.some((a) => !vistos().includes(a.id))) {
      espera = setTimeout(() => { if (!document.querySelector('.modal.show')) abrir(); }, 2500);
    }
  }

  const vistos = () => { try { return JSON.parse(sessionStorage.getItem('sige_avisos_vistos') || '[]'); } catch (_) { return []; } };

  // Só conta como visto quando a janela das notificações é fechada; fechada outra janela, a nossa tem a sua vez.
  document.addEventListener('hidden.bs.modal', (ev) => {
    if (ev.target.querySelector('[data-aviso-atendido]')) {
      try { sessionStorage.setItem('sige_avisos_vistos', JSON.stringify(avisos.map((a) => a.id))); } catch (_) { /* sem armazenamento */ }
    }
    if (avisos.length) setTimeout(desenhar, 300);
  });
  async function actualizar(forcar) {
    const u = utilizador();
    if (!u || !RECEBEM.includes(u.role)) { avisos = []; desenhar(); return; }
    if (!forcar && Date.now() - ultima < 30000) return;
    ultima = Date.now();
    try {
      const r = await apiFetch(URL_AVISOS, { noCache: true });
      if (!r?.success) return;
      avisos = r.data || [];
    } catch (_) { return; /* extra: nunca interrompe o sistema */ }
    desenhar();
  }

  document.addEventListener('click', async (ev) => {
    const alvo = ev.target.closest && ev.target.closest('[data-sige-notificar],[data-aviso-ver],[data-aviso-abrir],[data-aviso-atendido]');
    if (!alvo) return;
    ev.preventDefault();
    if (alvo.dataset.sigeNotificar) return notificar(alvo.dataset.sigeNotificar, alvo);
    if (alvo.dataset.avisoVer) return abrir();
    if (alvo.dataset.avisoAbrir) { fecharModal(); return navegarPara(alvo.dataset.avisoAbrir); }
    alvo.disabled = true;
    try {
      await apiFetch(`${URL_AVISOS}${alvo.dataset.avisoAtendido}/atendido/`, { method: 'POST' });
      await actualizar(true);
      const caixa = document.getElementById('sigeListaAvisos');
      if (caixa) caixa.outerHTML = lista();   // a janela fica aberta com o que resta
    } catch (e) {
      alvo.disabled = false;
      mostrarNotificacao(e.message || 'Não foi possível marcar.', 'danger');
    }
  });

  setInterval(() => { if (document.visibilityState !== 'hidden') actualizar(false); }, 30000);
  window.sigeAvisosSector = { actualizar, botaoHtml };
})();
