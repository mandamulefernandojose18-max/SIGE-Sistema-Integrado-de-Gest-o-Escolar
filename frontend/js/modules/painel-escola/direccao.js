/**
 * SIGEIMA - Direcção da Escola (ver, editar, adicionar membros).
 * Carregado por sigeCarregarDireccao() (app.js): nas Definições da escola e no modal Editar Escola do Super Admin.
 */
// ==================== DIRECÇÃO DA ESCOLA (ver, editar, adicionar) ====================
const DIR_BASE = '/api/v1/escola-admin/direccao';
// O Super Admin indica a escola (escola_id); a Direcção usa a sua própria.
window.direccaoEscolaId = null;
const dirUrl = (id) => DIR_BASE + (id ? '/' + id : '') + (window.direccaoEscolaId && document.getElementById('paneEdDireccao') ? '?escola_id=' + encodeURIComponent(window.direccaoEscolaId) : '');
let direccaoDados = [];
const dirEsc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));


// Bloco «Direcção» reutilizável (Super Admin, no modal de edição da escola)
window.htmlBlocoDireccao = function() {
  return `<div class="d-flex justify-content-end mb-2"><button type="button" class="btn btn-sm btn-outline-primary" onclick="abrirFormDireccao()"><i class="bi bi-plus-lg me-1"></i>Adicionar</button></div>
  <div id="listaDireccao" class="list-group list-group-flush border rounded"></div>
  <div id="formDireccao" class="border rounded p-2 mt-2 bg-light" style="display:none;">
    <input type="hidden" id="dirId">
    <div class="row g-2">
      <div class="col-12 col-md-6"><label class="form-label small mb-1">Nome completo</label><input type="text" id="dirNome" class="form-control form-control-sm"></div>
      <div class="col-12 col-md-6"><label class="form-label small mb-1">Cargo</label><select id="dirCargo" class="form-select form-select-sm"></select></div>
      <div class="col-12 col-md-4"><label class="form-label small mb-1">Categoria</label><input type="text" id="dirCategoria" class="form-control form-control-sm" maxlength="100"></div>
      <div class="col-6 col-md-4"><label class="form-label small mb-1">Telefone</label><input type="tel" id="dirTelefone" class="form-control form-control-sm" inputmode="tel"></div>
      <div class="col-6 col-md-4"><label class="form-label small mb-1">E-mail</label><input type="email" id="dirEmail" class="form-control form-control-sm"></div>
    </div>
    <div class="d-flex gap-2 justify-content-end mt-2">
      <button type="button" class="btn btn-sm btn-light border" onclick="fecharFormDireccao()">Cancelar</button>
      <button type="button" class="btn btn-sm btn-primary" onclick="guardarDireccao()">Guardar</button>
    </div>
  </div>`;
};
window.carregarDireccao = async function() {
  const lista = document.getElementById('listaDireccao');
  if (!lista) return;
  try {
    const r = await apiFetch(dirUrl(), { noCache: true });
    if (!r || !r.success) throw new Error('falha');
    direccaoDados = r.data || [];
    const sel = document.getElementById('dirCargo');
    if (sel) sel.innerHTML = (r.cargos || []).map(c => `<option value="${dirEsc(c.id)}">${dirEsc(c.nome)}</option>`).join('');
  } catch (_) {
    lista.innerHTML = '<div class="list-group-item small text-muted">Não foi possível carregar a Direcção.</div>';
    return;
  }
  if (!direccaoDados.length) {
    lista.innerHTML = '<div class="list-group-item small text-muted">Sem membros registados.</div>';
    return;
  }
  lista.innerHTML = direccaoDados.map(d => `
    <div class="list-group-item d-flex align-items-center gap-2 ${d.ativo ? '' : 'opacity-50'}">
      <div class="flex-grow-1 min-w-0">
        <div class="fw-semibold text-break" style="font-size:.85rem;">${dirEsc(d.nome)}</div>
        <div class="text-muted" style="font-size:.75rem;">${dirEsc(d.cargo_nome)}${d.titular ? ' · titular' : ''}${d.ativo ? '' : ' · inactivo'}${d.codigo_acesso ? ' · ' + dirEsc(d.codigo_acesso) : ''}</div>
      </div>
      <button type="button" class="btn btn-sm btn-outline-secondary" title="Editar" onclick="abrirFormDireccao('${dirEsc(d.id)}')"><i class="bi bi-pencil"></i></button>
      ${d.titular ? '' : `<button type="button" class="btn btn-sm btn-outline-${d.ativo ? 'danger' : 'success'}" title="${d.ativo ? 'Desactivar' : 'Reactivar'}" onclick="alternarDireccao('${dirEsc(d.id)}', ${!d.ativo})"><i class="bi bi-${d.ativo ? 'person-dash' : 'person-check'}"></i></button>`}
    </div>`).join('');
};

