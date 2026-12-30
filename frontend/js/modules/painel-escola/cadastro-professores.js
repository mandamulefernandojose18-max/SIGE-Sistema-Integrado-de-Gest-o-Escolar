/**
 * SIGEIMA - PAINEL-ESCOLA | Cadastro de Todos os Professores (Secretaria)
 * Ficha pessoal completa, partilhada com os funcionários da Secretaria (js/ficha-pessoal.js).
 * Para o professor a «categoria» é a carreira docente.
 */
let cpDados = [];
const CP_URL = '/api/v1/professores/';
const CP_CHAVE = { categoriaChave: 'carreira' };

function cpEsc(t) { return SigeFicha.esc(t); }

async function carregarCadastroProfessores() {
  const corpo = document.getElementById('cpCorpo');
  if (!corpo) return;
  try {
    const r = await apiFetch(CP_URL, { noCache: true });
    if (!r || !r.success) throw new Error('falha');
    cpDados = r.data || [];
  } catch (_) {
    corpo.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-danger">Não foi possível carregar os professores.</td></tr>';
    return;
  }
  const sel = document.getElementById('cpFiltroCategoria');
  const guarda = sel.value;
  const cats = Array.from(new Set(cpDados.map(p => p.carreira).filter(Boolean))).sort((a, b) => a.localeCompare(b, 'pt'));
  sel.innerHTML = '<option value="">Todas as categorias</option>' + cats.map(c => `<option value="${cpEsc(c)}">${cpEsc(c)}</option>`).join('');
  sel.value = cats.includes(guarda) ? guarda : '';
  cpDesenhar();
}

function cpDesenhar() {
  const corpo = document.getElementById('cpCorpo');
  if (!corpo) return;
  const cat = document.getElementById('cpFiltroCategoria').value;
  const estado = document.getElementById('cpFiltroEstado').value;
  const q = (document.getElementById('cpPesquisa').value || '').toLowerCase().trim();
  const lista = cpDados.filter(p =>
    (!cat || p.carreira === cat) &&
    (estado === '' || (estado === '1') === !!p.ativo) &&
    (!q || [p.nome, p.apelido, p.codigo, p.nuit, p.area_formacao, p.especialidade].some(v => (v || '').toLowerCase().includes(q))));
  document.getElementById('cpTotal').textContent = lista.length;
  if (!cpDados.length) {
    corpo.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-muted">Ainda não há professores registados. Use «Novo professor» para cadastrar o primeiro.</td></tr>';
    return;
  }
  if (!lista.length) {
    corpo.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-muted">Nenhum professor corresponde aos filtros.</td></tr>';
    return;
  }
  corpo.innerHTML = lista.map(p => `
    <tr class="${p.ativo ? '' : 'text-muted'}">
      <td><span class="badge bg-dark font-monospace">${cpEsc(p.codigo || '-')}</span></td>
      <td><strong>${cpEsc([p.nome, p.apelido].filter(Boolean).join(' '))}</strong>${p.data_nascimento ? '' : ' <span class="badge bg-warning text-dark" title="Ficha pessoal por completar">Ficha incompleta</span>'}</td>
      <td>${p.genero === 'F' ? 'Feminino' : p.genero === 'M' ? 'Masculino' : '-'}</td>
      <td>${cpEsc(p.carreira || '-')}</td>
      <td>${cpEsc(p.area_formacao || p.especialidade || '-')}</td>
      <td><small>${cpEsc(p.telefone || '-')}<br>${cpEsc(p.email || '')}</small></td>
      <td><span class="badge ${p.ativo ? 'bg-success' : 'bg-danger'}">${p.ativo ? 'Activo' : 'Inactivo'}</span></td>
      <td class="text-end text-nowrap">
        <button class="btn btn-outline-primary btn-sm" onclick="cpAbrirFormulario('${cpEsc(p.id)}')"><i class="bi bi-pencil"></i> Editar</button>
        <button class="btn btn-outline-secondary btn-sm" onclick="cpDocumentos('${cpEsc(p.id)}')" title="Documentos de identificação"><i class="bi bi-person-vcard"></i></button>
        <button class="btn btn-sm ${p.ativo ? 'btn-outline-danger' : 'btn-outline-success'}" onclick="cpAlternarEstado('${cpEsc(p.id)}', ${p.ativo ? 'false' : 'true'})">
          ${p.ativo ? '<i class="bi bi-slash-circle"></i> Desactivar' : '<i class="bi bi-check-circle"></i> Reactivar'}
        </button>
      </td>
    </tr>`).join('');
}

