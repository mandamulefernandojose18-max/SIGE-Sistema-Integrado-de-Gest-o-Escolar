/* SIGEIMA — Dashboard de cada portal: gráficos e resumo de todas as páginas do portal do utilizador.
 *
 * Os cartões saem do próprio menu (MENUS_POR_PAINEL), por isso uma página nova aparece aqui sozinha; os números
 * vêm de GET /api/v1/dashboard/sintese/ (backend/apps/dashboard/sintese.py). Regra: skill `dashboard-portais`.
 */
(function () {
  'use strict';

  const RESUMO = ['dashboard', 'sintese'];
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
      el.className = 'sigeima-sintese mt-4';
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

  const inteiro = (n) => Number(n || 0).toLocaleString('pt-PT');
  const valorTexto = (g, n) => (g.moeda ? inteiro(n) + ' MZN' : inteiro(n));
  const pct = (n, total) => (total ? Math.round((100 * n) / total) : 0);
  const soma = (lista) => lista.reduce((a, b) => a + b, 0);
  const barra = (partes) => `<span class="sige-barra">${partes.filter(p => p.largura > 0)
    .map(p => `<span style="width:${p.largura}%;background:var(--sg-${p.tom})" title="${escapeHtml(p.dica)}"></span>`).join('')}</span>`;
  const destaque = (valor, legenda) => `<div class="d-flex align-items-baseline gap-2 mb-3"><span class="sige-destaque">${valor}</span><span class="text-muted">${escapeHtml(legenda)}</span></div>`;

  // Comparar categorias: uma barra por linha, com o valor e o peso no total.
  function corpoBarras(g) {
    const dados = g.series[0].dados, total = soma(dados), maior = Math.max(...dados);
    return destaque(inteiro(total), g.unidade) + g.rotulos.map((r, i) => `<div class="sige-linha">
      <span class="sige-rotulo">${escapeHtml(r)}</span>
      ${barra([{ largura: (100 * dados[i]) / maior, tom: 'ok', dica: `${r}: ${inteiro(dados[i])}` }])}
      <span class="sige-valor"><strong>${inteiro(dados[i])}</strong> <span class="text-muted">${pct(dados[i], total)}%</span></span></div>`).join('');
  }

  // Repartição de um total: uma só barra dividida e a lista com contagem e percentagem.
  function corpoPartes(g) {
    const dados = g.series[0].dados, total = soma(dados);
    const topo = g.destaque === 'primeiro'
      ? destaque(pct(dados[0], total) + '%', `${g.rotulos[0].toLowerCase()} em ${inteiro(total)} ${g.unidade}`)
      : destaque(inteiro(total), g.unidade);
    return topo + `<div class="sige-faixa">${barra(dados.map((n, i) => ({ largura: (100 * n) / total, tom: g.tons[i], dica: `${g.rotulos[i]}: ${inteiro(n)}` })))}</div>`
      + g.rotulos.map((r, i) => `<div class="sige-item ${dados[i] ? '' : 'text-muted'}">
        <span class="sige-ponto" style="background:var(--sg-${g.tons[i]})"></span><span class="flex-grow-1">${escapeHtml(r)}</span>
        <strong>${inteiro(dados[i])}</strong><span class="sige-pct text-muted">${pct(dados[i], total)}%</span></div>`).join('');
  }

  // Positivas e negativas por trimestre (negativas a vermelho, padrão MEC).
  function corpoPositivas(g) {
    const [boas, mas] = [g.series[0].dados, g.series[1].dados];
    const total = soma(boas) + soma(mas);
    return destaque(pct(soma(boas), total) + '%', `de médias positivas em ${inteiro(total)}`) + g.rotulos.map((r, i) => {
      const n = boas[i] + mas[i];
      return `<div class="mb-3"><div class="d-flex justify-content-between gap-2"><span class="fw-semibold">${escapeHtml(r)}</span>
        <span>${n ? `<strong>${pct(boas[i], n)}%</strong> positivas` : '<span class="text-muted">Sem notas</span>'}</span></div>
        <div class="sige-faixa my-1">${barra([{ largura: n ? (100 * boas[i]) / n : 0, tom: 'ok', dica: `Positivas: ${boas[i]}` }, { largura: n ? (100 * mas[i]) / n : 0, tom: 'mau', dica: `Negativas: ${mas[i]}` }])}</div>
        ${n ? `<div class="small text-muted">${inteiro(boas[i])} positiva${boas[i] === 1 ? '' : 's'} · <span class="${mas[i] ? 'text-danger fw-semibold' : ''}">${inteiro(mas[i])} negativa${mas[i] === 1 ? '' : 's'}</span></div>` : ''}</div>`;
    }).join('');
  }

  // Médias 0–20 por disciplina, da mais alta para a mais baixa; a marca ao meio é o 10.
  function corpoNotas(g) {
    const linhas = g.rotulos.map((r, i) => [r, g.series[0].dados[i]]).sort((a, b) => b[1] - a[1]);
    const media = soma(g.series[0].dados) / g.series[0].dados.length;
    const nota = (n) => n.toLocaleString('pt-PT', { maximumFractionDigits: 1 });
    return destaque(nota(media), 'de média geral (0 a 20)') + linhas.map(([r, n]) => `<div class="sige-linha">
      <span class="sige-rotulo">${escapeHtml(r)}</span>
      <span class="sige-com-meio">${barra([{ largura: n * 5, tom: n < 10 ? 'mau' : 'ok', dica: `${r}: ${nota(n)}` }])}</span>
      <span class="sige-valor"><strong class="${n < 10 ? 'text-danger' : ''}">${nota(n)}</strong></span></div>`).join('');
  }

  // Evolução por mês: totais em destaque e colunas lado a lado.
  function corpoMeses(g, i) {
    return `<div class="d-flex flex-wrap gap-4 mb-3">${g.series.map((s, k) => `<span><span class="d-block small text-muted">
        <span class="sige-ponto me-1" style="background:var(--sg-${k ? 'aviso' : 'ok'})"></span>${escapeHtml(s.nome)}</span>
        <span class="fs-4 fw-bold">${valorTexto(g, soma(s.dados))}</span></span>`).join('')}</div>
      <div style="position:relative;height:230px"><canvas data-grafico="${i}" role="img" aria-label="${escapeHtml(g.titulo)}"></canvas></div>
      <details class="mt-2 small"><summary class="text-muted">Ver valores por mês</summary><table class="table table-sm mb-0"><thead><tr><th>Mês</th>
      ${g.series.map(s => `<th class="text-end">${escapeHtml(s.nome)}</th>`).join('')}</tr></thead><tbody>
      ${g.rotulos.map((r, k) => `<tr><td>${escapeHtml(r)}</td>${g.series.map(s => `<td class="text-end">${valorTexto(g, s.dados[k])}</td>`).join('')}</tr>`).join('')}
      </tbody></table></details>`;
  }

  const CORPOS = { barras: corpoBarras, partes: corpoPartes, positivas: corpoPositivas, notas: corpoNotas, meses: corpoMeses };
  const temDados = (g) => g.series.some(s => s.dados.some(n => n));

  // Só se desenha o que tem registos; os restantes ficam numa linha, sem caixas vazias.
  function zonaGraficos(lista) {
    const vazios = lista.filter(g => !temDados(g));
    const cartoes = lista.map((g, i) => !temDados(g) ? '' : `<div class="col-12 ${g.tipo === 'meses' ? 'col-xl-8' : 'col-lg-6 col-xl-4'}">
      <div class="card border-0 shadow-sm h-100"><div class="card-body p-3 p-md-4">
      <h6 class="fw-bold mb-2">${escapeHtml(g.titulo)}</h6>${CORPOS[g.tipo](g, i)}</div></div></div>`).join('');
    return `<div class="row g-3 mb-3">${cartoes}</div>`
      + (vazios.length ? `<p class="small text-muted mb-3"><i class="bi bi-inbox me-1"></i>Sem registos: ${vazios.map(g => escapeHtml(g.titulo)).join(' · ')}.</p>` : '');
  }

  function pintarGraficos(el, lista) {
    graficosAbertos.forEach(c => c.destroy());
    graficosAbertos = [];
    if (!window.Chart) return;
    const estiloEl = getComputedStyle(el);
    const cores = ['--sg-ok', '--sg-aviso'].map(v => estiloEl.getPropertyValue(v).trim());
    const curto = new Intl.NumberFormat('pt-PT', { notation: 'compact' });
    el.querySelectorAll('canvas[data-grafico]').forEach(tela => {
      const g = lista[Number(tela.dataset.grafico)];
      graficosAbertos.push(new Chart(tela, {
        type: 'bar',
        data: {
          labels: g.rotulos,
          datasets: g.series.map((s, i) => ({ label: s.nome, data: s.dados, backgroundColor: cores[i], borderRadius: 4, maxBarThickness: 22 }))
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: {
            legend: { display: false },
            tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${valorTexto(g, c.parsed.y)}` } }
          },
          scales: {
            x: { grid: { display: false } },
            y: { beginAtZero: true, border: { display: false }, ticks: { maxTicksLimit: 5, callback: (v) => curto.format(v) } }
          }
        }
      }));
    });
  }

  // Na página «dashboard», os gráficos antigos repetidos pelos novos (género e receitas por mês) ficam ocultos.
  function ocultarRepetidos(viewId, lista) {
    if (viewId !== 'dashboard') return;
    [['genero', 'chartDashboardGenero'], ['financas_mes', 'chartDashboardFaturamento']].forEach(([id, tela]) => {
      if (lista.some(g => g.id === id)) document.getElementById(tela)?.closest('[class*="col-"]')?.classList.add('d-none');
    });
  }
  // ---- Super Admin: navegação por instituição (utilizadores por perfil e pagamentos da assinatura) ----
  const mzn = (n) => inteiro(n) + ' MZN';
  const bloco = (titulo, corpo, col = 'col-lg-6') => `<div class="col-12 ${col}"><div class="card border-0 shadow-sm h-100"><div class="card-body p-3 p-md-4">
    <h6 class="fw-bold mb-2">${titulo}</h6>${corpo}</div></div></div>`;
  const par = (rotulo, valor) => `<div class="sige-item"><span class="flex-grow-1 text-muted">${rotulo}</span><strong class="text-end">${escapeHtml(valor || '—')}</strong></div>`;
  const tabela = (colunas, linhas, vazio) => linhas.length ? `<div class="table-responsive"><table class="table table-sm align-middle mb-0">
    <thead><tr>${colunas.map(c => `<th class="small text-muted">${c}</th>`).join('')}</tr></thead>
    <tbody>${linhas.map(l => `<tr>${l.map(v => `<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
    : `<div class="small text-muted fst-italic">${vazio}</div>`;

  function corpoEscola(d) {
    const contas = d.utilizadores.map(u => u.activos);
    const inactivos = soma(d.utilizadores.map(u => u.inactivos));
    const utilizadores = corpoBarras({ rotulos: d.utilizadores.map(u => u.perfil), series: [{ dados: contas.some(n => n) ? contas : contas.map(() => 0) }], unidade: 'contas activas' })
      + `<div class="border-top pt-2 mt-2">${par('Alunos matriculados', inteiro(d.alunos_matriculados))}${par('Professores activos', inteiro(d.professores_activos))}${par('Contas inactivas', inteiro(inactivos))}</div>`;
    const a = d.assinatura;
    const assinatura = (a
      ? par('Plano', a.plano) + par('Estado', a.estado) + par('Periodicidade', a.periodicidade) + par('Mensalidade', mzn(a.mensalidade))
        + par('Valor por período', mzn(a.valor_periodo)) + par('Desde', a.desde) + par('Próxima fatura', a.proxima_fatura)
      : '<div class="small text-muted fst-italic mb-2">Sem assinatura registada.</div>'
        + (d.contrato ? par('Contrato válido até', d.contrato.validade) + par('Valor do contrato', mzn(d.contrato.valor)) : ''));
    const t = d.totais;
    const pagamento = destaque(mzn(t.divida), 'em dívida') + (t.facturado ? `<div class="sige-faixa">${barra([
      { largura: (100 * t.pago) / (t.pago + t.divida || 1), tom: 'ok', dica: 'Pago' }, { largura: (100 * t.divida) / (t.pago + t.divida || 1), tom: 'mau', dica: 'Em dívida' }])}</div>` : '')
      + par('Facturado', mzn(t.facturado)) + par('Pago', mzn(t.pago)) + par('Faturas', inteiro(t.faturas));
    return `<div class="small text-muted mb-2">${[d.escola.codigo, d.escola.provincia, d.escola.estado].filter(Boolean).map(escapeHtml).join(' · ')}</div>
      <div class="row g-3">
        ${bloco('Utilizadores por perfil', utilizadores, 'col-xl-4 col-lg-6')}
        ${bloco('Assinatura do sistema', assinatura, 'col-xl-4 col-lg-6')}
        ${bloco('Pagamentos', pagamento, 'col-xl-4')}
        ${bloco('Últimas faturas', tabela(['Fatura', 'Período', 'Valor', 'Pago', 'Limite', 'Estado'], d.faturas.map(f => [escapeHtml(f.numero), f.periodo, mzn(f.valor), mzn(f.pago), f.limite,
          `<span class="${f.atraso ? 'text-danger fw-semibold' : ''}">${escapeHtml(f.estado)}</span>`]), 'Sem faturas emitidas.'), 'col-12')}
        ${bloco('Últimos pagamentos', tabela(['Data', 'Método', 'Referência', 'Fatura', 'Valor', 'Estado'], d.pagamentos.map(p => [p.data, escapeHtml(p.metodo), escapeHtml(p.referencia), escapeHtml(p.fatura), mzn(p.valor), escapeHtml(p.estado)]), 'Sem pagamentos registados.'), 'col-12')}
      </div>`;
  }

  function zonaEscolas(escolas) {
    if (!escolas) return '';
    if (!escolas.length) return '<p class="small text-muted">Sem instituições registadas.</p>';
    return `<div class="card border-0 shadow-sm mb-3 bg-light"><div class="card-body p-3">
        <label class="fw-bold mb-2 d-block" for="sigeEscolaDashboard"><i class="bi bi-building me-2 text-primary"></i>Ver uma instituição</label>
        <select id="sigeEscolaDashboard" class="form-select" style="max-width:520px" onchange="sigeVerEscolaNoDashboard(this.value)">
          <option value="">-- Escolha a instituição --</option>${escolas.map(e => `<option value="${escapeHtml(e.id)}">${escapeHtml(e.nome)}</option>`).join('')}
        </select></div></div><div id="sigeEscolaDetalhe" class="mb-3"></div>`;
  }

  window.sigeVerEscolaNoDashboard = async function (id) {
    const alvo = document.getElementById('sigeEscolaDetalhe');
    if (!alvo) return;
    alvo.dataset.pedido = id;
    if (!id) { alvo.innerHTML = ''; return; }
    alvo.innerHTML = '<div class="text-muted py-2"><span class="spinner-border spinner-border-sm me-2"></span>A carregar…</div>';
    try {
      const res = await apiFetch('/api/v1/dashboard/escola/?id=' + encodeURIComponent(id), { noCache: true, ignoreAuthRedirect: true });
      if (alvo.dataset.pedido !== id) return;   // entretanto escolheu outra
      if (!res || !res.success) throw new Error(res?.message || 'Sem resposta.');
      alvo.innerHTML = corpoEscola(res.data);
    } catch (err) {
      alvo.innerHTML = `<div class="alert alert-warning mb-0">${escapeHtml(err.message || 'Não foi possível carregar a instituição.')}</div>`;
    }
  };

  function desenhar(el, painel, viewId, dados) {
    const paginas = paginasDoPortal(painel);
    const itens = dados.itens || {};
    const alertas = [];
    paginas.forEach(p => (itens[p.id] || []).forEach(m => { if (m.t === 'alerta') alertas.push({ p, m }); }));
    const semRegistos = paginas.filter(p => (itens[p.id] || []).length && itens[p.id].every(m => m.v === 0)).length;
    const graficos = dados.graficos || [];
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
      ${zonaEscolas(dados.escolas)}
      ${zonaGraficos(graficos)}
      ${alertas.length ? `<div class="card border-0 shadow-sm mb-3"><div class="card-body p-3">
        <h6 class="fw-bold text-danger mb-2"><i class="bi bi-exclamation-triangle-fill me-2"></i>Merece atenção</h6>
        <div class="table-responsive"><table class="table table-sm table-hover align-middle mb-0"><tbody>
        ${alertas.map(a => `<tr role="button" onclick="navegarPara('${a.p.id}')"><td><i class="bi ${a.p.icone} me-2"></i>${escapeHtml(a.p.titulo)}</td>
          <td class="text-muted">${escapeHtml(a.m.r)}</td><td class="text-end fw-bold text-danger">${numero(a.m)}</td></tr>`).join('')}
        </tbody></table></div></div></div>` : ''}
      ${[...grupos].map(([categoria, lista]) => `<div class="small text-uppercase fw-bold text-muted mt-3 mb-2">${escapeHtml(categoria)}</div>
        <div class="row g-3">${lista.map(p => cartao(p, itens[p.id] || [])).join('')}</div>`).join('')}`;
    pintarGraficos(el, graficos);
    ocultarRepetidos(viewId, graficos);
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
  estilo.textContent = '.sige-sintese{--sg-ok:#257de0;--sg-aviso:#f2a600;--sg-info:#00b894;--sg-mau:#d92d20;--sg-neutro:#98a2b3;--sg-trilho:#eef1f5}'
    + '[data-bs-theme="dark"] .sige-sintese{--sg-ok:#338ced;--sg-aviso:#d28e05;--sg-info:#00a888;--sg-mau:#eb6263;--sg-neutro:#667085;--sg-trilho:#2b3340}'
    + '.sige-barra{display:flex;gap:2px;height:100%;width:100%;background:var(--sg-trilho);border-radius:4px;overflow:hidden}.sige-barra>span{height:100%}'
    + '.sige-linha{display:grid;grid-template-columns:minmax(80px,32%) 1fr auto;align-items:center;gap:.6rem;margin-bottom:.55rem}'
    + '.sige-linha>.sige-barra,.sige-com-meio{height:14px}.sige-rotulo{overflow-wrap:anywhere}.sige-valor{min-width:4.2rem;text-align:right;white-space:nowrap}'
    + '.sige-com-meio{position:relative;display:block}.sige-com-meio::after{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;border-left:2px dashed var(--sg-neutro)}'
    + '.sige-faixa{height:18px;margin-bottom:.75rem}.sige-item{display:flex;align-items:center;gap:.5rem;padding:.25rem 0}'
    + '.sige-ponto{display:inline-block;width:11px;height:11px;border-radius:3px;flex:none}.sige-pct{min-width:2.8rem;text-align:right}'
    + '.sige-destaque{font-size:2rem;font-weight:700;line-height:1.1}.sige-sintese *{-webkit-print-color-adjust:exact;print-color-adjust:exact}'
    + '@media print{.sige-sintese,.sige-sintese *{font-family:"Times New Roman",serif!important}.sige-sintese .card{break-inside:avoid;border:1px solid #999!important}}';
  document.head.appendChild(estilo);
})();
