/**
 * SIGEIMA - PAINEL-ESCOLA | Funcionários da Secretaria
 * Exclusivo da Direcção da Escola (Director da Escola e Director Pedagógico): a API recusa os outros perfis.
 */
let fsDados = [];
let fsFuncoes = [];
let fsPode = false;
const FS_URL = '/api/v1/escola-admin/funcionarios-secretaria';
const FS_OUTRA = '__outra__';

function fsEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

async function carregarFuncionariosSecretaria() {
  const corpo = document.getElementById('fsCorpo');
  if (!corpo) return;
  try {
    const r = await apiFetch(FS_URL, { noCache: true });
    if (!r || !r.success) throw new Error('falha');
    fsDados = r.data || [];
    fsFuncoes = r.funcoes || [];
    fsPode = !!r.pode_cadastrar;
    const novo = document.getElementById('fsBtnNovo');
    if (novo) novo.style.display = fsPode ? '' : 'none';
  } catch (_) {
    corpo.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-danger">Não foi possível carregar. Esta página é exclusiva da Direcção da Escola.</td></tr>';
    return;
  }
  const sel = document.getElementById('fsFiltroFuncao');
  const guarda = sel.value;
  const funcoes = Array.from(new Set(fsDados.map(f => f.funcao).filter(Boolean))).sort((a, b) => a.localeCompare(b, 'pt'));
  sel.innerHTML = '<option value="">Todas as funções</option>' + funcoes.map(f => `<option value="${fsEsc(f)}">${fsEsc(f)}</option>`).join('');
  sel.value = funcoes.includes(guarda) ? guarda : '';
  fsDesenhar();
}

function fsDesenhar() {
  const corpo = document.getElementById('fsCorpo');
  if (!corpo) return;
  const funcao = document.getElementById('fsFiltroFuncao').value;
  const estado = document.getElementById('fsFiltroEstado').value;
  const q = (document.getElementById('fsPesquisa').value || '').toLowerCase().trim();
  const lista = fsDados.filter(f =>
    (!funcao || f.funcao === funcao) &&
    (estado === '' || (estado === '1') === !!f.ativo) &&
    (!q || (f.nome || '').toLowerCase().includes(q) || (f.codigo_acesso || '').toLowerCase().includes(q)));
  const total = document.getElementById('fsTotal');
  total.textContent = lista.length;
  if (!fsDados.length) {
    corpo.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-muted">Ainda não há funcionários da Secretaria registados.</td></tr>';
    return;
  }
  if (!lista.length) {
    corpo.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-muted">Nenhum funcionário corresponde aos filtros.</td></tr>';
    return;
  }
  corpo.innerHTML = lista.map(f => `
    <tr class="${f.ativo ? '' : 'text-muted'}">
      <td><span class="badge bg-dark font-monospace">${fsEsc(f.codigo_acesso || '-')}</span></td>
      <td><strong>${fsEsc(f.nome)}</strong></td>
      <td>${f.role === 'CHEFE_SECRETARIA' ? '<span class="badge bg-primary">' + fsEsc(f.funcao) + '</span>' : fsEsc(f.funcao || '-')}
        ${f.categoria ? '<div class="small text-muted">' + fsEsc(f.categoria) + (f.area_formacao ? ' · ' + fsEsc(f.area_formacao) : '') + '</div>' : ''}</td>
      <td>${fsEsc(f.telefone || '-')}</td>
      <td><span class="badge ${f.ativo ? 'bg-success' : 'bg-danger'}">${f.ativo ? 'Activo' : 'Inactivo'}</span></td>
      <td class="text-end text-nowrap">${state.user?.role !== 'DAP' ? `<button class="btn btn-outline-secondary btn-sm" onclick="fsDocumentos('${fsEsc(f.id)}')" title="Documentos de identificação"><i class="bi bi-person-vcard"></i></button>` : ''}
        ${fsPode && f.role !== 'CHEFE_SECRETARIA' ? `
        <button class="btn btn-outline-primary btn-sm" onclick="fsAbrirFormulario('${fsEsc(f.id)}')"><i class="bi bi-pencil"></i> Editar</button>
        <button class="btn btn-sm ${f.ativo ? 'btn-outline-danger' : 'btn-outline-success'}" onclick="fsAlternarEstado('${fsEsc(f.id)}', ${f.ativo ? 'false' : 'true'})">
          ${f.ativo ? '<i class="bi bi-slash-circle"></i> Desactivar' : '<i class="bi bi-check-circle"></i> Reactivar'}
        </button>` : ''}
      </td>
    </tr>`).join('');
}