async function cpAbrirFormulario(id) {
  const p = id ? cpDados.find(x => x.id === id) : null;
  let ops;
  try {
    ops = await SigeFicha.opcoes(true);
  } catch (_) {
    if (typeof mostrarToast === 'function') mostrarToast('Não foi possível carregar as categorias e deficiências.', 'danger');
    return;
  }
  const CP_OPCOES = { categoriaChave: 'carreira', categorias: ops.categorias_professor, opcoes: ops };
  abrirModal(p ? 'Editar ficha do professor' : 'Novo professor', `
    <div class="row g-2 mb-2">
      <div class="col-md-7">
        <label class="form-label fw-bold small">Nome *</label>
        <input type="text" id="cpNome" class="form-control" maxlength="255" value="${cpEsc(p ? p.nome : '')}">
      </div>
      <div class="col-md-5">
        <label class="form-label fw-bold small">Apelido</label>
        <input type="text" id="cpApelido" class="form-control" maxlength="100" value="${cpEsc(p ? p.apelido : '')}">
      </div>
    </div>
    ${SigeFicha.html('cpF', p, CP_OPCOES)}
    <div class="row g-2 mb-3">
      <div class="col-md-6">
        <label class="form-label fw-bold small">E-mail *</label>
        <input type="email" id="cpEmail" class="form-control" maxlength="254" value="${cpEsc(p ? p.email : '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label fw-bold small">Telefone</label>
        <input type="text" id="cpTelefone" class="form-control" inputmode="tel" maxlength="30" value="${cpEsc(p ? p.telefone : '')}">
      </div>
    </div>
    ${p ? `<div class="small text-muted mb-2">Código de acesso: <span class="badge bg-dark font-monospace">${cpEsc(p.codigo || '-')}</span> (fixo, não muda).</div>` : ''}
    <div class="mb-2">${SigeId.bloco('cpDocs', 'professor', p ? p.id : null)}</div>
    <div id="cpErro" class="text-danger small mb-2"></div>
    <div class="d-flex justify-content-end gap-2">
      <button type="button" class="btn btn-outline-secondary" onclick="fecharModal()">Cancelar</button>
      <button type="button" class="btn btn-primary" id="cpGuardar" onclick="cpGuardar('${p ? cpEsc(p.id) : ''}')"><i class="bi bi-check2 me-1"></i>Guardar</button>
    </div>`);
  if (p && p.tem_foto) SigeFicha.carregarFoto('cpF', `${CP_URL}${p.id}/foto/`);
  SigeId.montar('cpDocs');
}

async function cpGuardar(id) {
  const erro = document.getElementById('cpErro');
  const btn = document.getElementById('cpGuardar');
  const nome = document.getElementById('cpNome').value.trim();
  const email = document.getElementById('cpEmail').value.trim();
  const ficha = SigeFicha.ler('cpF', CP_CHAVE);
  if (nome.length < 3) { erro.textContent = 'Indique o nome do professor.'; return; }
  if (ficha.erro) { erro.textContent = ficha.erro; return; }
  if (!email) { erro.textContent = 'Indique o e-mail do professor.'; return; }
  const corpo = {
    ...ficha.campos,
    nome,
    apelido: document.getElementById('cpApelido').value.trim(),
    email,
    telefone: document.getElementById('cpTelefone').value.trim(),
    especialidade: ficha.campos.area_formacao,
  };
  erro.textContent = '';
  btn.disabled = true;
  try {
    const r = await apiFetch(id ? `${CP_URL}${id}/` : CP_URL, { method: id ? 'PATCH' : 'POST', body: JSON.stringify(corpo) });
    if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível guardar.');
    const falhasDocs = id ? '' : await SigeId.enviarPendentes('cpDocs', r.data.id);
    if (falhasDocs) alert(`Professor registado, mas estes documentos não foram carregados:\n\n${falhasDocs}`);
    fecharModal();
    if (typeof mostrarToast === 'function') {
      mostrarToast(id ? 'Ficha do professor actualizada.' : `Professor registado. Código de acesso: ${r.data.codigo}.`, 'success');
    }
    await carregarCadastroProfessores();
  } catch (e) {
    erro.textContent = e.message || 'Não foi possível guardar.';
    btn.disabled = false;
  }
}

async function cpAlternarEstado(id, ativo) {
  const p = cpDados.find(x => x.id === id);
  if (!p) return;
  if (!ativo && !confirm(`Desactivar ${p.nome}?`)) return;
  try {
    const r = await apiFetch(`${CP_URL}${id}/`, { method: 'PATCH', body: JSON.stringify({ ativo }) });
    if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível alterar o estado.');
    await carregarCadastroProfessores();
  } catch (e) {
    if (typeof mostrarToast === 'function') mostrarToast(e.message || 'Não foi possível alterar o estado.', 'danger');
  }
}

function cpDocumentos(id) {
  const p = cpDados.find(x => x.id === id);
  if (p) SigeId.abrir('professor', id, [p.nome, p.apelido].filter(Boolean).join(' '));
}

window.carregarCadastroProfessores = carregarCadastroProfessores;
