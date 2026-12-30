/**
 * SIGEIMA - PAINEL-ALUNO | As Minhas Propinas & Mensalidades
 * Ficheiro de código independente do menu: aluno-pagamentos.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 */
async function carregarAlunoPagamentos(anoFiltro) {
  try {
    const ano = anoFiltro || state.anosPorView?.['aluno-pagamentos'] || state.anoLectivoVisualizacao || '';
    const url = ano ? `/api/v1/alunos/me/pagamentos?ano=${encodeURIComponent(ano)}` : '/api/v1/alunos/me/pagamentos';
    const res = await apiFetch(url);
    if (res.success && Array.isArray(res.data)) {
      const pagamentos = res.data;
      window.listaAlunoPagamentos = pagamentos;
      window.contasEscolaAluno = res.contas_escola || null;
      document.getElementById('btnContasEscolaAluno')?.classList.toggle('d-none', !contasEscolaAlunoHtml());

      const t = calcularTotaisPagamentos(pagamentos);
      const totalPago = t.pago;
      const totalPendente = t.pendente;
      const totalAtraso = t.atraso;
      const temAtrasado = t.qtdAtraso > 0;
      const totalEmAberto = t.emAberto;

      const elPago = document.getElementById('alunoTotalPagoCard');
      if (elPago) elPago.innerHTML = formatarMoeda(totalPago);

      const elPendente = document.getElementById('alunoTotalPendenteCard');
      if (elPendente) elPendente.innerHTML = formatarMoeda(totalPendente);

      const elAtraso = document.getElementById('alunoTotalAtrasoCard');
      if (elAtraso) elAtraso.innerHTML = formatarMoeda(totalAtraso);
      const elAtrasoQtd = document.getElementById('alunoTotalAtrasoQtd');
      if (elAtrasoQtd) elAtrasoQtd.textContent = `${t.qtdAtraso} ${t.qtdAtraso === 1 ? 'mensalidade vencida' : 'mensalidades vencidas'}`;

      const elSituacao = document.getElementById('alunoSituacaoPropinaCard');
      if (elSituacao) {
        if (totalEmAberto === 0) {
          elSituacao.textContent = 'Regularizado';
          elSituacao.className = 'fw-bold mb-0 text-success';
        } else if (temAtrasado) {
          elSituacao.textContent = 'Em Atraso';
          elSituacao.className = 'fw-bold mb-0 text-danger';
        } else {
          elSituacao.textContent = 'Pendente';
          elSituacao.className = 'fw-bold mb-0 text-warning';
        }
      }

      const tbody = document.getElementById('tabelaAlunoPagamentosCorpo');
      if (tbody) {
        if (pagamentos.length === 0) {
          tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4"><i class="bi bi-info-circle me-1"></i>Nenhuma mensalidade lançada até ao momento.</td></tr>`;
        } else {
          tbody.innerHTML = pagamentos.map(p => `
            <tr>
              <td><strong>${escapeHtml(p.descricao || 'Mensalidade Escolar')}</strong></td>
              <td><code>${escapeHtml(p.mes_referencia || '-')}</code></td>
              <td><strong class="text-success">${formatarMoeda(p.valor || 0)}</strong></td>
              <td>${p.data_vencimento ? new Date(p.data_vencimento).toLocaleDateString('pt-PT') : '-'}</td>
              <td>
                <span class="badge ${estadoEfectivoPagamento(p) === 'PAGO' ? 'bg-success' : estadoEfectivoPagamento(p) === 'ATRASADO' ? 'bg-danger' : 'bg-warning text-dark'}">
                  ${escapeHtml(estadoEfectivoPagamento(p))}
                </span>
                ${p.comunicado_em && p.status !== 'PAGO' ? `<div class="small text-primary fw-semibold mt-1"><i class="bi bi-hourglass-split me-1"></i>Aguarda confirmação da escola (ref. ${escapeHtml(p.comunicado_referencia || '')})</div>` : ''}
              </td>
              <td class="text-end">
                <div class="d-inline-flex gap-1 align-items-center justify-content-end">
                  ${p.status !== 'PAGO' && p.status !== 'CANCELADO' ? `
                    <button class="btn btn-sm btn-success fw-bold shadow-sm d-inline-flex align-items-center gap-1" data-descricao="${escapeHtml(p.descricao || 'Mensalidade Escolar')}" data-mes="${escapeHtml(p.mes_referencia || '')}" onclick="modalPagarSaldoCarteiraAluno('${p.id}', ${Number(p.valor) || 0}, this.dataset.descricao, this.dataset.mes)" title="Comunicar à escola um pagamento feito por M-Pesa ou e-Mola">
                      <i class="bi bi-phone-fill"></i> <span>${p.comunicado_em ? 'Corrigir referência' : 'Comunicar pagamento'}</span>
                    </button>
                  ` : ''}
                  <div class="btn-group btn-group-sm ${p.status === 'CANCELADO' ? 'd-none' : ''}">
                    <button class="btn ${p.status === 'PAGO' ? 'btn-outline-primary' : 'btn-outline-secondary'}" onclick="imprimirReciboPagamento('${p.id}')" title="Visualizar e Imprimir Recibo ${p.status === 'PAGO' ? '(Pago)' : '(Não Pago)'}">
                      <i class="bi bi-printer me-1"></i> Imprimir
                    </button>
                    <button class="btn ${p.status === 'PAGO' ? 'btn-primary' : 'btn-outline-danger'}" data-portal-pdf="RECIBOS" onclick="descarregarReciboPdf('${p.id}')" title="Descarregar Recibo Oficial em PDF ${p.status === 'PAGO' ? '(Pago)' : '(Não Pago)'}">
                      <i class="bi bi-file-earmark-pdf me-1"></i> PDF
                    </button>
                  </div>
                </div>
              </td>
            </tr>
          `).join('');
        }
      }
    }
  } catch (err) {
    console.warn('Erro ao carregar pagamentos do aluno:', err);
  }
}

