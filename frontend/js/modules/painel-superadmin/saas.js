/**
 * SIGEIMA - PAINEL-SUPERADMIN | Gestão de Escolas & Planos SaaS
 * Ficheiro de código independente do menu: saas.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 */

// ==================== 0. FILTROS EM CASCATA + PAGINAÇÃO (n escolas) ====================
// Altura da tabela constante: no máximo `tamanho` linhas por página, qualquer que seja n.
const saasFiltros = { q: '', provincia: '', distrito: '', estado: '', plano: '', validade: '', ordem: 'nome', pagina: 1, tamanho: 10 };

// Validade da escola: a da FACTURAÇÃO (e.validade, vinda do servidor) e só sem ela o fim do contrato antigo.
function dataFimEscolaSaaS(e) {
  if (e.validade?.data) {
    const v = new Date(String(e.validade.data).slice(0, 10) + 'T00:00:00');
    return isNaN(v) ? null : v;
  }
  const ass = (e.assinaturas && e.assinaturas[0]) || e.assinatura_ativa || null;
  if (!ass?.data_fim) return null;
  const d = new Date(ass.data_fim);
  return isNaN(d) ? null : d;
}

function textoDataFimEscolaSaaS(e) {
  const d = dataFimEscolaSaaS(e);
  return d ? d.toLocaleDateString('pt-PT') : '-';
}

function diasRestantesEscolaSaaS(e) {
  const d = dataFimEscolaSaaS(e);
  if (!d) return null;
  const hoje = new Date(); hoje.setHours(0, 0, 0, 0);
  return Math.ceil((d - hoje) / 86400000);
}

function badgeDiasRestantesSaaS(e) {
  const dias = diasRestantesEscolaSaaS(e);
  if (dias === null) return '';
  let cls = 'bg-success-subtle text-success', txt = `faltam ${dias} dias`;
  if (dias < 0) { cls = 'bg-danger-subtle text-danger'; txt = `expirou há ${-dias} dias`; }
  else if (dias <= 15) cls = 'bg-danger-subtle text-danger';
  else if (dias <= 60) cls = 'bg-warning-subtle text-warning-emphasis';
  return `<span class="badge ${cls}" style="font-size:0.68rem;">${txt}</span>`;
}

