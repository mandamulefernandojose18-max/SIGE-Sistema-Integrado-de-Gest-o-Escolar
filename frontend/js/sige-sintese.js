/* SIGE — Dashboard de cada portal: gráficos e resumo de todas as páginas do portal do utilizador.
 *
 * Os cartões saem do próprio menu (MENUS_POR_PAINEL), por isso uma página nova aparece aqui sozinha; os números
 * vêm de GET /api/v1/dashboard/sintese/ (backend/apps/dashboard/sintese.py). Regra: skill `dashboard-portais`.
 */
(function () {
  'use strict';

  const RESUMO = ['dashboard', 'sintese'];
  // Cores das séries (paleta validada para daltonismo), em modo claro e escuro.
  const CORES = { claro: ['#257de0', '#f47230'], escuro: ['#338ced', '#e76624'] };
  // Na página «dashboard» estes dois já existem por cima (receitas por mês e género): não se repetem.
  const JA_NO_PAINEL = ['genero', 'financas_mes'];
  let graficosAbertos = [];

  function painelActual() {
    if (state.user?.role === 'SUPERADMIN') return localStorage.getItem('sige_selected_tenant') ? 'painel-escola' : 'painel-superadmin';
    return MAPA_PAINEIS[state.user?.role] || 'painel-escola';
  }

  // Só as páginas que este utilizador pode realmente abrir (menu do portal, cargo e plano da escola).
  function paginasDoPortal(painel) {
    return (MENUS_POR_PAINEL[painel] || []).filter(m => !RESUMO.includes(m.id)
      && paginaDeCargoPermitida(m.id) && !funcionalidadeEmFaltaNoPlano(m.id) && !paginaSoParaFicheiros(m.id));
  }

  // Na página «dashboard» (que já tem os seus cartões e gráficos) a síntese é acrescentada por baixo.
  function contentor(viewId) {
    const vista = document.getElementById('view-' + viewId);
    if (!vista) return null;
    let el = vista.querySelector('.sige-sintese');
    if (!el) {
      el = document.createElement('div');
      el.className = 'sige-sintese mt-4';
      (vista.querySelector('.sige-conteudo-modulo-dinamico') || vista).appendChild(el);
    }
    return el;
  }

  const numero = (m) => m.m ? formatarMoeda(m.v) : escapeHtml(typeof m.v === 'number' ? m.v.toLocaleString('pt-PT') : m.v);

  function cartao(p, metricas) {
    const atencao = metricas.some(m => m.t === 'alerta');
    const linhas = metricas.map(m => `<span class="d-flex justify-content-between gap-2 small">
        <span class="text-muted">${escapeHtml(m.r)}</span>
        <strong class="${m.t === 'alerta' ? 'text-danger' : (m.t === 'ok' ? 'text-success' : 'text-dark')}">${numero(m)}</strong></span>`).join('');
    const vazio = metricas.length && metricas.every(m => m.v === 0);
    return `<div class="col-12 col-sm-6 col-xl-3">
      <a class="card h-100 border-0 shadow-sm text-decoration-none ${atencao ? 'border-start border-4 border-danger' : ''}" href="#/${p.id}" onclick="navegarPara('${p.id}'); return false;">
        <span class="card-body p-3 d-block">
          <span class="d-flex align-items-center gap-2 mb-2 fw-semibold text-dark"><i class="bi ${p.icone}"></i><span>${escapeHtml(p.titulo)}</span></span>
          ${linhas || '<span class="small text-muted d-block">Indicador indisponível.</span>'}
          ${vazio ? '<span class="small text-muted fst-italic d-block mt-1">Sem registos.</span>' : ''}
        </span>
      </a></div>`;
  }

  function resumo(rotulo, valor, cor, icone) {
    return `<div class="col-4"><div class="card border-0 shadow-sm h-100"><div class="card-body p-3 d-flex align-items-center justify-content-between gap-2">
      <span><span class="d-block small text-uppercase text-muted fw-semibold">${rotulo}</span><span class="fs-3 fw-bold ${cor}">${valor}</span></span>
      <i class="bi ${icone} fs-3 ${cor} d-none d-md-inline"></i></div></div></div>`;
  }

  const valorTexto = (g, n) => (g.moeda ? n.toLocaleString('pt-PT') + ' MZN' : n.toLocaleString('pt-PT'));

  function cartaoGrafico(g, i) {
    const vazio = !g.series.some(s => s.dados.some(n => n));
    const tabela = vazio ? '' : `<details class="mt-2 small"><summary class="text-muted">Ver tabela</summary>
      <div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th></th>${g.series.map(s => `<th class="text-end">${escapeHtml(s.nome)}</th>`).join('')}</tr></thead>
      <tbody>${g.rotulos.map((r, k) => `<tr><td>${escapeHtml(r)}</td>${g.series.map(s => `<td class="text-end">${valorTexto(g, s.dados[k])}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
    return `<div class="col-12 col-lg-6"><div class="card border-0 shadow-sm h-100"><div class="card-body p-3">
      <h6 class="fw-bold mb-3">${escapeHtml(g.titulo)}</h6>
      ${vazio ? '<div class="text-muted small fst-italic">Sem registos.</div>'
        : `<div style="position:relative;height:240px"><canvas data-grafico="${i}" role="img" aria-label="${escapeHtml(g.titulo)}"></canvas></div>`}
      ${tabela}</div></div></div>`;
  }

  function pintarGraficos(el, lista) {
    graficosAbertos.forEach(c => c.destroy());
    graficosAbertos = [];
    if (!window.Chart) return;
    const cores = CORES[document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'escuro' : 'claro'];
    el.querySelectorAll('canvas[data-grafico]').forEach(tela => {
      const g = lista[Number(tela.dataset.grafico)];
      graficosAbertos.push(new Chart(tela, {
        type: 'bar',
        data: {
          labels: g.rotulos,
          datasets: g.series.map((s, i) => ({ label: s.nome, data: s.dados, backgroundColor: cores[i], borderRadius: 4, maxBarThickness: 36 }))
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { display: g.series.length > 1, position: 'bottom' },
            tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${valorTexto(g, c.parsed.y)}` } }
          },
          scales: {
            x: { stacked: g.empilhado, grid: { display: false } },
            y: { stacked: g.empilhado, beginAtZero: true, ticks: { precision: 0 } }
          }
        }
      }));
    });
  }

  function desenhar(el, painel, viewId, dados) {
    const paginas = paginasDoPortal(painel);
    const itens = dados.itens || {};
    const alertas = [];
    paginas.forEach(p => (itens[p.id] || []).forEach(m => { if (m.t === 'alerta') alertas.push({ p, m }); }));
    const semRegistos = paginas.filter(p => (itens[p.id] || []).length && itens[p.id].every(m => m.v === 0)).length;
    const graficos = (dados.graficos || []).filter(g => viewId !== 'dashboard' || !JA_NO_PAINEL.includes(g.id));
    const grupos = new Map();
    paginas.forEach(p => { if (!grupos.has(p.categoria)) grupos.set(p.categoria, []); grupos.get(p.categoria).push(p); });

    el.innerHTML = `
      <div class="d-flex align-items-center justify-content-between gap-2 mb-3">
        <h5 class="fw-bold mb-0"><i class="bi bi-bar-chart-line me-2 text-primary"></i>Dashboard${painel === 'painel-superadmin' ? '' : ' — ' + escapeHtml(dados.ano_letivo)}</h5>
        <button type="button" class="btn btn-sm btn-outline-primary no-print" onclick="sigeImprimirSintese()"><i class="bi bi-printer me-1"></i>Imprimir</button>
      </div>
      <div class="row g-3 mb-3">
        ${resumo('Áreas', paginas.length, 'text-primary', 'bi-grid-fill')}
        ${resumo('A pedir atenção', new Set(alertas.map(a => a.p.id)).size, alertas.length ? 'text-danger' : 'text-success', 'bi-bell-fill')}
        ${resumo('Sem registos', semRegistos, 'text-secondary', 'bi-inbox-fill')}
      </div>
      <div class="row g-3 mb-3">${graficos.map(cartaoGrafico).join('')}</div>
      ${alertas.length ? `<div class="card border-0 shadow-sm mb-3"><div class="card-body p-3">
        <h6 class="fw-bold text-danger mb-2"><i class="bi bi-exclamation-triangle-fill me-2"></i>Merece atenção</h6>
        <div class="table-responsive"><table class="table table-sm table-hover align-middle mb-0"><tbody>
        ${alertas.map(a => `<tr role="button" onclick="navegarPara('${a.p.id}')"><td><i class="bi ${a.p.icone} me-2"></i>${escapeHtml(a.p.titulo)}</td>
          <td class="text-muted">${escapeHtml(a.m.r)}</td><td class="text-end fw-bold text-danger">${numero(a.m)}</td></tr>`).join('')}
        </tbody></table></div></div></div>` : ''}
      ${[...grupos].map(([categoria, lista]) => `<div class="small text-uppercase fw-bold text-muted mt-3 mb-2">${escapeHtml(categoria)}</div>
        <div class="row g-3">${lista.map(p => cartao(p, itens[p.id] || [])).join('')}</div>`).join('')}`;
    pintarGraficos(el, graficos);
  }

  window.sigeImprimirSintese = function () { window.print(); };

  window.sigeCarregarSintese = async function (viewId, ano) {
    const el = contentor(viewId);
    if (!el) return;
    const painel = painelActual();
    if (painel === 'painel-superadmin') {   // o Super Admin não filtra por ano lectivo
      const vista = document.getElementById('view-' + viewId);
      vista.querySelector('.sige-barra-ano')?.classList.add('d-none');
      vista.querySelector('.sige-conteudo-modulo-dinamico')?.classList.remove('d-none');
    }
    el.innerHTML = '<div class="text-center text-muted py-4"><span class="spinner-border spinner-border-sm me-2"></span>A preparar o dashboard…</div>';
    try {
      const query = ano ? '?ano_letivo=' + encodeURIComponent(ano) : '';
      const res = await apiFetch('/api/v1/dashboard/sintese/' + query, { noCache: true, ignoreAuthRedirect: true });
      if (!res || !res.success || !res.data) throw new Error(res?.message || 'Sem resposta.');
      desenhar(el, painel, viewId, res.data);
    } catch (err) {
      console.error('Erro ao carregar o dashboard:', err);
      el.innerHTML = `<div class="alert alert-warning mb-0">${escapeHtml(err.message || 'Não foi possível carregar o dashboard.')}</div>`;
    }
  };

  const estilo = document.createElement('style');
  estilo.textContent = '@media print{.sige-sintese,.sige-sintese *{font-family:"Times New Roman",serif!important}.sige-sintese .card{break-inside:avoid;border:1px solid #999!important}}';
  document.head.appendChild(estilo);
})();