// Só o que a escola cadastrou; sem contas não se mostra nada
function contasEscolaAlunoHtml() {
  const c = window.contasEscolaAluno || {};
  const linha = (rotulo, dados) => `<div class="d-flex justify-content-between gap-3 small mb-1"><span class="text-muted fw-semibold">${rotulo}</span><span class="text-end">${dados}</span></div>`;
  const linhas = [];
  if (c.numerario_aceita) linhas.push(linha('Numerário', escapeHtml(c.numerario_local || 'Aceite')));
  if (c.pos_aceita) linhas.push(linha('Cartão (POS)', 'Aceite'));
  if (c.mpesa_numero) linhas.push(linha('M-Pesa', `<strong>${escapeHtml(c.mpesa_numero)}</strong> · ${escapeHtml(c.mpesa_titular || '')}`));
  if (c.emola_numero) linhas.push(linha('e-Mola', `<strong>${escapeHtml(c.emola_numero)}</strong> · ${escapeHtml(c.emola_titular || '')}`));
  (c.bancos || []).forEach(b => linhas.push(linha(escapeHtml(b.banco),
    [b.conta && `Conta <strong>${escapeHtml(b.conta)}</strong>`, b.nib && `NIB <strong>${escapeHtml(b.nib)}</strong>`, escapeHtml(b.titular || '')].filter(Boolean).join(' · '))));
  return linhas.length ? `<div class="p-3 mb-3 rounded border">${linhas.join('')}</div>` : '';
}

function modalContasEscolaAluno() {
  abrirModal('Contas de Pagamento da Escola', contasEscolaAlunoHtml());
}

function opcoesCarteiraAluno() {
  const c = window.contasEscolaAluno || {};
  const todas = [['MPESA', c.mpesa_numero, '🔴 M-Pesa (Vodacom - 84 / 85)'], ['EMOLA', c.emola_numero, '🟡 e-Mola (Movitel - 86 / 87 / 88)']];
  return todas.filter(o => o[1]).map(o => `<option value="${o[0]}">${o[2]}</option>`).join('');
}

function modalPagarSaldoCarteiraAluno(id, valor, descricao, mesRef) {
  const descSegura = escapeHtml(descricao || 'Mensalidade Escolar');
  const valorFormatado = formatarMoeda(valor);

  abrirModal('Comunicar Pagamento por Carteira Móvel', `
    <form id="formPagarSaldoAluno" onsubmit="confirmarPagamentoSaldoAluno(event, '${id}')">
      <div class="p-3 mb-3 bg-light rounded border">
        <div class="d-flex justify-content-between align-items-center mb-1">
          <span class="text-muted small text-uppercase fw-semibold">Cobrança</span>
          <strong class="text-dark">${descSegura} ${mesRef ? `(${mesRef})` : ''}</strong>
        </div>
        <div class="d-flex justify-content-between align-items-center">
          <span class="text-muted small text-uppercase fw-semibold">Valor em Dívida</span>
          <strong class="text-success fs-5">${valorFormatado}</strong>
        </div>
      </div>

      ${contasEscolaAlunoHtml()}

      <div class="mb-3">
        <label class="form-label small fw-semibold">Seleccione a Carteira Móvel *</label>
        <select id="alunoLiqMetodo" class="form-select" required onchange="aoMudarCarteiraAluno()" ${opcoesCarteiraAluno() ? '' : 'disabled'}>
          <option value="" selected disabled>${opcoesCarteiraAluno() ? '— Seleccione a carteira que usou —' : 'Aguarde o cadastro das contas pela escola'}</option>
          ${opcoesCarteiraAluno()}
        </select>
        ${opcoesCarteiraAluno() || !window.sigeAvisosSector ? '' : `<div class="mt-1">${window.sigeAvisosSector.botaoHtml('contas_pagamento')}</div>`}
      </div>

      <div class="p-3 mb-3 rounded border border-success bg-success bg-opacity-10">
        <div class="d-flex align-items-center gap-2 mb-2">
          <i class="bi bi-phone-fill text-success fs-5"></i>
          <strong class="small text-dark" id="alunoCarteiraTitulo">Pagamento M-Pesa (Vodacom)</strong>
        </div>
        <div class="row g-2">
          <div class="col-sm-6">
            <label class="form-label small fw-semibold">Número do Telemóvel (+258) *</label>
            <input type="tel" id="alunoLiqTelefone" class="form-control" placeholder="Ex: 84XXXXXXX ou 85XXXXXXX" maxlength="15" required>
          </div>
          <div class="col-sm-6">
            <label class="form-label small fw-semibold">Código / Referência da Transacção *</label>
            <input type="text" id="alunoLiqReferencia" class="form-control" placeholder="Ex: MP261017.0001" maxlength="100" required>
          </div>
        </div>
        <small class="text-muted d-block mt-2">
          <i class="bi bi-shield-check me-1"></i>Primeiro faça a transferência no seu telemóvel e depois indique aqui a referência. O SIGEIMA não retira dinheiro da sua carteira: a escola confirma o pagamento e só então emite o recibo.
        </small>
      </div>

      <div class="d-flex justify-content-end gap-2 pt-2 border-top">
        <button type="button" class="btn btn-secondary" onclick="fecharModal()">Cancelar</button>
        <button type="submit" id="btnAlunoPagar" class="btn btn-success fw-bold" ${opcoesCarteiraAluno() ? '' : 'disabled'}>
          <i class="bi bi-send me-1"></i> Enviar Comunicação
        </button>
      </div>
    </form>
  `);
}

