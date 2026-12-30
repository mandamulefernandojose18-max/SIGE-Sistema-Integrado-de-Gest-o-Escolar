/**
 * SIGEIMA - PAINEL-FINANCEIRO | Gestão de Mensalidades & Propinas
 * Ficheiro de código independente do menu: pagamentos.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 */
// ==================== 10. FINANCEIRO & MENSALIDADES ====================
async function carregarPagamentos(anoParam) {
  try {
    const ano = anoParam || state.anoLectivoVisualizacao || state.tenant?.ano_letivo_ativo || '2026';
    const queryAno = (ano && ano !== 'TODOS') ? `?ano_letivo=${encodeURIComponent(ano)}` : '';

    const [resP, resStats] = await Promise.all([
      apiFetch(`/api/v1/pagamentos${queryAno}`),
      apiFetch(`/api/v1/pagamentos/stats${queryAno}`)
    ]);

    window.anoPagamentosActual = ano;
    if (resStats.success) {
      const s = resStats.data;
      const def = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };
      def('finFaturadoCard', formatarMoeda(s.totalFaturado));
      def('finPagoCard', formatarMoeda(s.totalPago));
      def('finPagoQtd', `${s.qtdPagas || 0} cobranças liquidadas`);
      def('finPendenteCard', formatarMoeda(s.totalPendente));
      def('finPendenteQtd', `${s.qtdPendentes || 0} por vencer`);
      def('finAtrasadoCard', formatarMoeda(s.totalAtrasado));
      def('finAtrasadoQtd', `${s.qtdEmAtraso || 0} cobranças · ${s.alunosEmAtraso || 0} alunos`);
      def('finInadimplenciaCard', s.taxaInadimplencia + '%');
      def('finAdimplentesCard', s.percentualAdimplentes + '%');
    }

    if (resP.success) {
      window.listaUltimosPagamentos = resP.data || [];
      window._pagLimite = PAG_JANELA;
      pagamentosPrepararFiltros(window.listaUltimosPagamentos, true);   // inclui a referência acabada de gerar, se vier de lá
      renderizarTabelaPagamentos();
      carregarPlanosEscola();
    }
  } catch (err) {
    console.warn('[PAGAMENTOS] Falha ao carregar cobranças:', err);
    const tb = document.getElementById('tabelaPagamentos');
    if (tb) tb.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-danger"><i class="bi bi-exclamation-triangle me-1"></i>Não foi possível carregar as cobranças${err && err.message ? ': ' + escapeHtml(err.message) : ''}. <button class="btn btn-sm btn-outline-primary ms-2" onclick="carregarPagamentos(window.anoPagamentosActual)">Tentar de novo</button></td></tr>`;
  }
}

// Filtros compactos em cascata (Tipo → Referência, Classe → Turma), pesquisa e estado: ver app.js
function pagamentosFiltradosPorEstado() {
  return pagamentosAplicarFiltros(window.listaUltimosPagamentos || []);
}

