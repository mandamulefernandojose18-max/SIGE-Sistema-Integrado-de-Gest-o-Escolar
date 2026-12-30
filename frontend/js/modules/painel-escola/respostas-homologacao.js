/**
 * SIGEIMA - Decisões do Director (homologação / aprovação), SEPARADAS por sector.
 *  - Direcção (Director da Escola): vê quantos e quais decidiu em cada sector (Pedagógico, Secretaria e Finanças).
 *  - Sector que submeteu (DAP, Secretaria, Finanças): vê só as respostas às suas submissões; ao abrir a página
 *    as respostas novas ficam vistas e o aviso (faixa, número no menu, separador) desaparece.
 * Filtros em cascata (Sector → Tipo → Decisão) e lista de altura fixa com «Carregar mais»: a altura não cresce com o n.
 */
(function () {
  if (window.hdMontar) return;   // o mesmo ficheiro é carregado pela página do sector e pela da Direcção

  const NOMES_SECTOR = { PEDAGOGICO: 'Sector Pedagógico', SECRETARIA: 'Secretaria', FINANCAS: 'Finanças' };
  const ICONES_SECTOR = { PEDAGOGICO: 'bi-mortarboard-fill', SECRETARIA: 'bi-folder2-open', FINANCAS: 'bi-cash-coin' };
  const PAGINA = 100;
  const estados = {};

  function esc(t) {
    const d = document.createElement('div');
    d.textContent = t == null ? '' : String(t);
    return d.innerHTML.replace(/"/g, '&quot;');
  }

  function rotuloDecisao(i) {
    if (i.decisao === 'REJEITADO') return 'Rejeitado';
    return ['TRANSACAO', 'FOLHA'].includes(i.tipo) ? 'Aprovado' : 'Homologado';
  }

  function consulta(e, extra) {
    const p = new URLSearchParams();
    if (e.sector) p.set('sector', e.sector);
    if (e.tipo) p.set('tipo', e.tipo);
    if (e.decisao) p.set('decisao', e.decisao);
    p.set('limite', PAGINA);
    Object.entries(extra || {}).forEach(([k, v]) => p.set(k, v));
    return '/api/v1/pedagogico/homologacao/decididos/?' + p.toString();
  }

  function esqueleto(raiz, e) {
    raiz.innerHTML = `
      <div class="row g-2 mb-3" id="${e.id}-cartoes"></div>
      <div class="row g-2 mb-3">
        ${e.director ? `<div class="col-md-4"><label class="form-label small fw-bold mb-1">1. Sector</label><select id="${e.id}-sector" class="form-select form-select-sm"></select></div>` : ''}
        <div class="col-md-4"><label class="form-label small fw-bold mb-1">${e.director ? '2. Tipo' : '1. Tipo'}</label><select id="${e.id}-tipo" class="form-select form-select-sm"></select></div>
        <div class="col-md-4"><label class="form-label small fw-bold mb-1">${e.director ? '3. Decisão' : '2. Decisão'}</label>
          <select id="${e.id}-decisao" class="form-select form-select-sm">
            <option value="">Todas</option><option value="HOMOLOGADO">Homologados / aprovados</option><option value="REJEITADO">Rejeitados</option>
          </select></div>
      </div>
      <div id="${e.id}-lista" class="border rounded bg-white" style="height: 420px; overflow-y: auto;"></div>
      <div class="d-flex justify-content-between align-items-center mt-2 small text-muted">
        <span id="${e.id}-conta"></span>
        <button type="button" class="btn btn-sm btn-outline-secondary d-none" id="${e.id}-mais">Carregar mais</button>
      </div>`;
    const sel = (s) => document.getElementById(`${e.id}-${s}`);
    if (e.director) sel('sector').onchange = () => { e.sector = sel('sector').value; e.tipo = ''; carregar(e); };
    sel('tipo').onchange = () => { e.tipo = sel('tipo').value; carregar(e); };
    sel('decisao').onchange = () => { e.decisao = sel('decisao').value; carregar(e); };
    sel('mais').onclick = () => maisItens(e);
  }

  function cartoes(e, d) {
    const el = document.getElementById(`${e.id}-cartoes`);
    if (!el) return;
    const col = 'col-md-4';
    el.innerHTML = d.sectores.map(s => {
      const activo = e.director && e.sector === s.id;
      return `<div class="${col}"><div class="border rounded p-2 h-100 ${activo ? 'border-success border-2 bg-light' : ''}" ${e.director ? `style="cursor:pointer" data-sector="${esc(s.id)}"` : ''}>
        <div class="fw-bold small mb-1"><i class="bi ${ICONES_SECTOR[s.id] || 'bi-building'} me-1"></i>${esc(s.nome)}</div>
        <div class="d-flex gap-3 small">
          <span class="text-success fw-bold"><i class="bi bi-check2-circle me-1"></i>${s.homologados} homologado(s)/aprovado(s)</span>
          <span class="text-danger fw-bold"><i class="bi bi-x-circle me-1"></i>${s.rejeitados} rejeitado(s)</span>
        </div></div></div>`;
    }).join('');
    if (e.director) {
      el.querySelectorAll('[data-sector]').forEach(c => {
        c.onclick = () => { e.sector = e.sector === c.dataset.sector ? '' : c.dataset.sector; e.tipo = ''; carregar(e); };
      });
    }
  }

  function filtros(e, d) {
    const sSector = document.getElementById(`${e.id}-sector`);
    if (sSector) {
      sSector.innerHTML = '<option value="">Todos os sectores</option>' +
        d.sectores.map(s => `<option value="${esc(s.id)}">${esc(s.nome)} (${s.total})</option>`).join('');
      sSector.value = e.sector;
    }
    const tipos = d.por_tipo.filter(t => !e.sector || t.sector === e.sector);
    const agrupado = {};
    tipos.forEach(t => { agrupado[t.tipo] = agrupado[t.tipo] || { nome: t.nome, n: 0 }; agrupado[t.tipo].n += t.n; });
    const sTipo = document.getElementById(`${e.id}-tipo`);
    sTipo.innerHTML = '<option value="">Todos os tipos</option>' +
      Object.entries(agrupado).map(([k, v]) => `<option value="${esc(k)}">${esc(v.nome)} (${v.n})</option>`).join('');
    if (!agrupado[e.tipo]) e.tipo = '';
    sTipo.value = e.tipo;
    document.getElementById(`${e.id}-decisao`).value = e.decisao;
  }

  function linhas(e) {
    const dt = (x) => (x ? new Date(x).toLocaleString('pt-MZ', { dateStyle: 'short', timeStyle: 'short' }) : '—');
    return e.itens.map(i => `<tr>
      <td class="text-nowrap">${i.nova ? '<span class="badge bg-danger me-1">Nova</span>' : ''}<span class="badge ${i.decisao === 'REJEITADO' ? 'bg-danger' : 'bg-success'}">${rotuloDecisao(i)}</span></td>
      ${e.director ? `<td><span class="badge bg-light text-dark border">${esc(i.sector_nome)}</span></td>` : ''}
      <td>${esc(i.titulo)}${i.motivo ? `<div class="text-danger small"><i class="bi bi-chat-left-text me-1"></i>${esc(i.motivo)}</div>` : ''}</td>
      <td>${esc(i.detalhe)}</td><td>${esc(i.proposto_por || '—')}</td><td>${esc(i.decidido_por || '—')}</td><td class="text-nowrap">${dt(i.decidido_em)}</td></tr>`).join('');
  }

  function desenhar(e) {
    const lista = document.getElementById(`${e.id}-lista`);
    if (!e.itens.length) {
      lista.innerHTML = `<div class="p-4 text-center text-muted"><i class="bi bi-inbox text-secondary fs-3 d-block mb-2"></i>${e.director ? 'O Director ainda não decidiu nenhum item neste filtro.' : 'O Director ainda não respondeu a nenhuma submissão deste sector.'}</div>`;
    } else {
      lista.innerHTML = `<table class="table table-sm table-striped align-middle mb-0 small"><thead class="table-light"><tr><th>Decisão</th>${e.director ? '<th>Sector</th>' : ''}<th>Item</th><th>Detalhe</th><th>Submetido por</th><th>Decidido por</th><th>Data</th></tr></thead><tbody>${linhas(e)}</tbody></table>`;
    }
    document.getElementById(`${e.id}-conta`).textContent = e.itens.length ? `A mostrar ${e.itens.length} de ${e.total}` : '';
    document.getElementById(`${e.id}-mais`).classList.toggle('d-none', e.itens.length >= e.total);
  }

  async function carregar(e) {
    const lista = document.getElementById(`${e.id}-lista`);
    if (lista) lista.innerHTML = '<div class="p-3 text-muted small">A carregar...</div>';
    let r;
    try {
      r = await apiFetch(consulta(e), { noCache: true });
    } catch (err) {
      if (lista) lista.innerHTML = '<div class="p-3 text-danger small">Não foi possível carregar as decisões.</div>';
      return;
    }
    const d = r && r.success ? r.data : null;
    if (!d) return;
    e.itens = d.itens; e.total = d.total_filtrado; e.novas = d.novas || 0;
    e.contagens = d.sectores;
    cartoes(e, d); filtros(e, d); desenhar(e);
    if (typeof e.aoCarregar === 'function') e.aoCarregar(d);
  }

  async function maisItens(e) {
    try {
      const r = await apiFetch(consulta(e, { offset: e.itens.length }), { noCache: true });
      if (r && r.success) { e.itens = e.itens.concat(r.data.itens); desenhar(e); }
    } catch (_) { mostrarToast('Não foi possível carregar mais.', 'danger'); }
  }

  // raizId: elemento onde montar; director=true mostra os três sectores com o filtro de sector
  window.hdMontar = async function (raizId, director, aoCarregar) {
    const raiz = document.getElementById(raizId);
    if (!raiz) return;
    const e = estados[raizId] = { id: raizId, director: !!director, sector: '', tipo: '', decisao: '', itens: [], total: 0, aoCarregar };
    esqueleto(raiz, e);
    await carregar(e);
    return e;
  };

  // --- página do sector que submeteu: abrir = ver as respostas novas e marcá-las como vistas
  window.carregarRespostasHomologacao = async function () {
    await window.hdMontar('hdRaizSector', false);
    try { await apiFetch('/api/v1/pedagogico/homologacao/decididos/vistas/', { method: 'POST', body: JSON.stringify({}) }); } catch (_) {}
    if (typeof window.sigeAtualizarRespostas === 'function') window.sigeAtualizarRespostas(true);
  };
})();
