/**
 * SIGEIMA - PAINEL-ALUNO | Material Didáctico & Escolar
 * Ficheiro de código independente do menu: material-escolar.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 */
// ==================== MATERIAL ESCOLAR POR CLASSE ====================
state.materialEscolar = {
  classeAtiva: 'TODAS',
  materiais: [],
  classes: []
};

// CLASSES_SISTEMA_ORDEM já é declarada em app.js (redeclarar com const impede este módulo de executar).

// ---------- Aluno: ano -> classe real -> disciplina (da sua área/secção) -> material ----------
function _escolaAtivaMaterialAluno() {
  return state.tenant?.id || state.user?.escola_id || '';
}

function _htmlEstadoMaterialAluno(icone, titulo, texto) {
  return `<div class="col-12 text-center py-5"><div class="p-4 bg-light rounded-4 border d-inline-block">
    <i class="bi ${icone} text-muted display-4 d-block mb-2"></i>
    <h6 class="fw-bold text-secondary mb-1">${titulo}</h6>
    <p class="text-muted small mb-0">${texto}</p></div></div>`;
}

async function carregarMaterialEscolarAluno() {
  const grelha = document.getElementById('grelhaMateriaisEscolares');
  const badge = document.getElementById('badgeClasseAtiva');
  const contador = document.getElementById('contadorMateriaisEncontrados');
  const selDisc = document.getElementById('filtroMaterialDisciplinaSelect');
  const btnCarregar = document.getElementById('btnCarregarMaterial');
  if (btnCarregar) btnCarregar.style.display = 'none';
  if (typeof garantirAnosAluno === 'function') await garantirAnosAluno();

  const ano = String(state.anosPorView?.['material-escolar'] || '');
  const reg = (state.anosAluno || []).find(a => String(a.ano) === ano);
  const classe = reg?.classe || '';
  state.materialEscolar.classeAtiva = classe;
  state.materialEscolar.materiais = [];
  state.materialEscolar.disciplinaId = '';

  const selClasse = document.getElementById('filtroMaterialClasseSelect');
  if (selClasse) {
    selClasse.innerHTML = classe ? `<option value="${classe}">${classe}</option>` : '<option value="">Sem matrícula neste ano</option>';
    selClasse.disabled = true;
  }
  if (badge) badge.textContent = classe || 'Sem classe';
  if (contador) contador.textContent = '';

  if (!classe) {
    if (selDisc) { selDisc.innerHTML = '<option value="">--</option>'; selDisc.disabled = true; }
    if (grelha) grelha.innerHTML = _htmlEstadoMaterialAluno('bi-folder-x', 'Sem matrícula neste ano', 'Não existe matrícula sua no ano lectivo seleccionado.');
    return;
  }

  try {
    const res = await apiFetch(`/api/v1/material-escolar/disciplinas-aluno?ano=${encodeURIComponent(ano)}`);
    const discs = (res && res.success && Array.isArray(res.data)) ? res.data : [];
    if (selDisc) {
      selDisc.innerHTML = '<option value="">-- Escolha a disciplina --</option>' +
        discs.map(d => `<option value="${d.id}">${String(d.nome).replace(/</g, '&lt;')}</option>`).join('');
      selDisc.disabled = false;
      selDisc.onchange = () => selecionarDisciplinaMaterialAluno(selDisc.value);
    }
    if (grelha) {
      grelha.innerHTML = discs.length
        ? _htmlEstadoMaterialAluno('bi-journal-bookmark', 'Escolha a disciplina', 'Seleccione a disciplina para ver e descarregar o material escolar.')
        : _htmlEstadoMaterialAluno('bi-folder-x', 'Sem disciplinas', 'Ainda não existem disciplinas registadas para a sua classe e secção.');
    }
  } catch (err) {
    if (grelha) grelha.innerHTML = `<div class="col-12"><div class="alert alert-danger text-center">Erro ao contactar o servidor: ${err.message || ''}</div></div>`;
  }
}

