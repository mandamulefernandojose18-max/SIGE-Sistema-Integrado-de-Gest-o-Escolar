/**
 * SIGEIMA - Finanças | Contas de Pagamento da Escola.
 * Cada escola cadastra as suas; as do Super Admin só servem as assinaturas e nunca entram aqui.
 */
function linhaBancoEscolaHtml(b = {}) {
  const campo = (nome, rotulo, max, col) => `<div class="col-sm-${col}"><input type="text" class="form-control form-control-sm" data-campo="${nome}" placeholder="${rotulo}" aria-label="${rotulo}" maxlength="${max}" value="${escapeHtml(b[nome] || '')}"></div>`;
  return `<div class="row g-2 mb-2 linha-banco-escola">${campo('banco', 'Banco', 80, 2)}${campo('conta', 'N.º da conta', 40, 3)}${campo('nib', 'NIB (21 dígitos)', 30, 3)}${campo('titular', 'Titular', 150, 3)}
    <div class="col-sm-1 text-end"><button type="button" class="btn btn-sm btn-outline-danger" title="Retirar esta conta" onclick="this.closest('.linha-banco-escola').remove()"><i class="bi bi-x-lg"></i></button></div></div>`;
}

function adicionarBancoEscola() {
  const caixa = document.getElementById('bancosEscola');
  if (caixa && caixa.children.length < 10) caixa.insertAdjacentHTML('beforeend', linhaBancoEscolaHtml());
}

const CAMPOS_CONTAS = { ceNumerarioLocal: 'numerario_local', ceMpesaNumero: 'mpesa_numero', ceMpesaTitular: 'mpesa_titular',
  ceEmolaNumero: 'emola_numero', ceEmolaTitular: 'emola_titular' };

function preencherContasPagamento(c) {
  Object.entries(CAMPOS_CONTAS).forEach(([id, campo]) => { const el = document.getElementById(id); if (el) el.value = c[campo] || ''; });
  const aceita = document.getElementById('ceNumerarioAceita');
  if (aceita) aceita.checked = !!c.numerario_aceita;
  const pos = document.getElementById('cePosAceita');
  if (pos) pos.checked = !!c.pos_aceita;
  const caixa = document.getElementById('bancosEscola');
  if (caixa) caixa.innerHTML = (c.bancos || []).map(linhaBancoEscolaHtml).join('');
}

let contasGravadas = {};

// Já gravadas: campos fechados até «Editar» e gravação por «Actualizar». Sem nada gravado: abertos, com «Guardar».
function modoContasPagamento(editar) {
  const temContas = (contasGravadas.formas || []).length > 0;
  const campos = document.getElementById('camposContasEscola');
  if (campos) campos.disabled = !editar;
  const mostrar = (id, sim) => document.getElementById(id)?.classList.toggle('d-none', !sim);
  mostrar('btnEditarContas', temContas && !editar);
  mostrar('btnCancelarContas', temContas && editar);
  mostrar('btnGuardarContas', editar);
  const rotulo = document.getElementById('rotuloGuardarContas');
  if (rotulo) rotulo.textContent = temContas ? 'Actualizar' : 'Guardar';
}

function editarContasPagamento() { modoContasPagamento(true); }

function cancelarEdicaoContas() {
  preencherContasPagamento(contasGravadas);
  modoContasPagamento(false);
}

async function carregarContasPagamento() {
  // Só se pode guardar depois de ler o que está gravado (para não apagar contas com um formulário vazio)
  contasGravadas = {};
  modoContasPagamento(false);
  preencherContasPagamento({});
  try {
    const res = await apiFetch('/api/v1/pagamentos/contas-escola/');
    if (!res?.success) throw new Error(res?.message || '');
    contasGravadas = res.data;
    preencherContasPagamento(contasGravadas);
    modoContasPagamento(!(contasGravadas.formas || []).length);
  } catch (err) {
    mostrarNotificacao(err.message || 'Não foi possível abrir as contas de pagamento.', 'danger');
  }
}

async function guardarContasPagamento(event) {
  event.preventDefault();
  const btn = document.getElementById('btnGuardarContas');
  const corpo = { numerario_aceita: !!document.getElementById('ceNumerarioAceita')?.checked,
    pos_aceita: !!document.getElementById('cePosAceita')?.checked };
  Object.entries(CAMPOS_CONTAS).forEach(([id, campo]) => { corpo[campo] = document.getElementById(id)?.value?.trim() || ''; });
  corpo.bancos = [...document.querySelectorAll('.linha-banco-escola')]
    .map(l => Object.fromEntries([...l.querySelectorAll('[data-campo]')].map(i => [i.dataset.campo, i.value.trim()])))
    .filter(b => Object.values(b).some(Boolean));
  if (btn) btn.disabled = true;
  try {
    const res = await apiFetch('/api/v1/pagamentos/contas-escola/', { method: 'PUT', body: JSON.stringify(corpo) });
    if (!res?.success) throw new Error(res?.message || 'Falha ao guardar.');
    contasGravadas = res.data;
    preencherContasPagamento(contasGravadas);
    modoContasPagamento(!(contasGravadas.formas || []).length);
    mostrarNotificacao('Contas de pagamento guardadas.', 'success');
  } catch (err) {
    mostrarNotificacao(err.message || 'Falha ao guardar as contas.', 'danger');
  } finally {
    if (btn) btn.disabled = false;
  }
}

window.carregarContasPagamento = carregarContasPagamento;
