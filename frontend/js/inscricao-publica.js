// SIGEIMA - Auto-inscrição pública (página de entrada, sem sessão).
// Filtros em cascata: Província → Distrito → Escola → Classe → Secção/Área. API: /api/v1/public/
(function () {
  'use strict';
  var modal = document.getElementById('modalInscricaoPublica');
  if (!modal) return;
  var API = ((window.SIGE_CONFIG || {}).API_BASE_URL || '/api/v1') + '/public/';
  var escolas = [], oferta = null, pedido = 0;

  function $(id) { return document.getElementById(id); }
  function esc(t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML.replace(/"/g, '&quot;'); }
  function opcao(valor, texto) { return '<option value="' + esc(valor) + '">' + esc(texto) + '</option>'; }
  function dinheiro(v) { return Number(v || 0).toLocaleString('pt-PT', { minimumFractionDigits: 2 }) + ' MZN'; }
  function data(iso) { return iso ? iso.split('-').reverse().join('/') : ''; }
  function mostrar(el, texto) { el.textContent = texto || ''; el.classList.toggle('d-none', !texto); }

  function mensagemDe(corpo, estado) {
    if (estado === 429) return 'Demasiados pedidos a partir desta ligação. Tente mais tarde.';
    var erros = corpo && corpo.errors;
    if (erros && typeof erros === 'object') {
      var v = Object.values(erros)[0];
      if (v) return String(Array.isArray(v) ? v[0] : v);
    }
    return (corpo && corpo.message) || 'Não foi possível concluir. Tente novamente.';
  }

  async function chamar(caminho, dados) {
    var r = await fetch(API + caminho, dados
      ? { method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) }
      : { credentials: 'omit', cache: 'no-store' });
    var corpo = null;
    try { corpo = await r.json(); } catch (e) { corpo = null; }
    if (!r.ok) throw new Error(mensagemDe(corpo, r.status));
    return corpo.data;
  }

  // ---- boletim -----------------------------------------------------------------------------------------
  var feito = null;                 // referência e data de nascimento do pedido acabado de enviar

  async function baixarBoletim(cred, botao, caixaErro) {
    botao.disabled = true;
    mostrar(caixaErro, '');
    try {
      var r = await fetch(API + 'inscricao-boletim/', { method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cred) });
      if (!r.ok) throw new Error(mensagemDe(await r.json().catch(function () { return null; }), r.status));
      var url = URL.createObjectURL(await r.blob());
      var a = document.createElement('a');
      a.href = url;
      a.download = 'boletim_inscricao_' + cred.referencia + '.pdf';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
    } catch (e) {
      mostrar(caixaErro, e.message);
    } finally {
      botao.disabled = false;
    }
  }

  // ---- cascata ---------------------------------------------------------------------------------------
  function encher(sel, valores, vazio, bloqueado) {
    sel.innerHTML = bloqueado ? opcao('', bloqueado) : opcao('', vazio) + valores.map(function (v) { return opcao(v[0], v[1]); }).join('');
    sel.disabled = !!bloqueado;
  }
  function unicos(lista) { return Array.from(new Set(lista)).sort().map(function (v) { return [v, v]; }); }

  function esconderDados() {
    oferta = null;
    pedido++;
    $('inscDados').classList.add('d-none');
    $('inscDados').disabled = true;
    mostrar($('inscAviso'), '');
    mostrar($('inscErro'), '');
  }

  async function carregarEscolas() {
    esconderDados();
    try {
      escolas = await chamar('escolas/');
    } catch (e) {
      escolas = [];
      mostrar($('inscAviso'), e.message);
    }
    encher($('inscProvincia'), unicos(escolas.map(function (e) { return e.provincia; })), '-- Escolha --',
      escolas.length ? '' : 'Sem escolas com inscrições');
    mudouProvincia();
    if (!escolas.length && $('inscAviso').classList.contains('d-none')) mostrar($('inscAviso'), 'Nenhuma escola tem inscrições abertas.');
  }

  function mudouProvincia() {
    esconderDados();
    var p = $('inscProvincia').value;
    encher($('inscDistrito'), unicos(escolas.filter(function (e) { return e.provincia === p; }).map(function (e) { return e.distrito; })),
      '-- Escolha --', p ? '' : 'Seleccione primeiro a Província');
    mudouDistrito();
  }

  function mudouDistrito() {
    esconderDados();
    var p = $('inscProvincia').value, d = $('inscDistrito').value;
    var lista = escolas.filter(function (e) { return e.provincia === p && e.distrito === d; });
    encher($('inscEscola'), lista.map(function (e) { return [e.id, e.nome]; }), '-- Escolha --',
      d || (p && !$('inscDistrito').disabled && lista.length) ? '' : 'Seleccione primeiro o Distrito');
  }

  async function mudouEscola() {
    esconderDados();
    var id = $('inscEscola').value;
    if (!id) return;
    var meu = pedido;
    try {
      var dados = await chamar('escolas/' + encodeURIComponent(id) + '/oferta/');
      if (meu !== pedido) return;
      oferta = dados;
    } catch (e) {
      if (meu === pedido) mostrar($('inscAviso'), e.message);   // inclui «O período de inscrições expirou»
      return;
    }
    encher($('inscClasse'), oferta.classes.map(function (c) { return [c.nome, c.nome]; }), '-- Escolha --');
    mudouClasse();
    var multas = (oferta.multas || []).map(function (m) { return 'a partir de ' + data(m.a_partir_de) + ': +' + Number(m.percentagem) + '%'; });
    $('inscResumo').innerHTML = 'Ano lectivo <strong>' + esc(oferta.ano_letivo) + '</strong>'
      + (oferta.fim ? ' · Inscrições até <strong>' + esc(data(oferta.fim)) + '</strong>' : '')
      + ' · Taxa <strong>' + esc(dinheiro(oferta.taxa)) + '</strong>'
      + (multas.length ? ' · Multa ' + esc(multas.join('; ')) + ' · A pagar hoje <strong>' + esc(dinheiro(oferta.a_pagar_hoje)) + '</strong>' : '');
    var online = oferta.pagamento.formas_online || [];
    $('inscForma').innerHTML = opcao('PRESENCIAL', 'Presencial, na escola') + (online.length ? opcao('ONLINE', 'Online') : '');
    $('inscMetodo').innerHTML = online.map(function (f) { return opcao(f, NOMES[f] || f); }).join('');
    $('inscContas').innerHTML = contas(oferta.pagamento);
    mudouForma();
    $('inscDados').classList.remove('d-none');
    $('inscDados').disabled = false;
  }

  var NOMES = { MPESA: 'M-Pesa', EMOLA: 'e-Mola', TRANSFERENCIA: 'Transferência bancária' };

  function contas(p) {
    var linhas = [];
    if (p.mpesa_numero) linhas.push('<strong>M-Pesa:</strong> ' + esc(p.mpesa_numero) + ' (' + esc(p.mpesa_titular) + ')');
    if (p.emola_numero) linhas.push('<strong>e-Mola:</strong> ' + esc(p.emola_numero) + ' (' + esc(p.emola_titular) + ')');
    (p.bancos || []).forEach(function (b) {
      linhas.push('<strong>' + esc(b.banco) + ':</strong> ' + (b.conta ? 'Conta ' + esc(b.conta) + ' ' : '')
        + (b.nib ? 'NIB ' + esc(b.nib) + ' ' : '') + '(' + esc(b.titular) + ')');
    });
    return linhas.join('<br>');
  }

  function mudouClasse() {
    var c = (oferta && oferta.classes.filter(function (x) { return x.nome === $('inscClasse').value; })[0]) || null;
    var areas = c ? c.areas : [];
    encher($('inscArea'), areas.map(function (a) { return [a, a]; }), '-- Escolha --',
      !c ? 'Seleccione primeiro a Classe' : (areas.length ? '' : 'Sem Secções / Áreas'));
  }

  function mudouForma() {
    var online = $('inscForma').value === 'ONLINE';
    modal.querySelectorAll('.insc-online').forEach(function (el) { el.classList.toggle('d-none', !online); });
  }

  // ---- envio -------------------------------------------------------------------------------------------
  async function enviar(ev) {
    ev.preventDefault();
    var form = $('inscForm');
    if (!oferta) return;
    mostrar($('inscErro'), '');
    if (!form.checkValidity()) { form.reportValidity(); return; }
    var dados = Object.fromEntries(new FormData(form).entries());
    dados.escola = $('inscEscola').value;
    dados.area = $('inscArea').value;
    if (dados.forma_pagamento !== 'ONLINE') { delete dados.pagamento_metodo; delete dados.pagamento_referencia; }
    var btn = $('inscEnviar');
    btn.disabled = true;
    try {
      var r = await chamar('inscrever-aluno/', dados);
      $('inscReferencia').textContent = r.referencia;
      feito = { referencia: r.referencia, data_nascimento: dados.data_nascimento };
      mostrar($('inscBoletimErro'), '');
      form.classList.add('d-none');
      $('inscFeito').classList.remove('d-none');
      form.reset();
    } catch (e) {
      mostrar($('inscErro'), e.message);
    } finally {
      btn.disabled = false;
    }
  }

  // ---- consulta do pedido ------------------------------------------------------------------------------
  function credenciais() { return { referencia: $('inscCRef').value.trim().toUpperCase(), data_nascimento: $('inscCNasc').value }; }

  function formularioPagamento(d) {
    var formas = d.pagamento.formas_online || [];
    if (d.estado !== 'PENDENTE' || d.pagamento_confirmado || !formas.length) return '';
    return '<div class="border rounded p-2 small mt-2">' + contas(d.pagamento) + '</div>'
      + '<form id="inscPagForm" class="row g-2 align-items-end mt-1">'
      + '<div class="col-md-4"><label class="form-label small fw-bold mb-1" for="inscPMetodo">Forma</label><select id="inscPMetodo" class="form-select form-select-sm">'
      + formas.map(function (f) { return opcao(f, NOMES[f] || f); }).join('') + '</select></div>'
      + '<div class="col-md-5"><label class="form-label small fw-bold mb-1" for="inscPRef">Referência da transacção</label><input id="inscPRef" class="form-control form-control-sm" maxlength="100" required></div>'
      + '<div class="col-md-3 d-grid"><button type="submit" class="btn btn-success btn-sm fw-bold">Comunicar</button></div>'
      + '</form><div class="alert alert-danger mt-2 mb-0 py-2 small d-none" id="inscPErro"></div>';
  }

  async function consultar(ev) {
    if (ev) ev.preventDefault();
    var caixa = $('inscCResultado');
    try {
      var d = await chamar('inscricao-estado/', credenciais());
      var estados = { PENDENTE: ['warning', 'A aguardar decisão'], APROVADO: ['success', 'Aprovado: matrícula confirmada'], REJEITADO: ['danger', 'Rejeitado'] };
      var e = estados[d.estado] || ['secondary', d.estado];
      var pagamento = d.pagamento_confirmado ? 'Confirmado' : (d.pagamento_comunicado ? 'Comunicado, por confirmar' : 'Por efectuar');
      caixa.innerHTML = '<div class="alert alert-' + e[0] + ' mb-2"><strong>' + esc(e[1]) + '</strong>'
        + (d.motivo_rejeicao ? '<br>' + esc(d.motivo_rejeicao) : '') + '</div>'
        + '<div class="small">' + esc(d.escola) + ' · ' + esc(d.classe) + ' · ' + esc(d.ano_letivo)
        + (d.turma ? ' · Turma ' + esc(d.turma) : '') + '</div>'
        + '<div class="small">Pagamento: <strong>' + esc(pagamento) + '</strong> · ' + esc(dinheiro(d.a_pagar))
        + (Number(d.multa_percentual) ? ' (inclui multa de ' + Number(d.multa_percentual) + '%)' : '') + '</div>'
        + (d.estado === 'APROVADO' ? '<div class="small fw-bold mt-2">Levante o código de acesso na Secretaria.</div>' : '')
        + '<button type="button" class="btn btn-outline-primary btn-sm mt-2" id="inscCBoletim"><i class="bi bi-file-earmark-pdf me-1"></i>Boletim de Inscrição</button>'
        + '<div class="alert alert-danger mt-2 mb-0 py-2 small d-none" id="inscCBoletimErro"></div>'
        + formularioPagamento(d);
      var cred = credenciais();
      $('inscCBoletim').addEventListener('click', function () { baixarBoletim(cred, this, $('inscCBoletimErro')); });
      var f = $('inscPagForm');
      if (f) f.addEventListener('submit', comunicar);
    } catch (e) {
      caixa.innerHTML = '<div class="alert alert-danger mb-0">' + esc(e.message) + '</div>';
    }
  }

  async function comunicar(ev) {
    ev.preventDefault();
    var dados = credenciais();
    dados.pagamento_metodo = $('inscPMetodo').value;
    dados.pagamento_referencia = $('inscPRef').value.trim();
    try {
      await chamar('inscricao-pagamento/', dados);
      await consultar();
    } catch (e) {
      mostrar($('inscPErro'), e.message);
    }
  }

  modal.addEventListener('show.bs.modal', carregarEscolas);
  $('inscProvincia').addEventListener('change', mudouProvincia);
  $('inscDistrito').addEventListener('change', mudouDistrito);
  $('inscEscola').addEventListener('change', mudouEscola);
  $('inscClasse').addEventListener('change', mudouClasse);
  $('inscForma').addEventListener('change', mudouForma);
  $('inscForm').addEventListener('submit', enviar);
  $('inscConsultaForm').addEventListener('submit', consultar);
  $('inscBoletim').addEventListener('click', function () { if (feito) baixarBoletim(feito, this, $('inscBoletimErro')); });
  $('inscOutra').addEventListener('click', function () {
    $('inscFeito').classList.add('d-none');
    $('inscForm').classList.remove('d-none');
    carregarEscolas();
  });
})();