async function selecionarDisciplinaMaterialAluno(disciplinaId) {
  const grelha = document.getElementById('grelhaMateriaisEscolares');
  const contador = document.getElementById('contadorMateriaisEncontrados');
  state.materialEscolar.disciplinaId = disciplinaId || '';
  if (!disciplinaId) {
    state.materialEscolar.materiais = [];
    if (contador) contador.textContent = '';
    if (grelha) grelha.innerHTML = _htmlEstadoMaterialAluno('bi-journal-bookmark', 'Escolha a disciplina', 'Seleccione a disciplina para ver e descarregar o material escolar.');
    return;
  }
  const ano = String(state.anosPorView?.['material-escolar'] || '');
  // Ao mudar de disciplina mostra logo todos os materiais dela (sem filtros antigos a esconder resultados)
  const selTipo = document.getElementById('filtroMaterialTipo');
  const inpBusca = document.getElementById('filtroMaterialBusca');
  if (selTipo) selTipo.value = '';
  if (inpBusca) inpBusca.value = '';
  if (contador) contador.textContent = 'A carregar...';
  if (grelha) grelha.innerHTML = '<div class="col-12 text-center py-5"><div class="spinner-border text-primary"></div></div>';
  try {
    const res = await apiFetch(`/api/v1/material-escolar?disciplina_id=${encodeURIComponent(disciplinaId)}&ano=${encodeURIComponent(ano)}`);
    if (state.materialEscolar.disciplinaId !== disciplinaId) return; // o aluno já escolheu outra disciplina
    state.materialEscolar.materiais = (res && res.success) ? (res.data || []) : [];
    filtrarMateriaisEscolares();
  } catch (err) {
    if (grelha) grelha.innerHTML = `<div class="col-12"><div class="alert alert-danger text-center">Erro ao contactar o servidor: ${err.message || ''}</div></div>`;
  }
}

async function carregarPainelMaterialEscolar(classeFiltro) {
  if (state.user?.role === 'ALUNO') return carregarMaterialEscolarAluno();
  if (classeFiltro !== undefined) {
    state.materialEscolar.classeAtiva = classeFiltro;
  }
  const grelha = document.getElementById('grelhaMateriaisEscolares');
  const badgeAtiva = document.getElementById('badgeClasseAtiva');
  const btnCarregar = document.getElementById('btnCarregarMaterial');
  const isAluno = state.user?.role === 'ALUNO';

  if (btnCarregar) {
    btnCarregar.style.display = isAluno ? 'none' : '';
  }

  // Escola ativa do usuário / inspeção
  const escolaAtivaId = (state.user?.role === 'SUPERADMIN' ? localStorage.getItem('sige_selected_tenant') : null)
    || state.tenant?.id
    || state.user?.escola_id;

  // Limpar materiais em memória antes de carregar para evitar resquícios entre escolas
  state.materialEscolar.materiais = [];

  try {
    // 1. Obter contagens por classe estritamente da escola ativa
    const paramEscola = escolaAtivaId ? `?escola_id=${encodeURIComponent(escolaAtivaId)}` : '';
    const resClasses = await apiFetch(`/api/v1/material-escolar/classes${paramEscola}`);
    if (resClasses.success) {
      state.materialEscolar.classes = resClasses.data || [];
      if (isAluno) {
        // Classe real do aluno no ano lectivo escolhido (nunca a 1ª da lista de classes do sistema)
        const anoSel = String(state.anosPorView?.['material-escolar'] || '');
        const reg = (state.anosAluno || []).find(a => String(a.ano) === anoSel);
        state.materialEscolar.classeAtiva = reg?.classe || '';
      }
      renderizarBotoesClasses();
    }

    if (badgeAtiva) {
      badgeAtiva.textContent = state.materialEscolar.classeAtiva === 'TODAS' ? 'Todas as Classes' : state.materialEscolar.classeAtiva;
    }

    if (isAluno && !state.materialEscolar.classeAtiva) {
      state.materialEscolar.materiais = [];
      filtrarMateriaisEscolares();
      return;
    }

    // 2. Obter materiais da classe seleccionada estritamente da escola ativa
    const queryParts = [];
    if (state.materialEscolar.classeAtiva !== 'TODAS') {
      queryParts.push(`classe=${encodeURIComponent(state.materialEscolar.classeAtiva)}`);
    }
    if (escolaAtivaId) {
      queryParts.push(`escola_id=${encodeURIComponent(escolaAtivaId)}`);
    }
    const query = queryParts.length > 0 ? `?${queryParts.join('&')}` : '';
    const resMat = await apiFetch(`/api/v1/material-escolar${query}`);
    if (resMat.success) {
      state.materialEscolar.materiais = resMat.data || [];
      filtrarMateriaisEscolares();
    } else {
      if (grelha) grelha.innerHTML = `<div class="col-12"><div class="alert alert-warning text-center">Não foi possível carregar os materiais escolares.</div></div>`;
    }
  } catch (err) {
    if (grelha) grelha.innerHTML = `<div class="col-12"><div class="alert alert-danger text-center">Erro ao contactar o servidor: ${err.message || ''}</div></div>`;
  }
}

