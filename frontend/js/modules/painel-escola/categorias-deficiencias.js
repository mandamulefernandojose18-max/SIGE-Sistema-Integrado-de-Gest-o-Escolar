/**
 * SIGEIMA - PAINEL-ESCOLA | Categorias e Deficiências (catálogos das fichas pessoais, geridos pela Direcção).
 * Nada se apaga: desactiva-se. As listas dos formulários só mostram o que está activo.
 */
let cdCategorias = [];
let cdDeficiencias = [];
const CD_CAT = '/api/v1/escola-admin/categorias-funcionais';
const CD_DEF = '/api/v1/escola-admin/tipos-deficiencia';
const CD_PUBLICO = { SECRETARIA: 'Funcionários da Secretaria', PROFESSOR: 'Professores', AMBOS: 'Ambos' };

function cdEsc(t) { return SigeFicha.esc(t); }

function cdAviso(msg, tipo) {
  if (typeof mostrarToast === 'function') mostrarToast(msg, tipo || 'danger');
}

async function carregarCategoriasDeficiencias() {
  try {
    const [a, b] = await Promise.all([apiFetch(CD_CAT, { noCache: true }), apiFetch(CD_DEF, { noCache: true })]);
    cdCategorias = (a && a.data) || [];
    cdDeficiencias = (b && b.data) || [];
  } catch (_) {
    document.getElementById('catCorpo').innerHTML = '<tr><td colspan="5" class="text-center py-4 text-danger">Não foi possível carregar. Esta página é exclusiva da Direcção da Escola.</td></tr>';
    document.getElementById('defCorpo').innerHTML = '<tr><td colspan="4" class="text-center py-4 text-danger">Não foi possível carregar.</td></tr>';
    return;
  }
  cdDesenharCategorias();
  cdDesenharDeficiencias();
}

function cdDesenharCategorias() {
  const corpo = document.getElementById('catCorpo');
  if (!corpo) return;
  const pub = document.getElementById('catFiltroPublico').value;
  const q = (document.getElementById('catPesquisa').value || '').toLowerCase().trim();
  const lista = cdCategorias.filter(c => (!pub || c.aplica_a === pub || c.aplica_a === 'AMBOS') && (!q || c.nome.toLowerCase().includes(q)));
  document.getElementById('catTotal').textContent = lista.length;
  if (!lista.length) {
    corpo.innerHTML = '<tr><td colspan="5" class="text-center py-4 text-muted">Nenhuma categoria corresponde ao filtro.</td></tr>';
    return;
  }
  corpo.innerHTML = lista.map(c => `
    <tr class="${c.ativo ? '' : 'text-muted'}">
      <td><strong>${cdEsc(c.nome)}</strong></td>
      <td>
        <select class="form-select form-select-sm" onchange="cdMudarPublico('${cdEsc(c.id)}', this.value)">
          ${Object.entries(CD_PUBLICO).map(([k, v]) => `<option value="${k}"${c.aplica_a === k ? ' selected' : ''}>${v}</option>`).join('')}
        </select>
      </td>
      <td class="text-center">${c.em_uso}</td>
      <td><span class="badge ${c.ativo ? 'bg-success' : 'bg-secondary'}">${c.ativo ? 'Activa' : 'Desactivada'}</span></td>
      <td class="text-end"><button class="btn btn-sm ${c.ativo ? 'btn-outline-danger' : 'btn-outline-success'}" onclick="cdAlternar('${CD_CAT}', '${cdEsc(c.id)}', ${c.ativo ? 'false' : 'true'})">${c.ativo ? 'Desactivar' : 'Reactivar'}</button></td>
    </tr>`).join('');
}

function cdDesenharDeficiencias() {
  const corpo = document.getElementById('defCorpo');
  if (!corpo) return;
  document.getElementById('defTotal').textContent = cdDeficiencias.length;
  if (!cdDeficiencias.length) {
    corpo.innerHTML = '<tr><td colspan="4" class="text-center py-4 text-muted">Sem tipos de deficiência.</td></tr>';
    return;
  }
  corpo.innerHTML = cdDeficiencias.map(d => `
    <tr class="${d.ativo ? '' : 'text-muted'}">
      <td><strong>${cdEsc(d.nome)}</strong></td>
      <td class="text-center">${d.em_uso}</td>
      <td><span class="badge ${d.ativo ? 'bg-success' : 'bg-secondary'}">${d.ativo ? 'Activo' : 'Desactivado'}</span></td>
      <td class="text-end"><button class="btn btn-sm ${d.ativo ? 'btn-outline-danger' : 'btn-outline-success'}" onclick="cdAlternar('${CD_DEF}', '${cdEsc(d.id)}', ${d.ativo ? 'false' : 'true'})">${d.ativo ? 'Desactivar' : 'Reactivar'}</button></td>
    </tr>`).join('');
}

async function cdPedido(url, metodo, corpo) {
  try {
    const r = await apiFetch(url, { method: metodo, body: JSON.stringify(corpo) });
    if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível guardar.');
    await carregarCategoriasDeficiencias();
    return true;
  } catch (e) {
    cdAviso(e.message || 'Não foi possível guardar.');
    return false;
  }
}

async function cdAdicionarCategoria() {
  const nome = document.getElementById('catNome').value.trim();
  if (nome.length < 2) { cdAviso('Indique o nome da categoria.'); return; }
  if (await cdPedido(CD_CAT, 'POST', { nome, aplica_a: document.getElementById('catAplica').value })) {
    document.getElementById('catNome').value = '';
    cdAviso('Categoria adicionada.', 'success');
  }
}

async function cdAdicionarDeficiencia() {
  const nome = document.getElementById('defNome').value.trim();
  if (nome.length < 2) { cdAviso('Indique o nome do tipo de deficiência.'); return; }
  if (await cdPedido(CD_DEF, 'POST', { nome })) {
    document.getElementById('defNome').value = '';
    cdAviso('Tipo de deficiência adicionado.', 'success');
  }
}

function cdMudarPublico(id, aplica_a) { return cdPedido(`${CD_CAT}/${id}`, 'PATCH', { aplica_a }); }
function cdAlternar(base, id, ativo) { return cdPedido(`${base}/${id}`, 'PATCH', { ativo }); }

window.carregarCategoriasDeficiencias = carregarCategoriasDeficiencias;