function renderizarTabelaPagamentos() {
  const tbody = document.getElementById('tabelaPagamentos');
  if (!tbody) return;
  const lista = pagamentosFiltradosPorEstado();
  const limite = window._pagLimite || PAG_JANELA;
  const contador = document.getElementById('contagemPagamentos');
  if (contador) contador.textContent = `${lista.length} de ${(window.listaUltimosPagamentos || []).length} cobranças`;
  const t = calcularTotaisPagamentos(lista);
  const rodape = document.getElementById('rodapeTotaisPagamentos');
  if (rodape) {
    rodape.innerHTML = lista.length === 0 ? '' : `
      <tr class="table-light fw-bold"><td colspan="8">
        <div class="d-flex flex-wrap gap-4 justify-content-end">
          <span class="text-success"><i class="bi bi-check-circle-fill me-1"></i>Total pago: ${formatarMoeda(t.pago)}</span>
          <span class="text-warning"><i class="bi bi-clock-history me-1"></i>Pendente: ${formatarMoeda(t.pendente)}</span>
          <span class="text-danger"><i class="bi bi-exclamation-circle-fill me-1"></i>Em atraso: ${formatarMoeda(t.atraso)} (${t.qtdAtraso})</span>
        </div>
      </td></tr>`;
  }
  if (lista.length === 0) {
    const haDados = (window.listaUltimosPagamentos || []).length > 0;
    tbody.innerHTML = `<tr><td colspan="8" class="text-center py-4 text-muted"><i class="bi bi-info-circle me-1"></i>${haDados
      ? 'Nenhuma cobrança corresponde aos filtros escolhidos. <button class="btn btn-sm btn-outline-secondary ms-2" onclick="pagamentosLimparFiltros()">Limpar filtros</button>'
      : 'Sem cobranças registadas para o ano seleccionado.'}</td></tr>`;
    return;
  }
  {
      const maisLinhas = lista.length > limite
        ? `<tr><td colspan="8" class="text-center py-3"><button class="btn btn-outline-primary btn-sm" onclick="pagamentosMostrarMais()"><i class="bi bi-chevron-double-down me-1"></i>Mostrar mais (${Math.min(PAG_JANELA, lista.length - limite)} de ${lista.length - limite} restantes)</button></td></tr>` : '';
      tbody.innerHTML = lista.slice(0, limite).map(p => { const est = estadoEfectivoPagamento(p); const aberto = est === 'PENDENTE' || est === 'ATRASADO'; return `
        <tr>
          <td><strong>${escapeHtml(p.aluno?.nome || (p.aluno_nome || '-'))}</strong>${pagTurmaNomeDe(p) ? `<div class="small text-muted">${escapeHtml(pagClasseDe(p))} &bull; ${escapeHtml(pagTurmaNomeDe(p))}</div>` : ''}</td>
          <td>${escapeHtml(p.descricao)}</td>
          <td>
            ${p.plano ? `<span class="badge bg-primary bg-opacity-10 text-primary border border-primary"><i class="bi bi-tag me-1"></i>${escapeHtml(p.plano.nome)}</span>` : '<span class="text-muted small">Avulso</span>'}
          </td>
          <td><code>${escapeHtml(p.mes_referencia)}</code></td>
          <td><strong class="${est === 'ATRASADO' ? 'text-danger' : 'text-success'}">${formatarMoeda(p.valor)}</strong></td>
          <td>${new Date(p.data_vencimento).toLocaleDateString('pt-PT')}</td>
          <td>
            <span class="badge ${est === 'PAGO' ? 'bg-success' : est === 'ATRASADO' ? 'bg-danger' : 'bg-warning text-dark'}">
              ${est}
            </span>
            ${p.comunicado_em && p.status !== 'PAGO' ? `<div class="small text-primary fw-semibold mt-1"><i class="bi bi-hourglass-split me-1"></i>Comunicado pelo portal: ${escapeHtml(p.comunicado_metodo || '')}, ref. ${escapeHtml(p.comunicado_referencia || '')}. Confirme antes de liquidar.</div>` : ''}
          </td>
          <td class="text-end">
            <div class="btn-group btn-group-sm">
              ${aberto ? `
                <button class="btn btn-outline-success fw-semibold" onclick="modalLiquidarSaldoCarteira('${p.id}', ${p.valor}, '${(p.aluno?.nome || p.aluno_nome || '').replace(/'/g, "\\'")}', '${(p.descricao || '').replace(/'/g, "\\'")}')" title="Liquidar saldo com carteira móvel (M-Pesa / e-Mola)">
                  <i class="bi bi-wallet2 me-1"></i> Liquidar Saldo
                </button>
              ` : ''}
              <button class="btn btn-outline-primary" onclick="imprimirReciboPagamento('${p.id}')" title="${aberto ? 'Visualizar e imprimir a guia de cobrança' : 'Visualizar e imprimir o recibo'}">
                <i class="bi bi-receipt me-1"></i> ${aberto ? 'Guia' : 'Recibo'}
              </button>
              <button class="btn btn-primary" onclick="descarregarReciboPdf('${p.id}')" title="Descarregar Recibo Oficial em PDF">
                <i class="bi bi-file-earmark-pdf me-1"></i> PDF
              </button>
              <button class="btn btn-outline-primary" onclick="descarregarReciboDuplicado('${p.id}')" title="Recibo em Duplicado (2 vias na mesma página)" aria-label="Recibo em Duplicado">
                <i class="bi bi-files"></i>
              </button>
            </div>
          </td>
        </tr>
      `; }).join('') + maisLinhas;
  }
}

