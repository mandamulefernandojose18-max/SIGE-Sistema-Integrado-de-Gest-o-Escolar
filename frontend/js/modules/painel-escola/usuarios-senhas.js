/**
 * SIGEIMA - PAINEL-ESCOLA | Cofre de Credenciais da Escola
 * Ficheiro de código independente do menu: usuarios-senhas.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 */
// ==================== COFRE DE CREDENCIAIS DA ESCOLA ====================
// cacheUsuariosCofre: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).

function _escSenha(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML;
}

// ---- Folha de acessos da turma (PDF): filtros em cascata Classe → Secção / Área → Turma ----
let _folhaTurmas = [];

function _opcaoFolha(valor, texto) {
  return '<option value="' + _escSenha(valor).replace(/"/g, '&quot;') + '">' + _escSenha(texto) + '</option>';
}

async function carregarFolhaAcessosFiltros() {
  const selClasse = document.getElementById('faClasse');
  if (!selClasse) return;
  const ano = document.getElementById('usuariosSenhasAnoSelect')?.value || '';
  try {
    const r = await apiFetch('/api/v1/escola-admin/folha-acessos/turmas' + (ano ? '?ano=' + encodeURIComponent(ano) : ''), { noCache: true });
    _folhaTurmas = (r && Array.isArray(r.data)) ? r.data : [];
  } catch (_) {
    _folhaTurmas = [];
  }
  const classes = Array.from(new Set(_folhaTurmas.map(t => t.classe)));
  selClasse.innerHTML = _opcaoFolha('', classes.length ? 'Seleccione a classe' : 'Sem turmas cadastradas neste ano lectivo')
    + classes.map(c => _opcaoFolha(c, c)).join('');
  selClasse.disabled = !classes.length;
  folhaMudouClasse();
}

function folhaMudouClasse() {
  const classe = document.getElementById('faClasse')?.value || '';
  const selArea = document.getElementById('faArea');
  if (!selArea) return;
  const areas = Array.from(new Set(_folhaTurmas.filter(t => t.classe === classe).map(t => t.area)));
  selArea.innerHTML = _opcaoFolha('', classe ? 'Seleccione a secção / área' : 'Seleccione primeiro a classe')
    + areas.map(a => _opcaoFolha(a, a)).join('');
  selArea.disabled = !classe;
  folhaMudouArea();
}

function folhaMudouArea() {
  const classe = document.getElementById('faClasse')?.value || '';
  const area = document.getElementById('faArea')?.value || '';
  const selTurma = document.getElementById('faTurma');
  if (!selTurma) return;
  const turmas = _folhaTurmas.filter(t => t.classe === classe && t.area === area);
  selTurma.innerHTML = _opcaoFolha('', area ? 'Seleccione a turma' : 'Seleccione primeiro a secção / área')
    + turmas.map(t => _opcaoFolha(t.id, t.nome)).join('');
  selTurma.disabled = !area;
  folhaMudouTurma();
}

function folhaMudouTurma() {
  const btn = document.getElementById('faEmitir');
  if (btn) btn.disabled = !(document.getElementById('faTurma')?.value);
}

async function emitirFolhaAcessos() {
  const turma = document.getElementById('faTurma')?.value || '';
  if (!turma) return;
  const t = _folhaTurmas.find(x => x.id === turma) || {};
  const btn = document.getElementById('faEmitir');
  if (btn) btn.disabled = true;
  try {
    await downloadFicheiroBinario('/api/v1/escola-admin/folha-acessos/pdf?turma=' + encodeURIComponent(turma),
      'Folha_Acessos_' + String((t.classe || '') + '_' + (t.nome || 'turma')).replace(/[^A-Za-z0-9]+/g, '_') + '.pdf');
  } finally {
    folhaMudouTurma();
  }
}

async function carregarCofreUsuarios() {
  const container = document.getElementById('tabelaCofreUsuariosCorpo');
  if (!container) return;
  carregarFolhaAcessosFiltros();
  container.innerHTML = '<tr><td colspan="8" class="text-center py-4"><div class="spinner-border text-primary spinner-border-sm me-2"></div>A aceder ao cofre da escola...</td></tr>';
  try {
    const res = await apiFetch('/api/v1/escola-admin/usuarios-credenciais');
    if (res && res.success && Array.isArray(res.data)) {
      cacheUsuariosCofre = res.data;
      renderizarTabelaCofreUsuarios(cacheUsuariosCofre);
    } else {
      container.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-danger">Falha ao carregar credenciais.</td></tr>';
    }
  } catch (err) {
    const safeMsg = (err.message || 'Falha de rede').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    container.innerHTML = '<tr><td colspan="8" class="text-center py-4 text-danger">Erro: ' + safeMsg + '</td></tr>';
  }
}

function renderizarTabelaCofreUsuarios(lista) {
  const tbody = document.getElementById('tabelaCofreUsuariosCorpo');
  if (!tbody) return;

  const dados = Array.isArray(lista) ? lista : [];
  if (dados.length === 0) {
    tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-4">Nenhum utilizador encontrado no cofre.</td></tr>';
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

    const codEscapado = (u.codigo_acesso || '').replace(/'/g, "\\'");
    const badgeSenha = u.senha_redefinida
      ? '<span class="badge bg-info bg-opacity-10 text-dark border border-info ms-1" style="font-size: 0.68rem;" title="O utilizador personalizou a sua senha">Senha Redefinida</span>'
      : '<span class="badge bg-warning bg-opacity-25 text-dark border border-warning ms-1" style="font-size: 0.68rem;" title="Ainda não mudou a senha inicial">Senha inicial</span>';

    return `
      <tr>
        <td>
          <span class="badge bg-dark text-white font-monospace">${u.codigo_acesso || '-'}</span>
          <div class="mt-1">${badgeSenha}</div>
          <div class="mt-1 small">${(u.senha_actual || u.senha_inicial)
            ? (u.senha_inicial ? 'Senha inicial: ' : 'Senha actual: ') + '<code class="user-select-all">' + _escSenha(u.senha_actual || u.senha_inicial) + '</code>'
            : (u.regra_senha_inicial
              ? '<span class="text-muted">Entra com ' + _escSenha(u.regra_senha_inicial) + '</span>'
              : '<span class="text-muted">Senha escolhida pelo utilizador</span>')}</div>
        </td>
        <td><strong>${u.nome || '-'}</strong></td>
        <td><code>${u.email || '-'}</code></td>
        <td><span class="badge bg-secondary">${u.role || '-'}</span></td>
        <td>${u.telefone || '-'}</td>
        <td><small class="text-muted">${dtAcesso}</small></td>
        <td><span class="badge ${u.ativo ? 'bg-success' : 'bg-danger'}">${u.ativo ? 'Activo' : 'Inactivo'}</span></td>
        <td class="text-end">
          <button class="btn btn-outline-warning btn-sm" onclick="modalRedefinirSenhaUsuario('${u.id}', '${(u.nome || '').replace(/'/g, "\\'")}', '${codEscapado}')">
            <i class="bi bi-key me-1"></i> Gerir Senha
          </button>
        </td>
      </tr>
    `;
  }).join('');
}

function renderizarTabelaCofre(lista) {
  renderizarTabelaCofreUsuarios(lista);
}

function filtrarUsuariosCofre() {
  const termo = (document.getElementById('filtroUsuarioCofre')?.value || '').toLowerCase().trim();
  const role = document.getElementById('filtroRoleCofre')?.value || '';

  const filtrados = (cacheUsuariosCofre || []).filter(u => {
    const bateTexto = !termo ||
      (u.nome || '').toLowerCase().includes(termo) ||
      (u.email || '').toLowerCase().includes(termo) ||
      (u.codigo_acesso || '').toLowerCase().includes(termo);
    const bateRole = !role || u.role === role;
    return bateTexto && bateRole;
  });

  renderizarTabelaCofreUsuarios(filtrados);
}

// Exportação global explícita para evitar erros de escopo
window.carregarCofreUsuarios = carregarCofreUsuarios;
window.renderizarTabelaCofreUsuarios = renderizarTabelaCofreUsuarios;
window.renderizarTabelaCofre = renderizarTabelaCofre;
window.filtrarUsuariosCofre = filtrarUsuariosCofre;
window.carregarFolhaAcessosFiltros = carregarFolhaAcessosFiltros;
window.folhaMudouClasse = folhaMudouClasse;
window.folhaMudouArea = folhaMudouArea;
window.folhaMudouTurma = folhaMudouTurma;
window.emitirFolhaAcessos = emitirFolhaAcessos;
