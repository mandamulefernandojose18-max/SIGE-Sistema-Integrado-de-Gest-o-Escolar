/**
 * SIGEIMA - PAINEL-SUPERADMIN | Administradores das instituições
 * Cadastro, edição, desactivação e eliminação (API /api/v1/saas-admin/administradores).
 * A lista é paginada e filtrada no servidor (instituição, estado e pesquisa), por isso a altura é constante.
 */
(function () {
  'use strict';
  var URL = '/api/v1/saas-admin/administradores';
  var dados = [];
  var pagina = 1;
  var total = 0;
  var porPagina = 50;
  var temporizador = null;

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }
  function aviso(m, t) { if (typeof mostrarNotificacao === 'function') mostrarNotificacao(m, t || 'info'); else alert(m); }
  function el(id) { return document.getElementById(id); }

  async function carregarEscolas() {
    var sel = el('adFiltroEscola');
    if (!sel || sel.options.length > 1) return;
    try {
      var r = await apiFetch('/api/v1/saas-admin/escolas-opcoes');
      var ops = (r && r.data) || [];
      var html = ops.map(function (e) { return '<option value="' + esc(e.id) + '">' + esc(e.nome) + (e.codigo ? ' [' + esc(e.codigo) + ']' : '') + '</option>'; }).join('');
      sel.insertAdjacentHTML('beforeend', html);
      el('adEscola').innerHTML = html;
    } catch (_) { /* a lista de administradores continua a funcionar sem o filtro */ }
  }

  async function carregar(p) {
    pagina = p || pagina;
    var corpo = el('adCorpo'); if (!corpo) return;
    var qs = new URLSearchParams({ pagina: pagina });
    if (el('adFiltroEscola').value) qs.set('escola_id', el('adFiltroEscola').value);
    if (el('adFiltroEstado').value) qs.set('estado', el('adFiltroEstado').value);
    if (el('adPesquisa').value.trim()) qs.set('q', el('adPesquisa').value.trim());
    corpo.innerHTML = '<tr><td colspan="6" class="text-center py-4"><span class="spinner-border spinner-border-sm text-warning me-2"></span>A carregar...</td></tr>';
    try {
      var r = await apiFetch(URL + '?' + qs.toString(), { noCache: true });
      if (!r || !r.success) throw new Error((r && r.message) || 'Resposta inválida');
      dados = r.data || []; total = r.total || 0; porPagina = r.por_pagina || 50;
      render();
    } catch (e) {
      corpo.innerHTML = '<tr><td colspan="6" class="text-center text-danger py-4"><i class="bi bi-exclamation-triangle-fill me-2"></i>Falha ao carregar (' + esc(e.message || 'erro') + '). <button type="button" class="btn btn-sm btn-outline-primary ms-2" onclick="adCarregar()">Recarregar</button></td></tr>';
    }
  }

  function render() {
    var corpo = el('adCorpo');
    corpo.innerHTML = dados.map(function (a) {
      return '<tr class="' + (a.ativo ? '' : 'text-muted') + '">' +
        '<td><div class="fw-semibold">' + esc(a.escola_nome) + '</div><small class="text-muted font-monospace">' + esc(a.escola_codigo) + '</small></td>' +
        '<td>' + esc(a.nome) + '</td>' +
        '<td class="font-monospace small">' + esc(a.codigo_acesso || '') + '</td>' +
        '<td class="small">' + esc(a.telefone) + (a.telefone && a.email && !/@sige\.edu\.mz$/i.test(a.email) ? '<br>' : '') + (/@sige\.edu\.mz$/i.test(a.email) ? '' : esc(a.email)) + '</td>' +
        '<td><span class="badge ' + (a.ativo ? 'bg-success' : 'bg-secondary') + '">' + (a.ativo ? 'Activo' : 'Inactivo') + '</span></td>' +
        '<td class="text-end text-nowrap">' +
        '<button type="button" class="btn btn-sm btn-outline-secondary me-1" title="Editar" onclick="adEditar(\'' + esc(a.id) + '\')"><i class="bi bi-pencil"></i></button>' +
        '<button type="button" class="btn btn-sm btn-outline-' + (a.ativo ? 'warning' : 'success') + ' me-1" title="' + (a.ativo ? 'Desactivar' : 'Reactivar') + '" onclick="adAlternar(\'' + esc(a.id) + '\')"><i class="bi bi-' + (a.ativo ? 'person-dash' : 'person-check') + '"></i></button>' +
        '<button type="button" class="btn btn-sm btn-outline-danger" title="Eliminar" onclick="adEliminar(\'' + esc(a.id) + '\')"><i class="bi bi-trash"></i></button>' +
        '</td></tr>';
    }).join('');
    var vazio = el('adVazio');
    vazio.style.display = dados.length ? 'none' : '';
    vazio.textContent = 'Nenhum administrador encontrado.';
    var ini = dados.length ? (pagina - 1) * porPagina + 1 : 0;
    el('adResumo').textContent = total ? (ini + '–' + (ini + dados.length - 1) + ' de ' + total) : '';
    el('adAnterior').disabled = pagina <= 1;
    el('adSeguinte').disabled = pagina * porPagina >= total;
  }

  function erro(msg) { var e = el('adErro'); e.textContent = msg || ''; e.style.display = msg ? '' : 'none'; }

  window.adCarregar = function (p) { return carregar(p); };
  window.adPagina = function (d) { carregar(Math.max(1, pagina + d)); };
  window.adPesquisar = function () { clearTimeout(temporizador); temporizador = setTimeout(function () { carregar(1); }, 350); };

  window.adNovo = function () {
    el('adModalTitulo').textContent = 'Novo administrador';
    ['adId', 'adNome', 'adTelefone', 'adEmail'].forEach(function (i) { el(i).value = ''; });
    el('adEscola').disabled = false;
    if (el('adFiltroEscola').value) el('adEscola').value = el('adFiltroEscola').value;
    erro('');
    bootstrap.Modal.getOrCreateInstance(el('adModal')).show();
  };

  window.adEditar = function (id) {
    var a = dados.find(function (x) { return x.id === id; }); if (!a) return;
    el('adModalTitulo').textContent = 'Editar administrador';
    el('adId').value = a.id; el('adNome').value = a.nome; el('adTelefone').value = a.telefone;
    el('adEmail').value = /@sige\.edu\.mz$/i.test(a.email) ? '' : a.email;
    el('adEscola').value = a.escola_id; el('adEscola').disabled = true;
    erro('');
    bootstrap.Modal.getOrCreateInstance(el('adModal')).show();
  };

  window.adGuardar = async function (ev) {
    ev.preventDefault();
    var id = el('adId').value;
    var corpo = { nome: el('adNome').value, telefone: el('adTelefone').value, email: el('adEmail').value };
    if (!id) corpo.escola_id = el('adEscola').value;
    try {
      var r = await apiFetch(id ? URL + '/' + id : URL, { method: id ? 'PATCH' : 'POST', body: JSON.stringify(corpo) });
      if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível guardar.');
      bootstrap.Modal.getOrCreateInstance(el('adModal')).hide();
      aviso(r.message || 'Guardado.', 'success');
      carregar();
    } catch (e) { erro(e.message || 'Não foi possível guardar.'); }
  };

  window.adAlternar = async function (id) {
    var a = dados.find(function (x) { return x.id === id; }); if (!a) return;
    if (!confirm((a.ativo ? 'Desactivar' : 'Reactivar') + ' o administrador «' + a.nome + '»?')) return;
    try {
      var r = await apiFetch(URL + '/' + id, { method: 'PATCH', body: JSON.stringify({ ativo: !a.ativo }) });
      if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível alterar.');
      carregar();
    } catch (e) { aviso(e.message || 'Não foi possível alterar.', 'danger'); }
  };

  window.adEliminar = async function (id) {
    var a = dados.find(function (x) { return x.id === id; }); if (!a) return;
    if (!confirm('Eliminar definitivamente o administrador «' + a.nome + '» de ' + a.escola_nome + '? Esta acção não se pode desfazer.')) return;
    try {
      var r = await apiFetch(URL + '/' + id, { method: 'DELETE' });
      if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível eliminar.');
      aviso(r.message || 'Eliminado.', 'success');
      if (dados.length === 1 && pagina > 1) pagina -= 1;
      carregar();
    } catch (e) { aviso(e.message || 'Não foi possível eliminar.', 'danger'); }
  };

  window.carregarAdministradoresEscolas = function () { carregarEscolas().then(function () { carregar(1); }); };
  if (document.getElementById('view-administradores-escolas')) window.carregarAdministradoresEscolas();
})();