function popularFiltrosEscolasSaaS() {
  const lista = state.escolasSaaS || [];
  const unicos = (fn) => [...new Set(lista.map(fn).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt'));
  const preencher = (id, rotulo, valores, atual) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.innerHTML = `<option value="">${rotulo}</option>` + valores.map(v => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join('');
    el.value = valores.includes(atual) ? atual : '';
  };
  preencher('saasFiltroProvincia', 'Todas as províncias', unicos(e => e.provincia), saasFiltros.provincia);
  const base = saasFiltros.provincia ? lista.filter(e => e.provincia === saasFiltros.provincia) : lista;
  preencher('saasFiltroDistrito', 'Todos os distritos', [...new Set(base.map(e => e.distrito).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt')), saasFiltros.distrito);
  preencher('saasFiltroPlano', 'Todos os planos', unicos(e => e.plano?.nome || e.plano_nome), saasFiltros.plano);
}

function aplicarFiltroEscolasSaaS(campo, valor) {
  saasFiltros[campo] = valor;
  if (campo === 'provincia') { saasFiltros.distrito = ''; popularFiltrosEscolasSaaS(); }
  saasFiltros.pagina = 1;
  renderizarTabelaEscolasSaaS();
}

function limparFiltrosEscolasSaaS() {
  Object.assign(saasFiltros, { q: '', provincia: '', distrito: '', estado: '', plano: '', validade: '', ordem: 'nome', pagina: 1 });
  ['saasFiltroBusca', 'saasFiltroEstado', 'saasFiltroValidade', 'saasFiltroOrdem'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = id === 'saasFiltroOrdem' ? 'nome' : '';
  });
  popularFiltrosEscolasSaaS();
  renderizarTabelaEscolasSaaS();
}

function mudarPaginaEscolasSaaS(p) {
  saasFiltros.pagina = p;
  renderizarTabelaEscolasSaaS();
}

function renderizarTabelaEscolasSaaS() {
  const tbody = document.getElementById('tabelaSaasEscolas');
  if (!tbody || typeof window._linhaEscolaSaaS !== 'function') return;
  const f = saasFiltros;
  const q = f.q.trim().toLowerCase();
  let lista = (state.escolasSaaS || []).filter(e => {
    const estado = (e.status || 'ATIVA').toUpperCase();
    const dias = diasRestantesEscolaSaaS(e);
    if (q) {
      const alvo = [e.nome, e.nif_cnpj, e.codigo_escola, e.codigo_gabinete_director, e.codigo_direccao_pedagogica, e.codigo_secretaria, e.email]
        .filter(Boolean).join(' ').toLowerCase();
      if (!alvo.includes(q)) return false;
    }
    if (f.provincia && e.provincia !== f.provincia) return false;
    if (f.distrito && e.distrito !== f.distrito) return false;
    if (f.estado && estado !== f.estado) return false;
    if (f.plano && (e.plano?.nome || e.plano_nome) !== f.plano) return false;
    if (f.validade === 'expiradas' && !(dias !== null && dias < 0)) return false;
    if (f.validade && f.validade !== 'expiradas') {
      if (dias === null || dias < 0 || dias > Number(f.validade)) return false;
    }
    return true;
  });

  lista.sort((a, b) => {
    if (f.ordem === 'validade') {
      const da = diasRestantesEscolaSaaS(a), db = diasRestantesEscolaSaaS(b);
      return (da ?? Infinity) - (db ?? Infinity);
    }
    return (a.nome || '').localeCompare(b.nome || '', 'pt');
  });

  const total = lista.length;
  const paginas = Math.max(1, Math.ceil(total / f.tamanho));
  if (f.pagina > paginas) f.pagina = paginas;
  const ini = (f.pagina - 1) * f.tamanho;
  const pagina = lista.slice(ini, ini + f.tamanho);

  if (total === 0) {
    const semEscolas = (state.escolasSaaS || []).length === 0;
    tbody.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-muted">${semEscolas ? 'Nenhuma escola cadastrada no momento.' : 'Nenhuma escola corresponde aos filtros aplicados.'}</td></tr>`;
  } else {
    tbody.innerHTML = pagina.map(window._linhaEscolaSaaS).join('');
  }

  const info = document.getElementById('saasPaginacaoInfo');
  if (info) info.textContent = total === 0 ? '0 escolas' : `${ini + 1}–${ini + pagina.length} de ${total} escola(s)`;
  const nav = document.getElementById('saasPaginacaoNav');
  if (nav) {
    nav.innerHTML = `
      <button class="btn btn-outline-secondary btn-sm" ${f.pagina <= 1 ? 'disabled' : ''} onclick="mudarPaginaEscolasSaaS(${f.pagina - 1})" aria-label="Página anterior"><i class="bi bi-chevron-left"></i></button>
      <span class="small mx-2">Página ${f.pagina} / ${paginas}</span>
      <button class="btn btn-outline-secondary btn-sm" ${f.pagina >= paginas ? 'disabled' : ''} onclick="mudarPaginaEscolasSaaS(${f.pagina + 1})" aria-label="Página seguinte"><i class="bi bi-chevron-right"></i></button>`;
  }
}

// ==================== 0.2 SUPERVISÃO DE PAGAMENTOS (ALARMES) ====================
const ALARME_ESTILO = {
  critica: { cls: 'danger', icone: 'bi-exclamation-octagon-fill', rotulo: 'Crítico' },
  aviso: { cls: 'warning', icone: 'bi-exclamation-triangle-fill', rotulo: 'Atenção' },
  info: { cls: 'info', icone: 'bi-info-circle-fill', rotulo: 'Info' }
};

function actualizarBadgeAlarmesSaaS(total, nivel) {
  const link = document.getElementById('nav-pagamentos-saas');
  if (!link) return;
  let badge = link.querySelector('.badge-alarmes-saas');
  if (!total) { if (badge) badge.remove(); return; }
  if (!badge) {
    badge = document.createElement('span');
    badge.className = 'badge rounded-pill ms-auto badge-alarmes-saas';
    link.appendChild(badge);
  }
  badge.className = `badge rounded-pill ms-auto badge-alarmes-saas bg-${nivel === 'critica' ? 'danger' : 'warning text-dark'}`;
  badge.textContent = total > 99 ? '99+' : total;
  badge.title = `${total} alerta(s) de supervisão de pagamentos`;
}

// Botões de acção directa em cada item do alarme (confirmar/rejeitar comprovativo, abrir ou adiar suspensão)
function botoesAccaoAlarme(codigo, item) {
  const id = escapeHtml(item.instituicao_id || '');
  if (codigo === 'comprovativos_pendentes' && item.pagamento_id) {
    const pid = escapeHtml(item.pagamento_id);
    return `<button class="btn btn-success btn-sm py-0 px-2" onclick="decidirPagamentoAlarme('${pid}', true)" title="Confirmar pagamento"><i class="bi bi-check-lg"></i> Confirmar</button>
            <button class="btn btn-outline-danger btn-sm py-0 px-2" onclick="decidirPagamentoAlarme('${pid}', false)" title="Rejeitar pagamento"><i class="bi bi-x-lg"></i> Rejeitar</button>`;
  }
  if (!item.instituicao_id) return '';
  if (codigo === 'a_entrar_em_suspensao') {
    return `<button class="btn btn-outline-warning btn-sm py-0 px-2" onclick="modalEditarEscolaSuperAdmin('${id}', 'acesso')" title="Registar excepção de suspensão"><i class="bi bi-shield-exclamation"></i> Adiar suspensão</button>`;
  }
  return `<button class="btn btn-outline-primary btn-sm py-0 px-2" onclick="modalEditarEscolaSuperAdmin('${id}')" title="Abrir escola"><i class="bi bi-box-arrow-up-right"></i> Abrir</button>`;
}

async function decidirPagamentoAlarme(pagamentoId, confirmar) {
  try {
    let corpo;
    if (confirmar) {
      if (!confirm('Confirmar este pagamento? A fatura será abatida e, se estiver liquidada, a escola é reactivada.')) return;
    } else {
      const motivo = prompt('Motivo da rejeição (obrigatório):');
      if (motivo === null) return;
      if (!motivo.trim()) return alert('O motivo de rejeição é obrigatório.');
      corpo = JSON.stringify({ motivo: motivo.trim() });
    }
    const res = await apiFetch(`/api/v1/saas/pagamentos/${pagamentoId}/${confirmar ? 'confirmar' : 'rejeitar'}`, { method: 'POST', body: corpo });
    mostrarNotificacao((res && (res.message || res.data?.mensagem)) || (confirmar ? 'Pagamento confirmado.' : 'Pagamento rejeitado.'), 'success');
    carregarAlarmesSaaS();
    carregarPainelSaaS();
  } catch (err) {
    alert(err.message || 'Não foi possível concluir a operação.');
  }
}

async function carregarAlarmesSaaS() {
  const lista = document.getElementById('listaAlarmesSaas');
  const resumo = document.getElementById('resumoAlarmesSaas');
  const icone = document.getElementById('iconeAlarmesSaas');
  try {
    const res = await apiFetch('/api/v1/saas/alarmes', { ignoreAuthRedirect: true });
    if (!res || !res.success) throw new Error((res && res.message) || 'Resposta inválida');
    const d = res.data;
    actualizarBadgeAlarmesSaaS(d.total_alertas, d.nivel);
    if (!lista) return;
    if (icone) icone.className = `bi bi-bell-fill me-2 text-${d.nivel === 'critica' ? 'danger' : d.nivel === 'aviso' ? 'warning' : 'success'}`;
    const ultima = d.ultima_rotina ? new Date(d.ultima_rotina).toLocaleString('pt-PT') : 'nunca';
    if (resumo) resumo.textContent = d.total_alertas
      ? `${d.total_alertas} escola(s)/item(ns) com alertas, ${d.criticos} crítico(s). Última rotina diária: ${ultima}.`
      : `Sem alertas. Última rotina diária: ${ultima}.`;
    if (!d.alarmes.length) {
      lista.innerHTML = '<div class="alert alert-success py-2 mb-0 small"><i class="bi bi-check-circle-fill me-2"></i>Tudo em ordem: não há pagamentos por supervisionar.</div>';
      return;
    }
    lista.innerHTML = '<div class="row g-2">' + d.alarmes.map(a => {
      const est = ALARME_ESTILO[a.severidade] || ALARME_ESTILO.info;
      const itens = a.itens.map(i => `<li class="small mb-1"><div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">
          <span><strong>${escapeHtml(i.instituicao)}</strong> <span class="text-muted">— ${escapeHtml(i.detalhe)}</span></span>
          <span class="d-flex gap-1">${botoesAccaoAlarme(a.codigo, i)}</span></div></li>`).join('');
      const mais = a.total > a.itens.length ? `<li class="small text-muted">… e mais ${a.total - a.itens.length}. <a href="javascript:void(0)" onclick="navegarPara('pagamentos-saas')">Ver todos em Assinaturas &amp; Pagamentos</a>.</li>` : '';
      return `<div class="col-12 col-lg-6">
        <details ${a.severidade === 'critica' ? 'open' : ''} class="border border-${est.cls} border-opacity-50 rounded p-2 bg-${est.cls} bg-opacity-10 h-100">
          <summary class="d-flex align-items-center gap-2 fw-semibold" style="cursor:pointer">
            <i class="bi ${est.icone} text-${est.cls}"></i>
            <span class="flex-grow-1">${escapeHtml(a.titulo)}</span>
            <span class="badge bg-${est.cls} ${est.cls === 'warning' ? 'text-dark' : ''}">${a.total}</span>
          </summary>
          ${a.descricao ? `<div class="small text-muted mt-1">${escapeHtml(a.descricao)}</div>` : ''}
          <ul class="mt-2 mb-0 ps-3">${itens}${mais}</ul>
        </details></div>`;
    }).join('') + '</div>';
  } catch (err) {
    if (resumo) resumo.textContent = 'Não foi possível verificar os alarmes agora.';
    if (lista) lista.innerHTML = `<div class="alert alert-secondary py-2 mb-0 small">Falha ao carregar alarmes (${escapeHtml(err.message || 'erro')}). <button class="btn btn-sm btn-outline-primary ms-2" onclick="carregarAlarmesSaaS()">Tentar novamente</button></div>`;
  }
}

// Monitor: actualiza o distintivo do menu a cada 5 minutos enquanto o SuperAdmin tiver sessão.
function iniciarMonitorAlarmesSaaS() {
  if (window._monitorAlarmesSaaS) return;
  window._monitorAlarmesSaaS = setInterval(() => {
    if (state?.user?.role === 'SUPERADMIN' && !document.hidden) carregarAlarmesSaaS();
  }, 300000);
}

// ==================== 0.1 PACOTES DE FUNCIONALIDADES ====================
// Opções <option> dos pacotes para os modais de escola. `selecionado` = id ou código do pacote.
function opcoesPacotesSaaS(selecionado, porCodigo) {
  const lista = (state.pacotesSaaS || []).filter(p => p.ativo !== false);
  let html = porCodigo ? '' : '<option value="">Acesso total (sem restrições)</option>';
  html += lista.map(p => {
    const sel = porCodigo ? p.codigo === selecionado : p.id === selecionado;
    return `<option value="${escapeHtml(p.id)}" ${sel ? 'selected' : ''}>${escapeHtml(p.nome)} — ${formatarMoeda(Number(p.preco_mensal))}/mês</option>`;
  }).join('');
  return html || '<option value="">Acesso total (sem restrições)</option>';
}

// Carrega só em memória os pacotes (usados nos modais de criar/editar escola).
// A gestão dos pacotes (preços, limites, descontos, funcionalidades) fica na página «Planos».
async function carregarPacotesSaaS() {
  try {
    const res = await apiFetch('/api/v1/saas-admin/pacotes');
    if (!res || !res.success || !Array.isArray(res.data)) return;
    state.pacotesSaaS = res.data;
    state.catalogoPacotesSaaS = res.catalogo || [];
  } catch (_) { /* os modais voltam a tentar ao abrir */ }
}

// ==================== 1. CARREGAMENTO DO PAINEL SAAS ====================
async function carregarPainelSaaS() {
  const tbodyEscolas = document.getElementById('tabelaSaasEscolas');

  if (tbodyEscolas && !tbodyEscolas.innerHTML.includes('spinner-border')) {
    tbodyEscolas.innerHTML = '<tr><td colspan="8" class="text-center py-4"><span class="spinner-border spinner-border-sm text-primary me-2" role="status"></span>A carregar escolas...</td></tr>';
  }

  try {
    const [settledMetrics, settledEscolas] = await Promise.allSettled([
      apiFetch('/api/v1/saas-admin/metrics'),
      apiFetch('/api/v1/saas-admin/escolas')
    ]);

    // 1. Métricas do SaaS
    if (settledMetrics.status === 'fulfilled' && settledMetrics.value && settledMetrics.value.success) {
      const d = settledMetrics.value.data || settledMetrics.value.metrics || {};
      const mrr = Number(d.mrr ?? d.receitaMensalEstimada ?? 0);
      const arr = Number(d.arr ?? (mrr * 12));
      const churn = Number(d.churn ?? 0);
      const totalEscolas = d.escolas?.total ?? d.totalEscolas ?? 0;
      const ativas = d.escolas?.ativas ?? d.escolasAtivas ?? 0;
      const expiradas = d.escolas?.expiradas ?? d.escolasExpiradas ?? 0;

      const elMRR = document.getElementById('saasMRR');
      if (elMRR) elMRR.innerHTML = formatarMoeda(mrr);

      const elARR = document.getElementById('saasARR');
      if (elARR) elARR.innerHTML = formatarMoeda(arr);

      const elChurn = document.getElementById('saasChurn');
      if (elChurn) elChurn.textContent = churn + '%';
      const elChurnDet = document.getElementById('saasChurnDetalhe');
      if (elChurnDet) elChurnDet.textContent = `Últimos ${d.churn_janela_dias ?? 30} dias: ${d.churn_escolas ?? 0} escola(s) perdida(s)`;

      const elTotal = document.getElementById('saasTotalEscolas');
      if (elTotal) elTotal.textContent = totalEscolas;

      const elAtivas = document.getElementById('saasEscolasAtivas');
      if (elAtivas) elAtivas.textContent = ativas;

      const elExpiradas = document.getElementById('saasEscolasExpiradas');
      if (elExpiradas) elExpiradas.textContent = expiradas;
    }

    // 2. Tabela de Escolas
    if (tbodyEscolas) {
      if (settledEscolas.status === 'fulfilled' && settledEscolas.value && settledEscolas.value.success && Array.isArray(settledEscolas.value.data)) {
        const listaEscolas = settledEscolas.value.data;
        state.escolasSaaS = listaEscolas;
        const superAdminSelect = document.getElementById('superAdminTenantSelect');
        if (superAdminSelect && listaEscolas.length > 0) {
          superAdminSelect.innerHTML = '<option value="">(Visão Master SaaS)</option>' +
            listaEscolas.map(e => `<option value="${escapeHtml(e.id)}">${escapeHtml(e.nome)} [${escapeHtml(e.status)}]</option>`).join('');
          const saved = localStorage.getItem('sige_selected_tenant');
          if (saved) superAdminSelect.value = saved;
        }
        saasFiltros.pagina = 1;
        {
          window._linhaEscolaSaaS = (e) => {
            const ass = (e.assinaturas && e.assinaturas[0]) || e.assinatura_ativa || null;
            const dataFim = textoDataFimEscolaSaaS(e);
            const statusUpper = (e.status || 'ATIVA').toUpperCase();
            const isAtiva = statusUpper === 'ATIVA';
            const emblemaIcon = e.usar_emblema_nacional
              ? '<span class="badge bg-warning text-dark me-1" title="Emblema Nacional">🇲🇿 Emblema</span>'
              : '';
            const valorContratoNum = Number(ass?.valor_pago ?? ass?.valor ?? e.plano?.preco ?? 0);
            const valorContrato = formatarMoeda(valorContratoNum);
            const planoNome = e.plano?.nome || e.plano_nome || 'MENSAL';
            const totalAlunos = e._count?.alunos ?? e.total_alunos ?? 0;
            const totalProfs = e._count?.professores ?? e.total_professores ?? 0;
            const nomeEscapado = (e.nome || '').replace(/\\/g, '\\\\').replace(/'/g, "\\'");
            const codEscola = e.codigo_escola || '0101S0001';
            const codGD = e.codigo_gabinete_director || '—';
            const codDP = e.codigo_direccao_pedagogica || '—';
            const codSECR = e.codigo_secretaria || '—';

            let badgeClasse = 'bg-success';
            if (statusUpper === 'SUSPENSA') badgeClasse = 'bg-warning text-dark';
            else if (statusUpper === 'EXPIRADA' || statusUpper === 'INACTIVA') badgeClasse = 'bg-danger';

            return `
              <tr>
                <td>
                  <div class="d-flex align-items-center gap-2">
                    <div>
                      <span class="badge bg-primary font-monospace me-1" title="Código Único Oficial da Escola">${escapeHtml(codEscola)}</span>
                      <strong>${escapeHtml(e.nome)}</strong> ${emblemaIcon}
                      <br><small class="text-muted">${escapeHtml(e.email)} | ${escapeHtml(e.telefone || '-')}</small>
                      <div class="mt-1 d-flex flex-wrap gap-1">
                        <span class="badge bg-light text-primary border font-monospace" style="font-size: 0.68rem;" title="Gabinete do Director (Admin Geral)">${escapeHtml(codGD)}</span>
                        <span class="badge bg-light text-info border font-monospace" style="font-size: 0.68rem;" title="Direcção Pedagógica (Sub-Admin)">${escapeHtml(codDP)}</span>
                        <span class="badge bg-light text-secondary border font-monospace" style="font-size: 0.68rem;" title="Chefe da Secretaria">${escapeHtml(codSECR)}</span>
                      </div>
                    </div>
                  </div>
                </td>
                <td><small>${escapeHtml(e.provincia || '-')}<br><span class="text-muted">${escapeHtml(e.distrito || '-')}</span></small></td>
                <td><code>${escapeHtml(e.nif_cnpj)}</code></td>
                <td>
                  <span class="badge bg-light text-dark border">${escapeHtml(planoNome)}</span>
                  <span class="badge bg-primary-subtle text-primary border border-primary-subtle" title="Pacote de funcionalidades">${escapeHtml(e.pacote_nome || 'Acesso total')}</span>
                  <br><strong class="small text-success">${valorContrato}</strong>
                  ${e.preco_alunos ? `<br><small class="text-muted" title="Actualizado automaticamente a cada entrada, saída ou transferência de aluno">${Number(e.preco_alunos.alunos)} activos → <strong>${formatarMoeda(Number(e.preco_alunos.mensalidade))}/mês</strong>${e.preco_alunos.facturado ? '' : ' (contrato fixo)'}</small>` : ''}
                </td>
                <td><small title="${e.validade?.origem === 'saas' ? 'Validade da facturação (próxima fatura)' : 'Fim do contrato'}">${escapeHtml(dataFim)}</small><br>${badgeDiasRestantesSaaS(e)}</td>
                <td><span class="badge ${badgeClasse}">${escapeHtml(statusUpper)}</span></td>
                <td><small>${totalAlunos} alunos<br>${totalProfs} profs</small></td>
                <td class="text-end">
                  <div class="btn-group btn-group-sm">
                    <button class="btn btn-primary" title="Entrar na Escola como SuperAdmin" onclick="alternarEscolaSuperAdmin('${escapeHtml(e.id)}', '${escapeHtml(nomeEscapado)}')">
                      <i class="bi bi-box-arrow-in-right me-1"></i> Entrar
                    </button>
                    <button class="btn ${isAtiva ? 'btn-outline-danger' : 'btn-outline-success'}" 
                            title="${isAtiva ? 'Desactivar Escola' : 'Activar Escola'}"
                            onclick="toggleStatusEscola('${escapeHtml(e.id)}', '${escapeHtml(nomeEscapado)}', '${escapeHtml(statusUpper)}')">
                      <i class="bi ${isAtiva ? 'bi-toggle-on text-success' : 'bi-toggle-off text-danger'}"></i>
                      ${isAtiva ? 'Activa' : 'Inactiva'}
                    </button>
                    <button class="btn btn-outline-primary" title="Editar Dados & Prazo" onclick="modalEditarEscolaSuperAdmin('${escapeHtml(e.id)}')">
                      <i class="bi bi-pencil"></i>
                    </button>
                    <button class="btn btn-outline-info" title="Descarregar Extrato / Contrato da Escola" onclick="descarregarExtratoEscolaSuperAdmin('${escapeHtml(e.id)}')">
                      <i class="bi bi-file-earmark-pdf"></i>
                    </button>
                    <button class="btn btn-outline-secondary" title="Relatório de cadastro (PDF com códigos e senhas)" onclick="descarregarRelatorioCadastroEscola('${escapeHtml(e.id)}', '${escapeHtml(e.codigo_escola || '')}')">
                      <i class="bi bi-key"></i>
                    </button>
                    <button class="btn btn-outline-danger" title="Eliminar Escola Definitivamente" onclick="eliminarEscolaSuperAdmin('${escapeHtml(e.id)}', '${escapeHtml(nomeEscapado)}', '${escapeHtml(e.codigo_escola || '')}')">
                      <i class="bi bi-trash"></i>
                    </button>
                  </div>
                </td>
              </tr>
            `;
          };
          popularFiltrosEscolasSaaS();
          renderizarTabelaEscolasSaaS();
        }
      } else {
        const errMsg = settledEscolas.reason?.message || (settledEscolas.value && settledEscolas.value.message) || 'Erro de comunicação ao carregar lista de instituições';
        tbodyEscolas.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-danger"><i class="bi bi-exclamation-triangle-fill me-2"></i>Falha ao carregar escolas (${escapeHtml(errMsg)}). <button class="btn btn-sm btn-outline-primary ms-2" onclick="carregarPainelSaaS()"><i class="bi bi-arrow-clockwise me-1"></i> Recarregar</button></td></tr>`;
      }
    }

    // 2.1 Pacotes de funcionalidades e alarmes de supervisão (não bloqueiam o resto do painel)
    carregarPacotesSaaS();
    carregarAlarmesSaaS();
    iniciarMonitorAlarmesSaaS();

  } catch (err) {
    console.error('Erro ao carregar Painel SaaS:', err);
    if (tbodyEscolas) {
      tbodyEscolas.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-danger"><i class="bi bi-exclamation-triangle-fill me-2"></i>Erro ao carregar escolas. <button class="btn btn-sm btn-outline-primary ms-2" onclick="carregarPainelSaaS()"><i class="bi bi-arrow-clockwise me-1"></i> Tentar Novamente</button></td></tr>`;
    }
  }
}

// ==================== 2. MODO INSPEÇÃO & VALIDAÇÃO DE ESTADO ====================
async function alternarEscolaSuperAdmin(escolaId, escolaNome = '', escolaStatus = '') {
  if (!escolaId) {
    sairModoInspecaoSuperAdmin();
    return;
  }

  const st = (escolaStatus || '').toUpperCase();
  // SÓ E SÓ O SUPER ADMIN DEVE TER ACESSO SEMPRE INDEPENDENTEMENTE DE A ESCOLA ESTAR OU NÃO ACTIVA.
  // O SuperAdmin possui privilégios totais de auditoria e inspeciona qualquer instituição sem bloqueio.

  try {
    localStorage.setItem('sige_selected_tenant', escolaId);
    state.filtroAlunoClasse = 'TODAS';
    state.filtroAlunoTurma = 'TODAS';
    const nomeLimpo = (escolaNome || '').replace(/\\'/g, "'");
    state.tenant = { id: escolaId, nome: nomeLimpo || 'Escola Seleccionada', status: st || 'ATIVA' };
    state.plano = null;   // o plano mostrado é sempre o da escola inspeccionada

    // Sincronizar selector no topo
    const select = document.getElementById('superAdminTenantSelect');
    if (select) select.value = escolaId;

    // Atualizar badges
    atualizarBadgeTenant(state.tenant);
    if (typeof atualizarBotaoToggleNotasDap === 'function') {
      atualizarBotaoToggleNotasDap(state.tenant.permitir_visualizacao_notas !== false);
    }

    // Auditoria: regista o início da inspeção (não bloqueia a navegação se falhar)
    apiFetch(`/api/v1/saas-admin/escolas/${escolaId}/inspecao`, { method: 'POST', body: JSON.stringify({ fase: 'INICIO' }), ignoreAuthRedirect: true }).catch(() => {});

    // Activar banner de inspeção (SÓ E SÓ PARA O SUPERADMIN)
    document.body.classList.add('role-superadmin');
    document.body.classList.add('inspecionando-escola');

    const bannerInspecao = document.getElementById('superAdminInspecaoBanner');
    if (bannerInspecao) {
      bannerInspecao.style.setProperty('display', 'flex', 'important');
      const elNome = document.getElementById('superAdminInspecaoNome');
      if (elNome) elNome.textContent = `A Inspecionar: ${state.tenant.nome}`;
      const elStatus = document.getElementById('superAdminInspecaoStatus');
      if (elStatus) elStatus.textContent = st || 'ATIVA';
    }

    // Re-renderizar sidebar para navegação escolar em modo inspeção
    renderizarSidebarPorNivel('ADMIN_ESCOLA');

    mostrarNotificacao(`Acesso directo concedido à instituição [${state.tenant.nome}] em modo de inspeção.`, 'success');

    // Navegar para o painel principal da instituição
    navegarPara('dashboard');

    // Carregar dados complementares em segundo plano
    try {
      const res = await apiFetch('/api/v1/escola-admin/info', { ignoreAuthRedirect: true });
      if (res && res.success && res.data) {
        state.tenant = res.data;
        atualizarBadgeTenant(state.tenant);
        aplicarTemaEFundoInstituicao(state.tenant);
        if (typeof aplicarFuncionalidadesPacoteNoMenu === 'function') aplicarFuncionalidadesPacoteNoMenu();
      }
      if (typeof carregarDadosGlobaisEscola === 'function') {
        carregarDadosGlobaisEscola();
      }
    } catch (_) {}
  } catch (err) {
    console.error('Erro ao alternar para a escola:', err);
    alert('Não foi possível entrar na escola: ' + (err.message || 'Erro desconhecido'));
  }
}

function sairModoInspecaoSuperAdmin() {
  const tenantId = state.tenant?.id || localStorage.getItem('sige_selected_tenant');
  if (tenantId) {
    apiFetch(`/api/v1/saas-admin/escolas/${tenantId}/inspecao`, { method: 'POST', body: JSON.stringify({ fase: 'FIM' }), ignoreAuthRedirect: true }).catch(() => {});
  }
  document.body.classList.remove('inspecionando-escola');
  if (state.user?.role !== 'SUPERADMIN') {
    document.body.classList.remove('role-superadmin');
  }
  localStorage.removeItem('sige_selected_tenant');
  state.tenant = null;
  state.plano = null;
  const cartaoPlano = document.getElementById('sigeForaDoPlano');
  if (cartaoPlano) cartaoPlano.remove();
  const faixaPlano = document.getElementById('sigeFaixaPlano');
  if (faixaPlano) faixaPlano.remove();

  const select = document.getElementById('superAdminTenantSelect');
  if (select) select.value = '';

  const bannerInspecao = document.getElementById('superAdminInspecaoBanner');
  if (bannerInspecao) bannerInspecao.style.setProperty('display', 'none', 'important');

  // Restaurar badge da sidebar para SIGEIMA Master
  const elNome = document.getElementById('sidebarEscolaNome');
  if (elNome) elNome.textContent = 'SIGEIMA';
  const elStatus = document.getElementById('sidebarStatusBadge');
  if (elStatus) elStatus.textContent = 'ATIVA';
  const elProv = document.getElementById('sidebarProvinciaBadge');
  if (elProv) elProv.textContent = 'SaaS Master';
  const elAno = document.getElementById('headerAnoLetivo');
  if (elAno) elAno.textContent = 'Ano Lectivo: 2026';

  // Restaurar menus do SuperAdmin
  renderizarSidebarPorNivel('SUPERADMIN');

  mostrarNotificacao('Modo de inspeção encerrado. Retornou à Gestão Master SaaS.', 'info');
  navegarPara('saas');
}

// ==================== 3. ACTIVAR / DESACTIVAR ESCOLA ====================
async function toggleStatusEscola(escolaId, nome, statusAtual) {
  const stUpper = (statusAtual || 'ATIVA').toUpperCase();
  const proximo = stUpper === 'ATIVA' ? 'SUSPENSA' : 'ATIVA';
  if (!confirm(`Confirma a alteração de estado da instituição [${nome}] para [${proximo}]?`)) return;

  try {
    const res = await apiFetch(`/api/v1/saas-admin/escolas/${escolaId}/toggle-status`, {
      method: 'PATCH'
    });
    if (res && res.success) {
      alert(res.message || `Estado da escola alterado para ${proximo} com sucesso.`);
      carregarPainelSaaS();
    } else {
      alert((res && res.message) || 'Erro ao alterar estado da escola.');
    }
  } catch (err) {
    alert('Erro ao alterar estado da escola: ' + (err.message || 'Erro de comunicação'));
  }
}

// Valor do contrato = preço do período do pacote escolhido (só leitura enquanto houver preço de pacote).
function atualizarValorContratoCadastro() {
  const pacoteId = document.getElementById('cadEscolaPacote')?.value;
  const periodo = document.getElementById('cadEscolaPlano')?.selectedOptions[0]?.dataset.periodo;
  const pacote = (state.pacotesSaaS || []).find(p => p.id === pacoteId);
  const campo = document.getElementById('cadEscolaValor');
  const info = document.getElementById('cadEscolaValorInfo');
  if (!campo) return;
  const preco = pacote?.precos?.[periodo]?.preco;
  if (preco != null) {
    campo.value = preco;
    campo.readOnly = true;
    if (info) info.textContent = `Calculado: pacote ${pacote.nome} · ${periodo} (${formatarMoeda(pacote.precos[periodo].preco_mensal_equivalente)}/mês equivalente, desconto ${pacote.precos[periodo].desconto_percentual}%).`;
  } else {
    campo.readOnly = false;
    if (info) info.textContent = 'Sem preço de pacote para este período: indique o valor do contrato.';
  }
}

// ==================== 3b. CATEGORIA, CLASSES E DIRECTORES PEDAGÓGICOS (só Super Admin) ====================
// Categorias: Primário (1.ª–6.ª), Básico/1.º Ciclo (1.ª–9.ª), 2.º Ciclo (10.ª–12.ª) e 1.º e 2.º Ciclos (7.ª–12.ª).
// As classes escolhem-se por botões de alternar (máx. 6, altura constante) e só existem se o regime for «Classes».
// Só a categoria «1.º e 2.º Ciclos» admite 2 Directores Pedagógicos (1 por ciclo), cada um com as suas classes.
const acad = { cad: null, edit: null };

async function garantirCategoriasEscola() {
  if (!(state.geografia?.categoriasEscola || []).length && typeof carregarDadosGeografia === 'function') {
    await carregarDadosGeografia();
  }
}
function acadCategorias() { return state.geografia?.categoriasEscola || []; }
function acadCategoria(cod) { return acadCategorias().find(c => c.codigo === cod); }
function acadNum(nome) { const m = String(nome).match(/\d+/); return m ? Number(m[0]) : 0; }
function acadOrdenar(lista) { return [...lista].sort((a, b) => acadNum(a) - acadNum(b)); }

function acadIniciar(p, escola) {
  const cat = escola?.categoria_escola || '';
  const def = acadCategoria(cat);
  const autorizadas = (escola?.classes_autorizadas || []).length ? escola.classes_autorizadas : (def ? def.classes : []);
  const st = {
    categoria: cat,
    regime: escola?.regime_curricular || 'CLASSES',
    classes: new Set(autorizadas),
    unico: escola?.dap_nome || '',
    daps: { 1: { nome: '', classes: new Set() }, 2: { nome: '', classes: new Set() } },
  };
  (escola?.directores_pedagogicos || []).forEach(d => {
    const k = d.ciclo === 2 ? 2 : 1;
    if (cat === 'SEC_1E2CICLO') st.daps[k] = { nome: d.nome || '', classes: new Set(d.classes || []) };
    else st.unico = d.nome || st.unico;
  });
  acad[p] = st;
}

function acadHtml(p) {
  const st = acad[p];
  const opcoes = acadCategorias().map(c =>
    `<option value="${c.codigo}" ${c.codigo === st.categoria ? 'selected' : ''}>${escapeHtml(c.rotulo)}</option>`).join('');
  return `
    <div class="col-12">
      <div class="border rounded p-3 bg-light">
        <div class="fw-bold small text-primary mb-2"><i class="bi bi-diagram-3 me-1"></i>Categoria, classes e Direcção Pedagógica <span class="text-muted fw-normal">(só o Super Administrador define)</span></div>
        <div class="row g-2">
          <div class="col-md-7">
            <label class="form-label small fw-semibold" for="${p}Categoria">Categoria da escola</label>
            <select id="${p}Categoria" class="form-select border-primary fw-semibold" required onchange="acadMudarCategoria('${p}', this.value)">
              <option value="">Seleccione a categoria</option>${opcoes}
            </select>
          </div>
          <div class="col-md-5">
            <label class="form-label small fw-semibold" for="${p}Regime">A instituição usa</label>
            <select id="${p}Regime" class="form-select" onchange="acadMudarRegime('${p}', this.value)">
              <option value="CLASSES" ${st.regime === 'CLASSES' ? 'selected' : ''}>Classes</option>
              <option value="NIVEIS" ${st.regime === 'NIVEIS' ? 'selected' : ''}>Níveis (e não classes)</option>
            </select>
          </div>
        </div>
        <div id="${p}AcadClasses" class="mt-2"></div>
        <div id="${p}AcadDaps" class="mt-2"></div>
      </div>
    </div>`;
}

function acadBotaoClasse(p, escopo, nome, marcado) {
  const id = `${p}-${escopo}-${acadNum(nome)}`;
  return `<input type="checkbox" class="btn-check" id="${id}" ${marcado ? 'checked' : ''} onchange="acadAlternarClasse('${p}','${escopo}','${nome}')">` +
         `<label class="btn btn-outline-primary btn-sm px-2" for="${id}">${acadNum(nome)}.ª</label>`;
}

function acadRender(p) {
  const st = acad[p];
  const cat = acadCategoria(st.categoria);
  const boxC = document.getElementById(`${p}AcadClasses`);
  const boxD = document.getElementById(`${p}AcadDaps`);
  if (!boxC || !boxD) return;
  if (!cat) {
    boxC.innerHTML = '<div class="small text-muted">Seleccione a categoria para indicar as classes e a Direcção Pedagógica.</div>';
    boxD.innerHTML = '';
    return;
  }
  if (st.regime === 'NIVEIS') {
    boxC.innerHTML = '<div class="alert alert-info py-2 small mb-0"><i class="bi bi-info-circle me-1"></i>Instituição que usa <strong>Níveis</strong>: não há classes a autorizar. A escola define os seus níveis no painel próprio.</div>';
  } else {
    boxC.innerHTML = `<div class="small fw-semibold mb-1">Classes autorizadas para cadastro <span class="text-muted fw-normal">(${escapeHtml(cat.classes[0])} a ${escapeHtml(cat.classes[cat.classes.length - 1])})</span></div>
      <div class="d-flex flex-wrap gap-1">${cat.classes.map(c => acadBotaoClasse(p, 'aut', c, st.classes.has(c))).join('')}</div>`;
  }

  if (cat.permite_dois_directores) {
    const bloco = (k) => {
      const d = st.daps[k];
      const doCiclo = (cat.ciclos[String(k)] || []).filter(c => st.classes.has(c) || st.regime === 'NIVEIS');
      const botoes = st.regime === 'NIVEIS' ? '' : `<div class="small text-muted mt-1 mb-1">Classes que coordena:</div>
        <div class="d-flex flex-wrap gap-1">${doCiclo.length ? doCiclo.map(c => acadBotaoClasse(p, 'c' + k, c, d.classes.has(c))).join('') : '<span class="small text-muted">Autorize primeiro classes deste ciclo.</span>'}</div>`;
      return `<div class="col-md-6"><div class="border rounded bg-white p-2 h-100">
        <label class="form-label small fw-semibold mb-1" for="${p}Dap${k}">Director Pedagógico do ${k}.º Ciclo</label>
        <input type="text" id="${p}Dap${k}" class="form-control form-control-sm" placeholder="Nome (deixe vazio se não houver)" value="${escapeHtml(d.nome)}" oninput="acadNomeDap('${p}', ${k}, this.value)">
        ${botoes}</div></div>`;
    };
    boxD.innerHTML = `<div class="small fw-semibold mb-1">Direcção Pedagógica <span class="text-muted fw-normal">(até 2 Directores: um por ciclo)</span></div><div class="row g-2">${bloco(1)}${bloco(2)}</div>`;
  } else {
    boxD.innerHTML = `<label class="form-label small fw-semibold mb-1" for="${p}DapUnico">Director Pedagógico (DP)</label>
      <input type="text" id="${p}DapUnico" class="form-control form-control-sm" placeholder="Nome do Director Pedagógico" value="${escapeHtml(st.unico)}" oninput="acad['${p}'].unico = this.value">`;
  }
}

function acadMudarCategoria(p, cod) {
  const st = acad[p];
  st.categoria = cod;
  const cat = acadCategoria(cod);
  st.classes = new Set(cat ? cat.classes : []);
  st.daps = { 1: { nome: st.daps[1].nome, classes: new Set() }, 2: { nome: st.daps[2].nome, classes: new Set() } };
  acadRender(p);
  if (p === 'cad' && typeof atualizarPreviewModalCadastroEscola === 'function') atualizarPreviewModalCadastroEscola();
}
function acadMudarRegime(p, regime) { acad[p].regime = regime; acadRender(p); }
function acadNomeDap(p, k, v) { acad[p].daps[k].nome = v; }
function acadAlternarClasse(p, escopo, nome) {
  const st = acad[p];
  const alvo = escopo === 'aut' ? st.classes : st.daps[escopo.slice(1)].classes;
  if (alvo.has(nome)) alvo.delete(nome); else alvo.add(nome);
  if (escopo === 'aut') {
    [1, 2].forEach(k => { if (!st.classes.has(nome)) st.daps[k].classes.delete(nome); });
  } else {
    const outro = escopo === 'c1' ? 2 : 1;   // uma classe não pode ter dois Directores
    if (alvo.has(nome)) st.daps[outro].classes.delete(nome);
  }
  acadRender(p);
}

// Devolve a configuração a enviar ou lança Error com a mensagem a mostrar ao Super Admin.
function acadPayload(p) {
  const st = acad[p];
  const cat = acadCategoria(st.categoria);
  if (!cat) throw new Error('Seleccione a categoria da escola.');
  const out = { categoria_escola: st.categoria, regime_curricular: st.regime, directores_pedagogicos: [] };
  if (st.regime === 'CLASSES') {
    out.classes_autorizadas = acadOrdenar([...st.classes]);
    if (!out.classes_autorizadas.length) throw new Error('Autorize pelo menos uma classe para esta escola.');
  } else {
    out.classes_autorizadas = [];
  }
  if (cat.permite_dois_directores) {
    [1, 2].forEach(k => {
      const d = st.daps[k];
      if (d.nome.trim()) out.directores_pedagogicos.push({ ciclo: k, nome: d.nome.trim(), classes: acadOrdenar([...d.classes]) });
    });
  } else if (st.unico.trim()) {
    out.directores_pedagogicos.push({ ciclo: null, nome: st.unico.trim() });
  }
  return out;
}
window.acadMudarCategoria = acadMudarCategoria;
window.acadMudarRegime = acadMudarRegime;
window.acadNomeDap = acadNomeDap;
window.acadAlternarClasse = acadAlternarClasse;
window.acad = acad;

// ==================== 4. CADASTRO DE NOVA ESCOLA ====================
async function modalCadastrarEscolaSuperAdmin() {
  try {
    await garantirCategoriasEscola();
    acadIniciar('cad', null);
    const planosRes = await apiFetch('/api/v1/saas-admin/planos');
    // A periodicidade (plano) define o período; o preço vem do pacote escolhido (calculado, sem contradições)
    const optPlanos = (planosRes.data || []).map(p =>
      `<option value="${p.id}" data-periodo="${escapeHtml((p.nome || '').toLowerCase())}">${escapeHtml(p.nome)} (${p.duracao_dias} dias)</option>`
    ).join('');
    if (!state.pacotesSaaS) { try { const rp = await apiFetch('/api/v1/saas-admin/pacotes'); state.pacotesSaaS = rp.data || []; } catch (_) {} }

    const optProvincias = (state.geografia?.provincias || [
      'Maputo Cidade', 'Maputo Província', 'Gaza', 'Inhambane', 'Sofala',
      'Manica', 'Tete', 'Zambézia', 'Nampula', 'Cabo Delgado', 'Niassa'
    ]).map(p => `<option value="${p}">${p}</option>`).join('');

    abrirModal('Cadastrar Nova Escola no SIGEIMA', `
      <form id="formModalCadastrarEscola">
        <div class="alert alert-primary border-primary bg-primary bg-opacity-10 py-2 px-3 mb-3">
          <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
            <div>
              <small class="fw-bold text-primary d-block"><i class="bi bi-upc-scan me-1"></i> Geração Automática do Código Único da Escola & Órgãos:</small>
              <small class="text-muted" style="font-size: 0.73rem;">[2 díg. Província] + [2 díg. Distrito] + [P/B/S Nível] + [Nº Escola]</small>
            </div>
            <span class="badge bg-primary fs-6 font-monospace px-3 py-2" id="cadPreviewCodEscola">0101S0001</span>
          </div>
          <div class="row g-2 mt-1 pt-2 border-top border-primary border-opacity-25 text-center small">
            <div class="col-4">
              <span class="text-muted d-block" style="font-size: 0.7rem;">Gabinete do Director (GD)</span>
              <code class="fw-bold text-primary" id="cadPreviewCodGD">GD0101S0001</code>
            </div>
            <div class="col-4">
              <span class="text-muted d-block" style="font-size: 0.7rem;">Direcção Pedagógica (DP)</span>
              <code class="fw-bold text-info" id="cadPreviewCodDP">DP0101S0001</code>
            </div>
            <div class="col-4">
              <span class="text-muted d-block" style="font-size: 0.7rem;">Chefe da Secretaria (SECR)</span>
              <code class="fw-bold text-secondary" id="cadPreviewCodSECR">SECR0101S0001</code>
            </div>
          </div>
        </div>

        <div class="row g-3">
          <div class="col-md-9">
            <label class="form-label small fw-semibold">Nome da Instituição</label>
            <input type="text" id="cadEscolaNome" class="form-control" required placeholder="Ex: Escola Secundária de Massinga" oninput="atualizarPreviewModalCadastroEscola()">
          </div>
          <div class="col-md-3">
            <label class="form-label small fw-semibold">NUIT da Escola</label>
            <input type="text" id="cadEscolaNUIT" class="form-control" required placeholder="Ex: 400123456">
          </div>

          <div class="col-md-6">
            <label class="form-label small fw-semibold">E-mail da Instituição</label>
            <input type="email" id="cadEscolaEmail" class="form-control" required placeholder="secretaria@escola.edu.mz">
          </div>
          <div class="col-md-6">
            <label class="form-label small fw-semibold">Contacto da Instituição (telefone, +258)</label>
            <input type="text" id="cadEscolaTelefone" class="form-control" value="" required>
          </div>

          <div class="col-12">
            <div class="border rounded p-2 bg-light">
              <label class="form-label small fw-bold text-primary mb-1"><i class="bi bi-upc-scan me-1"></i> Definição do Código da Escola</label>
              <div class="d-flex flex-wrap gap-3 align-items-center">
                <div class="form-check mb-0">
                  <input class="form-check-input" type="radio" name="cadCodModo" id="cadCodModoAuto" value="auto" checked onchange="alternarModoCodigoEscola()">
                  <label class="form-check-label small" for="cadCodModoAuto">Automático (gerado pelo sistema)</label>
                </div>
                <div class="form-check mb-0">
                  <input class="form-check-input" type="radio" name="cadCodModo" id="cadCodModoManual" value="manual" onchange="alternarModoCodigoEscola()">
                  <label class="form-check-label small" for="cadCodModoManual">Definir manualmente</label>
                </div>
                <input type="text" id="cadEscolaCodigoManual" class="form-control form-control-sm font-monospace text-uppercase d-none" style="max-width: 200px;" maxlength="8" inputmode="numeric" pattern="\d{8}" placeholder="Ex: 12345678" oninput="atualizarPreviewModalCadastroEscola()">
              </div>
              <small class="text-muted d-none" id="cadCodManualAjuda" style="font-size: 0.72rem;">Exactamente 8 dígitos numéricos. Tem de ser único.</small>
            </div>
          </div>

          <div class="col-md-6">
            <label class="form-label small fw-semibold">Província</label>
            <select id="cadEscolaProvincia" class="form-select" onchange="atualizarDistritosCadastroEscola(this.value); atualizarPreviewModalCadastroEscola();" required>
              <option value="">Selecione a Província</option>
              ${optProvincias}
            </select>
          </div>
          <div class="col-md-6">
            <label class="form-label small fw-semibold">Distrito</label>
            <select id="cadEscolaDistrito" class="form-select" onchange="atualizarPreviewModalCadastroEscola()" required>
              <option value="">Selecione primeiro a província</option>
            </select>
          </div>

          ${acadHtml('cad')}

          <div class="col-md-5">
            <label class="form-label small fw-semibold">Pacote de Funcionalidades</label>
            <select id="cadEscolaPacote" class="form-select" onchange="atualizarValorContratoCadastro()">${opcoesPacotesSaaS('pedagogico', true)}</select>
          </div>
          <div class="col-md-4">
            <label class="form-label small fw-semibold">Periodicidade do Contrato</label>
            <select id="cadEscolaPlano" class="form-select" onchange="atualizarValorContratoCadastro()" required>${optPlanos}</select>
          </div>
          <div class="col-md-3">
            <label class="form-label small fw-semibold">Valor do Contrato (MZN)</label>
            <input type="number" id="cadEscolaValor" class="form-control fw-bold" placeholder="Valor em MZN">
          </div>
          <div class="col-12 -mt-2"><small class="text-muted" id="cadEscolaValorInfo"></small></div>

          <div class="col-md-6">
            <label class="form-label small fw-semibold">Director da Escola (GD)</label>
            <input type="text" id="cadEscolaAdminNome" class="form-control" placeholder="Nome do Director">
          </div>
          <div class="col-md-6">
            <label class="form-label small fw-semibold">Chefe da Secretaria (SECR)</label>
            <input type="text" id="cadEscolaChefeSecNome" class="form-control" placeholder="Nome do Chefe da Secretaria">
          </div>

          <div class="col-md-6">
            <label class="form-label small fw-semibold">Telefone do Director (próprio)</label>
            <input type="text" id="cadEscolaAdminTelefone" class="form-control" inputmode="tel" placeholder="+258 ...">
          </div>
          <div class="col-md-6">
            <label class="form-label small fw-semibold">Telefone do Chefe da Secretaria (próprio)</label>
            <input type="text" id="cadEscolaChefeSecTelefone" class="form-control" inputmode="tel" placeholder="+258 ...">
          </div>

          <div class="col-md-6">
            <label class="form-label small fw-semibold">E-mail do Director (Opcional)</label>
            <input type="email" id="cadEscolaAdminEmail" class="form-control" placeholder="director@escola.edu.mz">
          </div>
          <div class="col-md-6">
            <label class="form-label small fw-semibold">Senha do Director</label>
            <input type="password" id="cadEscolaAdminSenha" class="form-control" minlength="8" autocomplete="new-password" placeholder="Gerada pelo sistema">
          </div>

          <div class="col-12">
            <div class="form-check">
              <input class="form-check-input" type="checkbox" id="cadEscolaEmblema" checked>
              <label class="form-check-label small fw-semibold" for="cadEscolaEmblema">
                Utilizar Emblema Oficial nos documentos e pautas
              </label>
            </div>
          </div>

          <div class="col-12">
            <div class="card bg-light border p-3">
              <label class="form-label small fw-bold mb-2">
                <i class="bi bi-image me-1 text-primary"></i> Logótipo da Instituição
              </label>
              <div class="d-flex align-items-center gap-3">
                <div class="border rounded bg-white p-1 text-center d-flex align-items-center justify-content-center shadow-sm" style="width: 60px; height: 60px; overflow: hidden;">
                  <img id="cadEscolaLogoPreview" src="img/emblema-mocambique.png" alt="Logo" style="max-width: 100%; max-height: 100%; object-fit: contain;">
                </div>
                <div class="flex-grow-1">
                  <input type="file" id="cadEscolaLogoFile" accept="image/*" class="form-control form-control-sm mb-1" onchange="processarUploadLogoModal(this, 'cadEscolaLogoFinal', 'cadEscolaLogoPreview')">
                  <input type="hidden" id="cadEscolaLogoFinal" value="">
                </div>
              </div>
            </div>
          </div>
        </div>
        <button type="submit" class="btn btn-primary w-100 mt-4">Concluir Cadastro da Escola</button>
      </form>
    `);

    // Event listener do formulário
    acadRender('cad');
    document.getElementById('formModalCadastrarEscola')?.addEventListener('submit', submeterCadastroEscolaSuperAdmin);
    atualizarValorContratoCadastro();
  } catch (err) {
    console.error('Erro ao abrir modal de cadastro:', err);
    alert('Erro ao carregar dados do cadastro: ' + err.message);
  }
}

function atualizarDistritosCadastroEscola(provincia) {
  const distritos = state.geografia?.distritos?.[provincia] || [];
  const select = document.getElementById('cadEscolaDistrito');
  if (select) {
    if (distritos.length === 0) {
      select.innerHTML = '<option value="">Nenhum distrito registado</option>';
    } else {
      select.innerHTML = distritos.map(d => `<option value="${d}">${d}</option>`).join('');
    }
  }
}

function atualizarPreviewModalCadastroEscola() {
  const prov = document.getElementById('cadEscolaProvincia')?.value || '';
  const dist = document.getElementById('cadEscolaDistrito')?.value || '';
  const tipo = acadCategoria(acad.cad?.categoria)?.tipo || 'S';

  let codProv = '01';
  let codDist = '01';

  const mapaProv = {
    'Niassa': '01', 'Cabo Delgado': '02', 'Nampula': '03', 'Zambézia': '04',
    'Tete': '05', 'Manica': '06', 'Sofala': '07', 'Inhambane': '08',
    'Gaza': '09', 'Maputo Província': '10', 'Maputo Cidade': '11'
  };
  if (mapaProv[prov]) codProv = mapaProv[prov];

  let codFinal = `${codProv}${codDist}${tipo}0001`;
  if (document.getElementById('cadCodModoManual')?.checked) {
    const man = (document.getElementById('cadEscolaCodigoManual')?.value || '').trim().toUpperCase();
    if (man) codFinal = man;
  }

  const elCod = document.getElementById('cadPreviewCodEscola');
  if (elCod) elCod.textContent = codFinal;
  const elGD = document.getElementById('cadPreviewCodGD');
  if (elGD) elGD.textContent = `GD${codFinal}-AAAA-NNNNN-D`;
  const elDP = document.getElementById('cadPreviewCodDP');
  if (elDP) elDP.textContent = `DP${codFinal}-AAAA-NNNNN-D`;
  const elSECR = document.getElementById('cadPreviewCodSECR');
  if (elSECR) elSECR.textContent = `SECR${codFinal}-AAAA-NNNNN-D`;
}

function alternarModoCodigoEscola() {
  const manual = document.getElementById('cadCodModoManual')?.checked;
  document.getElementById('cadEscolaCodigoManual')?.classList.toggle('d-none', !manual);
  document.getElementById('cadCodManualAjuda')?.classList.toggle('d-none', !manual);
  atualizarPreviewModalCadastroEscola();
}
window.alternarModoCodigoEscola = alternarModoCodigoEscola;

// Senha forte e aleatória (12 caracteres, sem 0/O/1/l/I que se confundem ao imprimir), do gerador seguro do navegador.
function gerarSenhaForteCadastro() {
  const grupos = ['ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789'];
  const todos = grupos.join('');
  const aleatorio = (n) => {                       // inteiro uniforme em [0, n) sem enviesamento
    const limite = Math.floor(0x100000000 / n) * n;
    const buf = new Uint32Array(1);
    do { crypto.getRandomValues(buf); } while (buf[0] >= limite);
    return buf[0] % n;
  };
  const chars = grupos.map(g => g[aleatorio(g.length)]);   // pelo menos uma maiúscula, uma minúscula e um algarismo
  while (chars.length < 12) chars.push(todos[aleatorio(todos.length)]);
  for (let i = chars.length - 1; i > 0; i--) { const j = aleatorio(i + 1); [chars[i], chars[j]] = [chars[j], chars[i]]; }
  return chars.join('');
}
window.gerarSenhaForteCadastro = gerarSenhaForteCadastro;

async function submeterCadastroEscolaSuperAdmin(e) {
  e.preventDefault();
  try {
    let codigoManual;
    if (document.getElementById('cadCodModoManual')?.checked) {
      codigoManual = (document.getElementById('cadEscolaCodigoManual')?.value || '').trim().toUpperCase();
      if (!/^\d{8}$/.test(codigoManual)) {
        alert('Código da escola inválido. O código manual deve ter exactamente 8 dígitos numéricos.');
        return;
      }
    }
    const nome = document.getElementById('cadEscolaNome')?.value?.trim();
    let academico;
    try { academico = acadPayload('cad'); } catch (errAcad) { alert(errAcad.message); return; }
    const tipo = acadCategoria(academico.categoria_escola)?.tipo || 'S';
    const nuit = document.getElementById('cadEscolaNUIT')?.value?.trim();
    const email = document.getElementById('cadEscolaEmail')?.value?.trim();
    const telefone = document.getElementById('cadEscolaTelefone')?.value?.trim();
    const provincia = document.getElementById('cadEscolaProvincia')?.value;
    const distrito = document.getElementById('cadEscolaDistrito')?.value;
    const planoId = document.getElementById('cadEscolaPlano')?.value;
    const valor = Number(document.getElementById('cadEscolaValor')?.value) || undefined;
    const adminNome = document.getElementById('cadEscolaAdminNome')?.value?.trim();
    const secrNome = document.getElementById('cadEscolaChefeSecNome')?.value?.trim();
    const adminEmail = document.getElementById('cadEscolaAdminEmail')?.value?.trim();
    const adminTelefone = document.getElementById('cadEscolaAdminTelefone')?.value?.trim();
    const secrTelefone = document.getElementById('cadEscolaChefeSecTelefone')?.value?.trim();
    // Sem senha escrita, o sistema gera uma forte e aleatória (vai no relatório de cadastro); nunca há senha por omissão.
    const adminSenhaEscrita = document.getElementById('cadEscolaAdminSenha')?.value?.trim() || '';
    if (adminSenhaEscrita && adminSenhaEscrita.length < 8) {
      alert('A senha do Director deve ter pelo menos 8 caracteres (ou deixe vazio para o sistema gerar uma).');
      return;
    }
    const adminSenha = adminSenhaEscrita || gerarSenhaForteCadastro();
    const usarEmblema = document.getElementById('cadEscolaEmblema')?.checked !== false;
    const logoUrl = document.getElementById('cadEscolaLogoFinal')?.value || null;

    if (!nome || !nuit || !email || !provincia) {
      alert('Preencha os campos obrigatórios: Nome da Escola, NUIT, E-mail e Província.');
      return;
    }

    const payload = {
      nome,
      tipo_escola: tipo,
      codigo_escola: codigoManual || undefined,
      nif_cnpj: nuit,
      email,
      telefone,
      provincia,
      distrito,
      plano_id: planoId,
      pacote_id: document.getElementById('cadEscolaPacote')?.value || undefined,
      valor_contrato: valor,
      director_nome: adminNome || undefined,
      ...academico,
      chefe_secretaria_nome: secrNome || undefined,
      adminEmail: adminEmail || undefined,
      adminTelefone: adminTelefone || undefined,
      secretariaTelefone: secrTelefone || undefined,
      adminSenha: adminSenha || undefined,
      usar_emblema_nacional: usarEmblema,
      logo_url: logoUrl
    };

    const res = await apiFetch('/api/v1/saas-admin/escolas', {
      method: 'POST',
      body: JSON.stringify(payload)
    });

    if (res && res.success) {
      carregarPainelSaaS();
      // Fim do cadastro: o relatório (dados da escola + código e senha de cada conta) abre pronto a imprimir.
      // As senhas escolhidas no formulário seguem só neste pedido; o servidor só imprime as que conferem e não as guarda.
      mostrarCadastroConcluidoEscola(res, { adminSenha: payload.adminSenha });
    } else {
      alert((res && res.message) || 'Erro ao cadastrar instituição de ensino.');
    }
  } catch (err) {
    alert('Erro ao cadastrar escola: ' + (err.message || 'Erro de comunicação'));
  }
}

// ==================== 4.1 RELATÓRIO DE CADASTRO (PDF com códigos e senhas) ====================
// Só o Super Admin chega aqui. O PDF vem do servidor; nada é guardado no navegador além do ficheiro descarregado.
async function obterRelatorioCadastroEscola(escolaId, senhas) {
  const url = formatarUrlApi(`/api/v1/saas-admin/escolas/${encodeURIComponent(escolaId)}/relatorio-cadastro`);
  const pedir = () => {
    const h = { Authorization: `Bearer ${state.token}` };
    if (!senhas) return fetch(url, { headers: h });
    return fetch(url, { method: 'POST', headers: { ...h, 'Content-Type': 'application/json' }, body: JSON.stringify(senhas) });
  };
  let res = await pedir();
  if (res.status === 401 && typeof renovarTokenAcesso === 'function' && await renovarTokenAcesso()) res = await pedir();
  if (!res.ok) {
    let msg = 'Não foi possível gerar o relatório de cadastro.';
    try { const j = await res.json(); msg = j.message || j.detail || msg; } catch (_) {}
    throw new Error(msg);
  }
  return await res.blob();
}

function guardarFicheiroRelatorio(blob, nome) {
  const href = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = href; a.download = nome;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 60000);
}

async function descarregarRelatorioCadastroEscola(escolaId, codigoEscola) {
  try {
    const blob = await obterRelatorioCadastroEscola(escolaId);
    guardarFicheiroRelatorio(blob, `Relatorio_Cadastro_${(codigoEscola || 'escola').replace(/[^\w.-]/g, '_')}.pdf`);
  } catch (err) {
    mostrarNotificacao(err.message || 'Erro ao descarregar o relatório de cadastro.', 'danger');
  }
}

// Impressão directa: o PDF carrega num quadro invisível e abre a janela de impressão; se o navegador não deixar,
// abre-o num separador.
function imprimirBlobPdf(blob) {
  const href = URL.createObjectURL(blob);
  const quadro = document.createElement('iframe');
  quadro.style.cssText = 'position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none';
  quadro.onload = () => {
    try { quadro.contentWindow.focus(); quadro.contentWindow.print(); }
    catch (_) { window.open(href, '_blank'); }
  };
  quadro.src = href;
  document.body.appendChild(quadro);
  setTimeout(() => { quadro.remove(); URL.revokeObjectURL(href); }, 10 * 60 * 1000);
}

async function mostrarCadastroConcluidoEscola(res, senhas) {
  const escola = res.data?.escola || {};
  const nome = escola.nome || 'Instituição';
  const codigo = escola.codigo_escola || '';
  const nomeFicheiro = `Relatorio_Cadastro_${(codigo || 'escola').replace(/[^\w.-]/g, '_')}.pdf`;
  abrirModal('Escola cadastrada com sucesso', `
    <div class="text-center py-2">
      <i class="bi bi-check-circle-fill text-success" style="font-size:2.5rem"></i>
      <h6 class="fw-bold mt-2 mb-1">${escapeHtml(nome)}</h6>
      <div class="mb-3">Código oficial: <code class="fw-bold">${escapeHtml(codigo || '—')}</code></div>
      <div id="relatorioCadastroEstado" class="small text-muted mb-3">
        <span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>A preparar o relatório de cadastro…
      </div>
      <div class="d-flex flex-wrap justify-content-center gap-2">
        <button type="button" id="btnRelatorioImprimir" class="btn btn-primary" disabled><i class="bi bi-printer me-1"></i> Imprimir relatório</button>
        <button type="button" id="btnRelatorioDescarregar" class="btn btn-outline-primary" disabled><i class="bi bi-file-earmark-pdf me-1"></i> Descarregar PDF</button>
        <button type="button" class="btn btn-outline-secondary" onclick="fecharModal()">Fechar</button>
      </div>
    </div>
  `);
  const estado = document.getElementById('relatorioCadastroEstado');
  const btnImp = document.getElementById('btnRelatorioImprimir');
  const btnDesc = document.getElementById('btnRelatorioDescarregar');
  try {
    const blob = await obterRelatorioCadastroEscola(escola.id, senhas);
    if (estado) estado.innerHTML = '<i class="bi bi-file-earmark-check text-success me-1"></i>Relatório pronto.';
    btnImp.disabled = btnDesc.disabled = false;
    btnImp.onclick = () => imprimirBlobPdf(blob);
    btnDesc.onclick = () => guardarFicheiroRelatorio(blob, nomeFicheiro);
    guardarFicheiroRelatorio(blob, nomeFicheiro);          // fica logo descarregado; imprimir é só carregar no botão
  } catch (err) {
    if (estado) {
      estado.className = 'small text-danger mb-3';
      estado.textContent = (err.message || 'Não foi possível gerar o relatório.') + ' A escola ficou cadastrada; pode descarregá-lo na lista de escolas.';
    }
  }
}

// ==================== 5. EDIÇÃO DE ESCOLA & PRAZO ====================
// Pré-visualização do pacote escolhido na edição: preços por período e funcionalidades ganhas/perdidas.
function atualizarPreviewPacoteEdicao(escolaFuncionalidades) {
  const sel = document.getElementById('editEscolaPacote');
  const caixa = document.getElementById('editEscolaPreviewPacote');
  const chkWrap = document.getElementById('editEscolaFacturarWrap');
  if (!sel || !caixa) return;
  const pacote = (state.pacotesSaaS || []).find(p => p.id === sel.value);
  if (chkWrap) chkWrap.style.display = pacote ? '' : 'none';
  if (!pacote) {
    caixa.innerHTML = '<div class="small text-muted">Acesso total: sem restrições de funcionalidades nem limites.</div>';
    return;
  }
  const catalogo = state.catalogoPacotesSaaS || [];
  const rot = c => (catalogo.find(x => x.chave === c) || {}).rotulo || c;
  const actuais = new Set(escolaFuncionalidades || []);
  const novas = new Set(pacote.funcionalidades || []);
  const ganha = [...novas].filter(c => !actuais.has(c)).map(rot);
  const perde = [...actuais].filter(c => !novas.has(c)).map(rot);
  const linhasPreco = ['mensal', 'trimestral', 'semestral', 'anual'].map(k => {
    const p = pacote.precos?.[k];
    return p ? `<div class="d-flex justify-content-between"><span class="text-capitalize">${k}</span><strong>${formatarMoeda(p.preco)}</strong></div>` : '';
  }).join('');
  caixa.innerHTML = `
    <div class="row g-2 small">
      <div class="col-md-5"><div class="fw-semibold mb-1">Preços do pacote ${escapeHtml(pacote.nome)}</div>${linhasPreco}
        <div class="text-muted mt-1">Limites: ${pacote.limite_alunos} alunos · ${pacote.limite_professores} professores</div></div>
      <div class="col-md-7">
        <div class="fw-semibold text-success">A escola passa a ter</div>${ganha.length ? `<ul class="mb-1">${ganha.map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul>` : '<div class="text-muted mb-1">Nada de novo</div>'}
        <div class="fw-semibold text-danger">A escola deixa de ter</div>${perde.length ? `<ul class="mb-0">${perde.map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul>` : '<div class="text-muted">Nada retirado</div>'}
      </div>
    </div>`;
}

async function modalEditarEscolaSuperAdmin(escolaId, aba) {
  try {
    const res = await apiFetch('/api/v1/saas-admin/escolas');
    const escola = (res.data || []).find(e => e.id === escolaId);
    if (!escola) return alert('Escola não encontrada');
    await garantirCategoriasEscola();
    acadIniciar('edit', escola);
    if (!state.pacotesSaaS) { try { const rp = await apiFetch('/api/v1/saas-admin/pacotes'); state.pacotesSaaS = rp.data || []; state.catalogoPacotesSaaS = rp.catalogo || []; } catch (_) {} }

    const ass = escola.assinaturas && escola.assinaturas[0];
    const dataFimStr = ass?.data_fim ? new Date(ass.data_fim).toISOString().split('T')[0] : '';
    const optProvincias = (state.geografia?.provincias || [
      'Maputo Cidade', 'Maputo Província', 'Gaza', 'Inhambane', 'Sofala',
      'Manica', 'Tete', 'Zambézia', 'Nampula', 'Cabo Delgado', 'Niassa'
    ]).map(p =>
      `<option value="${p}" ${p === escola.provincia ? 'selected' : ''}>${p}</option>`
    ).join('');
    const codEscola = escola.codigo_escola || '0101S0001';
    const adiada = escola.suspensao_adiada;
    const avisoAdiada = adiada
      ? `<div class="alert alert-warning py-2 small mb-2"><i class="bi bi-shield-exclamation me-1"></i>Excepção <strong>activa até ${new Date(adiada.ate).toLocaleDateString('pt-PT')}</strong>${adiada.motivo ? ` — ${escapeHtml(adiada.motivo)}` : ''}
           <button type="button" class="btn btn-outline-danger btn-sm py-0 ms-2" id="btnRemoverAdiamento">Remover</button></div>`
      : '<div class="small text-muted mb-2">Sem excepção activa.</div>';

    abrirModal(`Editar Escola: ${escapeHtml(escola.nome)} [${codEscola}]`, `
      <form id="formModalEditarEscola">
        <div class="alert alert-light border py-2 px-3 mb-3 d-flex justify-content-between align-items-center flex-wrap gap-2">
          <div class="small">
            <strong>Código Único da Escola:</strong> <code class="fs-6 fw-bold text-primary ms-1">${codEscola}</code>
          </div>
          <div class="d-flex gap-2 small">
            <span class="badge bg-primary-subtle text-primary border font-monospace">GD: ${escola.codigo_gabinete_director || '—'}</span>
            <span class="badge bg-info-subtle text-info-emphasis border font-monospace">DP: ${escola.codigo_direccao_pedagogica || '—'}</span>
            <span class="badge bg-secondary-subtle text-secondary-emphasis border font-monospace">SECR: ${escola.codigo_secretaria || '—'}</span>
          </div>
        </div>

        <ul class="nav nav-tabs mb-3" role="tablist">
          <li class="nav-item"><button class="nav-link active" id="tabEdDados" type="button" data-bs-toggle="tab" data-bs-target="#paneEdDados" role="tab"><i class="bi bi-building me-1"></i>Dados</button></li>
          <li class="nav-item"><button class="nav-link" id="tabEdDireccao" type="button" data-bs-toggle="tab" data-bs-target="#paneEdDireccao" role="tab"><i class="bi bi-people-fill me-1"></i>Direcção</button></li>
          <li class="nav-item"><button class="nav-link" id="tabEdContrato" type="button" data-bs-toggle="tab" data-bs-target="#paneEdContrato" role="tab"><i class="bi bi-boxes me-1"></i>Contrato &amp; Pacote</button></li>
          <li class="nav-item"><button class="nav-link" id="tabEdAcesso" type="button" data-bs-toggle="tab" data-bs-target="#paneEdAcesso" role="tab"><i class="bi bi-shield-exclamation me-1"></i>Excepções</button></li>
        </ul>

        <div class="tab-content">
          <div class="tab-pane fade show active" id="paneEdDados" role="tabpanel">
            <div class="row g-3">
              <div class="col-md-9">
                <label class="form-label small fw-semibold">Nome da Instituição</label>
                <input type="text" id="editEscolaNome" class="form-control" value="${escapeHtml(escola.nome)}" required>
              </div>
              <div class="col-md-3">
                <label class="form-label small fw-semibold">NUIT</label>
                <input type="text" id="editEscolaNUIT" class="form-control" value="${escapeHtml(escola.nif_cnpj)}" required>
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-semibold">E-mail</label>
                <input type="email" id="editEscolaEmail" class="form-control" value="${escapeHtml(escola.email)}" required>
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-semibold">Contacto da Instituição (telefone)</label>
                <input type="text" id="editEscolaTelefone" class="form-control" value="${escapeHtml(escola.telefone || '+258 ')}">
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-semibold">Província</label>
                <select id="editEscolaProvincia" class="form-select" onchange="atualizarDistritosEdicaoEscola(this.value)">
                  ${optProvincias}
                </select>
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-semibold">Distrito</label>
                <select id="editEscolaDistrito" class="form-select"></select>
              </div>
              ${acadHtml('edit')}
              <div class="col-12">
                <div class="border rounded p-2 bg-light">
                  <label class="form-label small fw-bold text-primary mb-1"><i class="bi bi-upc-scan me-1"></i> Código da Escola</label>
                  <div class="d-flex flex-wrap gap-3 align-items-center">
                    <div class="form-check mb-0">
                      <input class="form-check-input" type="radio" name="editCodModo" id="editCodModoManter" value="manter" checked onchange="alternarModoCodigoEdicaoEscola()">
                      <label class="form-check-label small" for="editCodModoManter">Manter actual (<code>${escapeHtml(codEscola)}</code>)</label>
                    </div>
                    <div class="form-check mb-0">
                      <input class="form-check-input" type="radio" name="editCodModo" id="editCodModoAuto" value="auto" onchange="alternarModoCodigoEdicaoEscola()">
                      <label class="form-check-label small" for="editCodModoAuto">Automático (gerado pelo sistema)</label>
                    </div>
                    <div class="form-check mb-0">
                      <input class="form-check-input" type="radio" name="editCodModo" id="editCodModoManual" value="manual" onchange="alternarModoCodigoEdicaoEscola()">
                      <label class="form-check-label small" for="editCodModoManual">Definir manualmente</label>
                    </div>
                    <input type="text" id="editEscolaCodigoManual" class="form-control form-control-sm font-monospace text-uppercase d-none" style="max-width: 200px;" maxlength="8" inputmode="numeric" value="${/^\d{8}$/.test(escola.codigo_escola || '') ? escapeHtml(escola.codigo_escola) : ''}" placeholder="Ex: 12345678">
                  </div>
                  <small class="text-muted d-none" id="editCodManualAjuda" style="font-size: 0.72rem;">Exactamente 8 dígitos numéricos. Tem de ser único.</small>
                  <small class="text-warning-emphasis d-none" id="editCodAviso" style="font-size: 0.72rem;"><i class="bi bi-exclamation-triangle me-1"></i>Ao mudar o código, os códigos de acesso GD, DP e SECR da escola são actualizados.</small>
                </div>
              </div>
              <div class="col-12">
                <div class="form-check">
                  <input class="form-check-input" type="checkbox" id="editEscolaEmblema" ${escola.usar_emblema_nacional ? 'checked' : ''}>
                  <label class="form-check-label small fw-semibold" for="editEscolaEmblema">Utilizar Emblema Oficial nos documentos</label>
                </div>
              </div>
              <div class="col-12">
                <div class="card bg-light border p-3">
                  <label class="form-label small fw-bold mb-2"><i class="bi bi-image me-1 text-primary"></i> Logótipo da Instituição</label>
                  <div class="d-flex align-items-center gap-3 mb-2">
                    <div class="border rounded bg-white p-1 text-center d-flex align-items-center justify-content-center shadow-sm" style="width: 60px; height: 60px; overflow: hidden;">
                      <img id="editEscolaLogoPreview" src="${escola.logo_url || 'img/emblema-mocambique.png'}" alt="Logo" style="max-width: 100%; max-height: 100%; object-fit: contain;">
                    </div>
                    <div class="flex-grow-1">
                      <input type="file" id="editEscolaLogoFile" accept="image/*" class="form-control form-control-sm mb-1" onchange="processarUploadLogoModal(this, 'editEscolaLogoFinal', 'editEscolaLogoPreview')">
                      <input type="hidden" id="editEscolaLogoFinal" value="${escola.logo_url || ''}">
                      <button type="button" class="btn btn-outline-secondary btn-sm py-0 px-2" style="font-size: 0.75rem;" onclick="document.getElementById('editEscolaLogoFinal').value=''; document.getElementById('editEscolaLogoPreview').src='img/emblema-mocambique.png';">
                        <i class="bi bi-arrow-counterclockwise me-1"></i> Usar Emblema Nacional
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="tab-pane fade" id="paneEdDireccao" role="tabpanel"></div>

          <div class="tab-pane fade" id="paneEdContrato" role="tabpanel">
            <div class="row g-3">
              <div class="col-12">
                <label class="form-label small fw-bold text-primary">Pacote de Funcionalidades</label>
                <select id="editEscolaPacote" class="form-select border-primary">${opcoesPacotesSaaS(escola.pacote, false)}</select>
                <div id="editEscolaFacturarWrap" class="form-check mt-2" ${escola.pacote ? '' : 'style="display:none"'}>
                  <input class="form-check-input" type="checkbox" id="editEscolaFacturarPacote" ${escola.facturar_por_pacote ? 'checked' : ''}>
                  <label class="form-check-label small" for="editEscolaFacturarPacote">
                    <strong>Facturar pelo preço do pacote</strong> — as <em>próximas</em> faturas e adiantamentos usam o preço e os descontos do pacote. Faturas já emitidas e contratos antigos (desmarcado) não mudam.
                  </label>
                </div>
              </div>
              <div class="col-12"><div class="border rounded p-2 bg-light" id="editEscolaPreviewPacote"></div></div>
              <div class="col-md-6">
                <label class="form-label small fw-semibold">Data de Vencimento do Contrato</label>
                <input type="date" id="editEscolaDataFim" class="form-control" value="${dataFimStr}">
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-semibold">Estender Prazo (Dias Adicionais)</label>
                <input type="number" id="editEscolaDiasAdicionais" class="form-control" placeholder="Ex: 30" min="0">
              </div>
            </div>
          </div>

          <div class="tab-pane fade" id="paneEdAcesso" role="tabpanel">
            <div class="border rounded p-3 bg-light">
              <label class="form-label small fw-bold mb-1"><i class="bi bi-shield-exclamation text-warning me-1"></i>Excepção: não suspender automaticamente</label>
              ${avisoAdiada}
              <div class="row g-2">
                <div class="col-md-4"><input type="date" id="editEscolaAdiarAte" class="form-control form-control-sm" aria-label="Não suspender até"></div>
                <div class="col-md-8"><input type="text" id="editEscolaAdiarMotivo" class="form-control form-control-sm" placeholder="Motivo obrigatório (ex.: acordo de pagamento)" maxlength="500"></div>
              </div>
              <small class="text-muted">Até à data indicada (máx. 90 dias) a escola fica no máximo em modo restrito. Fica registado na auditoria. Deixe vazio para não alterar.</small>
            </div>
          </div>
        </div>
        <div id="editEscolaErro" class="alert alert-danger py-2 small mt-3 mb-0" style="display:none" role="alert"></div>
        <button type="submit" class="btn btn-primary w-100 mt-3">Guardar alterações</button>
      </form>
    `);

    atualizarDistritosEdicaoEscola(escola.provincia || 'Maputo Cidade', escola.distrito);
    acadRender('edit');
    atualizarPreviewPacoteEdicao(escola.funcionalidades);
    document.getElementById('tabEdDireccao')?.addEventListener('shown.bs.tab', () => { window.direccaoEscolaId = escolaId; window.sigeCarregarDireccao().then(() => window.htmlBlocoDireccao && (document.getElementById('paneEdDireccao').innerHTML = window.htmlBlocoDireccao(), window.carregarDireccao())); });
    document.getElementById('editEscolaPacote')?.addEventListener('change', () => atualizarPreviewPacoteEdicao(escola.funcionalidades));
    if (aba === 'acesso' && typeof bootstrap !== 'undefined') bootstrap.Tab.getOrCreateInstance(document.getElementById('tabEdAcesso')).show();

    const mostrarErro = (msg) => {
      const el = document.getElementById('editEscolaErro');
      if (el) { el.textContent = msg; el.style.display = ''; el.scrollIntoView({ block: 'nearest' }); }
    };

    document.getElementById('btnRemoverAdiamento')?.addEventListener('click', async () => {
      if (!confirm('Remover a excepção de suspensão desta escola?')) return;
      try {
        const r = await apiFetch(`/api/v1/saas/instituicoes/${escolaId}/adiar-suspensao`, { method: 'POST', body: JSON.stringify({ ate: null }) });
        mostrarNotificacao((r && r.message) || 'Excepção removida.', 'success');
        fecharModal();
        carregarAlarmesSaaS();
        carregarPainelSaaS();
      } catch (err) { mostrarErro(err.message || 'Erro ao remover excepção.'); }
    });

    document.getElementById('formModalEditarEscola')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const erroEl = document.getElementById('editEscolaErro');
      if (erroEl) erroEl.style.display = 'none';
      try {
        const adiarAte = document.getElementById('editEscolaAdiarAte')?.value;
        const adiarMotivo = document.getElementById('editEscolaAdiarMotivo')?.value?.trim();
        if (adiarAte) {
          if (!adiarMotivo || adiarMotivo.length < 5) {
            bootstrap.Tab.getOrCreateInstance(document.getElementById('tabEdAcesso')).show();
            return mostrarErro('Indique o motivo da excepção de suspensão (mínimo 5 caracteres).');
          }
          const rAd = await apiFetch(`/api/v1/saas/instituicoes/${escolaId}/adiar-suspensao`, {
            method: 'POST', body: JSON.stringify({ ate: adiarAte, motivo: adiarMotivo })
          });
          if (!rAd || !rAd.success) return mostrarErro((rAd && rAd.message) || 'Não foi possível registar a excepção.');
        }
        const pacoteSel = document.getElementById('editEscolaPacote')?.value || null;
        const modoCod = document.querySelector('input[name="editCodModo"]:checked')?.value || 'manter';
        let codigoManualEd;
        if (modoCod === 'manual') {
          codigoManualEd = (document.getElementById('editEscolaCodigoManual')?.value || '').trim().toUpperCase();
          if (!/^\d{8}$/.test(codigoManualEd)) {
            return mostrarErro('Código da escola inválido. O código manual deve ter exactamente 8 dígitos numéricos.');
          }
        }
        let academico;
        try { academico = acadPayload('edit'); } catch (errAcad) { return mostrarErro(errAcad.message); }
        const body = {
          ...academico,
          codigo_modo: modoCod,
          codigo_escola: codigoManualEd,
          nome: document.getElementById('editEscolaNome').value,
          tipo_escola: acadCategoria(academico.categoria_escola)?.tipo || 'S',
          nif_cnpj: document.getElementById('editEscolaNUIT').value,
          email: document.getElementById('editEscolaEmail').value,
          telefone: document.getElementById('editEscolaTelefone').value,
          data_fim: document.getElementById('editEscolaDataFim').value || undefined,
          data_fim_assinatura: document.getElementById('editEscolaDataFim').value || undefined,
          dias_adicionais: Number(document.getElementById('editEscolaDiasAdicionais').value) || undefined,
          provincia: document.getElementById('editEscolaProvincia').value,
          distrito: document.getElementById('editEscolaDistrito').value,
          pacote: pacoteSel,
          facturar_por_pacote: !!document.getElementById('editEscolaFacturarPacote')?.checked && !!pacoteSel,
          usar_emblema_nacional: document.getElementById('editEscolaEmblema').checked,
          logo_url: document.getElementById('editEscolaLogoFinal')?.value || null
        };

        const updRes = await apiFetch(`/api/v1/saas-admin/escolas/${escolaId}`, {
          method: 'PATCH',
          body: JSON.stringify(body)
        });
        if (updRes && updRes.success) {
          fecharModal();
          mostrarNotificacao('Dados da escola actualizados com sucesso.', 'success');
          carregarPainelSaaS();
        } else {
          mostrarErro((updRes && updRes.message) || 'Erro ao actualizar dados');
        }
      } catch (err) {
        mostrarErro(err.message || 'Erro ao actualizar dados');
      }
    });
  } catch (err) {
    alert('Erro ao carregar dados da escola para edição: ' + err.message);
  }
}

function alternarModoCodigoEdicaoEscola() {
  const modo = document.querySelector('input[name="editCodModo"]:checked')?.value || 'manter';
  document.getElementById('editEscolaCodigoManual')?.classList.toggle('d-none', modo !== 'manual');
  document.getElementById('editCodManualAjuda')?.classList.toggle('d-none', modo !== 'manual');
  document.getElementById('editCodAviso')?.classList.toggle('d-none', modo === 'manter');
}
window.alternarModoCodigoEdicaoEscola = alternarModoCodigoEdicaoEscola;

// atualizarDistritosEdicaoEscola: usa-se a versao do js/app.js.

// ==================== 7. EXTRATO / CONTRATO EM PDF ====================
async function descarregarExtratoEscolaSuperAdmin(escolaId) {
  try {
    const res = await apiFetch(`/api/v1/saas-admin/escolas/${escolaId}/comprovativo-contrato`);
    if (!res || !res.success) throw new Error((res && res.message) || 'Falha ao obter comprovativo');

    const c = res.data;
    const agora = new Date();
    const dataEmissao = agora.toLocaleDateString('pt-PT') + ' ' + agora.toLocaleTimeString('pt-PT');

    abrirModal('Extrato Oficial de Contrato de Prestação de Serviços SIGEIMA', `
      <div id="printExtratoContrato" class="p-4 bg-white" style="font-family: 'Times New Roman', serif;">
        <div class="text-center border-bottom pb-3 mb-4">
          <img src="/img/emblema-mocambique.png" style="width: 50px; height: 50px; margin-bottom: 4px;" alt="Emblema Nacional">
          <h5 class="fw-bold mb-0 text-uppercase">REPÚBLICA DE MOÇAMBIQUE</h5>
          <h6 class="fw-bold text-primary mb-1">SIGEIMA — SISTEMA INFORMÁTICO DE GESTÃO ESCOLAR INTEGRADA E MONITORIA ACADÉMICA</h6>
          <small class="text-muted">EXTRATO OFICIAL DE LICENCIAMENTO E TERMO DE CONTRATO SAAS</small>
        </div>

        <div class="row g-3 mb-4 small">
          <div class="col-6">
            <strong>Instituição de Ensino:</strong> ${c.escola?.nome}<br>
            <strong>NUIT / NIF:</strong> ${c.escola?.nif_cnpj}<br>
            <strong>Localização:</strong> ${c.escola?.distrito || '-'}, ${c.escola?.provincia || '-'}<br>
            <strong>Contacto:</strong> ${c.escola?.telefone || '-'} | ${c.escola?.email || '-'}
          </div>
          <div class="col-6 text-end">
            <strong>Referência Contratual:</strong> ${c.comprovativo_numero}<br>
            <strong>Plano Subscrito:</strong> <span class="badge bg-primary">${c.plano?.nome || 'MENSAL'}</span><br>
            <strong>Estado da Licença:</strong> <span class="badge bg-success">${c.status_atual}</span><br>
            <strong>Valor Contratual:</strong> ${formatarMoeda(c.assinatura?.valor || 0)}
          </div>
        </div>

        <div class="table-responsive">
          <table class="table table-bordered table-sm small mb-4">
            <tr class="table-light"><th colspan="2" class="text-center fw-bold">VIGÊNCIA E CLÁUSULAS CONTRATUAIS</th></tr>
            <tr><th class="w-40">Data de Início:</th><td>${c.assinatura?.data_inicio ? new Date(c.assinatura.data_inicio).toLocaleDateString('pt-PT') : '-'}</td></tr>
            <tr><th>Data de Vencimento:</th><td>${c.assinatura?.data_fim ? new Date(c.assinatura.data_fim).toLocaleDateString('pt-PT') : '-'}</td></tr>
            <tr><th>Capacidade Licenciada:</th><td>Até ${c.plano?.max_alunos || 5000} alunos matriculados e ${c.plano?.max_professores || 500} docentes</td></tr>
            <tr><th>Alunos Registados:</th><td>${c.estatisticas?.total_alunos ?? 0} alunos</td></tr>
            <tr><th>Corpo Docente Ativo:</th><td>${c.estatisticas?.total_professores ?? 0} professores</td></tr>
            <tr><th>Turmas Cadastradas:</th><td>${c.estatisticas?.total_turmas ?? 0} turmas ativas</td></tr>
          </table>
        </div>

        <div class="alert alert-light border small text-muted text-center py-2 mb-4">
          Extrato emitido aos <strong>${dataEmissao}</strong> | Assinado digitalmente pelo Engenheiro de Sistemas SuperAdmin
        </div>

        <div class="row text-center pt-4 border-top small">
          <div class="col-6">
            <p class="mb-0 border-top pt-2 mx-4 fw-bold">O Engenheiro do Sistema (SuperAdmin)</p>
            <small class="text-muted">mandamulefj@sigeima.com</small>
          </div>
          <div class="col-6">
            <p class="mb-0 border-top pt-2 mx-4 fw-bold">A Direcção da Escola</p>
            <small class="text-muted">${c.escola?.nome}</small>
          </div>
        </div>
      </div>
      <div class="d-flex justify-content-end gap-2 mt-3">
        <button class="btn btn-primary" onclick="window.print()"><i class="bi bi-printer me-1"></i> Imprimir Extrato</button>
      </div>
    `);
  } catch (err) {
    alert('Erro ao gerar extrato: ' + (err.message || 'Erro desconhecido'));
  }
}

// ==================== 8. ELIMINAR ESCOLA ====================
async function eliminarEscolaSuperAdmin(escolaId, nome, codigo = '') {
  const nomeLimpo = (nome || '').replace(/\\'/g, "'");
  const rotulo = codigo ? `[${escapeHtml(codigo)}] ${escapeHtml(nomeLimpo)}` : `[${escapeHtml(nomeLimpo)}]`;
  window._eliminarEscolaPendente = { escolaId, nome: nomeLimpo };
  // Confirmação reforçada: o nome da escola tem de ser digitado; o botão só activa quando coincide.
  abrirModal('Mover escola para a lixeira', `
    <div class="alert alert-danger small mb-3">
      <i class="bi bi-exclamation-octagon-fill me-1"></i>
      Vai mover <strong>${rotulo}</strong> para a lixeira. A escola fica <strong>oculta e bloqueada</strong>, mas os dados são mantidos e pode <strong>restaurá-la durante 30 dias</strong>. Só depois desse prazo pode ser apagada de vez. Fica registado na auditoria.
    </div>
    <label class="form-label small fw-semibold" for="inputConfirmarEliminarEscola">Para confirmar, digite o nome exacto da escola:</label>
    <div class="form-text mb-1 user-select-all fw-bold">${escapeHtml(nomeLimpo)}</div>
    <input type="text" id="inputConfirmarEliminarEscola" class="form-control" autocomplete="off" oninput="validarConfirmacaoEliminarEscola()">
    <div id="erroEliminarEscola" class="text-danger small mt-2" style="display:none" role="alert"></div>
    <div class="d-flex justify-content-end gap-2 mt-3">
      <button class="btn btn-outline-secondary" onclick="fecharModal()">Cancelar</button>
      <button class="btn btn-danger" id="btnConfirmarEliminarEscola" disabled onclick="confirmarEliminarEscolaSuperAdmin()"><i class="bi bi-trash me-1"></i>Mover para a lixeira</button>
    </div>`);
}

function validarConfirmacaoEliminarEscola() {
  const p = window._eliminarEscolaPendente;
  const digitado = (document.getElementById('inputConfirmarEliminarEscola')?.value || '').trim().toLowerCase();
  const btn = document.getElementById('btnConfirmarEliminarEscola');
  if (btn && p) btn.disabled = digitado !== p.nome.trim().toLowerCase();
}

async function confirmarEliminarEscolaSuperAdmin() {
  const p = window._eliminarEscolaPendente;
  const digitado = (document.getElementById('inputConfirmarEliminarEscola')?.value || '').trim();
  const erro = document.getElementById('erroEliminarEscola');
  if (!p || digitado.toLowerCase() !== p.nome.trim().toLowerCase()) return;
  try {
    const res = await apiFetch(`/api/v1/saas-admin/escolas/${p.escolaId}`, {
      method: 'DELETE',
      body: JSON.stringify({ confirmar_nome: digitado })
    });
    if (res && res.success) {
      window._eliminarEscolaPendente = null;
      fecharModal();
      mostrarNotificacao(res.message || 'Instituição eliminada com sucesso.', 'success');
      carregarPainelSaaS();
      if (typeof carregarEscolasSuperAdminSelect === 'function') carregarEscolasSuperAdminSelect();
    } else if (erro) {
      erro.textContent = (res && res.message) || 'Erro ao eliminar instituição.'; erro.style.display = '';
    }
  } catch (err) {
    if (erro) { erro.textContent = err.message || 'Erro ao eliminar escola'; erro.style.display = ''; }
  }
}
// ==================== 8b. LIXEIRA DE ESCOLAS (eliminação reversível) ====================
const RETENCAO_LIXEIRA_DIAS = 30;

async function abrirLixeiraEscolas() {
  abrirModal('Lixeira de escolas', '<div id="lixeiraEscolasConteudo" class="text-center text-muted py-3">A carregar...</div>');
  await carregarLixeiraEscolas();
}

async function carregarLixeiraEscolas() {
  const el = document.getElementById('lixeiraEscolasConteudo');
  if (!el) return;
  try {
    const res = await apiFetch('/api/v1/saas-admin/escolas?lixeira=1');
    const lista = res && res.success && Array.isArray(res.data) ? res.data : [];
    if (lista.length === 0) {
      el.innerHTML = '<div class="text-muted py-3">A lixeira está vazia.</div>';
      return;
    }
    el.className = '';
    el.innerHTML = `<p class="small text-muted">As escolas ficam ${RETENCAO_LIXEIRA_DIAS} dias na lixeira. Até lá podem ser restauradas; depois podem ser apagadas de vez.</p>
      <div class="table-responsive"><table class="table table-sm align-middle mb-0">
        <thead class="table-light"><tr><th>Escola</th><th>Eliminada</th><th>Prazo</th><th class="text-end">Acções</th></tr></thead>
        <tbody>${lista.map(e => {
          const quando = e.eliminada_em ? new Date(e.eliminada_em) : null;
          const restam = quando ? Math.ceil((quando.getTime() + RETENCAO_LIXEIRA_DIAS * 86400000 - Date.now()) / 86400000) : null;
          const podeApagar = restam !== null && restam <= 0;
          return `<tr>
            <td><strong>${escapeHtml(e.nome)}</strong><div class="small text-muted">${escapeHtml(e.codigo_escola || '')}</div></td>
            <td><small>${quando ? quando.toLocaleDateString('pt-PT') : '-'}<br>${escapeHtml(e.eliminada_por || '')}</small></td>
            <td><small>${podeApagar ? '<span class="text-danger">Pode ser apagada</span>' : `Restam ${restam} dia(s)`}</small></td>
            <td class="text-end">
              <button class="btn btn-outline-success btn-sm" data-id="${escapeHtml(e.id)}" onclick="restaurarEscolaSuperAdmin(this.dataset.id)"><i class="bi bi-arrow-counterclockwise me-1"></i>Restaurar</button>
              <button class="btn btn-outline-danger btn-sm" ${podeApagar ? '' : 'disabled title="Disponível após o período de retenção"'} data-id="${escapeHtml(e.id)}" data-nome="${escapeHtml(e.nome)}" onclick="apagarEscolaDefinitivo(this.dataset.id, this.dataset.nome)"><i class="bi bi-x-octagon me-1"></i>Apagar de vez</button>
            </td></tr>`;
        }).join('')}</tbody></table></div>`;
  } catch (err) {
    el.innerHTML = `<div class="text-danger py-3">${escapeHtml(err.message || 'Falha ao carregar a lixeira.')}</div>`;
  }
}

async function restaurarEscolaSuperAdmin(id) {
  if (!confirm('Restaurar esta escola? Volta ao estado que tinha antes de ser eliminada.')) return;
  try {
    const res = await apiFetch(`/api/v1/saas-admin/escolas/${encodeURIComponent(id)}/restaurar`, { method: 'POST' });
    mostrarNotificacao((res && res.message) || 'Operação concluída.', res && res.success ? 'success' : 'danger');
    await carregarLixeiraEscolas();
    carregarPainelSaaS();
  } catch (err) {
    mostrarNotificacao(err.message || 'Falha ao restaurar.', 'danger');
  }
}

async function apagarEscolaDefinitivo(id, nome) {
  const digitado = prompt(`APAGAR DE VEZ (irreversível): todos os dados da escola serão destruídos.\n\nPara confirmar, digite o nome exacto:\n${nome}`);
  if (digitado === null) return;
  try {
    const res = await apiFetch(`/api/v1/saas-admin/escolas/${encodeURIComponent(id)}/eliminar-definitivo`, {
      method: 'POST',
      body: JSON.stringify({ confirmar_nome: digitado.trim() })
    });
    mostrarNotificacao((res && res.message) || 'Operação concluída.', res && res.success ? 'success' : 'danger');
    await carregarLixeiraEscolas();
  } catch (err) {
    mostrarNotificacao(err.message || 'Falha ao apagar.', 'danger');
  }
}

window.abrirLixeiraEscolas = abrirLixeiraEscolas;
window.restaurarEscolaSuperAdmin = restaurarEscolaSuperAdmin;
window.apagarEscolaDefinitivo = apagarEscolaDefinitivo;
// ==================== 9. LOGÓTIPO SAAS CADASTRO ====================
function processarLogoCadastroLocal(input) {
  const file = input.files?.[0];
  if (!file) return;
  if (!file.type.startsWith('image/')) {
    alert('Por favor, seleccione um ficheiro de imagem válido.');
    return;
  }
  const reader = new FileReader();
  reader.onload = (e) => {
    const hidden = document.getElementById('cadEscolaLogoBase64');
    if (hidden) hidden.value = e.target.result;
  };
  reader.readAsDataURL(file);
}

function processarUploadLogoModal(input, hiddenInputId, previewImgId) {
  const file = input.files?.[0];
  if (!file) return;
  if (!file.type.startsWith('image/')) {
    alert('Por favor, seleccione um ficheiro de imagem válido (PNG, JPG, WebP).');
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    alert('A imagem seleccionada é muito pesada (máximo 5MB).');
    return;
  }
  const reader = new FileReader();
  reader.onload = (e) => {
    const dataUrl = e.target.result;
    const hidden = document.getElementById(hiddenInputId);
    if (hidden) hidden.value = dataUrl;
    const preview = document.getElementById(previewImgId);
    if (preview) preview.src = dataUrl;
  };
  reader.readAsDataURL(file);
}

async function executarCronVerificacaoManual() {
  try {
    const res = await apiFetch('/api/v1/saas-admin/verificar-expiracoes', { method: 'POST' });
    if (res && res.success) {
      alert(`Verificação de expiração executada com sucesso!\nProcessadas: ${res.data?.processadas ?? 0}\nExpiradas: ${res.data?.expiradas ?? 0}`);
      carregarPainelSaaS();
    } else {
      alert((res && res.message) || 'Erro ao executar verificação.');
    }
  } catch (err) {
    alert('Erro ao executar verificação de expiração: ' + (err.message || 'Erro de comunicação'));
  }
}

// ==================== BINDING GLOBAL PARA ACESSO IMEDIATO ====================
window.carregarPainelSaaS = carregarPainelSaaS;
window.alternarEscolaSuperAdmin = alternarEscolaSuperAdmin;
window.sairModoInspecaoSuperAdmin = sairModoInspecaoSuperAdmin;
window.toggleStatusEscola = toggleStatusEscola;
window.executarCronVerificacaoManual = executarCronVerificacaoManual;
window.modalCadastrarEscolaSuperAdmin = modalCadastrarEscolaSuperAdmin;
window.atualizarDistritosCadastroEscola = atualizarDistritosCadastroEscola;
window.atualizarPreviewModalCadastroEscola = atualizarPreviewModalCadastroEscola;
window.submeterCadastroEscolaSuperAdmin = submeterCadastroEscolaSuperAdmin;
window.modalEditarEscolaSuperAdmin = modalEditarEscolaSuperAdmin;
window.atualizarDistritosEdicaoEscola = atualizarDistritosEdicaoEscola;
window.descarregarExtratoEscolaSuperAdmin = descarregarExtratoEscolaSuperAdmin;
window.descarregarRelatorioCadastroEscola = descarregarRelatorioCadastroEscola;
window.eliminarEscolaSuperAdmin = eliminarEscolaSuperAdmin;
window.processarLogoCadastroLocal = processarLogoCadastroLocal;
window.processarUploadLogoModal = processarUploadLogoModal;

// Auto-disparo imediato e resiliente se a tabela estiver em estado de carregamento
if (typeof document !== 'undefined') {
  const elEscolas = document.getElementById('tabelaSaasEscolas');
  if (elEscolas && (elEscolas.innerHTML.includes('spinner-border') || elEscolas.innerHTML.includes('A carregar escolas'))) {
    setTimeout(() => { carregarPainelSaaS(); }, 50);
  }
}

