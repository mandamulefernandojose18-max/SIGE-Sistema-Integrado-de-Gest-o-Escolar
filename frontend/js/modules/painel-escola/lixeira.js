// Lixeira do sistema: o que se apaga fica 30 dias aqui e pode ser restaurado (só a Direcção).
// Lista paginada com filtro por módulo e pesquisa: altura constante para qualquer número de itens.
(function() {
  const BASE = '/api/v1/lixeira/';
  const est = { modulo: '', q: '', pagina: 1 };
  let temporizador = null;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (iso) => { try { return new Date(iso).toLocaleString('pt-PT', { dateStyle: 'short', timeStyle: 'short' }); } catch (_) { return ''; } };
  const aviso = (msg, tipo) => { if (typeof mostrarToast === 'function') mostrarToast(msg, tipo || 'info'); };

  function garantirModal() {
    let el = document.getElementById('modalLixeira');
    if (el) return el;
    el = document.createElement('div');
    el.className = 'modal fade';
    el.id = 'modalLixeira';
    el.tabIndex = -1;
    el.innerHTML = `
      <div class="modal-dialog modal-lg modal-dialog-scrollable">
        <div class="modal-content">
          <div class="modal-header py-2">
            <h5 class="modal-title"><i class="bi bi-trash3 me-2"></i>Lixeira</h5>
            <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
          </div>
          <div class="modal-body">
            <div class="row g-2 mb-2">
              <div class="col-12 col-sm-5"><select id="lixModulo" class="form-select form-select-sm"></select></div>
              <div class="col-12 col-sm-7"><input id="lixBusca" class="form-control form-control-sm" placeholder="Pesquisar pelo nome"></div>
            </div>
            <div id="lixLista" class="list-group list-group-flush" style="min-height:240px;"></div>
            <div class="d-flex justify-content-between align-items-center mt-2">
              <button id="lixAnt" type="button" class="btn btn-sm btn-outline-secondary"><i class="bi bi-chevron-left"></i></button>
              <span id="lixPag" class="small text-muted"></span>
              <button id="lixSeg" type="button" class="btn btn-sm btn-outline-secondary"><i class="bi bi-chevron-right"></i></button>
            </div>
          </div>
          <div class="modal-footer py-2">
            <span id="lixRetencao" class="small text-muted me-auto"></span>
            <button type="button" class="btn btn-sm btn-outline-danger" id="lixEsvaziar"><i class="bi bi-trash3-fill me-1"></i>Esvaziar lixeira</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(el);
    el.querySelector('#lixModulo').addEventListener('change', (e) => { est.modulo = e.target.value; est.pagina = 1; carregar(); });
    el.querySelector('#lixBusca').addEventListener('input', (e) => {
      clearTimeout(temporizador);
      temporizador = setTimeout(() => { est.q = e.target.value.trim(); est.pagina = 1; carregar(); }, 300);
    });
    el.querySelector('#lixAnt').addEventListener('click', () => { if (est.pagina > 1) { est.pagina--; carregar(); } });
    el.querySelector('#lixSeg').addEventListener('click', () => { est.pagina++; carregar(); });
    el.querySelector('#lixEsvaziar').addEventListener('click', esvaziar);
    el.querySelector('#lixLista').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-acao]');
      if (!b) return;
      if (b.dataset.acao === 'restaurar') restaurar(b.dataset.id);
      else eliminar(b.dataset.id);
    });
    return el;
  }

  async function carregar() {
    const lista = document.getElementById('lixLista');
    lista.innerHTML = '<div class="list-group-item small text-muted">A carregar…</div>';
    try {
      const qs = new URLSearchParams({ pagina: est.pagina });
      if (est.modulo) qs.set('modulo', est.modulo);
      if (est.q) qs.set('q', est.q);
      const r = await apiFetch(`${BASE}?${qs}`, { noCache: true });
      if (!r || !r.success) throw new Error('falha');
      const d = r.data;
      const sel = document.getElementById('lixModulo');
      sel.innerHTML = '<option value="">Todos os módulos</option>' + d.modulos.map((m) =>
        `<option value="${esc(m.modulo)}" ${m.modulo === est.modulo ? 'selected' : ''}>${esc(m.modulo)} (${m.total})</option>`).join('');
      document.getElementById('lixRetencao').textContent = `Os itens são eliminados de vez ao fim de ${d.dias_retencao} dias.`;
      const paginas = Math.max(1, Math.ceil(d.total / d.tamanho));
      document.getElementById('lixPag').textContent = `Página ${d.pagina} de ${paginas} · ${d.total} item(ns)`;
      document.getElementById('lixAnt').disabled = d.pagina <= 1;
      document.getElementById('lixSeg').disabled = d.pagina >= paginas;
      lista.innerHTML = d.itens.length ? d.itens.map((i) => `
        <div class="list-group-item d-flex align-items-center gap-2">
          <div class="flex-grow-1 min-w-0">
            <div class="fw-semibold text-break" style="font-size:.85rem;">${esc(i.titulo)}</div>
            <div class="text-muted" style="font-size:.75rem;">${esc(i.modulo)} · apagado ${esc(fmt(i.eliminado_em))}${i.eliminado_por ? ' por ' + esc(i.eliminado_por) : ''}${i.detalhe ? ' · ' + esc(i.detalhe) : ''}</div>
          </div>
          <button type="button" class="btn btn-sm btn-outline-success" title="Restaurar" data-acao="restaurar" data-id="${esc(i.id)}"><i class="bi bi-arrow-counterclockwise"></i></button>
          <button type="button" class="btn btn-sm btn-outline-danger" title="Eliminar de vez" data-acao="eliminar" data-id="${esc(i.id)}"><i class="bi bi-x-lg"></i></button>
        </div>`).join('') : '<div class="list-group-item small text-muted">A lixeira está vazia.</div>';
    } catch (_) {
      lista.innerHTML = '<div class="list-group-item small text-danger">Não foi possível carregar a lixeira.</div>';
    }
  }

  async function chamar(url, metodo, ok) {
    try {
      const r = await apiFetch(url, { method: metodo });
      if (r && r.success) { aviso(r.message || ok, 'success'); } else { aviso((r && r.message) || 'Operação não concluída.', 'danger'); }
    } catch (e) {
      aviso((e && e.message) || 'Operação não concluída.', 'danger');
    }
    carregar();
  }

  function restaurar(id) { chamar(`${BASE}${id}/restaurar/`, 'POST', 'Item restaurado.'); }
  function eliminar(id) {
    if (confirm('Eliminar este item de vez? Esta acção não pode ser desfeita.')) chamar(`${BASE}${id}/`, 'DELETE', 'Item eliminado.');
  }
  function esvaziar() {
    if (confirm('Esvaziar a lixeira? Todos os itens serão eliminados de vez e não poderão ser recuperados.')) chamar(BASE, 'DELETE', 'Lixeira esvaziada.');
  }

  window.abrirLixeira = function() {
    const el = garantirModal();
    est.modulo = ''; est.q = ''; est.pagina = 1;
    el.querySelector('#lixBusca').value = '';
    bootstrap.Modal.getOrCreateInstance(el).show();
    carregar();
  };
})();
