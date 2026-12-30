/**
 * SIGEIMA — «O horário foi actualizado»: faixa no topo e número no menu, em todos os portais afectados,
 * até a pessoa abrir a página do horário.
 */
(function () {
  'use strict';
  const URL = '/api/v1/turmas/horarios/novidades/';
  const RECEBEM = ['ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'SECRETARIA', 'CHEFE_SECRETARIA', 'PROFESSOR', 'ALUNO', 'ENCARREGADO'];
  let dados = { total: 0, itens: [] };
  let ultima = 0;
  let dono = '';

  const utilizador = () => (typeof state !== 'undefined' && state.token && state.user) || null;

  function numeroNoMenu() {
    ['nav-horarios', 'subnav-horarios'].forEach((id) => {
      const link = document.getElementById(id);
      if (!link) return;
      let selo = link.querySelector('.sige-selo-horario');
      if (!dados.total) { selo?.remove(); return; }
      if (!selo) {
        selo = document.createElement('span');
        selo.className = 'badge rounded-pill bg-danger ms-1 sige-selo-horario';
        link.appendChild(selo);
      }
      selo.textContent = dados.total;
    });
  }

  function desenhar() {
    numeroNoMenu();
    let faixa = document.getElementById('sigeFaixaHorario');
    if (!dados.total) { faixa?.remove(); return; }
    if (!faixa) {
      const alvo = document.getElementById('conteudo-modulo') || document.querySelector('main.content-area');
      if (!alvo) return;
      faixa = document.createElement('div');
      faixa.id = 'sigeFaixaHorario';
      faixa.setAttribute('role', 'status');
      faixa.className = 'alert alert-info border-info d-flex align-items-center justify-content-between flex-wrap gap-2 py-2 px-3 mb-3 shadow-sm no-print';
      if (alvo.parentElement) alvo.parentElement.insertBefore(faixa, alvo); else alvo.prepend(faixa);
    }
    const ultimo = dados.itens[0] || {};
    faixa.innerHTML = `<span><i class="bi bi-calendar2-week-fill me-2"></i><strong>${escapeHtml(ultimo.descricao || 'O horário foi actualizado.')}</strong> <span class="small d-block d-md-inline">${escapeHtml(ultimo.em || '')}</span></span>
      <button type="button" class="btn btn-sm btn-primary fw-bold" data-horario-ver="1"><i class="bi bi-eye me-1"></i>Ver horário</button>`;
  }

  async function actualizar(forcar) {
    const u = utilizador();
    if (!u || !RECEBEM.includes(u.role)) { dados = { total: 0, itens: [] }; desenhar(); return; }
    const chave = `${u.id}|${state.tenant?.id || u.escola_id || ''}`;
    if (chave !== dono) { dono = chave; forcar = true; }
    if (!forcar && Date.now() - ultima < 60000) { numeroNoMenu(); return; }
    ultima = Date.now();
    try {
      const r = await apiFetch(URL, { noCache: true });
      if (!r?.success) return;
      dados = r.data || { total: 0, itens: [] };
    } catch (_) { return; /* extra: nunca interrompe o sistema */ }
    desenhar();
  }

  document.addEventListener('click', (ev) => {
    if (ev.target.closest?.('[data-horario-ver]')) { ev.preventDefault(); navegarPara('horarios'); }
  });

  setTimeout(() => actualizar(true), 3000);
  setInterval(() => { if (document.visibilityState !== 'hidden') actualizar(false); }, 10000);
  window.sigeHorariosAvisos = { actualizar };
})();
