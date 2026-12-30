// Plano de Alunos e Turmas: previsão do ano seguinte (só a Direcção da escola).
(function () {
  'use strict';
  const BASE = '/api/v1/percurso/plano-alunos/';
  let dados = null;      // { anos, parametros, plano, previsao, comparacao }
  let porGuardar = false;
  let grafico = null;

  const $ = (id) => document.getElementById(id);
  const esc = (t) => escapeHtml(t == null ? '' : t);
  const aviso = (m, t) => mostrarNotificacao(m, t || 'info');
  const soma = (o) => (o.M || 0) + (o.F || 0);
  const online = (n) => (n ? ` <span class="badge text-bg-light border" title="Inscrições online">online ${n}</span>` : '');

  function textoErro(r) {
    const e = r && (r.errors || r.error || r.data);
    if (e && typeof e === 'object') {
      const partes = Object.values(e).flat().filter((x) => typeof x === 'string');
      if (partes.length) return partes.join(' ');
    }
    return (r && r.message) || 'Não foi possível concluir a operação.';
  }

  async function api(caminho, metodo, corpo) {
    const r = await apiFetch(BASE + caminho, corpo
      ? { method: metodo, body: JSON.stringify(corpo), timeout: 120000 }
      : { noCache: true, timeout: 120000 });
    if (!r || r.success === false) throw new Error(textoErro(r));
    return r.data;
  }

  // ---------------------------------------------------------------- leitura dos ajustes do ecrã
  function lerParametros() {
    const p = { classes: {} };
    if ($('plaLotacao').value) p.lotacao = Number($('plaLotacao').value);
    p.turnos = Number($('plaTurnos').value);
    document.querySelectorAll('#plaAjustes [data-classe]').forEach((el) => {
      if (el.value === '') return;
      const item = p.classes[el.dataset.classe] || (p.classes[el.dataset.classe] = {});
      if (el.dataset.area) (item.areas || (item.areas = {}))[el.dataset.area] = Number(el.value);
      else item[el.dataset.campo] = Number(el.value);
    });
    // classes que não aparecem no ecrã mantêm o que estava guardado
    Object.entries((dados.parametros || {}).classes || {}).forEach(([nome, v]) => {
      if (!document.querySelector(`#plaAjustes [data-classe="${CSS.escape(nome)}"]`)) p.classes[nome] = v;
    });
    return p;
  }

  // ---------------------------------------------------------------- desenho
  const linhasDoCiclo = () => dados.previsao.classes.filter((c) => !$('plaCiclo').value || String(c.ciclo) === $('plaCiclo').value);
  const sinal = (n) => (n > 0 ? `<span class="badge text-bg-warning">+${n}</span>` : n < 0 ? `<span class="badge text-bg-info">${n}</span>` : '<span class="text-muted">=</span>');

  function cartao(rotulo, valor, detalhe, cor) {
    return `<div class="col-6 col-lg"><div class="card border-0 shadow-sm h-100"><div class="card-body p-3">
      <div class="small text-muted">${rotulo}</div><div class="fs-3 fw-bold text-${cor}">${valor}</div><div class="small text-muted">${detalhe}</div></div></div></div>`;
  }

  function desenharCartoes() {
    const p = dados.previsao;
    const t = p.totais;
    const r = p.recursos;
    const dif = t.total - t.actual;
    $('plaCartoes').innerHTML = cartao('Alunos previstos', t.total, `${dif >= 0 ? '+' : ''}${dif} face a ${t.actual}`, 'primary')
      + cartao('Masculino', t.m, `actual ${t.actual_m}`, 'info')
      + cartao('Feminino', t.f, `actual ${t.actual_f}`, 'danger')
      + cartao('Turmas', t.turmas, `actuais ${t.turmas_actuais}`, 'success')
      + cartao('Salas', r.salas_necessarias, `registadas ${r.salas_registadas}`, 'dark')
      + cartao('Professores', r.docentes_previstos || '—', `actuais ${r.docentes_actuais}`, 'dark')
      + cartao('Concluintes', soma(p.concluintes), `M ${p.concluintes.M} · F ${p.concluintes.F}`, 'secondary');
  }

  function desenharTabela() {
    const corpo = linhasDoCiclo().map((c) => {
      const cabeca = `<tr class="${c.com_areas ? 'table-light fw-semibold' : ''}">
        <td class="text-start">${esc(c.classe)}</td><td>${c.com_areas ? 'Todas' : '—'}</td><td>${c.actual}</td>
        <td>${c.transitam}</td><td>${c.repetem}</td><td>${c.novos_m + c.novos_f}${online(c.inscritos)}</td>
        <td>${c.m}</td><td>${c.f}</td><td class="fw-bold">${c.total}</td><td class="fw-bold text-success">${c.turmas}</td>
        <td>${c.com_areas ? '' : c.areas[0].por_turma}</td><td>${c.turmas_actuais}</td><td>${sinal(c.turmas - c.turmas_actuais)}</td></tr>`;
      if (!c.com_areas) return cabeca;
      return cabeca + c.areas.map((g) => `<tr>
        <td></td><td class="text-start"><i class="bi bi-arrow-return-right text-muted me-1"></i>${esc(g.area)}</td><td></td><td></td><td></td><td></td>
        <td>${g.m}</td><td>${g.f}</td><td>${g.total}</td><td class="text-success">${g.turmas}</td><td>${g.por_turma}</td>
        <td>${g.turmas_actuais}</td><td>${sinal(g.diferenca_turmas)}</td></tr>`).join('');
    }).join('');
    const l = linhasDoCiclo();
    const s = (k) => l.reduce((a, c) => a + c[k], 0);
    $('plaTabela').innerHTML = `<thead class="table-primary"><tr><th class="text-start">Classe</th><th>Secção / Área</th><th>Actual</th>
      <th>Transitam</th><th>Repetem</th><th>Novos</th><th>M</th><th>F</th><th>Previsto</th><th>Turmas</th><th>Por turma</th><th>Turmas actuais</th><th>Dif.</th></tr></thead>
      <tbody>${corpo}</tbody><tfoot class="table-secondary fw-bold"><tr><td class="text-start">Total</td><td></td><td>${s('actual')}</td>
      <td>${s('transitam')}</td><td>${s('repetem')}</td><td>${s('novos_m') + s('novos_f')}${online(l.reduce((a, c) => a + (c.inscritos || 0), 0))}</td><td>${s('m')}</td><td>${s('f')}</td>
      <td>${s('total')}</td><td>${s('turmas')}</td><td></td><td>${s('turmas_actuais')}</td><td>${sinal(s('turmas') - s('turmas_actuais'))}</td></tr></tfoot>`;
    $('plaSugestoes').innerHTML = dados.previsao.sugestoes
      .map((x) => `<div class="alert alert-${x.tom} py-1 px-2 mb-0 small">${esc(x.texto)}</div>`).join('');
  }

  function campo(c, nome, sugerido, max) {
    const guardado = (((dados.parametros || {}).classes || {})[c.classe] || {})[nome];
    return `<input type="number" min="0" max="${max}" step="1" class="form-control form-control-sm text-center mx-auto" style="max-width:6rem"
      data-classe="${esc(c.classe)}" data-campo="${nome}" value="${guardado == null ? '' : guardado}" placeholder="${sugerido}" aria-label="${esc(c.classe)} ${nome}">`;
  }

  function desenharAjustes() {
    const linhas = dados.previsao.classes.map((c) => {
      const quotas = (((dados.parametros || {}).classes || {})[c.classe] || {}).areas || {};
      const areas = c.com_areas ? `<div class="d-flex flex-wrap gap-2 justify-content-center">${c.areas.map((g) => `
        <label class="small">${esc(g.area)} %<input type="number" min="0" max="100" class="form-control form-control-sm text-center" style="width:6rem"
          data-classe="${esc(c.classe)}" data-area="${esc(g.area)}" value="${quotas[g.area] == null ? '' : quotas[g.area]}"
          placeholder="${c.total ? Math.round(g.total * 100 / c.total) : 0}"></label>`).join('')}</div>` : '—';
      const tom = c.fonte === 'SEM_HISTORICO' ? 'danger' : c.fonte === 'DIRECCAO' ? 'primary' : 'secondary';
      return `<tr><td class="text-start fw-semibold">${esc(c.classe)}</td>
        <td>${campo(c, 'aprovacao', c.aprovacao, 100)}<span class="badge text-bg-${tom}">${esc(c.fonte_nome)}</span></td>
        <td>${campo(c, 'abandono', c.abandono, 100)}</td><td>${campo(c, 'novos_m', c.novos_m, 20000)}</td>
        <td>${campo(c, 'novos_f', c.novos_f, 20000)}</td><td>${campo(c, 'lotacao', c.lotacao, 200)}</td><td>${areas}</td></tr>`;
    }).join('');
    $('plaAjustes').innerHTML = `<thead class="table-primary"><tr><th class="text-start">Classe</th><th>Aprovação %</th><th>Abandono %</th>
      <th>Novos M</th><th>Novos F</th><th>Por turma</th><th>Repartição por área</th></tr></thead><tbody>${linhas}</tbody>`;
  }

  function desenharCenarios() {
    $('plaCenarios').innerHTML = `<thead class="table-primary"><tr><th class="text-start">Cenário</th><th>Masculino</th><th>Feminino</th><th>Alunos</th><th>Turmas</th><th>Salas</th></tr></thead>
      <tbody>${dados.previsao.cenarios.map((c) => `<tr class="${c.chave === 'ESPERADO' ? 'table-success fw-bold' : ''}">
      <td class="text-start">${esc(c.nome)}</td><td>${c.m}</td><td>${c.f}</td><td>${c.total}</td><td>${c.turmas}</td><td>${c.salas}</td></tr>`).join('')}</tbody>`;
  }

  function desenharGrafico() {
    if (!window.Chart || document.querySelector('[data-pla-painel="grafico"]').classList.contains('d-none')) return;
    const l = linhasDoCiclo();
    grafico?.destroy();
    grafico = new window.Chart($('plaGrafico'), {
      type: 'bar',
      data: {
        labels: l.map((c) => c.classe),
        datasets: [
          { label: 'Actual', data: l.map((c) => c.actual), backgroundColor: '#94a3b8', stack: 'actual' },
          { label: 'Previsto M', data: l.map((c) => c.m), backgroundColor: '#1e3a8a', stack: 'previsto' },
          { label: 'Previsto F', data: l.map((c) => c.f), backgroundColor: '#db2777', stack: 'previsto' }
        ]
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } } }
    });
  }

  function desenharReal() {
    const c = dados.comparacao || [];
    $('plaAbaReal').classList.toggle('d-none', !c.length);
    $('plaReal').innerHTML = `<thead class="table-primary"><tr><th class="text-start">Classe</th><th>Previsto</th><th>Real</th><th>Diferença</th></tr></thead>
      <tbody>${c.map((x) => `<tr><td class="text-start">${esc(x.classe)}</td><td>${x.previsto}</td><td>${x.real}</td><td>${sinal(x.diferenca)}</td></tr>`).join('')}</tbody>`;
  }

  function desenharEstado() {
    const p = dados.plano;
    $('plaEstado').textContent = porGuardar ? 'Alterações por guardar' : p.estado_nome;
    $('plaEstado').className = `badge text-bg-${porGuardar ? 'warning' : p.estado === 'APROVADO' ? 'success' : 'secondary'}`;
    $('plaActualizado').textContent = p.actualizado_em ? `${p.actualizado_em}${p.por ? ' · ' + p.por : ''}` : '';
    $('plaAprovar').disabled = porGuardar || p.estado !== 'RASCUNHO';
  }

  function desenhar() {
    const p = dados.previsao;
    const vazio = !p.classes.length;
    $('plaAnoDestino').textContent = p.ano_destino;
    $('plaVazio').textContent = vazio ? `Ainda não há alunos nem turmas em ${p.ano_base}.` : '';
    $('plaVazio').classList.toggle('d-none', !vazio);
    $('plaConteudo').classList.toggle('d-none', vazio);
    $('plaTurnos').value = String(p.recursos.turnos);
    $('plaLotacao').value = p.lotacao;
    desenharEstado();
    if (vazio) return;
    desenharCartoes();
    desenharTabela();
    desenharAjustes();
    desenharCenarios();
    desenharReal();
    desenharGrafico();
  }

  // ---------------------------------------------------------------- acções
  async function carregar(ano) {
    try {
      dados = await api(ano ? `?ano=${encodeURIComponent(ano)}` : '');
      porGuardar = false;
      const escolhido = dados.previsao.ano_base;
      $('plaAno').innerHTML = dados.anos.map((a) => `<option value="${esc(a)}">${esc(a)}</option>`).join('');
      $('plaAno').value = escolhido;
      desenhar();
    } catch (e) { aviso(e.message, 'danger'); }
  }

  async function calcular() {
    const parametros = lerParametros();
    const r = await api('calcular/', 'POST', { ano: $('plaAno').value, parametros });
    dados.previsao = r.previsao;
    dados.parametros = parametros;
    porGuardar = true;
    desenhar();
  }

  async function guardar() {
    const r = await api('', 'PUT', { ano: $('plaAno').value, parametros: lerParametros() });
    Object.assign(dados, r);
    porGuardar = false;
    desenhar();
    aviso('Plano guardado.', 'success');
  }

  async function aprovar() {
    if (!window.confirm(`Aprovar o plano de ${dados.previsao.ano_destino}?`)) return;
    const r = await api('aprovar/', 'POST', { ano: $('plaAno').value });
    dados.plano = r.plano;
    desenharEstado();
    aviso('Plano aprovado.', 'success');
  }

  async function exportar(formato) {
    if (porGuardar) return aviso('Guarde o plano antes de exportar.', 'warning');
    const consulta = new URLSearchParams({ ano: $('plaAno').value, formato }).toString();
    const url = await window.resolverUrlComCarimbo(formatarUrlApi(`${BASE}exportar/?${consulta}`));
    if (!url) return;
    const token = state.token || localStorage.getItem('sige_token');
    const escolaId = state.escolaSelecionada || state.user?.escola_id;
    const headers = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (escolaId) headers['X-Escola-ID'] = escolaId;
    const resp = await fetch(url, { headers });
    if (!resp.ok) throw new Error(textoErro(await resp.json().catch(() => null)));
    const blob = URL.createObjectURL(await resp.blob());
    const link = document.createElement('a');
    link.href = blob;
    link.download = `plano_alunos_${dados.previsao.ano_destino}.${formato}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(blob), 4000);
  }

  async function executar(botao, accao) {
    botao.disabled = true;
    try { await accao(); } catch (e) { aviso(e.message, 'danger'); } finally {
      botao.disabled = false;
      if (dados) desenharEstado();
    }
  }

  document.addEventListener('click', (ev) => {
    const b = ev.target.closest && ev.target.closest('#view-plano-alunos button');
    if (!b || !dados) return;
    if (b.dataset.plaAba) {
      document.querySelectorAll('[data-pla-aba]').forEach((x) => x.classList.toggle('active', x === b));
      document.querySelectorAll('[data-pla-painel]').forEach((x) => x.classList.toggle('d-none', x.dataset.plaPainel !== b.dataset.plaAba));
      return desenharGrafico();
    }
    if (b.dataset.plaExportar) return executar(b, () => exportar(b.dataset.plaExportar));
    if (b.id === 'plaCalcular') return executar(b, calcular);
    if (b.id === 'plaGuardar') return executar(b, guardar);
    if (b.id === 'plaAprovar') return executar(b, aprovar);
  });

  document.addEventListener('change', (ev) => {
    if (!dados || !ev.target.closest || !ev.target.closest('#view-plano-alunos')) return;
    if (ev.target.id === 'plaAno') return carregar(ev.target.value);
    if (ev.target.id === 'plaCiclo') { desenharTabela(); return desenharGrafico(); }
    porGuardar = true;
    desenharEstado();
  });

  window.planoAlunosCarregar = () => carregar($('plaAno')?.value || '');
})();