function modalLiquidarSaldoCarteira(id, valor, alunoNome, descricao) {
  const nomeSeguro = escapeHtml(alunoNome || 'Aluno');
  const descSegura = escapeHtml(descricao || 'Propina / Mensalidade');
  const valorFormatado = formatarMoeda(valor);

  abrirModal('Liquidar Saldo de Propina / Mensalidade', `
    <form id="formLiquidarSaldo" onsubmit="confirmarLiquidacaoSaldo(event, '${id}')">
      <div class="p-3 mb-3 bg-light rounded border">
        <div class="d-flex justify-content-between align-items-center mb-1">
          <span class="text-muted small text-uppercase fw-semibold">Aluno</span>
          <strong class="text-dark">${nomeSeguro}</strong>
        </div>
        <div class="d-flex justify-content-between align-items-center mb-1">
          <span class="text-muted small text-uppercase fw-semibold">Cobrança</span>
          <span>${descSegura}</span>
        </div>
        <div class="d-flex justify-content-between align-items-center">
          <span class="text-muted small text-uppercase fw-semibold">Saldo a Liquidar</span>
          <strong class="text-success fs-5">${valorFormatado}</strong>
        </div>
      </div>

      <div class="mb-3">
        <label class="form-label small fw-semibold">Método de Liquidação *</label>
        <select id="liqMetodo" class="form-select" required onchange="aoMudarMetodoLiquidacao()">
          <option value="" selected disabled>— Seleccione a forma de pagamento —</option>
          <option value="MPESA">🔴 M-Pesa (Vodacom)</option>
          <option value="EMOLA">🟡 e-Mola (Movitel)</option>
          <option value="POS">💳 POS / Cartão Bancário</option>
          <option value="TRANSFERENCIA">🏦 Transferência Bancária / Depósito</option>
          <option value="NUMERARIO">💵 Numerário</option>
        </select>
      </div>

      <div id="boxCamposCarteiraMovel" class="p-3 mb-3 rounded border border-warning bg-warning bg-opacity-10" style="display:none">
        <div class="d-flex align-items-center gap-2 mb-2">
          <i class="bi bi-phone-fill text-warning fs-5"></i>
          <strong class="small text-dark" id="liqCarteiraLabel">Carteira Móvel M-Pesa (Vodacom)</strong>
        </div>
        <div class="row g-2">
          <div class="col-sm-6">
            <label class="form-label small fw-semibold">Número de Carteira Móvel (+258)</label>
            <input type="tel" id="liqTelefone" class="form-control" placeholder="Ex: 84XXXXXXX ou 85XXXXXXX" maxlength="15">
          </div>
          <div class="col-sm-6">
            <label class="form-label small fw-semibold">Código / Referência da Transacção</label>
            <input type="text" id="liqReferencia" class="form-control" placeholder="Ex: MP261017.0001">
          </div>
        </div>
        <small class="text-muted d-block mt-2">
          <i class="bi bi-info-circle me-1"></i>Introduza o código da transacção recebido por SMS na carteira móvel para conciliação automática.
        </small>
      </div>

      <div class="mb-3">
        <label class="form-label small fw-semibold">Valor Liquidado em Meticais (MZN) *</label>
        <input type="number" step="0.01" min="0.01" id="liqValorPago" class="form-control fw-bold" value="${Number(valor)}" required>
      </div>

      <div class="d-flex justify-content-end gap-2 pt-2 border-top">
        <button type="button" class="btn btn-secondary" onclick="fecharModal()">Cancelar</button>
        <button type="submit" id="btnConfirmarLiq" class="btn btn-success fw-bold">
          <i class="bi bi-check-circle me-1"></i> Confirmar Liquidação de Saldo
        </button>
      </div>
    </form>
  `);
  sigeRestringirFormas('liqMetodo');
}