window.abrirFormDireccao = function(id) {
  const d = id ? direccaoDados.find(x => x.id === id) : null;
  const sel = document.getElementById('dirCargo');
  document.getElementById('dirId').value = d ? d.id : '';
  document.getElementById('dirNome').value = d ? d.nome : '';
  document.getElementById('dirTelefone').value = d ? d.telefone : '';
  document.getElementById('dirCategoria').value = d ? (d.categoria || '') : '';
  document.getElementById('dirEmail').value = d && !/@sige\.edu\.mz$/i.test(d.email) ? d.email : '';
  if (d) {
    // O titular com perfil de administração mantém o cargo de Director
    if (d.role === 'ADMIN_ESCOLA' && !sel.querySelector('option[value="DIRECTOR"]')) {
      sel.insertAdjacentHTML('afterbegin', '<option value="DIRECTOR">Director da Escola</option>');
    }
    sel.value = d.cargo;
    sel.disabled = d.role === 'ADMIN_ESCOLA';
  } else {
    sel.querySelector('option[value="DIRECTOR"]')?.remove();
    sel.disabled = false;
    if (sel.options.length) sel.selectedIndex = 0;
  }
  const anexos = document.getElementById('dirAnexos');
  if (anexos) {
    anexos.innerHTML = `<div class="mt-2">${SigeId.fotoHtml('dir')}</div><div class="mt-2">${SigeId.bloco('dirDocs', 'funcionario', d ? d.id : null)}</div>`;
    SigeId.montar('dirDocs');
    if (d && d.tem_foto) SigeId.carregarFoto('dir', dirUrl(d.id));
  }
  document.getElementById('formDireccao').style.display = '';
  document.getElementById('dirNome').focus();
};

window.fecharFormDireccao = function() {
  const f = document.getElementById('formDireccao');
  if (f) f.style.display = 'none';
};

window.guardarDireccao = async function() {
  const id = document.getElementById('dirId').value;
  const body = {
    nome: document.getElementById('dirNome').value,
    cargo: document.getElementById('dirCargo').value,
    categoria: document.getElementById('dirCategoria').value,
    telefone: document.getElementById('dirTelefone').value,
    email: document.getElementById('dirEmail').value,
  };
  const anexos = document.getElementById('dirAnexos');
  if (anexos && SigeId.fotoValor('dir') !== undefined) body.foto_base64 = SigeId.fotoValor('dir');
  try {
    const r = await apiFetch(dirUrl(id), { method: id ? 'PATCH' : 'POST', body: JSON.stringify(body) });
    if (!r || !r.success) throw new Error(r?.message || 'Não foi possível guardar.');
    if (anexos && !id) {   // membro novo: os documentos escolhidos seguem agora que já há registo
      const falhas = await SigeId.enviarPendentes('dirDocs', r.data?.id);
      if (falhas) alert(`Membro registado, mas estes documentos não foram carregados (pode carregá-los em Editar):\n\n${falhas}`);
    }
    fecharFormDireccao();
    await carregarDireccao();
    if (typeof carregarEscolaETurmas === 'function') carregarEscolaETurmas();
  } catch (err) {
    alert(err.message || 'Não foi possível guardar.');
  }
};

window.alternarDireccao = async function(id, ativo) {
  try {
    const r = await apiFetch(dirUrl(id), { method: 'PATCH', body: JSON.stringify({ ativo }) });
    if (!r || !r.success) throw new Error(r?.message || 'Não foi possível alterar.');
    await carregarDireccao();
  } catch (err) {
    alert(err.message || 'Não foi possível alterar.');
  }
};


// ==================== PARÂMETROS GERAIS DA ESCOLA (prazos e limites antes fixos no código) ====================
window.carregarParametrosGerais = async function() {
  const caixa = document.getElementById('listaParametrosGerais');
  if (!caixa) return;
  try {
    const r = await apiFetch('/api/v1/escola-admin/parametros-gerais', { noCache: true });
    if (!r || !r.success) throw new Error('falha');
    caixa.innerHTML = (r.data || []).map(p => `
      <div class="col-12 col-md-6">
        <label class="form-label small mb-1" for="pg_${dirEsc(p.chave)}">${dirEsc(p.rotulo)} (${dirEsc(p.unidade)})</label>
        <input type="number" class="form-control form-control-sm" id="pg_${dirEsc(p.chave)}" data-chave="${dirEsc(p.chave)}"
               min="${p.minimo}" max="${p.maximo}" step="1" value="${p.definido ? p.valor : ''}" placeholder="${p.padrao}">
      </div>`).join('');
  } catch (_) {
    caixa.innerHTML = '<div class="col-12 small text-muted">Não foi possível carregar os parâmetros.</div>';
  }
};

window.guardarParametrosGerais = async function() {
  const corpo = {};
  document.querySelectorAll('#listaParametrosGerais input[data-chave]').forEach(i => { corpo[i.dataset.chave] = i.value.trim(); });
  try {
    const r = await apiFetch('/api/v1/escola-admin/parametros-gerais', { method: 'PUT', body: JSON.stringify(corpo) });
    if (!r || !r.success) throw new Error(r?.message || 'Não foi possível guardar.');
    if (typeof mostrarToast === 'function') mostrarToast(r.message || 'Parâmetros guardados.', 'success');
    await carregarParametrosGerais();
  } catch (err) {
    if (typeof mostrarToast === 'function') mostrarToast(err.message || 'Não foi possível guardar.', 'danger'); else alert(err.message || 'Não foi possível guardar.');
  }
};