async function fsAbrirFormulario(id) {
  const f = id ? fsDados.find(x => x.id === id) : null;
  let ops;
  try {
    ops = await SigeFicha.opcoes(true);
  } catch (_) {
    if (typeof mostrarToast === 'function') mostrarToast('Não foi possível carregar as categorias e deficiências.', 'danger');
    return;
  }
  const sugeridas = fsFuncoes.length ? fsFuncoes : ['Chefe da Secretaria', 'Administrativo'];
  const nova = f && !sugeridas.includes(f.funcao);
  const opcoes = sugeridas.map(s => `<option value="${fsEsc(s)}"${f && f.funcao === s ? ' selected' : ''}>${fsEsc(s)}</option>`).join('')
    + `<option value="${FS_OUTRA}"${nova ? ' selected' : ''}>Outra função...</option>`;
  abrirModal(f ? 'Editar funcionário da Secretaria' : 'Novo funcionário da Secretaria', `
    <div class="mb-3">
      <label class="form-label fw-bold small">Nome completo *</label>
      <input type="text" id="fsNome" class="form-control" maxlength="255" value="${fsEsc(f ? f.nome : '')}">
    </div>
    <div class="mb-3">
      <label class="form-label fw-bold small">Função na Secretaria *</label>
      <select id="fsFuncao" class="form-select" onchange="document.getElementById('fsFuncaoOutraBox').style.display = this.value === '${FS_OUTRA}' ? 'block' : 'none'">${opcoes}</select>
      <div id="fsFuncaoOutraBox" class="mt-2" style="display: ${nova ? 'block' : 'none'};">
        <input type="text" id="fsFuncaoOutra" class="form-control" maxlength="80" placeholder="Escreva a função" value="${nova ? fsEsc(f.funcao) : ''}">
      </div>
      <div class="form-text">Só pode haver um Chefe da Secretaria activo. Os restantes funcionários entram com o perfil de Secretaria.</div>
    </div>
    ${SigeFicha.html('fsF', f, { categorias: ops.categorias_secretaria, opcoes: ops })}
    <div class="row g-2 mb-3">
      <div class="col-md-6">
        <label class="form-label fw-bold small">Telefone</label>
        <input type="text" id="fsTelefone" class="form-control" inputmode="tel" maxlength="30" value="${fsEsc(f ? f.telefone : '')}">
      </div>
      <div class="col-md-6">
        <label class="form-label fw-bold small">E-mail (opcional)</label>
        <input type="email" id="fsEmail" class="form-control" maxlength="254" value="${f && !/@sige\.edu\.mz$/i.test(f.email || '') ? fsEsc(f.email) : ''}">
      </div>
    </div>
    <div class="mb-2">${SigeId.bloco('fsDocs', 'funcionario', f ? f.id : null)}</div>
    <div id="fsErro" class="text-danger small mb-2"></div>
    <div class="d-flex justify-content-end gap-2">
      <button type="button" class="btn btn-outline-secondary" onclick="fecharModal()">Cancelar</button>
      <button type="button" class="btn btn-primary" id="fsGuardar" onclick="fsGuardar('${f ? fsEsc(f.id) : ''}')"><i class="bi bi-check2 me-1"></i>Guardar</button>
    </div>`);
  if (f && f.tem_foto) SigeFicha.carregarFoto('fsF', `${FS_URL}/${f.id}`);
  SigeId.montar('fsDocs');
}