function aoMudarMetodoLiquidacao() {
  const met = document.getElementById('liqMetodo')?.value;
  const box = document.getElementById('boxCamposCarteiraMovel');
  const lbl = document.getElementById('liqCarteiraLabel');
  const tel = document.getElementById('liqTelefone');
  if (!box) return;

  if (met === 'MPESA') {
    box.style.display = 'block';
    if (lbl) lbl.textContent = 'Carteira Móvel M-Pesa (Vodacom)';
    if (tel) tel.placeholder = 'Ex: 84XXXXXXX ou 85XXXXXXX';
  } else if (met === 'EMOLA') {
    box.style.display = 'block';
    if (lbl) lbl.textContent = 'Carteira Móvel e-Mola (Movitel)';
    if (tel) tel.placeholder = 'Ex: 86XXXXXXX, 87XXXXXXX ou 88XXXXXXX';
  } else {
    box.style.display = 'none';
  }
}

async function confirmarLiquidacaoSaldo(event, id) {
  event.preventDefault();
  const btn = document.getElementById('btnConfirmarLiq');
  if (btn) btn.disabled = true;

  try {
    const metodo = document.getElementById('liqMetodo')?.value || '';
    if (!metodo) { mostrarNotificacao('Seleccione a forma de pagamento.', 'warning'); return; }
    const valorPago = Number(document.getElementById('liqValorPago')?.value || 0);
    const telefone = document.getElementById('liqTelefone')?.value?.trim() || '';
    const referencia = document.getElementById('liqReferencia')?.value?.trim() || '';

    const res = await apiFetch(`/api/v1/pagamentos/${id}/liquidar`, {
      method: 'POST',
      body: JSON.stringify({
        valor_pago: valorPago,
        metodo_pagamento: metodo,
        telefone: telefone,
        referencia: referencia
      })
    });

    if (res && res.success) {
      fecharModal();
      mostrarNotificacao(res.message || 'Pagamento liquidado com sucesso!', 'success');
      await carregarPagamentos();
      await abrirModalReciboPagamento(id);
    } else {
      mostrarNotificacao(res?.message || 'Falha ao liquidar pagamento.', 'danger');
    }
  } catch (err) {
    mostrarNotificacao('Erro ao liquidar pagamento: ' + (err.message || ''), 'danger');
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function liquidarPagamento(id, valor) {
  return modalLiquidarSaldoCarteira(id, valor, '', '');
}

async function modalNovoPagamento() {
  const [alunosRes, planosRes] = await Promise.all([
    apiFetch('/api/v1/alunos'),
    apiFetch('/api/v1/pagamentos/planos-escola?ativo=true')
  ]);

  const optAlunos = (alunosRes.data || []).map(a => `<option value="${a.id}">${a.nome} (${a.matricula})</option>`).join('');
  const planos = (planosRes.data || []);
  const optPlanos = `<option value="">-- Personalizado / Sem Plano Vinculado --</option>` +
    planos.map(p => `<option value="${p.id}" data-valor="${p.valor}" data-nome="${p.nome}" data-dia="${p.dia_vencimento_padrao}">${p.nome} (${formatarMoeda(p.valor)})</option>`).join('');

  abrirModal('Lançar Cobrança Individual de Mensalidade', `
    <form id="formModalPag">
      <div class="mb-3">
        <label class="form-label small fw-semibold">Aluno *</label>
        <select id="mpagAluno" class="form-select" required>${optAlunos}</select>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Plano de Propinas da Escola (Opcional)</label>
        <select id="mpagPlano" class="form-select">${optPlanos}</select>
        <small class="text-muted">Seleccione um plano criado por esta escola para preenchimento automático.</small>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Descrição *</label>
        <input type="text" id="mpagDesc" class="form-control" value="" required>
      </div>
      <div class="row g-2 mb-3">
        <div class="col-6">
          <label class="form-label small fw-semibold">Mês Ref. *</label>
          <input type="text" id="mpagMes" class="form-control" value="" required>
        </div>
        <div class="col-6">
          <label class="form-label small fw-semibold">Valor em Meticais (MZN) *</label>
          <input type="number" id="mpagValor" class="form-control" value="" required>
        </div>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Data de Vencimento *</label>
        <input type="date" id="mpagVenc" class="form-control" required>
      </div>
      <button type="submit" class="btn btn-primary w-100">Gerar Cobrança</button>
    </form>
  `);

  const selPlano = document.getElementById('mpagPlano');
  if (selPlano) {
    selPlano.addEventListener('change', () => {
      const opt = selPlano.options[selPlano.selectedIndex];
      if (opt && opt.value) {
        document.getElementById('mpagDesc').value = opt.getAttribute('data-nome') || '';
        document.getElementById('mpagValor').value = opt.getAttribute('data-valor') || '';
        const dia = opt.getAttribute('data-dia') || '10';
        const hoje = new Date();
        const ano = hoje.getFullYear();
        const mes = String(hoje.getMonth() + 1).padStart(2, '0');
        document.getElementById('mpagVenc').value = `${ano}-${mes}-${String(dia).padStart(2, '0')}`;
      }
    });
  }

  document.getElementById('formModalPag').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const alunoId = document.getElementById('mpagAluno').value;
      const mesRef = document.getElementById('mpagMes').value.trim();
      const planoId = document.getElementById('mpagPlano').value || null;

      // Verificação preventiva local se a fatura já existe no sistema para este mês
      if (window.listaUltimosPagamentos && window.listaUltimosPagamentos.some(p => {
        const pAlunoId = p.aluno?.id || p.aluno_id || (typeof p.aluno === 'string' ? p.aluno : null);
        return String(pAlunoId) === String(alunoId) && String(p.mes_referencia).trim() === mesRef && p.status !== 'CANCELADO';
      })) {
        mostrarAlerta('A factura já foi gerada no sistema.', 'warning', 'Aviso');
        return;
      }

      const res = await apiFetch('/api/v1/pagamentos', {
        method: 'POST',
        body: JSON.stringify({
          aluno_id: alunoId,
          plano_pagamento_id: planoId,
          descricao: document.getElementById('mpagDesc').value,
          mes_referencia: mesRef,
          valor: Number(document.getElementById('mpagValor').value),
          data_vencimento: document.getElementById('mpagVenc').value
        })
      });
      if (res.success) {
        mostrarNotificacao('Cobrança gerada com sucesso!', 'success');
        fecharModal();
        carregarPagamentos();
      }
    } catch (err) {
      const msg = err.message || 'Erro ao criar cobrança';
      mostrarAlerta(msg, 'warning', 'Aviso');
    }
  });
}

