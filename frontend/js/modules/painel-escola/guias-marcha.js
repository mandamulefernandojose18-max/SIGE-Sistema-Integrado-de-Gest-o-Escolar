/**
 * SIGEIMA - PAINEL-SECRETARIA | Guias de Marcha
 * Exclusivo da Secretaria (a API recusa os outros perfis). Exporta em PDF, com a assinatura da Chefe da Secretaria.
 */
let gmDados = null;
const gmEscolhidos = new Set();
const GM_URL = '/api/v1/escola-admin/guias-marcha';

function gmEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function gmEl(id) {
  return document.getElementById(id);
}

function gmAviso(msg, tipo) {
  if (typeof mostrarToast === 'function') mostrarToast(msg, tipo);
}

async function carregarGuiasMarcha() {
  const estado = gmEl('gmEstado');
  if (!estado) return;
  try {
    const r = await apiFetch(GM_URL, { noCache: true });
    if (!r || !r.success) throw new Error((r && r.message) || '');
    gmDados = r;
  } catch (e) {
    gmEl('gmFormulario').style.display = 'none';
    estado.style.display = '';
    estado.textContent = e.message || 'Não foi possível carregar. Esta página é da Secretaria.';
    return;
  }
  gmEl('gmChefe').textContent = gmDados.chefe_nome
    ? `Assina: ${gmDados.chefe_nome} (Chefe da Secretaria) · ${gmDados.chefe_categoria || 'sem categoria registada'}`
    : 'Sem Chefe da Secretaria registada';
  if (!gmDados.funcionarios.length) {
    gmEl('gmFormulario').style.display = 'none';
    estado.style.display = '';
    estado.textContent = 'Ainda não há funcionários activos registados nesta escola.';
    return;
  }
  estado.style.display = 'none';
  gmEl('gmFormulario').style.display = '';

  const manter = (sel, html) => {
    const antes = sel.value;
    sel.innerHTML = html;
    if (Array.from(sel.options).some(o => o.value === antes)) sel.value = antes;
  };
  const tipoAntes = gmEl('gmTipo').value;
  manter(gmEl('gmTipo'), gmDados.tipos.map(t => `<option value="${gmEsc(t.chave)}">${gmEsc(t.nome)}</option>`).join(''));
  manter(gmEl('gmGrupo'), '<option value="">Todos os grupos</option>'
    + gmDados.grupos.map(g => `<option value="${gmEsc(g.chave)}">${gmEsc(g.nome)}</option>`).join(''));
  manter(gmEl('gmPorPagina'), gmDados.por_pagina.map(n => `<option value="${n}">${n} ${n === 1 ? 'guia' : 'guias'} por página</option>`).join(''));
  if (!tipoAntes) gmMudarTipo();
  if (!gmEl('gmLocal').value) gmEl('gmLocal').value = gmDados.local || '';
  if (!gmEl('gmEmissao').value) {
    const hoje = new Date();
    gmEl('gmEmissao').value = new Date(hoje.getTime() - hoje.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  }
  const existentes = new Set(gmDados.funcionarios.map(f => f.id));
  Array.from(gmEscolhidos).forEach(id => { if (!existentes.has(id)) gmEscolhidos.delete(id); });
  gmDesenharLista();
}

function gmMudarTipo() {
  const t = gmDados && gmDados.tipos.find(x => x.chave === gmEl('gmTipo').value);
  if (!t) return;
  gmEl('gmFinalidade').value = t.finalidade;
  gmEl('gmRegressoRotulo').textContent = t.rotulo_fim;
}

function gmDoGrupo() {
  const grupo = gmEl('gmGrupo').value;
  return gmDados.funcionarios.filter(f => !grupo || f.grupo === grupo);
}

// Quem vai receber guia: todo o grupo, ou os escolhidos (limitados ao grupo seleccionado)
function gmSelecionados() {
  const lista = gmDoGrupo();
  return gmEl('gmParaQuem').value === 'todos' ? lista : lista.filter(f => gmEscolhidos.has(f.id));
}

function gmDesenharLista() {
  if (!gmDados) return;
  const escolher = gmEl('gmParaQuem').value === 'escolher';
  gmEl('gmEscolha').style.display = escolher ? '' : 'none';
  if (escolher) {
    const q = (gmEl('gmPesquisa').value || '').toLowerCase().trim();
    const lista = gmDoGrupo().filter(f => !q || f.nome.toLowerCase().includes(q));
    gmEl('gmLista').innerHTML = lista.length ? lista.map(f => `
      <label class="d-flex align-items-center gap-2 py-1">
        <input type="checkbox" class="form-check-input m-0" value="${gmEsc(f.id)}" ${gmEscolhidos.has(f.id) ? 'checked' : ''} onchange="gmMarcar(this)">
        <span><strong>${gmEsc(f.nome)}</strong> <span class="small text-muted">${gmEsc(f.funcao)}</span></span>
      </label>`).join('') : '<div class="text-muted small">Nenhum funcionário corresponde à selecção.</div>';
  }
  gmActualizarResumo();
}

function gmMarcar(caixa) {
  if (caixa.checked) gmEscolhidos.add(caixa.value);
  else gmEscolhidos.delete(caixa.value);
  gmActualizarResumo();
}

function gmActualizarResumo() {
  if (!gmDados) return;
  const n = gmSelecionados().length;
  const porPagina = Number(gmEl('gmPorPagina').value) || 1;
  const paginas = Math.ceil(n / porPagina);
  gmEl('gmResumo').textContent = n
    ? `${n} ${n === 1 ? 'guia' : 'guias'} em ${paginas} ${paginas === 1 ? 'página' : 'páginas'}`
    : 'Nenhum funcionário seleccionado';
  gmEl('gmBtnPdf').disabled = !n;
}

async function gmExportarPDF() {
  const lista = gmSelecionados();
  if (!lista.length) return gmAviso('Escolha pelo menos um funcionário.', 'warning');
  const tipo = gmEl('gmTipo').value;
  const finalidade = gmEl('gmFinalidade').value.trim();
  const partida = gmEl('gmPartida').value;
  const regresso = gmEl('gmRegresso').value;
  if (tipo === 'OUTRO' && !finalidade) return gmAviso('Indique o motivo da guia.', 'warning');
  if (partida && regresso && regresso < partida) return gmAviso('A segunda data não pode ser anterior à data de partida.', 'warning');

  const logo = validarLogoInstituicaoParaDownload();
  if (!logo.valido) return gmAviso(logo.mensagem, 'danger');

  const url = await resolverUrlComCarimbo(`${GM_URL}/pdf`);
  if (url === null) return; // Cancelar: não emite nada

  const todos = gmEl('gmParaQuem').value === 'todos';
  const corpo = {
    tipo, finalidade,
    destino: gmEl('gmDestino').value.trim(),
    data_partida: partida,
    data_regresso: regresso,
    transporte: gmEl('gmTransporte').value.trim(),
    observacoes: gmEl('gmObservacoes').value.trim(),
    local: gmEl('gmLocal').value.trim(),
    data_emissao: gmEl('gmEmissao').value,
    numero_inicial: gmEl('gmNumero').value,
    por_pagina: Number(gmEl('gmPorPagina').value) || 1,
    grupo: gmEl('gmGrupo').value,
    todos,
    funcionarios: todos ? [] : lista.map(f => f.id),
  };
  const btn = gmEl('gmBtnPdf');
  btn.disabled = true;
  gmAviso('A preparar o documento...', 'info');
  const pedir = () => {
    const h = { 'Content-Type': 'application/json' };
    if (state.token) h.Authorization = `Bearer ${state.token}`;
    const escola = (state.user?.role === 'SUPERADMIN' ? localStorage.getItem('sige_selected_tenant') : null)
      || state.tenant?.id || state.user?.escola_id;
    if (escola) h['X-Tenant-ID'] = escola;
    return fetch(formatarUrlApi(url), { method: 'POST', headers: h, body: JSON.stringify(corpo) });
  };
  try {
    let res = await pedir();
    if (res.status === 401 && await renovarTokenAcesso()) res = await pedir();
    if (!res.ok) {
      let msg = '';
      try { const j = await res.json(); msg = j.message || j.detail || j.error || ''; } catch (_) {}
      throw new Error(msg || `Não foi possível gerar o PDF (HTTP ${res.status}).`);
    }
    const blob = await res.blob();
    const nome = ((res.headers.get('content-disposition') || '').match(/filename="([^"]+)"/) || [])[1] || 'Guias_de_Marcha.pdf';
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = nome;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    gmAviso('Documento descarregado.', 'success');
  } catch (e) {
    gmAviso(e.message || 'Não foi possível gerar o PDF.', 'danger');
  } finally {
    gmActualizarResumo();
  }
}

window.carregarGuiasMarcha = carregarGuiasMarcha;
