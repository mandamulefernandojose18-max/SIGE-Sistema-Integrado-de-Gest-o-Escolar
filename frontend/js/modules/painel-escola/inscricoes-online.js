// =====================================================================
// SIGEIMA - INSCRIÇÕES ONLINE
// Pedidos do portal público: período (Direcção), pagamento (Finanças/Direcção) e decisão (Secretaria/Direcção).
// API: /api/v1/alunos/inscricoes-online
// =====================================================================
(function () {
  'use strict';
  var API = '/api/v1/alunos/inscricoes-online/';
  var ctx = { pagina: 1, dados: null, pedido: 0, multas: [], podePeriodo: false };
  var NOMES = { MPESA: 'M-Pesa', EMOLA: 'e-Mola', POS: 'POS', TRANSFERENCIA: 'Transferência', NUMERARIO: 'Numerário' };
  var SITUACOES = { ABERTA: ['bg-success', 'A receber pedidos'], EXPIRADA: ['bg-danger', 'Período expirado'], POR_ABRIR: ['bg-warning text-dark', 'Ainda não começou'], FECHADA: ['bg-secondary', 'Fechadas'] };

  function $(id) { return document.getElementById(id); }
  function esc(t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML.replace(/"/g, '&quot;'); }
  function toast(m, t) { if (typeof window.mostrarToast === 'function') window.mostrarToast(m, t || 'info'); }
  function opcao(valor, texto) { return '<option value="' + esc(valor) + '">' + esc(texto) + '</option>'; }
  function dinheiro(v) { return Number(v || 0).toLocaleString('pt-PT', { minimumFractionDigits: 2 }) + ' MZN'; }
  function data(iso) { return iso ? String(iso).slice(0, 10).split('-').reverse().join('/') : '—'; }
  function enviar(url, corpo, metodo) { return apiFetch(url, { method: metodo || 'POST', body: JSON.stringify(corpo || {}) }); }

  // ---- período -----------------------------------------------------------------------------------------
  function desenharMultas() {
    $('ioMultas').innerHTML = ctx.multas.map(function (m, i) {
      return '<div class="row g-2 mb-1 align-items-center">'
        + '<div class="col-5 col-md-3"><input type="date" class="form-control form-control-sm" data-multa="' + i + '" data-campo="a_partir_de" value="' + esc(m.a_partir_de) + '" aria-label="Multa a partir de"></div>'
        + '<div class="col-5 col-md-3"><div class="input-group input-group-sm"><input type="number" class="form-control" min="0.01" max="100" step="0.01" data-multa="' + i + '" data-campo="percentagem" value="' + esc(m.percentagem) + '" aria-label="Percentagem da multa"><span class="input-group-text">%</span></div></div>'
        + '<div class="col-2 col-md-1"><button type="button" class="btn btn-outline-danger btn-sm" onclick="ioRetirarMulta(' + i + ')" aria-label="Retirar multa"><i class="bi bi-x-lg"></i></button></div></div>';
    }).join('');
    $('ioNovaMulta').disabled = ctx.multas.length >= 6;
  }

  function lerMultas() {
    document.querySelectorAll('#ioMultas [data-multa]').forEach(function (el) { ctx.multas[Number(el.dataset.multa)][el.dataset.campo] = el.value; });
  }

  window.ioAcrescentarMulta = function () { lerMultas(); ctx.multas.push({ a_partir_de: '', percentagem: '' }); desenharMultas(); };
  window.ioRetirarMulta = function (i) { lerMultas(); ctx.multas.splice(i, 1); desenharMultas(); };

  function mostrarPeriodo(p) {
    var s = SITUACOES[p.situacao] || SITUACOES.FECHADA;
    $('ioSituacao').className = 'badge ' + s[0];
    $('ioSituacao').textContent = s[1];
    $('ioAnoPeriodo').innerHTML = p.anos.map(function (a) { return opcao(a, a); }).join('');
    $('ioAnoPeriodo').value = p.ano;
    $('ioInicio').value = p.inicio;
    $('ioFim').value = p.fim;
    $('ioTaxa').value = p.taxa;
    $('ioAbertas').checked = p.abertas;
    ctx.multas = (p.multas || []).map(function (m) { return Object.assign({}, m); });
    desenharMultas();
    $('ioPeriodo').disabled = !p.pode_alterar;
    $('ioGuardar').classList.toggle('d-none', !p.pode_alterar);
    $('ioNovaMulta').classList.toggle('d-none', !p.pode_alterar);
  }

  async function carregarPeriodo() {
    try {
      mostrarPeriodo((await apiFetch(API + 'periodo/', { noCache: true })).data);
    } catch (e) { toast(e.message, 'danger'); }
  }

  window.ioGuardarPeriodo = async function () {
    lerMultas();
    var btn = $('ioGuardar');
    btn.disabled = true;
    try {
      var r = await enviar(API + 'periodo/', {
        ano: $('ioAnoPeriodo').value, abertas: $('ioAbertas').checked, inicio: $('ioInicio').value, fim: $('ioFim').value, taxa: $('ioTaxa').value, multas: ctx.multas,
      }, 'PUT');
      mostrarPeriodo(r.data);
      toast('Período de inscrições guardado.', 'success');
      $('ioAno').value = '';
      window.ioListar(1);
    } catch (e) { toast(e.message, 'danger'); } finally { btn.disabled = false; }
  };

  // ---- lista -------------------------------------------------------------------------------------------
  function linhaVazia(texto) { return '<tr><td colspan="6" class="text-center text-muted py-4">' + esc(texto) + '</td></tr>'; }

  window.ioListar = async function (pagina) {
    if (!$('ioLinhas')) return;
    ctx.pagina = pagina || ctx.pagina;
    var vez = ++ctx.pedido;
    var url = API + '?ano=' + $('ioAno').value + '&estado=' + $('ioEstado').value + '&classe=' + encodeURIComponent($('ioClasse').value) + '&pagina=' + ctx.pagina;
    $('ioLinhas').innerHTML = linhaVazia('A carregar...');
    try {
      var d = (await apiFetch(url, { noCache: true })).data;
      if (vez !== ctx.pedido) return;
      ctx.dados = d;
      ctx.pagina = d.pagina;
      $('ioAno').innerHTML = d.anos.map(function (a) { return opcao(a, a); }).join('');
      $('ioAno').value = d.ano_letivo;
      var classe = $('ioClasse').value;
      $('ioClasse').innerHTML = opcao('', 'Todas') + d.classes.map(function (c) { return opcao(c, c); }).join('');
      $('ioClasse').value = classe;
      $('ioLinhas').innerHTML = d.pedidos.length ? d.pedidos.map(function (p, i) {
        var pago = p.pagamento_confirmado ? ['bg-success', 'Confirmado'] : (p.pagamento_referencia ? ['bg-info text-dark', 'Comunicado'] : ['bg-warning text-dark', 'Por pagar']);
        return '<tr><td>' + esc(p.nome + ' ' + p.apelido) + '</td><td>' + esc(p.classe + (p.area ? ' · ' + p.area : '')) + '</td><td>' + data(p.criado_em) + '</td>'
          + '<td>' + dinheiro(p.a_pagar) + '</td><td><span class="badge ' + pago[0] + '">' + pago[1] + '</span></td>'
          + '<td class="text-end"><button type="button" class="btn btn-outline-primary btn-sm" onclick="ioAbrir(' + i + ')">Ver</button></td></tr>';
      }).join('') : linhaVazia('Sem pedidos neste estado.');
      var c = d.contagem;
      $('ioResumo').textContent = 'Ano ' + d.ano_letivo + ' · ' + c.PENDENTE + ' pendente(s) · ' + c.APROVADO + ' aprovado(s) · ' + c.REJEITADO + ' rejeitado(s) · Página ' + d.pagina + ' de ' + d.paginas;
      $('ioAnterior').disabled = d.pagina <= 1;
      $('ioSeguinte').disabled = d.pagina >= d.paginas;
    } catch (e) {
      if (vez === ctx.pedido) $('ioLinhas').innerHTML = linhaVazia(e.message || 'Não foi possível carregar os pedidos.');
    }
  };

  window.ioPagina = function (passo) { window.ioListar(ctx.pagina + passo); };

  // ---- um pedido ---------------------------------------------------------------------------------------
  function campo(rotulo, valor) { return '<div class="col-6 col-md-4"><div class="small text-muted">' + esc(rotulo) + '</div><div class="fw-semibold">' + esc(valor || '—') + '</div></div>'; }

  function blocoPagamento(p) {
    var h = '<hr><div class="row g-2">' + campo('Forma escolhida', p.forma_pagamento === 'ONLINE' ? 'Online' : 'Presencial')
      + campo('A pagar', dinheiro(p.a_pagar) + (Number(p.multa_percentual) ? ' (multa ' + Number(p.multa_percentual) + '%)' : ''))
      + campo('Referência da transacção', p.pagamento_referencia) + '</div>';
    if (p.estado !== 'PENDENTE') return h;
    if (p.pagamento_confirmado) {
      return h + '<div class="mt-2"><span class="badge bg-success me-2">Pagamento confirmado · ' + data(p.pagamento_data) + '</span>'
        + (ctx.dados.pode_confirmar ? '<button type="button" class="btn btn-outline-secondary btn-sm" onclick="ioPagamento(true)">Anular confirmação</button>' : '') + '</div>';
    }
    if (!ctx.dados.pode_confirmar) return h + '<div class="mt-2"><span class="badge bg-warning text-dark">A aguardar as Finanças ou a Direcção</span></div>';
    var hoje = new Date().toLocaleDateString('sv-SE');
    return h + '<div class="row g-2 mt-1 align-items-end">'
      + '<div class="col-md-3"><label class="form-label small fw-bold mb-1" for="ioMetodo">Forma</label><select id="ioMetodo" class="form-select form-select-sm">'
      + (ctx.dados.formas.length ? ctx.dados.formas.map(function (f) { return '<option value="' + f + '"' + (f === p.pagamento_metodo ? ' selected' : '') + '>' + esc(NOMES[f] || f) + '</option>'; }).join('') : opcao('', 'Cadastre as Contas de Pagamento')) + '</select></div>'
      + '<div class="col-md-3"><label class="form-label small fw-bold mb-1" for="ioData">Data do pagamento</label><input type="date" id="ioData" class="form-control form-control-sm" max="' + hoje + '" value="' + hoje + '"></div>'
      + '<div class="col-md-3"><label class="form-label small fw-bold mb-1" for="ioRef">Referência</label><input id="ioRef" class="form-control form-control-sm" maxlength="100" value="' + esc(p.pagamento_referencia) + '"></div>'
      + '<div class="col-md-3 d-grid"><button type="button" class="btn btn-success btn-sm fw-bold" onclick="ioPagamento(false)">Confirmar pagamento</button></div></div>';
  }

  function blocoDecisao(p) {
    if (p.estado === 'REJEITADO') return '<div class="alert alert-danger mt-3 mb-0">' + esc(p.motivo_rejeicao) + '</div>';
    if (p.estado !== 'PENDENTE' || !ctx.dados.pode_decidir) return '';
    return '<hr><div class="row g-2 align-items-end">'
      + '<div class="col-md-8"><label class="form-label small fw-bold mb-1" for="ioTurma">Turma</label><select id="ioTurma" class="form-select form-select-sm"><option value="">A carregar...</option></select></div>'
      + '<div class="col-md-4 d-grid"><button type="button" class="btn btn-primary btn-sm fw-bold" id="ioAprovar" onclick="ioAprovarPedido()"' + (p.pagamento_confirmado ? '' : ' disabled') + '>Aprovar matrícula</button></div>'
      + '<div class="col-md-8"><label class="form-label small fw-bold mb-1" for="ioMotivo">Motivo da rejeição</label><input id="ioMotivo" class="form-control form-control-sm" maxlength="255"></div>'
      + '<div class="col-md-4 d-grid"><button type="button" class="btn btn-outline-danger btn-sm" onclick="ioRejeitarPedido()">Rejeitar</button></div></div>';
  }

  async function desenharPedido(p) {
    ctx.actual = p;
    $('ioTitulo').textContent = p.nome + ' ' + p.apelido + ' · ' + p.referencia;
    $('ioDetalhe').innerHTML = '<div class="row g-2">' + campo('Classe', p.classe + (p.area ? ' · ' + p.area : '')) + campo('Turno', p.turno)
      + campo('Género', p.genero === 'F' ? 'Feminino' : 'Masculino') + campo('Data de nascimento', data(p.data_nascimento))
      + campo(p.tipo_documento, p.numero_documento) + campo('NUIT', p.nuit) + campo('Pai', p.pai) + campo('Mãe', p.mae)
      + campo('Encarregado', p.nome_responsavel) + campo('Contacto', p.contato_responsavel) + '</div>'
      + blocoPagamento(p) + blocoDecisao(p);
    if (!$('ioTurma')) return;
    try {
      var turmas = (await apiFetch(API + p.id + '/turmas/', { noCache: true })).data;
      if (ctx.actual !== p || !$('ioTurma')) return;
      $('ioTurma').innerHTML = opcao('', 'Sem turma (enturmar depois)') + turmas.map(function (t) {
        return '<option value="' + esc(t.id) + '"' + (t.vagas ? '' : ' disabled') + '>' + esc(t.nome + ' · ' + t.vagas + ' vaga(s)') + '</option>';
      }).join('');
      var livre = turmas.filter(function (t) { return t.vagas > 0; })[0];
      if (livre) $('ioTurma').value = livre.id;
    } catch (e) { toast(e.message, 'danger'); }
  }

  window.ioAbrir = function (i) {
    desenharPedido(ctx.dados.pedidos[i]);
    bootstrap.Modal.getOrCreateInstance($('modalPedidoInscricao')).show();
  };

  window.ioPagamento = async function (anular) {
    var p = ctx.actual;
    try {
      var r = await enviar(API + p.id + '/pagamento/', anular ? { anular: true }
        : { metodo: $('ioMetodo').value, data: $('ioData').value, referencia: $('ioRef').value });
      desenharPedido(r.data);
      window.ioListar();
    } catch (e) { toast(e.message, 'danger'); }
  };

  window.ioAprovarPedido = async function () {
    var btn = $('ioAprovar');
    btn.disabled = true;
    try {
      var d = (await enviar(API + ctx.actual.id + '/aprovar/', { turma_id: $('ioTurma').value })).data;
      $('ioDetalhe').innerHTML = '<div class="alert alert-success text-center mb-0"><div class="fw-bold">Matrícula confirmada</div>'
        + '<div>Matrícula <span class="font-monospace">' + esc(d.matricula) + '</span></div>'
        + '<div>Código de acesso <span class="font-monospace fs-5 fw-bold user-select-all">' + esc(d.codigo_acesso) + '</span></div>'
        + (d.turma ? '<div>Turma ' + esc(d.turma) + '</div>' : '') + '<div>Recibo ' + esc(d.recibo_numero) + '</div></div>';
      window.ioListar();
    } catch (e) { toast(e.message, 'danger'); btn.disabled = false; }
  };

  window.ioRejeitarPedido = async function () {
    try {
      await enviar(API + ctx.actual.id + '/rejeitar/', { motivo: $('ioMotivo').value });
      bootstrap.Modal.getOrCreateInstance($('modalPedidoInscricao')).hide();
      window.ioListar();
    } catch (e) { toast(e.message, 'danger'); }
  };

  window.carregarInscricoesOnline = function () {
    carregarPeriodo();
    window.ioListar(1);
  };
})();