function aoMudarCarteiraAluno() {
  const met = document.getElementById('alunoLiqMetodo')?.value;
  const tit = document.getElementById('alunoCarteiraTitulo');
  const tel = document.getElementById('alunoLiqTelefone');
  if (met === 'EMOLA') {
    if (tit) tit.textContent = 'Pagamento e-Mola (Movitel)';
    if (tel) tel.placeholder = 'Ex: 86XXXXXXX, 87XXXXXXX ou 88XXXXXXX';
  } else {
    if (tit) tit.textContent = 'Pagamento M-Pesa (Vodacom)';
    if (tel) tel.placeholder = 'Ex: 84XXXXXXX ou 85XXXXXXX';
  }
}

async function confirmarPagamentoSaldoAluno(event, id) {
  event.preventDefault();
  const btn = document.getElementById('btnAlunoPagar');
  if (btn) btn.disabled = true;

  try {
    const metodo = document.getElementById('alunoLiqMetodo')?.value || '';
    if (!metodo) { mostrarNotificacao('Seleccione a carteira móvel que usou.', 'warning'); return; }
    const telefone = document.getElementById('alunoLiqTelefone')?.value?.trim() || '';
    const referencia = document.getElementById('alunoLiqReferencia')?.value?.trim() || '';

    const res = await apiFetch(`/api/v1/alunos/me/pagamentos/`, {
      method: 'POST',
      body: JSON.stringify({
        pagamento_id: id,
        metodo_pagamento: metodo,
        telefone: telefone,
        referencia: referencia
      })
    });

    if (res && res.success) {
      fecharModal();
      mostrarNotificacao(res.message || 'Pagamento comunicado. Aguarda a confirmação da escola.', 'success');
      await carregarAlunoPagamentos();
    } else {
      mostrarNotificacao(res?.message || 'Falha ao comunicar o pagamento.', 'danger');
    }
  } catch (err) {
    mostrarNotificacao('Erro ao comunicar o pagamento: ' + (err.message || ''), 'danger');
  } finally {
    if (btn) btn.disabled = false;
  }
}

if (typeof window.imprimirReciboPagamento !== 'function') {
  window.imprimirReciboPagamento = function(pagamentoId) {
    if (typeof abrirModalReciboPagamento === 'function') {
      abrirModalReciboPagamento(pagamentoId);
    }
  };
}

if (typeof window.descarregarReciboPdf !== 'function') {
  window.descarregarReciboPdf = async function(pagamentoId) {
    try {
      if (typeof mostrarNotificacao === 'function') {
        mostrarNotificacao('A emitir e descarregar recibo oficial em PDF...', 'info');
      }
      if (typeof downloadFicheiroBinario === 'function') {
        await downloadFicheiroBinario(`/api/v1/impressao/recibo/${pagamentoId}/pdf`, `Recibo_${pagamentoId}.pdf`);
      } else {
        window.open(`/api/v1/impressao/recibo/${pagamentoId}/pdf`, '_blank');
      }
      if (typeof mostrarNotificacao === 'function') {
        mostrarNotificacao('Recibo oficial descarregado com sucesso!', 'success');
      }
    } catch (err) {
      alert('Erro ao descarregar recibo em PDF: ' + (err.message || ''));
    }
  };
}

window.modalPagarSaldoCarteiraAluno = modalPagarSaldoCarteiraAluno;
window.aoMudarCarteiraAluno = aoMudarCarteiraAluno;
window.confirmarPagamentoSaldoAluno = confirmarPagamentoSaldoAluno;