async function modalGerarMensalidadesTurma() {
  const [turmasRes, planosRes] = await Promise.all([
    apiFetch('/api/v1/escola-admin/turmas'),
    apiFetch('/api/v1/pagamentos/planos-escola?ativo=true')
  ]);

  const optTurmas = (turmasRes.data || []).map(t => `<option value="${t.id}">${t.nome}</option>`).join('');
  const planos = (planosRes.data || []);
  const optPlanos = `<option value="">-- Personalizado / Sem Plano Vinculado --</option>` +
    planos.map(p => `<option value="${p.id}" data-valor="${p.valor}" data-nome="${p.nome}" data-dia="${p.dia_vencimento_padrao}">${p.nome} (${formatarMoeda(p.valor)})</option>`).join('');

  abrirModal('Gerar Mensalidades em Lote para a Turma', `
    <form id="formModalLotePag">
      <div class="mb-3">
        <label class="form-label small fw-semibold">Turma *</label>
        <select id="mlotTurma" class="form-select" required>${optTurmas}</select>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Plano de Propinas da Escola (Opcional)</label>
        <select id="mlotPlano" class="form-select">${optPlanos}</select>
        <small class="text-muted">Seleccione um plano criado por esta escola para preenchimento automático.</small>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Descrição da Cobrança *</label>
        <input type="text" id="mlotDesc" class="form-control" value="" required>
      </div>
      <div class="row g-2 mb-3">
        <div class="col-6">
          <label class="form-label small fw-semibold">Mês Ref. (AAAA-MM) *</label>
          <input type="month" id="mlotMes" class="form-control" value="" required>
        </div>
        <div class="col-6">
          <label class="form-label small fw-semibold">Valor da Propina (MZN) *</label>
          <input type="number" id="mlotValor" class="form-control" value="" required>
        </div>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Data de Vencimento *</label>
        <input type="date" id="mlotVenc" class="form-control" required>
      </div>
      <button type="submit" class="btn btn-primary w-100">Gerar Mensalidades para Todos os Alunos</button>
    </form>
  `);

  const selPlano = document.getElementById('mlotPlano');
  if (selPlano) {
    selPlano.addEventListener('change', () => {
      const opt = selPlano.options[selPlano.selectedIndex];
      if (opt && opt.value) {
        document.getElementById('mlotValor').value = opt.getAttribute('data-valor') || '';
        const nomePlano = opt.getAttribute('data-nome') || '';
        const mesRef = document.getElementById('mlotMes').value || '';
        document.getElementById('mlotDesc').value = `${nomePlano} - ${mesRef}`;
        const dia = opt.getAttribute('data-dia') || '10';
        const hoje = new Date();
        const ano = hoje.getFullYear();
        const mes = String(hoje.getMonth() + 1).padStart(2, '0');
        document.getElementById('mlotVenc').value = `${ano}-${mes}-${String(dia).padStart(2, '0')}`;
      }
    });
  }

  document.getElementById('formModalLotePag').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const turmaId = document.getElementById('mlotTurma').value;
      const mesRef = document.getElementById('mlotMes').value.trim();
      const planoId = document.getElementById('mlotPlano').value || null;

      const res = await apiFetch('/api/v1/pagamentos/gerar-turma', {
        method: 'POST',
        timeout: 180000,
        body: JSON.stringify({
          turma_id: turmaId,
          plano_id: planoId,
          mes_referencia: mesRef,
          valor: Number(document.getElementById('mlotValor').value),
          data_vencimento: document.getElementById('mlotVenc').value,
          descricao: document.getElementById('mlotDesc').value
        })
      });
      if (res.success) {
        const msg = res.message || 'Mensalidades geradas com sucesso para a turma!';
        mostrarNotificacao(msg, 'success');
        fecharModal();
        carregarPagamentos();
      }
    } catch (err) {
      const msg = err.message || 'Erro ao gerar cobranças';
      mostrarAlerta(msg, 'warning', 'Aviso');
    }
  });
}

