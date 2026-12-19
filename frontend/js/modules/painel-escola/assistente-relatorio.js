// Relatório do Assistente (Super Admin e Direcção). API: GET /api/v1/assistente/relatorio/?dias=
const REL_ROTULO_INTENCAO = { desconhecida: 'Sem resposta', fora_do_painel: 'Fora do painel', navegacao: 'Onde fica…', escolher_escola: 'Pediu escola' };
const REL_COR_MOTIVO = { 'sem resposta': 'danger', 'fora do painel': 'secondary', 'não útil': 'warning' };

function relKpi(titulo, valor, cor, dica) {
  return `<div class="col-6 col-md"><div class="card border-0 shadow-sm h-100"><div class="card-body py-2 text-center">
    <div class="fs-4 fw-bold text-${cor}">${valor}</div><div class="small text-muted" title="${escapeHtml(dica || '')}">${escapeHtml(titulo)}</div></div></div></div>`;
}

// IA para perguntas livres: só o Super Admin vê e grava. As chaves ficam no servidor; aqui só se sabe se existem.
function relIaMostrar(d) {
  document.getElementById('relIaMinha').value = d.config.minha;
  document.getElementById('relIaClaude').checked = d.config.para_claude;
  document.getElementById('relIaGemini').checked = d.config.para_gemini;
  const estados = (d.ias || []).map(i => `${i.nome}: ${i.com_chave ? 'chave pronta' : 'falta a chave no servidor'}`);
  document.getElementById('relIaEstado').textContent = `${estados.join(' · ')} · Hoje: ${d.hoje} de ${d.limite} perguntas`;
}

async function relIaCarregar() {
  const card = document.getElementById('relIaCard');
  if (!card) return;
  if (state.user?.role !== 'SUPERADMIN') { card.style.display = 'none'; return; }
  try {
    relIaMostrar(await apiFetch('/api/v1/assistente/ia/', { noCache: true }));
    card.style.display = '';
  } catch (e) {
    card.style.display = 'none';
    mostrarToast(e.message || 'Não foi possível ler a configuração da IA.', 'danger');
  }
}

window.relIaGuardar = async function () {
  const btn = document.getElementById('relIaBtn');
  btn.disabled = true;
  try {
    const d = await apiFetch('/api/v1/assistente/ia/', { method: 'POST', body: JSON.stringify({
      minha: document.getElementById('relIaMinha').value,
      para_claude: document.getElementById('relIaClaude').checked,
      para_gemini: document.getElementById('relIaGemini').checked,
    }) });
    relIaMostrar(d);
    mostrarToast('Escolha da IA guardada.', 'success');
  } catch (e) {
    mostrarToast(e.message || 'Não foi possível guardar.', 'danger');
  } finally {
    btn.disabled = false;
  }
};

window.relCarregar = async function () {
  relIaCarregar();
  const dias = document.getElementById('relDias')?.value || 30;
  const kpis = document.getElementById('relKpis');
  try {
    const d = await apiFetch(`/api/v1/assistente/relatorio/?dias=${encodeURIComponent(dias)}`, { noCache: true });
    const t = d?.taxas || {};
    if (!d?.total) {
      kpis.innerHTML = relKpi('Perguntas', 0, 'primary', '');
      document.getElementById('relTabelaMelhorar').innerHTML = '<tr><td colspan="4" class="text-center py-4 text-muted">Ainda não houve perguntas ao assistente neste período.</td></tr>';
      document.getElementById('relTabelaIntencoes').innerHTML = '<tr><td class="text-center py-3 text-muted">Sem registos.</td></tr>';
      document.getElementById('relTabelaPerfis').innerHTML = '<tr><td class="text-center py-3 text-muted">Sem registos.</td></tr>';
      return;
    }
    kpis.innerHTML = relKpi('Perguntas', d.total, 'primary', 'Total no período')
      + relKpi('Sem resposta', `${t.sem_resposta_pct}%`, t.sem_resposta_pct > 10 ? 'danger' : 'success', 'O assistente não percebeu a pergunta')
      + relKpi('Fora do painel', `${t.fora_do_painel_pct}%`, 'secondary', 'Recusadas por não pertencerem ao painel do utilizador')
      + relKpi('Úteis', `${t.util_pct}%`, 'success', `${t.com_feedback} resposta(s) com feedback`)
      + relKpi('Não úteis', `${t.nao_util_pct}%`, t.nao_util_pct > 5 ? 'warning' : 'success', 'Marcadas com 👎');
    const verEscolas = d.ambito === 'plataforma';
    document.getElementById('relColEscola').style.display = verEscolas ? '' : 'none';
    const linhas = (d.perguntas_a_melhorar || []).map(p => `<tr>
      <td class="ps-3 small">${escapeHtml(p.pergunta)}</td><td class="text-center">${p.vezes}</td>
      <td>${(p.motivos || []).map(m => `<span class="badge bg-${REL_COR_MOTIVO[m] || 'secondary'} me-1">${escapeHtml(m)}</span>`).join('')}</td>
      <td class="pe-3 small text-muted" style="${verEscolas ? '' : 'display:none'}">${escapeHtml((p.escolas || []).join(', '))}</td></tr>`).join('');
    document.getElementById('relTabelaMelhorar').innerHTML = linhas || '<tr><td colspan="4" class="text-center py-4 text-muted">Nenhuma pergunta a melhorar neste período.</td></tr>';
    document.getElementById('relTabelaIntencoes').innerHTML = (d.por_intencao || []).map(r =>
      `<tr><td class="small ps-3">${escapeHtml(REL_ROTULO_INTENCAO[r.intencao] || r.intencao)}</td><td class="text-end pe-3">${r.n}</td></tr>`).join('');
    document.getElementById('relTabelaPerfis').innerHTML = (d.por_perfil || []).map(r =>
      `<tr><td class="small ps-3">${escapeHtml(r.usuario__role || 'Plataforma')}</td><td class="text-end pe-3">${r.n}</td></tr>`).join('');
  } catch (e) {
    kpis.innerHTML = '';
    document.getElementById('relTabelaMelhorar').innerHTML = `<tr><td colspan="4" class="text-center py-4 text-danger">${escapeHtml(e.message || 'Erro ao carregar o relatório.')}</td></tr>`;
  }
};

// Lista "perguntas a melhorar" em CSV (Excel), com coluna de decisão para a revisão semanal.
window.relExportar = async function () {
  const dias = document.getElementById('relDias')?.value || 30;
  try {
    const headers = {};
    const token = state.token || sessionStorage.getItem('sige_token') || localStorage.getItem('sige_token');
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const tenant = (state.user?.role === 'SUPERADMIN' ? localStorage.getItem('sige_selected_tenant') : null) || state.tenant?.id || state.user?.escola_id;
    if (tenant) headers['X-Tenant-ID'] = tenant;
    const resp = await fetch(formatarUrlApi(`/api/v1/assistente/relatorio/?dias=${encodeURIComponent(dias)}&formato=csv`), { headers });
    if (!resp.ok) throw new Error(`Erro ${resp.status} ao exportar`);
    const url = URL.createObjectURL(await resp.blob());
    const a = document.createElement('a');
    a.href = url;
    a.download = `perguntas-a-melhorar-${dias}d.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  } catch (e) {
    mostrarToast(e.message || 'Não foi possível exportar.', 'danger');
  }
};

// O router chama relCarregar() sempre que o ecrã é aberto.