async function fsGuardar(id) {
  const sel = document.getElementById('fsFuncao').value;
  const funcao = sel === FS_OUTRA ? document.getElementById('fsFuncaoOutra').value.trim() : sel;
  const erro = document.getElementById('fsErro');
  const btn = document.getElementById('fsGuardar');
  const nome = document.getElementById('fsNome').value.trim();
  const ficha = SigeFicha.ler('fsF');
  if (nome.length < 3) { erro.textContent = 'Indique o nome completo do funcionário.'; return; }
  if (!funcao) { erro.textContent = 'Indique a função do funcionário na Secretaria.'; return; }
  if (ficha.erro) { erro.textContent = ficha.erro; return; }
  const corpo = {
    ...ficha.campos,
    nome,
    funcao,
    telefone: document.getElementById('fsTelefone').value.trim(),
    email: document.getElementById('fsEmail').value.trim(),
  };
  erro.textContent = '';
  btn.disabled = true;
  try {
    const r = await apiFetch(id ? `${FS_URL}/${id}` : FS_URL, { method: id ? 'PATCH' : 'POST', body: JSON.stringify(corpo) });
    if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível guardar.');
    const falhasDocs = id ? '' : await SigeId.enviarPendentes('fsDocs', r.data.id);
    if (falhasDocs) alert(`Funcionário registado, mas estes documentos não foram carregados:\n\n${falhasDocs}`);
    fecharModal();
    if (typeof mostrarToast === 'function') {
      mostrarToast(id ? 'Funcionário actualizado.' : `Funcionário registado. Código de acesso: ${r.data.codigo_acesso}.`, 'success');
    }
    await carregarFuncionariosSecretaria();
  } catch (e) {
    erro.textContent = e.message || 'Não foi possível guardar.';
    btn.disabled = false;
  }
}

async function fsAlternarEstado(id, ativo) {
  const f = fsDados.find(x => x.id === id);
  if (!f) return;
  if (!ativo && !confirm(`Desactivar ${f.nome}? Deixa de poder entrar no sistema.`)) return;
  try {
    const r = await apiFetch(`${FS_URL}/${id}`, { method: 'PATCH', body: JSON.stringify({ ativo }) });
    if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível alterar o estado.');
    await carregarFuncionariosSecretaria();
  } catch (e) {
    if (typeof mostrarToast === 'function') mostrarToast(e.message || 'Não foi possível alterar o estado.', 'danger');
  }
}

// Exporta a lista com os mesmos filtros que o ecrã mostra (função, estado e pesquisa por nome)
async function fsExportar(formato) {
  if (!fsDados.length) {
    if (typeof mostrarToast === 'function') mostrarToast('Ainda não há funcionários registados para exportar.', 'warning');
    return;
  }
  const p = new URLSearchParams({ formato });
  const funcao = document.getElementById('fsFiltroFuncao').value;
  const estado = document.getElementById('fsFiltroEstado').value;
  const q = (document.getElementById('fsPesquisa').value || '').trim();
  if (funcao) p.set('funcao', funcao);
  if (estado) p.set('estado', estado);
  if (q) p.set('q', q);
  if (typeof mostrarToast === 'function') mostrarToast('A preparar o documento...', 'info');
  const ok = await downloadFicheiroBinario(`${FS_URL}/exportar?${p.toString()}`, `Funcionarios_da_Secretaria.${formato}`);
  if (ok && typeof mostrarToast === 'function') mostrarToast('Documento descarregado.', 'success');
}

function fsDocumentos(id) {
  const f = fsDados.find(x => x.id === id);
  if (f) SigeId.abrir('funcionario', id, f.nome);
}

window.carregarFuncionariosSecretaria = carregarFuncionariosSecretaria;