// ==================== GESTÃO DE PLANOS PRÓPRIOS DA ESCOLA ====================
async function carregarPlanosEscola() {
  const tbody = document.getElementById('tabelaPlanosEscola');
  if (!tbody) return;
  try {
    const res = await apiFetch('/api/v1/pagamentos/planos-escola');
    if (res && res.success && Array.isArray(res.data)) {
      window.listaPlanosEscola = res.data;
      if (res.data.length === 0) {
        tbody.innerHTML = `
          <tr>
            <td colspan="7" class="text-center py-4 text-muted">
              <i class="bi bi-info-circle me-1"></i>Nenhum plano ou emolumento criado ainda por esta instituição.
              <br><small>Clique em <strong>Novo Plano Escolar</strong> para definir a tabela oficial de propinas e taxas da escola.</small>
            </td>
          </tr>
        `;
        return;
      }

      tbody.innerHTML = res.data.map(plano => `
        <tr>
          <td>
            <strong>${plano.nome}</strong>
            ${plano.descricao ? `<br><small class="text-muted">${plano.descricao}</small>` : ''}
          </td>
          <td>
            <span class="badge bg-info bg-opacity-10 text-info border border-info">
              ${plano.periodicidade_display || plano.periodicidade}
            </span>
          </td>
          <td><strong class="text-success">${formatarMoeda(plano.valor)}</strong></td>
          <td>Dia <strong>${plano.dia_vencimento_padrao}</strong></td>
          <td><span class="badge bg-secondary">${plano.total_faturas || 0} faturas</span></td>
          <td>
            <span class="badge ${plano.ativo ? 'bg-success' : 'bg-secondary'}">
              ${plano.ativo ? 'Activo' : 'Inactivo'}
            </span>
          </td>
          <td class="text-end">
            <div class="btn-group btn-group-sm">
              <button class="btn btn-outline-primary btn-sm" onclick="modalEditarPlanoEscola('${plano.id}')" title="Editar Plano">
                <i class="bi bi-pencil me-1"></i> Editar
              </button>
              <button class="btn btn-outline-${plano.ativo ? 'danger' : 'success'} btn-sm" onclick="toggleStatusPlanoEscola('${plano.id}', ${plano.ativo})" title="${plano.ativo ? 'Desactivar' : 'Activar'}">
                <i class="bi bi-${plano.ativo ? 'slash-circle' : 'check-circle'} me-1"></i> ${plano.ativo ? 'Desactivar' : 'Activar'}
              </button>
            </div>
          </td>
        </tr>
      `).join('');
    }
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="7" class="text-center text-danger py-4">Erro ao carregar planos de pagamento: ${err.message || ''}</td></tr>`;
  }
}

async function modalNovoPlanoEscola() {
  abrirModal('Novo Plano de Propinas / Taxa da Escola', `
    <form id="formModalPlanoEscola">
      <div class="mb-3">
        <label class="form-label small fw-semibold">Nome do Plano / Emolumento *</label>
        <input type="text" id="planoNome" class="form-control" placeholder="ex: Propina Regular 10ª Classe, Taxa de Matrícula" required>
      </div>
      <div class="row g-2 mb-3">
        <div class="col-6">
          <label class="form-label small fw-semibold">Valor em Meticais (MZN) *</label>
          <input type="number" id="planoValor" class="form-control" min="0" step="0.01" placeholder="2500" required>
        </div>
        <div class="col-6">
          <label class="form-label small fw-semibold">Periodicidade *</label>
          <select id="planoPeriodicidade" class="form-select" required>
            <option value="MENSAL" selected>Mensal</option>
            <option value="TRIMESTRAL">Trimestral</option>
            <option value="SEMESTRAL">Semestral</option>
            <option value="ANUAL">Anual</option>
            <option value="UNICA">Taxa Única / Emolumento</option>
          </select>
        </div>
      </div>
      <div class="row g-2 mb-3">
        <div class="col-6">
          <label class="form-label small fw-semibold">Dia de Vencimento Padrão *</label>
          <input type="number" id="planoDiaVenc" class="form-control" min="1" max="31" value="" required>
        </div>
        <div class="col-6">
          <label class="form-label small fw-semibold">Multa por Atraso (%)</label>
          <input type="number" id="planoMulta" class="form-control" min="0" step="0.01" value="">
        </div>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Descrição / Observações</label>
        <textarea id="planoDescricao" class="form-control" rows="2" placeholder="Informações adicionais aplicáveis a esta propina ou taxa"></textarea>
      </div>
      <button type="submit" class="btn btn-primary w-100">Criar Plano de Propinas</button>
    </form>
  `);

  document.getElementById('formModalPlanoEscola').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const payload = {
        nome: document.getElementById('planoNome').value.trim(),
        valor: Number(document.getElementById('planoValor').value),
        periodicidade: document.getElementById('planoPeriodicidade').value,
        dia_vencimento_padrao: Number(document.getElementById('planoDiaVenc').value),
        multa_atraso_percentual: Number(document.getElementById('planoMulta').value || 0),
        descricao: document.getElementById('planoDescricao').value.trim(),
      };
      const res = await apiFetch('/api/v1/pagamentos/planos-escola', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      if (res.success) {
        mostrarNotificacao('Plano de pagamento escolar criado com sucesso!', 'success');
        fecharModal();
        await carregarPlanosEscola();
      }
    } catch (err) {
      mostrarAlerta(err.message || 'Erro ao criar plano', 'danger', 'Erro');
    }
  });
}

async function modalEditarPlanoEscola(planoId) {
  const plano = (window.listaPlanosEscola || []).find(p => String(p.id) === String(planoId));
  if (!plano) return;

  abrirModal('Editar Plano de Propinas da Escola', `
    <form id="formModalEditPlanoEscola">
      <div class="mb-3">
        <label class="form-label small fw-semibold">Nome do Plano / Emolumento *</label>
        <input type="text" id="editPlanoNome" class="form-control" value="${plano.nome}" required>
      </div>
      <div class="row g-2 mb-3">
        <div class="col-6">
          <label class="form-label small fw-semibold">Valor em Meticais (MZN) *</label>
          <input type="number" id="editPlanoValor" class="form-control" min="0" step="0.01" value="${plano.valor}" required>
        </div>
        <div class="col-6">
          <label class="form-label small fw-semibold">Periodicidade *</label>
          <select id="editPlanoPeriodicidade" class="form-select" required>
            <option value="MENSAL" ${plano.periodicidade === 'MENSAL' ? 'selected' : ''}>Mensal</option>
            <option value="TRIMESTRAL" ${plano.periodicidade === 'TRIMESTRAL' ? 'selected' : ''}>Trimestral</option>
            <option value="SEMESTRAL" ${plano.periodicidade === 'SEMESTRAL' ? 'selected' : ''}>Semestral</option>
            <option value="ANUAL" ${plano.periodicidade === 'ANUAL' ? 'selected' : ''}>Anual</option>
            <option value="UNICA" ${plano.periodicidade === 'UNICA' ? 'selected' : ''}>Taxa Única / Emolumento</option>
          </select>
        </div>
      </div>
      <div class="row g-2 mb-3">
        <div class="col-6">
          <label class="form-label small fw-semibold">Dia de Vencimento Padrão *</label>
          <input type="number" id="editPlanoDiaVenc" class="form-control" min="1" max="31" value="${plano.dia_vencimento_padrao || 10}" required>
        </div>
        <div class="col-6">
          <label class="form-label small fw-semibold">Multa por Atraso (%)</label>
          <input type="number" id="editPlanoMulta" class="form-control" min="0" step="0.01" value="${plano.multa_atraso_percentual || 0}">
        </div>
      </div>
      <div class="mb-3">
        <label class="form-label small fw-semibold">Descrição / Observações</label>
        <textarea id="editPlanoDescricao" class="form-control" rows="2">${plano.descricao || ''}</textarea>
      </div>
      <button type="submit" class="btn btn-primary w-100">Guardar Alterações</button>
    </form>
  `);

  document.getElementById('formModalEditPlanoEscola').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const payload = {
        nome: document.getElementById('editPlanoNome').value.trim(),
        valor: Number(document.getElementById('editPlanoValor').value),
        periodicidade: document.getElementById('editPlanoPeriodicidade').value,
        dia_vencimento_padrao: Number(document.getElementById('editPlanoDiaVenc').value),
        multa_atraso_percentual: Number(document.getElementById('editPlanoMulta').value || 0),
        descricao: document.getElementById('editPlanoDescricao').value.trim(),
      };
      const res = await apiFetch(`/api/v1/pagamentos/planos-escola/${planoId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload)
      });
      if (res.success) {
        mostrarNotificacao('Plano actualizado com sucesso!', 'success');
        fecharModal();
        await carregarPlanosEscola();
      }
    } catch (err) {
      mostrarAlerta(err.message || 'Erro ao actualizar plano', 'danger', 'Erro');
    }
  });
}