function renderizarBotoesClasses() {
  const container = document.getElementById('containerBotoesClassesMateriais') || document.getElementById('containerBotoesClasses');
  if (!container) return;

  const isAluno = state.user?.role === 'ALUNO';
  const selectMaterialClasse = document.getElementById('filtroMaterialClasseSelect');
  if (isAluno) {
    const clsAluno = state.materialEscolar.classeAtiva;
    const qtd = state.materialEscolar.classes.find(c => c.classe === clsAluno)?.totalMateriais || 0;
    if (selectMaterialClasse) {
      selectMaterialClasse.innerHTML = clsAluno
        ? `<option value="${clsAluno}">${clsAluno} (${qtd})</option>`
        : '<option value="">Sem matrícula neste ano</option>';
      selectMaterialClasse.disabled = true;
    }
    return;
  }

  const totalGeral = state.materialEscolar.classes.reduce((acc, c) => acc + (c.totalMateriais || 0), 0);
  const mapaContagens = new Map(state.materialEscolar.classes.map(c => [c.classe, c.totalMateriais || 0]));

  if (selectMaterialClasse) {
    selectMaterialClasse.disabled = false;
    let optHtml = `<option value="TODAS">Todas as Classes (${totalGeral})</option>`;
    CLASSES_SISTEMA_ORDEM.forEach(cls => {
      const qtd = mapaContagens.get(cls) || 0;
      optHtml += `<option value="${cls}">${cls} (${qtd})</option>`;
    });
    selectMaterialClasse.innerHTML = optHtml;
    selectMaterialClasse.value = state.materialEscolar.classeAtiva || 'TODAS';
  }
}

function selecionarClasseMaterial(classe) {
  if (state.user?.role === 'ALUNO') return; // Aluno não pode trocar para outras classes
  state.materialEscolar.classeAtiva = classe;
  const badgeAtiva = document.getElementById('badgeClasseAtiva');
  if (badgeAtiva) badgeAtiva.textContent = classe === 'TODAS' ? 'Todas as Classes' : classe;
  const selectMaterialClasse = document.getElementById('filtroMaterialClasseSelect');
  if (selectMaterialClasse && selectMaterialClasse.value !== classe) {
    selectMaterialClasse.value = classe;
  }
  renderizarBotoesClasses();
  carregarPainelMaterialEscolar(classe);
}

// filtrarMateriaisEscolares: usa-se a versao do js/app.js.

function descarregarMaterialEscolarArquivo(id, nome) {
  downloadFicheiroBinario(`/api/v1/material-escolar/${id}/download`, nome);
}

// modalCarregarMaterialEscolar: usa-se a versao do js/app.js.

function alternarAbaUploadMaterial(tipo) {
  const btnFile = document.getElementById('tab-file-btn');
  const btnLink = document.getElementById('tab-link-btn');
  const blocoFile = document.getElementById('blocoUploadArquivo');
  const blocoLink = document.getElementById('blocoUploadLink');

  if (tipo === 'arquivo') {
    btnFile.classList.add('active');
    btnLink.classList.remove('active');
    blocoFile.style.display = 'block';
    blocoLink.style.display = 'none';
  } else {
    btnFile.classList.remove('active');
    btnLink.classList.add('active');
    blocoFile.style.display = 'none';
    blocoLink.style.display = 'block';
  }
}

async function eliminarMaterialEscolar(id, titulo) {
  if (!confirm(`Tem a certeza que deseja eliminar o material escolar "${titulo}"?`)) return;
  try {
    const res = await apiFetch(`/api/v1/material-escolar/${id}`, { method: 'DELETE' });
    if (res.success) {
      alert('Material removido com sucesso!');
      carregarPainelMaterialEscolar();
    } else {
      alert(res.message || 'Erro ao remover material');
    }
  } catch (err) {
    alert(`Erro ao eliminar material: ${err.message}`);
  }
}

