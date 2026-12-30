/**
 * SIGEIMA - PAINEL-SUPERADMIN | Cofre de Credenciais Master
 * Ficheiro de código independente do menu: usuarios-senhas.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 * Filtros em cascata (Escola → Sector/Portal → pesquisa), paginação e exportação feitos no servidor: altura constante para n utilizadores.
 * Só se mostram utilizadores depois de escolher a escola (ou de pesquisar por código, nome ou e-mail).
 */
// ==================== COFRE DE CREDENCIAIS MASTER ====================
const estadoCofre = { pagina: 1, paginas: 1, temporizador: null, escolasCarregadas: false };
// cacheUsuariosCofre: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).

function _escCofre(v) {
  return typeof escapeHtml === 'function'
    ? escapeHtml(String(v ?? ''))
    : String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

async function carregarOpcoesEscolasCofre() {
  if (estadoCofre.escolasCarregadas) return;
  const sel = document.getElementById('filtroEscolaCofre');
  if (!sel) return;
  try {
    const res = await apiFetch('/api/v1/saas-admin/escolas-opcoes');
    if (res && res.success && Array.isArray(res.data)) {
      sel.innerHTML = '<option value="">Seleccione a escola</option>' + res.data.map(e =>
        `<option value="${_escCofre(e.id)}">${_escCofre(e.codigo ? e.codigo + ' — ' : '')}${_escCofre(e.nome)}</option>`).join('');
      estadoCofre.escolasCarregadas = true;
    }
  } catch (err) {
    console.warn('Não foi possível carregar as escolas para o filtro:', err);
  }
}

// Sectores e portais (cada um agrupa perfis); o servidor valida o mesmo conjunto.
const SECTORES_COFRE = [
  ['direccao', 'Direcção'], ['pedagogico', 'Sector Pedagógico'], ['secretaria', 'Secretaria'], ['financas', 'Finanças'],
  ['professores', 'Portal do Professor'], ['alunos', 'Portal do Aluno'], ['encarregados', 'Portal do Encarregado'],
];

function _filtrosCofre() {
  return {
    escola: document.getElementById('filtroEscolaCofre')?.value || '',
    sector: document.getElementById('filtroSectorCofre')?.value || '',
    q: (document.getElementById('filtroUsuarioCofre')?.value || '').trim(),
  };
}

// Escola escolhida → liberta o sector/portal (dependente) e os botões de exportar; sem escola ficam bloqueados.
function cofreMudouEscola() {
  const { escola } = _filtrosCofre();
  const sel = document.getElementById('filtroSectorCofre');
  if (sel) {
    sel.innerHTML = escola
      ? '<option value="">Todos os sectores e portais</option>' + SECTORES_COFRE.map(([id, nome]) => `<option value="${id}">${_escCofre(nome)}</option>`).join('')
      : '<option value="">Seleccione primeiro a escola</option>';
    sel.disabled = !escola;
    sel.value = '';
  }
  filtrarUsuariosCofre();
}

function _estadoBotoesExportarCofre() {
  const { escola } = _filtrosCofre();
  ['cofreExportarPdf', 'cofreExportarXlsx'].forEach(id => { const b = document.getElementById(id); if (b) b.disabled = !escola; });
}

async function carregarCofreUsuarios() {
  const container = document.getElementById('tabelaCofreUsuariosCorpo');
  if (!container) return;
  carregarOpcoesEscolasCofre();
  _estadoBotoesExportarCofre();
  const { escola, sector, q } = _filtrosCofre();
  const info0 = document.getElementById('cofrePaginacaoInfo');
  // Sem escola nem pesquisa (mín. 3 letras) não se pede nem se mostra nada: a interface mantém a mesma altura.
  if (!escola && q.length < 3) {
    container.innerHTML = '<tr><td colspan="9" class="text-center text-muted py-4">Seleccione a escola (ou pesquise por código, nome ou e-mail, com pelo menos 3 letras) para ver os utilizadores.</td></tr>';
    if (info0) info0.textContent = '';
    const a0 = document.getElementById('cofrePagAnterior'); const s0 = document.getElementById('cofrePagSeguinte');
    if (a0) a0.disabled = true;
    if (s0) s0.disabled = true;
    cacheUsuariosCofre = [];
    return;
  }
  container.innerHTML = '<tr><td colspan="9" class="text-center py-4"><div class="spinner-border text-primary spinner-border-sm me-2"></div>A aceder ao cofre seguro...</td></tr>';

  const params = new URLSearchParams({ pagina: estadoCofre.pagina, tamanho: 25 });
  if (escola) params.set('escola', escola);
  if (sector) params.set('sector', sector);
  if (q) params.set('q', q);

  try {
    const res = await apiFetch('/api/v1/escola-admin/usuarios-credenciais?' + params.toString());
    if (res && res.success && Array.isArray(res.data)) {
      cacheUsuariosCofre = res.data;
      const meta = res.meta || { total: res.data.length, pagina: 1, paginas: 1 };
      estadoCofre.pagina = meta.pagina;
      estadoCofre.paginas = meta.paginas;
      renderizarTabelaCofreUsuarios(cacheUsuariosCofre);
      const info = document.getElementById('cofrePaginacaoInfo');
      if (info) info.textContent = `${meta.total} utilizador(es) · página ${meta.pagina} de ${meta.paginas}`;
      const ant = document.getElementById('cofrePagAnterior');
      const seg = document.getElementById('cofrePagSeguinte');
      if (ant) ant.disabled = meta.pagina <= 1;
      if (seg) seg.disabled = meta.pagina >= meta.paginas;
    } else {
      container.innerHTML = '<tr><td colspan="9" class="text-center py-4 text-danger">Falha ao carregar credenciais.</td></tr>';
    }
  } catch (err) {
    container.innerHTML = '<tr><td colspan="9" class="text-center py-4 text-danger">Erro: ' + _escCofre(err.message || 'Falha de rede') + '</td></tr>';
  }
}

function renderizarTabelaCofreUsuarios(lista) {
  const tbody = document.getElementById('tabelaCofreUsuariosCorpo');
  if (!tbody) return;

  const dados = Array.isArray(lista) ? lista : [];
  if (dados.length === 0) {
    tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted py-4">Nenhum utilizador encontrado para os filtros seleccionados.</td></tr>';
    return;
  }

  tbody.innerHTML = dados.map(u => {
    let dtAcesso = 'Nunca';
    if (u.ultimo_acesso) {
      try {
        const dt = new Date(u.ultimo_acesso);
        dtAcesso = dt.toLocaleDateString('pt-PT') + ' ' + dt.toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit' });
      } catch (_) {
        dtAcesso = u.ultimo_acesso;
      }
    }

    const badgeSenha = u.senha_redefinida
      ? '<span class="badge bg-info bg-opacity-10 text-dark border border-info ms-1" style="font-size: 0.68rem;" title="O utilizador personalizou a sua senha">Senha Redefinida</span>'
      : '<span class="badge bg-warning bg-opacity-25 text-dark border border-warning ms-1" style="font-size: 0.68rem;" title="Ainda não mudou a senha inicial">Senha inicial</span>';

    // Valores em atributos data-*: o browser decodifica-os, sem risco de quebrar o JavaScript inline.
    return `
      <tr>
        <td>
          <span class="badge bg-dark text-white font-monospace">${_escCofre(u.codigo_acesso || '-')}</span>
          <div class="mt-1">${badgeSenha}</div>
          <div class="mt-1 small">${(u.senha_actual || u.senha_inicial)
            ? (u.senha_inicial ? 'Senha inicial: ' : 'Senha actual: ') + '<code class="user-select-all">' + _escCofre(u.senha_actual || u.senha_inicial) + '</code>'
            : '<span class="text-muted">Senha mudada antes de haver cópia: reponha em Gerir Senha</span>'}</div>
        </td>
        <td><strong>${_escCofre(u.nome || '-')}</strong></td>
        <td><small>${_escCofre(u.escola_nome || (u.role === 'SUPERADMIN' ? 'Plataforma' : '-'))}</small></td>
        <td><code>${_escCofre(u.email || '-')}</code></td>
        <td><span class="badge bg-secondary">${_escCofre(u.role || '-')}</span></td>
        <td>${_escCofre(u.telefone || '-')}</td>
        <td><small class="text-muted">${_escCofre(dtAcesso)}</small></td>
        <td><span class="badge ${u.ativo ? 'bg-success' : 'bg-danger'}">${u.ativo ? 'Activo' : 'Inactivo'}</span></td>
        <td class="text-end">
          <button class="btn btn-outline-warning btn-sm" data-id="${_escCofre(u.id)}" data-nome="${_escCofre(u.nome || '')}" data-cod="${_escCofre(u.codigo_acesso || '')}" onclick="abrirGestaoSenhaCofre(this)">
            <i class="bi bi-key me-1"></i> Gerir Senha
          </button>
        </td>
      </tr>
    `;
  }).join('');
}

function abrirGestaoSenhaCofre(btn) {
  modalRedefinirSenhaUsuario(btn.dataset.id, btn.dataset.nome || '', btn.dataset.cod || '');
}

function renderizarTabelaCofre(lista) {
  renderizarTabelaCofreUsuarios(lista);
}

function filtrarUsuariosCofre(comAtraso) {
  estadoCofre.pagina = 1;
  clearTimeout(estadoCofre.temporizador);
  if (comAtraso === true) {
    estadoCofre.temporizador = setTimeout(carregarCofreUsuarios, 350);
  } else {
    carregarCofreUsuarios();
  }
}

function mudarPaginaCofre(delta) {
  const nova = estadoCofre.pagina + delta;
  if (nova < 1 || nova > estadoCofre.paginas) return;
  estadoCofre.pagina = nova;
  carregarCofreUsuarios();
}

// Exporta (PDF ou Excel) o que o filtro Escola → Sector/Portal → pesquisa mostra, mas completo e não só a página.
async function exportarCofreSuperAdmin(formato) {
  const { escola, sector, q } = _filtrosCofre();
  if (!escola) return;
  const params = new URLSearchParams({ escola, formato });
  if (sector) params.set('sector', sector);
  if (q) params.set('q', q);
  const nomeEscola = document.getElementById('filtroEscolaCofre')?.selectedOptions?.[0]?.textContent || 'escola';
  const nomeSector = document.getElementById('filtroSectorCofre')?.selectedOptions?.[0]?.textContent || 'Todos';
  const base = ('Cofre_' + nomeEscola + '_' + (sector ? nomeSector : 'Todos')).replace(/[^A-Za-z0-9]+/g, '_').slice(0, 70);
  const botoes = ['cofreExportarPdf', 'cofreExportarXlsx'].map(id => document.getElementById(id));
  botoes.forEach(b => { if (b) b.disabled = true; });
  try {
    await downloadFicheiroBinario('/api/v1/escola-admin/usuarios-credenciais/exportar?' + params.toString(), base + '.' + formato);
  } finally {
    _estadoBotoesExportarCofre();
  }
}

// Exportação global explícita para evitar erros de escopo
window.cofreMudouEscola = cofreMudouEscola;
window.exportarCofreSuperAdmin = exportarCofreSuperAdmin;
window.carregarCofreUsuarios = carregarCofreUsuarios;
window.renderizarTabelaCofreUsuarios = renderizarTabelaCofreUsuarios;
window.renderizarTabelaCofre = renderizarTabelaCofre;
window.filtrarUsuariosCofre = filtrarUsuariosCofre;
window.mudarPaginaCofre = mudarPaginaCofre;
window.abrirGestaoSenhaCofre = abrirGestaoSenhaCofre;