async function toggleStatusPlanoEscola(planoId, estadoAtual) {
  const novoEstado = !estadoAtual;
  const acaoTexto = novoEstado ? 'activar' : 'desactivar';
  if (!confirm(`Tem a certeza que deseja ${acaoTexto} este plano de pagamento escolar?`)) return;

  try {
    const res = await apiFetch(`/api/v1/pagamentos/planos-escola/${planoId}`, {
      method: 'PATCH',
      body: JSON.stringify({ ativo: novoEstado })
    });
    if (res.success) {
      mostrarNotificacao(`Plano ${novoEstado ? 'activado' : 'desactivado'} com sucesso!`, 'success');
      await carregarPlanosEscola();
    }
  } catch (err) {
    mostrarAlerta(err.message || 'Erro ao alterar estado do plano', 'danger', 'Erro');
  }
}

// abrirModalReciboPagamento: usa-se a versao do js/app.js.

// imprimirElementoRecibo: usa-se a versao do js/app.js.

function imprimirReciboPagamento(pagamentoId) {
  abrirModalReciboPagamento(pagamentoId);
}

async function descarregarReciboPdf(pagamentoId) {
  try {
    mostrarNotificacao('A emitir e descarregar recibo oficial em PDF (PDFKit)...', 'info');
    await downloadFicheiroBinario(`/api/v1/impressao/recibo/${pagamentoId}/pdf`, `Recibo_${pagamentoId}.pdf`);
    mostrarNotificacao('Recibo oficial descarregado com sucesso!', 'success');
  } catch (err) {
    alert('Erro ao descarregar recibo em PDF: ' + (err.message || ''));
  }
}

