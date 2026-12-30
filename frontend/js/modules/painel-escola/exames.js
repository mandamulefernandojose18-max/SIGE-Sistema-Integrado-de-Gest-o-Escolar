// =====================================================================
// SIGEIMA - Módulo Exames | Pautas Oficiais de Exame (MEC / Moçambique)
// Modelagem e Cálculo Estrito: Dados reais das pautas de frequência,
// lançamento de notas de 1ª e 2ª época, janela de parâmetros (pesos e nota mínima),
// e integração com Certificados e Declarações.
// =====================================================================

window._sigePautaExamesData = null;
window._sigeNotasExameModificadas = new Map();

async function carregarExames(anoParam = null, forcarBusca = false) {
  const container = document.getElementById('view-exames');
  if (!container) return;
  const containerTabela = document.getElementById('containerTabelaPautaExames');
  const rodape = document.getElementById('pautaExameRodapeOficial');
  const cardFiltrosSec = document.getElementById('exameFiltrosSecundarios');
  
  // Enquanto não se escolher o ano e clicar em Buscar, ocultar todas as informações
  if (!forcarBusca && !anoParam) {
    if (containerTabela) containerTabela.innerHTML = '';
    if (rodape) rodape.classList.add('d-none');
    if (cardFiltrosSec) cardFiltrosSec.classList.add('d-none');
    return;
  }
  if (cardFiltrosSec) cardFiltrosSec.classList.remove('d-none');

  // Termos de Exame: só Direcção, DAP e Secretaria (a lógica é a mesma da página da Secretaria)
  const perfilTermos = ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP', 'CHEFE_SECRETARIA', 'SECRETARIA']
    .includes((typeof state !== 'undefined' && state.user && state.user.role) || '');
  document.getElementById('btnTermosExame')?.classList.toggle('d-none', !perfilTermos);
  if (perfilTermos && typeof carregarScriptModulo === 'function') carregarScriptModulo('painel-escola', 'termos-exame');

  // Actualizar imediatamente o cabeçalho oficial com a instituição ativa
  try {
    const escInit = window.state?.tenant || {};
    const escNomeInit = (escInit.nome || 'Escola Secundária de Massinga').toUpperCase();
    const provNomeInit = (escInit.provincia || 'Inhambane').toUpperCase();
    const distNomeInit = (escInit.distrito || 'Massinga').toUpperCase();

    const elEscInit = document.getElementById('pautaExameEscolaNome');
    if (elEscInit) elEscInit.textContent = escNomeInit;
    const elProvInit = document.getElementById('pautaExameProvincia');
    if (elProvInit) elProvInit.textContent = provNomeInit;
    const elDistInit = document.getElementById('pautaExameDistrito');
    if (elDistInit) elDistInit.textContent = distNomeInit;
    const elLogoInit = document.getElementById('pautaExameLogoImg');
    if (elLogoInit && escInit.logo) elLogoInit.src = escInit.logo;
  } catch (_) {}

  // Carregar e sincronizar parâmetros de exame ativos
  try {
    const resParam = await apiFetch('/api/v1/pautas/exames/parametros');
    if (resParam && resParam.success && resParam.parametros) {
      atualizarCamposParametrosExameNaInterface(resParam.parametros);
    }
  } catch (_) {}

  try {
    // 1. Obter classes com regime de exame configurado
    let classesComExame = new Set(['10ª Classe', '12ª Classe']);
    try {
      const resCfg = await apiFetch('/api/v1/escola-admin/classes-exames');
      if (resCfg && resCfg.success && Array.isArray(resCfg.data)) {
        resCfg.data.forEach(item => {
          if (item.tem_exame) {
            classesComExame.add(item.nome);
          }
        });
      }
    } catch (_) {}

    // 2. Obter todas as turmas da instituição
    const resTurmas = await apiFetch('/api/v1/escola-admin/turmas');
    const selectClasse = document.getElementById('exameClasseFilter');
    const selectTurma = document.getElementById('exameTurmaSelect');
    if (!selectClasse || !selectTurma) return;

    if (resTurmas && resTurmas.success && Array.isArray(resTurmas.data)) {
      // Filtrar apenas turmas de classes com regime de exame
      const turmasComExame = resTurmas.data.filter(t => {
        const grau = (t.grau_ano || '').trim();
        const eh10ou12 = /(^|[^\d])(10|12)([ªaº\.\s]|$)/i.test(grau);
        const estaConfigurada = classesComExame.has(grau) || Array.from(classesComExame).some(c => grau.toLowerCase().includes(c.toLowerCase()));
        return eh10ou12 || estaConfigurada || Boolean(t.tem_exame);
      });

      window._sigeTurmasExamesLista = turmasComExame;

      // Extrair classes únicas das turmas com exame
      const classesUnicas = Array.from(new Set(turmasComExame.map(t => t.grau_ano))).filter(Boolean);

      if (classesUnicas.length > 0) {
        selectClasse.innerHTML = classesUnicas.map(c => 
          `<option value="${c}">${c}</option>`
        ).join('');
      } else {
        selectClasse.innerHTML = '<option value="">Sem classes com exame cadastradas</option>';
      }

      filtrarTurmasExamesPorClasse();
    } else {
      selectClasse.innerHTML = '<option value="">Erro ao carregar turmas</option>';
      selectTurma.innerHTML = '<option value="">Nenhuma turma disponível</option>';
    }
  } catch (err) {
    console.error('Erro ao inicializar módulo de exames:', err);
    mostrarToast('Erro ao carregar módulo de exames.', 'danger');
  }
}

function filtrarTurmasExamesPorClasse() {
  const classeSel = document.getElementById('exameClasseFilter')?.value;
  const selectTurma = document.getElementById('exameTurmaSelect');
  if (!selectTurma) return;

  const turmas = window._sigeTurmasExamesLista || [];
  const filtradas = classeSel ? turmas.filter(t => t.grau_ano === classeSel) : turmas;

  if (filtradas.length > 0) {
    selectTurma.innerHTML = filtradas.map(t => {
      const area = t.area && !['geral', 'ensino geral', 'tronco comum'].includes(t.area.toLowerCase()) ? ` (${t.area})` : '';
      return `<option value="${t.id}">${t.grau_ano} &rarr; ${t.nome}${area}</option>`;
    }).join('');
    const _anoSel = document.getElementById('exameAnoSelect')?.value; if (_anoSel) carregarPautaExamesTurma();
  } else {
    selectTurma.innerHTML = '<option value="">Nenhuma turma encontrada para esta classe</option>';
    document.getElementById('containerTabelaPautaExames').innerHTML = `
      <div class="alert alert-warning text-center my-4">
        <i class="bi bi-exclamation-triangle-fill me-2"></i>
        Nenhuma turma com regime de exame registada para a classe selecionada.
      </div>
    `;
    const rodape = document.getElementById('pautaExameRodapeOficial');
    if (rodape) rodape.classList.add('d-none');
  }
}

async function carregarPautaExamesTurma(forcarBusca = true) {
  const anoSelect = document.getElementById('exameAnoSelect');
  const anoLetivo = anoSelect?.value || state.anoLectivoVisualizacao;
  if (!anoLetivo) {
    if (typeof mostrarToast === 'function') {
      mostrarToast('Por favor, selecione primeiro um Ano Lectivo antes de clicar em Buscar.', 'warning');
    }
    return;
  }
  const turmaId = document.getElementById('exameTurmaSelect')?.value;
  const container = document.getElementById('containerTabelaPautaExames');
  if (!turmaId || !container) return;

  container.innerHTML = `
    <div class="text-center py-5">
      <div class="spinner-border text-primary" role="status"></div>
      <p class="small text-muted mt-2">A carregar pauta oficial de exames e a sincronizar com pautas de frequência...</p>
    </div>
  `;

  try {
    const res = await apiFetch(`/api/v1/pautas/exames/turma/${turmaId}?anoLetivo=${anoLetivo}`);
    if (!res || !res.success) {
      container.innerHTML = `
        <div class="alert alert-danger text-center my-4">
          <i class="bi bi-x-circle-fill me-2"></i>
          ${res?.message || 'Não foi possível carregar a pauta de exames para esta turma.'}
        </div>
      `;
      return;
    }

    const d = res.data || res;
    window._sigePautaExamesData = d;
    if (!window._sigeNotasExameModificadas) {
      window._sigeNotasExameModificadas = new Map();
    }
    window._sigeNotasExameModificadas.clear();

    // Actualizar Cabeçalhos Oficiais Moçambique
    const escData = d.escola || window.state?.tenant || {};
    const escNome = (escData.nome || 'Escola Secundária de Massinga').toUpperCase();
    const provNome = (escData.provincia || 'Inhambane').toUpperCase();
    const distNome = (escData.distrito || 'Massinga').toUpperCase();

    const elEsc = document.getElementById('pautaExameEscolaNome');
    if (elEsc) elEsc.textContent = escNome;
    const elProv = document.getElementById('pautaExameProvincia');
    if (elProv) elProv.textContent = provNome;
    const elDist = document.getElementById('pautaExameDistrito');
    if (elDist) elDist.textContent = distNome;

    const elLogo = document.getElementById('pautaExameLogoImg');
    if (elLogo && escData.logo) elLogo.src = escData.logo;

    const grau = d.turma?.grau_ano || '10ª Classe';
    const area = d.turma?.area ? ` / ${d.turma.area}` : '';
    const elClasse = document.getElementById('pautaExameClasseArea');
    if (elClasse) elClasse.textContent = `Classe / Área ou Secção: ${grau}${area}`;

    const elAno = document.getElementById('pautaExameTituloAno');
    if (elAno) elAno.textContent = `PAUTA DE EXAMES / Ano ${anoLetivo}`;

    const elTurmaBadge = document.getElementById('pautaExameTurmaBadge');
    if (elTurmaBadge) elTurmaBadge.textContent = `Turma: ${d.turma?.nome || ''}`;

    const badgeTotal = document.getElementById('badgeTotalCandidatosExame');
    if (badgeTotal) badgeTotal.textContent = `${(d.alunos || []).length} Candidatos`;

    if (d.parametros) {
      atualizarCamposParametrosExameNaInterface(d.parametros);
    }

    renderizarTabelaExamesHtml(d);
  } catch (err) {
    console.error('Erro ao carregar pauta de exames:', err);
    const msg = err?.message || 'Erro de comunicação ao carregar pauta de exames.';
    const safeMsg = typeof escapeHtml === 'function' ? escapeHtml(msg) : msg;
    container.innerHTML = `
      <div class="alert alert-danger text-center my-4 py-3">
        <i class="bi bi-exclamation-triangle-fill fs-4 text-danger d-block mb-2"></i>
        <div class="fw-bold mb-1">${safeMsg}</div>
        <p class="small text-muted mb-3">Não foi possível carregar a pauta de exames desta turma.</p>
        <button type="button" class="btn btn-sm btn-outline-danger" onclick="carregarPautaExamesTurma()">
          <i class="bi bi-arrow-clockwise me-1"></i> Tentar Novamente
        </button>
      </div>
    `;
  }
}

function renderizarTabelaExamesHtml(d) {
  const container = document.getElementById('containerTabelaPautaExames');
  if (!container) return;

  const podeEditar = d.pode_editar !== false;
  const motivoBloqueio = d.motivo_bloqueio || '';

  // Gerir exibição do aviso de permissão de lançamento e estado do botão de salvar
  const elAviso = document.getElementById('avisoBloqueioLancamentoExame');
  const elTextoBloqueio = document.getElementById('textoBloqueioLancamentoExame');
  const btnSalvar = document.getElementById('btnSalvarNotasExame');
  const btnProf = document.getElementById('btnProfessoresExame');

  // Botão de autorizar professores visível apenas para Direcção / DAP
  const userRole = (window.state?.user?.role || '').toUpperCase();
  const isGestao = ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP'].includes(userRole) || !userRole;
  if (btnProf) {
    if (isGestao) btnProf.classList.remove('d-none');
    else btnProf.classList.add('d-none');
  }

  const disciplinasAutorizadas = Array.isArray(d.disciplinas_autorizadas_ids) ? d.disciplinas_autorizadas_ids.map(String) : null;
  const isPermissaoParcial = Boolean(d.is_permissao_parcial && podeEditar);

  if (elAviso && elTextoBloqueio) {
    if (!podeEditar) {
      elAviso.className = 'alert alert-warning py-2 px-3 small d-flex mb-3 shadow-sm border-warning align-items-center';
      elAviso.classList.remove('d-none');
      elTextoBloqueio.textContent = motivoBloqueio || 'O lançamento das notas de exame nesta classe está reservado ao Director Pedagógico ou professores autorizados.';
      if (btnSalvar) {
        btnSalvar.setAttribute('disabled', 'true');
        btnSalvar.classList.add('opacity-50');
      }
    } else if (isPermissaoParcial) {
      elAviso.className = 'alert alert-info py-2 px-3 small d-flex mb-3 shadow-sm border-info align-items-center';
      const nomes = (d.disciplinas_autorizadas_nomes || []).join(', ');
      elAviso.innerHTML = `
        <i class="bi bi-person-check-fill text-primary fs-5 me-2 flex-shrink-0"></i>
        <div>
          <strong>Lançamento Parcial Ativo:</strong> Está autorizado a lançar notas de exame exclusivamente para: <strong>${nomes}</strong>. As restantes disciplinas encontram-se em modo de apenas leitura.
        </div>
      `;
      elAviso.classList.remove('d-none');
      if (btnSalvar) {
        btnSalvar.removeAttribute('disabled');
        btnSalvar.classList.remove('opacity-50');
      }
    } else {
      elAviso.classList.add('d-none');
      if (btnSalvar) {
        btnSalvar.removeAttribute('disabled');
        btnSalvar.classList.remove('opacity-50');
      }
    }
  }

  const disciplinasComExame = d.disciplinas_com_exame || [];
  const disciplinasSemExame = d.disciplinas_sem_exame || [];
  const alunos = d.alunos || [];
  const params = d.parametros || { peso_frequencia: 50, peso_exame: 50, nota_minima_exame: 10 };
  const notaMinima = Number(params.nota_minima_exame || 10);

  if (alunos.length === 0) {
    container.innerHTML = `
      <div class="alert alert-info text-center my-4 py-3">
        <i class="bi bi-info-circle-fill fs-4 text-info d-block mb-2"></i>
        <div class="fw-semibold">Não existem alunos matriculados ativos nesta turma de exame.</div>
        <small class="text-muted">Selecione outra turma no filtro acima para visualizar e lançar notas de exame.</small>
      </div>
    `;
    const rodape = document.getElementById('pautaExameRodapeOficial');
    if (rodape) rodape.classList.add('d-none');
    return;
  }

  if (disciplinasComExame.length === 0 && disciplinasSemExame.length === 0) {
    container.innerHTML = `
      <div class="alert alert-warning text-center my-4 py-3">
        <i class="bi bi-exclamation-triangle-fill fs-4 text-warning d-block mb-2"></i>
        <div class="fw-semibold">Não foram encontradas disciplinas do plano curricular associadas à área desta turma.</div>
        <small class="text-muted">Classe: ${d.turma?.grau_ano || ''} | Área: ${d.turma?.area || 'Geral'}</small>
      </div>
    `;
    const rodape = document.getElementById('pautaExameRodapeOficial');
    if (rodape) rodape.classList.add('d-none');
    return;
  }

  // Montar Cabeçalhos da Tabela Fiel ao Modelo MEC (Ajuste Fino ao Conteúdo)
  let thLinha1 = `
    <th rowspan="3" class="align-middle bg-primary text-white border-end text-nowrap px-2" style="font-size: 0.72rem;">Nº</th>
    <th rowspan="3" class="align-middle bg-primary text-white border-end text-nowrap px-2" style="font-size: 0.72rem;">Nº Candidato</th>
    <th rowspan="3" class="align-middle bg-primary text-white border-end text-start ps-2 text-nowrap px-3" style="font-size: 0.75rem;">Nome do Aluno</th>
    <th rowspan="3" class="align-middle bg-primary text-white border-end text-nowrap px-1" style="font-size: 0.72rem;">Gén.</th>
    <th rowspan="3" class="align-middle bg-primary text-white border-end text-nowrap px-2" style="font-size: 0.72rem;">Turma</th>
  `;

  // Ordem das colunas de disciplinas. 2.º Ciclo (10.ª–12.ª): primeiro com exame, depois sem exame (como sempre).
  // 1.º Ciclo (7.ª–9.ª, agrupar_por_area): CCS → MCN → AP, com linha carregada entre grupos.
  const agruparPorArea = !!d.agrupar_por_area;
  const ordemAreas = { CCS: 0, MCN: 1, AP: 2 };
  const posDisc = {};
  (d.disciplinas || []).forEach((x, i) => { posDisc[String(x.id)] = i; });
  const colunasDisc = [
    ...disciplinasComExame.map(x => ({ disc: x, comExame: true })),
    ...disciplinasSemExame.map(x => ({ disc: x, comExame: false })),
  ];
  if (agruparPorArea) {
    colunasDisc.sort((a, b) =>
      ((ordemAreas[a.disc.area_exame] ?? 3) - (ordemAreas[b.disc.area_exame] ?? 3)) ||
      ((posDisc[String(a.disc.id)] ?? 0) - (posDisc[String(b.disc.id)] ?? 0)));
  }
  colunasDisc.forEach((c, i) => {
    c.inicioGrupo = agruparPorArea && i > 0 && (c.disc.area_exame || '') !== (colunasDisc[i - 1].disc.area_exame || '');
    c.linhaGrossa = c.inicioGrupo ? ' border-left: 3px solid #000 !important;' : '';
  });

  let thLinha2 = '';
  let thLinha3 = '';
  colunasDisc.forEach(c => {
    const disc = c.disc;
    if (c.comExame) {
      thLinha1 += `<th colspan="4" class="text-center bg-primary bg-opacity-10 text-primary fw-bold border-start border-end text-nowrap px-2" style="font-size: 0.75rem;${c.linhaGrossa}">${disc.nome}</th>`;
      thLinha2 += `
      <th rowspan="2" class="bg-light text-dark fw-bold border-end align-middle text-nowrap px-1" style="font-size: 0.68rem;${c.linhaGrossa}">Freq.</th>
      <th colspan="2" class="bg-warning bg-opacity-25 text-dark fw-bold border-end text-nowrap px-1" style="font-size: 0.68rem;">Exame</th>
      <th rowspan="2" class="bg-primary bg-opacity-10 text-primary fw-bold border-end align-middle text-nowrap px-1" style="font-size: 0.68rem;">Média</th>
    `;
      thLinha3 += `
      <th class="bg-warning bg-opacity-10 text-dark fw-bold border-end text-nowrap p-0" style="font-size: 0.65rem; width: 44px; min-width: 44px; max-width: 44px;">1ª</th>
      <th class="bg-warning bg-opacity-10 text-dark fw-bold border-end text-nowrap p-0" style="font-size: 0.65rem; width: 44px; min-width: 44px; max-width: 44px;">2ª</th>
    `;
    } else {
      thLinha1 += `<th rowspan="2" class="text-center bg-light text-dark fw-bold border-start border-end text-nowrap px-2" style="font-size: 0.72rem;${c.linhaGrossa}">${disc.nome}</th>`;
      thLinha3 += `<th class="bg-light text-muted border-end text-nowrap px-1" style="font-size: 0.65rem;${c.linhaGrossa}">Freq.</th>`;
    }
  });

  // RESULTADO FINAL: 3 colunas
  thLinha1 += `<th colspan="3" class="text-center bg-dark text-white fw-bold border-start text-nowrap px-2" style="font-size: 0.75rem;">RESULTADO FINAL</th>`;

  thLinha2 += `
    <th rowspan="2" class="bg-secondary bg-opacity-10 text-dark fw-bold border-end text-nowrap px-2" style="font-size: 0.72rem;">Resultado</th>
    <th rowspan="2" class="bg-secondary bg-opacity-10 text-dark fw-bold border-end text-nowrap px-1" style="font-size: 0.72rem;">MF</th>
    <th rowspan="2" class="bg-secondary bg-opacity-10 text-dark fw-bold text-start ps-2 text-nowrap px-2" style="font-size: 0.72rem;">${agruparPorArea ? 'Secção que Reprovou' : 'Disciplina(s) com Negativa'}</th>
  `;

  // Linhas dos Alunos
  let trsCorpo = '';
  alunos.forEach((aluno, idx) => {
    const discMap = aluno.disciplinas || {};
    const resFinal = aluno.resultado_final || {};
    const sufixoGen = (aluno.genero || 'M').toUpperCase().startsWith('F') ? 'a' : 'o';

    let tdsDiscs = '';

    // Disciplinas (ordem unificada; no 1.º Ciclo agrupadas CCS | MCN | AP)
    colunasDisc.forEach(col => {
      const d = col.disc;
      const dData = discMap[d.id] || {};
      if (!col.comExame) {
        const vFreqSE = dData.frequencia !== undefined && dData.frequencia !== null ? dData.frequencia : '-';
        const corFreqSE = (typeof vFreqSE === 'number' || (!isNaN(Number(vFreqSE)) && vFreqSE !== '-'))
          ? (Number(vFreqSE) >= 9.5 ? 'text-dark fw-bold' : 'text-danger fw-bold')
          : 'text-muted';
        tdsDiscs += `
        <td class="text-center border-end font-monospace small text-nowrap px-2 ${corFreqSE}" style="${col.linhaGrossa}">${vFreqSE}</td>
      `;
        return;
      }
      const rawFreq = (dData.frequencia_decimal !== undefined && dData.frequencia_decimal !== null) ? dData.frequencia_decimal : dData.frequencia;
      const freqNum = (rawFreq !== undefined && rawFreq !== null && rawFreq !== '-' && !isNaN(Number(rawFreq))) ? Number(rawFreq) : null;
      const vFreq = (freqNum !== null) ? (freqNum % 1 === 0 ? freqNum : Number(freqNum.toFixed(2))) : (dData.frequencia !== undefined && dData.frequencia !== null ? dData.frequencia : '-');
      const isExcluido = (freqNum !== null && freqNum <= 9.4);

      const e1Val = (!isExcluido && dData.exame_1epoca !== null && dData.exame_1epoca !== undefined) ? dData.exame_1epoca : '';
      const e2Val = (!isExcluido && dData.exame_2epoca !== null && dData.exame_2epoca !== undefined) ? dData.exame_2epoca : '';
      const vMed = isExcluido ? vFreq : (dData.media !== undefined && dData.media !== null ? dData.media : '-');

      const temE1 = e1Val !== '' && !isNaN(Number(e1Val));
      const numE1 = temE1 ? Number(e1Val) : null;
      const aprovou1e = temE1 && numE1 >= notaMinima;
      const pode2e = temE1 && numE1 < notaMinima;

      const temE2 = e2Val !== '' && !isNaN(Number(e2Val));
      const numE2 = temE2 ? Number(e2Val) : null;

      // Regra Oficial SIGEIMA: NUNCA pintar fundos, valores livres com notas negativas a vermelho e positivas a preto
      const corTextoE1 = temE1 ? (numE1 >= 9.5 ? 'color: #000000; font-weight: bold;' : 'color: #dc2626; font-weight: bold;') : 'color: #000000;';
      const corTextoE2 = temE2 ? (numE2 >= 9.5 ? 'color: #000000; font-weight: bold;' : 'color: #dc2626; font-weight: bold;') : 'color: #000000;';

      let estiloE1 = `background: transparent; ${corTextoE1}`;
      let estiloE2 = `background: transparent; ${corTextoE2}`;
      let titleE1 = `1ª Época: Mínimo ${notaMinima} valores para aprovação`;
      let titleE2 = 'Nota da 2ª época (se necessária)';

      if (isExcluido) {
        estiloE1 = 'background: transparent; cursor: not-allowed; color: #94a3b8; opacity: 0.6;';
        estiloE2 = 'background: transparent; cursor: not-allowed; color: #94a3b8; opacity: 0.6;';
        titleE1 = 'Estudante excluído do exame por ter frequência negativa (≤ 9.4). Não tem direito ao exame.';
        titleE2 = 'Estudante excluído do exame por ter frequência negativa (≤ 9.4). Não tem direito ao exame.';
      } else if (aprovou1e) {
        estiloE1 = `background: transparent; ${corTextoE1}`;
        estiloE2 = `background: transparent; cursor: not-allowed; opacity: 0.6; ${corTextoE2}`;
        titleE2 = `Aluno já aprovado na 1ª época (${e1Val} ≥ ${notaMinima})`;
      } else if (pode2e) {
        estiloE1 = `background: transparent; ${corTextoE1}`;
        estiloE2 = `background: transparent; ${corTextoE2}`;
        titleE2 = `Não atingiu nota mínima (${e1Val} < ${notaMinima}). Elegível para a 2ª época!`;
      }

      const corMed = isExcluido 
        ? 'text-danger fw-bold' 
        : ((typeof vMed === 'number' || (!isNaN(Number(vMed)) && vMed !== '-')) 
          ? (Number(vMed) >= 9.5 ? 'text-dark fw-bold' : 'text-danger fw-bold') 
          : (vMed === '2ª Época' ? 'text-dark fw-bold' : 'text-muted'));

      const textoMedExib = isExcluido ? `${vMed} (Excluído)` : vMed;

      const podeEditarEstaDisc = podeEditar && (!disciplinasAutorizadas || disciplinasAutorizadas.includes(String(d.id)));

      tdsDiscs += `
        <td class="text-center bg-light border-end font-monospace small text-nowrap px-2" style="${col.linhaGrossa}">${vFreq}</td>
        <td class="p-1 text-center border-end align-middle text-nowrap" style="width: 44px; min-width: 44px; max-width: 44px;">
          <input type="number" step="0.01" min="0" max="20" class="form-control form-control-sm text-center p-0 font-monospace input-exame-nota shadow-none"
            value="${e1Val}" placeholder="" data-aluno="${aluno.id}" data-disc="${d.id}" data-epoca="1"
            ${(!podeEditarEstaDisc || isExcluido) ? 'disabled readonly' : ''}
            onchange="aoMudarNotaExame(this)" oninput="aoMudarNotaExame(this)"
            style="width: 40px; height: 26px; font-size: 0.8rem; border: 1px solid #cbd5e1; ${(!podeEditarEstaDisc || isExcluido) ? 'background: transparent; cursor: not-allowed; opacity: 0.5;' : estiloE1}"
            title="${!podeEditarEstaDisc ? `Lançamento não autorizado na disciplina ${d.nome}. Reservado ao DAP ou professores autorizados.` : titleE1}">
        </td>
        <td class="p-1 text-center border-end align-middle text-nowrap" style="width: 44px; min-width: 44px; max-width: 44px;">
          <input type="number" step="0.01" min="0" max="20" class="form-control form-control-sm text-center p-0 font-monospace input-exame-nota shadow-none"
            value="${e2Val}" placeholder="" data-aluno="${aluno.id}" data-disc="${d.id}" data-epoca="2"
            ${(!podeEditarEstaDisc || isExcluido || aprovou1e) ? 'disabled readonly' : ''}
            onchange="aoMudarNotaExame(this)" oninput="aoMudarNotaExame(this)"
            style="width: 40px; height: 26px; font-size: 0.8rem; border: 1px solid #cbd5e1; ${(!podeEditarEstaDisc || isExcluido || aprovou1e) ? 'background: transparent; cursor: not-allowed; opacity: 0.5; ' + corTextoE2 : estiloE2}"
            title="${!podeEditarEstaDisc ? `Lançamento não autorizado na disciplina ${d.nome}. Reservado ao DAP ou professores autorizados.` : titleE2}">
        </td>
        <td class="text-center border-end font-monospace small text-nowrap px-2 ${corMed}" id="media_${aluno.id}_${d.id}" style="background: transparent;">
          ${textoMedExib}
        </td>
      `;
    });
    // Resultado Final do Aluno: Aprovado a preto e Reprovado a vermelho (sem pintar fundo)
    const rawRes = String(resFinal.aprovado || resFinal.resultado || `Reprovad${sufixoGen}`).trim();
    const resAprov = rawRes.includes('Aprovad') ? `Aprovad${sufixoGen}` : `Reprovad${sufixoGen}`;
    const corResClass = resAprov.includes('Aprovad') ? 'text-dark fw-bold' : 'text-danger fw-bold';
    const corResStyle = resAprov.includes('Aprovad') ? 'color: #000000; font-weight: bold;' : 'color: #dc2626; font-weight: bold;';

    const mfVal = resFinal.mf !== undefined && resFinal.mf !== null ? resFinal.mf : 0;
    const discRep = resFinal.disciplinas_reprovou || '---';

    trsCorpo += `
      <tr id="linha_aluno_${aluno.id}">
        <td class="text-center font-monospace text-muted small border-end align-middle text-nowrap px-2">${aluno.numero || idx + 1}</td>
        <td class="text-center font-monospace small border-end fw-semibold text-secondary align-middle text-nowrap px-2">${aluno.candidato || aluno.matricula}</td>
        <td class="text-start ps-2 text-dark fw-bold border-end small text-nowrap align-middle px-3">${aluno.nome}</td>
        <td class="text-center font-monospace small border-end align-middle text-nowrap px-2">${aluno.genero}</td>
        <td class="text-center small border-end text-muted align-middle text-nowrap px-2">${aluno.turma}</td>
        ${tdsDiscs}
        <td class="text-center border-end align-middle text-nowrap px-2">
          <span id="res_aluno_${aluno.id}" class="${corResClass}" style="font-size: 0.82rem; ${corResStyle}">${resAprov}</span>
        </td>
        <td class="text-center font-monospace fw-bold border-end align-middle text-nowrap px-2" id="mf_aluno_${aluno.id}" style="font-size: 0.82rem;">
          ${mfVal}
        </td>
        <td class="text-start ps-2 small text-danger font-monospace align-middle text-nowrap px-3" id="rep_aluno_${aluno.id}" style="font-size: 0.72rem;">
          ${discRep}
        </td>
      </tr>
    `;
  });

  const htmlTabela = `
    <table class="table table-bordered table-sm align-middle text-center sige-tabela-exames mb-0 border" style="font-size: 0.78rem; width: max-content !important; margin: 0 auto !important; border-collapse: collapse;">
      <thead>
        <tr class="align-middle">${thLinha1}</tr>
        <tr class="align-middle">${thLinha2}</tr>
        <tr class="align-middle">${thLinha3}</tr>
      </thead>
      <tbody>
        ${trsCorpo}
      </tbody>
    </table>
  `;

  container.innerHTML = htmlTabela;

  // Renderizar Rodapé Oficial com Resumo e Assinaturas
  const rodape = document.getElementById('pautaExameRodapeOficial');
  const boxEstat = document.getElementById('pautaExameEstatisticasBox');
  if (rodape && boxEstat) {
    const estat = d.estatisticas || {};
    const tot = estat.total || alunos.length;
    const aprov = estat.aprovados || 0;
    const rep = estat.reprovados || 0;
    const adm = estat.admitidos || 0;
    const seg = estat.segunda_epoca || 0;
    const taxa = estat.taxa_aprovacao || 0.0;

    boxEstat.innerHTML = `
      <div><strong>Total de Candidatos:</strong> <span class="badge bg-secondary ms-1">${tot}</span> (H: ${estat.homens || 0} | M: ${estat.mulheres || 0})</div>
      <div><strong>Aprovados:</strong> <span class="badge bg-success ms-1">${aprov}</span></div>
      <div><strong>2ª Época:</strong> <span class="badge bg-warning text-dark ms-1">${seg}</span></div>
      <div><strong>Reprovados:</strong> <span class="badge bg-danger ms-1">${rep}</span></div>
      <div><strong>Admitidos ao Exame:</strong> <span class="badge bg-primary ms-1">${adm}</span></div>
      <div><strong>Taxa de Aprovação:</strong> <span class="badge bg-dark ms-1">${taxa}%</span></div>
    `;

    const elDt = document.getElementById('pautaExameAssinaturaDT');
    if (elDt) elDt.textContent = d.turma?.director_turma || 'Director de Turma';

    const elDap = document.getElementById('pautaExameAssinaturaDAP');
    if (elDap) elDap.textContent = window.state?.tenant?.dap_nome || 'Direcção Pedagógica';

    const elDir = document.getElementById('pautaExameAssinaturaDir');
    if (elDir) elDir.textContent = window.state?.tenant?.director_nome || 'Director da Escola';

    rodape.classList.remove('d-none');
  }
}

function aoMudarNotaExame(inputEl) {
  const alunoId = inputEl.getAttribute('data-aluno');
  const discId = inputEl.getAttribute('data-disc');
  const dData = window._sigePautaExamesData?.alunos?.find(a => a.id === alunoId)?.disciplinas?.[discId] || {};
  const rawFreq = (dData.frequencia_decimal !== undefined && dData.frequencia_decimal !== null) ? dData.frequencia_decimal : dData.frequencia;
  const freqNum = (rawFreq !== undefined && rawFreq !== null && rawFreq !== '-' && !isNaN(Number(rawFreq))) ? Number(rawFreq) : null;
  if (freqNum !== null && freqNum <= 9.4) {
    inputEl.value = '';
    return;
  }
  const epoca = inputEl.getAttribute('data-epoca');
  let valStr = inputEl.value.trim().replace(',', '.');
  let valNum = null;

  if (valStr !== '' && !isNaN(Number(valStr))) {
    valNum = Math.max(0, Math.min(20, Number(valStr)));
    valNum = Math.round(valNum * 100) / 100; // Inteiros ou decimais com 1 ou 2 casas decimais em [0, 20]
    inputEl.value = valNum;
    inputEl.style.color = (valNum < 9.5) ? '#dc2626' : '#000000';
    inputEl.style.fontWeight = 'bold';
  } else {
    inputEl.value = '';
    inputEl.style.color = '#000000';
    inputEl.style.fontWeight = 'normal';
  }
  inputEl.style.background = 'transparent';

  const chave = `${alunoId}_${discId}`;
  if (!window._sigeNotasExameModificadas.has(chave)) {
    window._sigeNotasExameModificadas.set(chave, { aluno_id: alunoId, disciplina_id: discId });
  }
  const obj = window._sigeNotasExameModificadas.get(chave);
  if (epoca === '1') obj.exame_1epoca = valNum;
  if (epoca === '2') obj.exame_2epoca = valNum;

  const inputModalEl = document.getElementById(`formInputE${epoca}_${alunoId}_${discId}`);
  if (inputModalEl) {
    if (valNum !== null) {
      inputModalEl.style.color = (valNum < 9.5) ? '#dc2626' : '#000000';
      inputModalEl.style.fontWeight = 'bold';
    } else {
      inputModalEl.style.color = '#000000';
      inputModalEl.style.fontWeight = 'normal';
    }
    inputModalEl.style.background = 'transparent';
  }

  // Recalcular dinamicamente Média da Disciplina e Resultado do Aluno na interface
  recalcularLinhaAlunoInterface(alunoId);

  // Destacar botão de salvar com indicação visual de alteração pendente
  const btnSalvar = document.getElementById('btnSalvarNotasExame');
  if (btnSalvar) {
    btnSalvar.classList.add('btn-warning');
    btnSalvar.classList.remove('btn-primary');
    btnSalvar.innerHTML = `<i class="bi bi-floppy-fill me-1"></i> Guardar Alterações (${window._sigeNotasExameModificadas.size})`;
  }
}

function recalcularLinhaAlunoInterface(alunoId) {
  if (!window._sigePautaExamesData) return;
  const d = window._sigePautaExamesData;
  const aluno = (d.alunos || []).find(a => a.id === alunoId);
  if (!aluno) return;

  const params = d.parametros || { peso_frequencia: 50, peso_exame: 50, nota_minima_exame: 10 };
  const pesoFreq = Number(params.peso_frequencia || 50);
  const pesoExame = Number(params.peso_exame || 50);
  const notaMinima = Number(params.nota_minima_exame || 10);

  const disciplinasComExame = d.disciplinas_com_exame || [];
  const disciplinasSemExame = d.disciplinas_sem_exame || [];
  const grauAno = d.turma?.grau_ano || '10ª Classe';
  const is12a = /(^|[^\d])12([ªaº\.\s]|$)/i.test(grauAno);
  const sufixoGen = (aluno.genero || 'M').toUpperCase().startsWith('F') ? 'a' : 'o';

  const notasFinais = [];
  const discReprovadas = [];
  let temAlgumExame = false;
  let alunoTem2ePendente = false;

  disciplinasComExame.forEach(disc => {
    const dId = disc.id;
    const dData = aluno.disciplinas?.[dId] || {};
    const chave = `${alunoId}_${dId}`;
    const mod = window._sigeNotasExameModificadas.get(chave);

    const e1 = mod && mod.exame_1epoca !== undefined ? mod.exame_1epoca : dData.exame_1epoca;
    const e2 = mod && mod.exame_2epoca !== undefined ? mod.exame_2epoca : dData.exame_2epoca;

    const e1Num = (e1 !== null && e1 !== undefined && e1 !== '') ? Number(e1) : null;
    const e2Num = (e2 !== null && e2 !== undefined && e2 !== '') ? Number(e2) : null;

    if (e1Num !== null || e2Num !== null) {
      temAlgumExame = true;
    }

    let neEfetivo = null;
    let discEm2e = false;

    if (e1Num !== null && e1Num >= notaMinima) {
      // Passou logo na 1ª época!
      neEfetivo = e1Num;
    } else if (e1Num !== null && e1Num < notaMinima) {
      // Não passou na 1ª época -> tem direito à 2ª época
      if (e2Num !== null) {
        neEfetivo = e2Num;
      } else {
        // Aguarda 2ª época
        discEm2e = true;
        alunoTem2ePendente = true;
      }
    } else if (e1Num === null && e2Num !== null) {
      neEfetivo = e2Num;
    }

    const freqVal = typeof dData.frequencia_decimal === 'number' ? dData.frequencia_decimal : (typeof dData.frequencia === 'number' ? dData.frequencia : null);
    const isExcluido = (freqVal !== null && freqVal <= 9.4);
    let mediaFinalDisc = null;

    if (isExcluido) {
      mediaFinalDisc = Math.round(freqVal);
      const elMedia = document.getElementById(`media_${alunoId}_${dId}`);
      if (elMedia) {
        elMedia.textContent = `${mediaFinalDisc} (Excluído)`;
        elMedia.className = 'text-center border-end font-monospace small align-middle text-danger fw-bold';
      }
      notasFinais.push(mediaFinalDisc);
      discReprovadas.push(`${disc.nome} (Excluído)`);
      return;
    }

    if (neEfetivo !== null) {
      if (freqVal !== null) {
        mediaFinalDisc = Math.round((freqVal * (pesoFreq / 100)) + (neEfetivo * (pesoExame / 100)));
      } else {
        mediaFinalDisc = Math.round(neEfetivo);
      }
    } else {
      // REGRA SOLICITADA: Se não tem nota num dos exames (1ª ou 2ª) então a Média nessa disciplina é 0
      mediaFinalDisc = 0;
    }

    const elMedia = document.getElementById(`media_${alunoId}_${dId}`);
    if (elMedia) {
      elMedia.textContent = mediaFinalDisc;
      elMedia.className = `text-center border-end font-monospace small align-middle ${mediaFinalDisc >= 9.5 ? 'text-dark fw-bold' : 'text-danger fw-bold'}`;
      elMedia.style.color = (mediaFinalDisc >= 9.5) ? '#000000' : '#dc2626';
      elMedia.style.background = 'transparent';
    }

    notasFinais.push(mediaFinalDisc);
    if (mediaFinalDisc < 9.5) {
      discReprovadas.push(disc.nome);
    }
  });

  disciplinasSemExame.forEach(disc => {
    const dData = aluno.disciplinas?.[disc.id] || {};
    const fVal = typeof dData.frequencia === 'number' ? dData.frequencia : 0;
    notasFinais.push(fVal);
    if (fVal < 9.5) discReprovadas.push(disc.nome);
  });

  // Atualizar Resultado Final: 'Aprovado' se todas positivas e MF >= 9.5, caso contrário 'Reprovado'
  let resAprov = `Reprovad${sufixoGen}`;
  let mfGlobal = 0;

  if (notasFinais.length > 0) {
    const soma = notasFinais.reduce((acc, v) => acc + v, 0);
    mfGlobal = Math.round(soma / notasFinais.length);

    const aprovadoGeral = (discReprovadas.length === 0 && mfGlobal >= 9.5);
    resAprov = aprovadoGeral ? `Aprovad${sufixoGen}` : `Reprovad${sufixoGen}`;
  }

  const elRes = document.getElementById(`res_aluno_${alunoId}`);
  if (elRes) {
    elRes.textContent = resAprov;
    // Sem pintar: 'Aprovado' a preto e 'Reprovado' a vermelho
    if (resAprov.includes('Aprovad')) {
      elRes.className = 'text-dark fw-bold';
      elRes.style.color = '#000000';
    } else {
      elRes.className = 'text-danger fw-bold';
      elRes.style.color = '#dc2626';
    }
    elRes.style.background = 'transparent';
  }

  const elMf = document.getElementById(`mf_aluno_${alunoId}`);
  if (elMf) elMf.textContent = mfGlobal;

  const elRep = document.getElementById(`rep_aluno_${alunoId}`);
  if (elRep) elRep.textContent = discReprovadas.length > 0 ? discReprovadas.join(', ') : '---';
}

// Janela & Parâmetros Oficiais de Avaliação de Exame (MEC)
function atualizarCamposParametrosExameNaInterface(p) {
  if (!p) return;
  const pf = p.peso_frequencia !== undefined ? Number(p.peso_frequencia) : 50;
  const pe = p.peso_exame !== undefined ? Number(p.peso_exame) : 50;
  const nm = p.nota_minima_exame !== undefined ? Number(p.nota_minima_exame) : 10.0;

  // Atualizar inputs da janela inline
  const inpInFreq = document.getElementById('inlineParamPesoFreq');
  const inpInEx = document.getElementById('inlineParamPesoExame');
  const inpInMin = document.getElementById('inlineParamNotaMinima');
  if (inpInFreq) inpInFreq.value = pf;
  if (inpInEx) inpInEx.value = pe;
  if (inpInMin) inpInMin.value = nm;

  // Atualizar inputs do modal flutuante
  const inpModFreq = document.getElementById('inputParamPesoFreq');
  const inpModEx = document.getElementById('inputParamPesoExame');
  const inpModMin = document.getElementById('inputParamNotaMinima');
  if (inpModFreq) inpModFreq.value = pf;
  if (inpModEx) inpModEx.value = pe;
  if (inpModMin) inpModMin.value = nm;

  // Atualizar fórmulas visuais
  const lblF = document.getElementById('labelFormulaFreq');
  const lblE = document.getElementById('labelFormulaExame');
  if (lblF) lblF.textContent = `${pf}%`;
  if (lblE) lblE.textContent = `${pe}%`;

  // Atualizar badges
  const badgeParam = document.getElementById('badgeParametrosAtivos');
  if (badgeParam) badgeParam.textContent = `Freq: ${pf}% | Exame: ${pe}% | Mín: ${nm}`;

  const badgeClasse = document.getElementById('classeExameBadgeParametros');
  if (badgeClasse) badgeClasse.textContent = `Freq: ${pf}% | Exame: ${pe}% | Nota Mínima: ${nm}`;

  verificarAlertaPesos(pf, pe);
}

function alternarJanelaParametrosExame() {
  abrirModalParametrosExame();
}

async function abrirModalParametrosExame() {
  const modalEl = document.getElementById('modalParametrosExame');
  if (!modalEl) return;

  try {
    const res = await apiFetch('/api/v1/pautas/exames/parametros');
    if (res && res.success && res.parametros) {
      atualizarCamposParametrosExameNaInterface(res.parametros);
    }
  } catch (err) {
    console.warn('Erro ao carregar parâmetros de exame:', err);
  }

  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  modal.show();
}

function aoMudarPesoFrequencia(val) {
  const num = Math.max(0, Math.min(100, Number(val) || 0));
  const comp = 100 - num;
  const inpEx = document.getElementById('inputParamPesoExame');
  if (inpEx) inpEx.value = comp;

  // Sincronizar com inline
  const inpInFreq = document.getElementById('inlineParamPesoFreq');
  const inpInEx = document.getElementById('inlineParamPesoExame');
  if (inpInFreq) inpInFreq.value = num;
  if (inpInEx) inpInEx.value = comp;

  const lblF = document.getElementById('labelFormulaFreq');
  const lblE = document.getElementById('labelFormulaExame');
  if (lblF) lblF.textContent = `${num}%`;
  if (lblE) lblE.textContent = `${comp}%`;

  verificarAlertaPesos(num, comp);
}

function aoMudarPesoExame(val) {
  const num = Math.max(0, Math.min(100, Number(val) || 0));
  const comp = 100 - num;
  const inpFreq = document.getElementById('inputParamPesoFreq');
  if (inpFreq) inpFreq.value = comp;

  // Sincronizar com inline
  const inpInFreq = document.getElementById('inlineParamPesoFreq');
  const inpInEx = document.getElementById('inlineParamPesoExame');
  if (inpInFreq) inpInFreq.value = comp;
  if (inpInEx) inpInEx.value = num;

  const lblF = document.getElementById('labelFormulaFreq');
  const lblE = document.getElementById('labelFormulaExame');
  if (lblF) lblF.textContent = `${comp}%`;
  if (lblE) lblE.textContent = `${num}%`;

  verificarAlertaPesos(comp, num);
}

function aoMudarPesoFrequenciaInline(val) {
  aoMudarPesoFrequencia(val);
}

function aoMudarPesoExameInline(val) {
  aoMudarPesoExame(val);
}

function verificarAlertaPesos(pf, pe) {
  const alertaModal = document.getElementById('alertaSomaPesos');
  const alertaInline = document.getElementById('alertaSomaPesosInline');
  const badgeSoma = document.getElementById('badgeStatusSomaPesos');

  const valido = Math.round(pf + pe) === 100;
  if (!valido) {
    if (alertaModal) alertaModal.classList.remove('d-none');
    if (alertaInline) alertaInline.classList.remove('d-none');
    if (badgeSoma) {
      badgeSoma.className = 'badge bg-danger px-2 py-1';
      badgeSoma.textContent = `Soma: ${Math.round(pf + pe)}% (Inválido)`;
    }
  } else {
    if (alertaModal) alertaModal.classList.add('d-none');
    if (alertaInline) alertaInline.classList.add('d-none');
    if (badgeSoma) {
      badgeSoma.className = 'badge bg-success px-2 py-1';
      badgeSoma.textContent = 'Soma: 100% OK';
    }
  }
}

async function reporParametrosExamePadraoMEC() {
  const pPadrao = { peso_frequencia: 50, peso_exame: 50, nota_minima_exame: 10.0 };
  atualizarCamposParametrosExameNaInterface(pPadrao);
  await salvarParametrosExame();
}

async function salvarParametrosExame() {
  const inpFreq = document.getElementById('inputParamPesoFreq');
  const inpEx = document.getElementById('inputParamPesoExame');
  const inpMin = document.getElementById('inputParamNotaMinima');

  const pf = Number(inpFreq?.value || 50);
  const pe = Number(inpEx?.value || 50);
  const nm = Number(inpMin?.value || 10);

  if (isNaN(pf) || isNaN(pe) || isNaN(nm)) {
    mostrarToast('Preencha valores numéricos válidos.', 'warning');
    return;
  }

  if (Math.round(pf + pe) !== 100) {
    mostrarToast('A soma da percentagem de frequência e exame deve ser exatamente 100%.', 'danger');
    return;
  }

  if (nm < 0 || nm > 20) {
    mostrarToast('A nota mínima do exame deve estar entre 0 e 20 valores.', 'danger');
    return;
  }

  try {
    const res = await apiFetch('/api/v1/pautas/exames/parametros/', {
      method: 'POST',
      body: JSON.stringify({
        peso_frequencia: pf,
        peso_exame: pe,
        nota_minima_exame: nm
      })
    });

    if (res && res.success) {
      mostrarToast(res.message || 'Parâmetros de exame configurados com sucesso!', 'success');
      const modalEl = document.getElementById('modalParametrosExame');
      if (modalEl) {
        const modal = bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();
      }
      atualizarCamposParametrosExameNaInterface({
        peso_frequencia: pf,
        peso_exame: pe,
        nota_minima_exame: nm
      });

      // Recarregar pauta de exames para atualizar todos os cálculos
      const turmaId = document.getElementById('exameTurmaSelect')?.value;
      if (turmaId) {
        await carregarPautaExamesTurma();
      }
    } else {
      mostrarToast(res?.message || 'Erro ao guardar parâmetros.', 'danger');
    }
  } catch (err) {
    console.error('Erro ao guardar parâmetros de exame:', err);
    mostrarToast('Erro de comunicação ao guardar parâmetros.', 'danger');
  }
}

async function salvarParametrosExameInline() {
  const inpFreq = document.getElementById('inlineParamPesoFreq');
  const inpEx = document.getElementById('inlineParamPesoExame');
  const inpMin = document.getElementById('inlineParamNotaMinima');

  const pf = Number(inpFreq?.value || 50);
  const pe = Number(inpEx?.value || 50);
  const nm = Number(inpMin?.value || 10);

  if (isNaN(pf) || isNaN(pe) || isNaN(nm)) {
    mostrarToast('Preencha valores numéricos válidos.', 'warning');
    return;
  }

  if (Math.round(pf + pe) !== 100) {
    mostrarToast('A soma da percentagem de frequência e exame deve ser exatamente 100%.', 'danger');
    return;
  }

  if (nm < 0 || nm > 20) {
    mostrarToast('A nota mínima do exame deve estar entre 0 e 20 valores.', 'danger');
    return;
  }

  const btnSalvar = document.getElementById('btnSalvarParametrosInline');
  if (btnSalvar) {
    btnSalvar.disabled = true;
    btnSalvar.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> A guardar...`;
  }

  try {
    const res = await apiFetch('/api/v1/pautas/exames/parametros/', {
      method: 'POST',
      body: JSON.stringify({
        peso_frequencia: pf,
        peso_exame: pe,
        nota_minima_exame: nm
      })
    });

    if (res && res.success) {
      mostrarToast(res.message || 'Parâmetros de exame configurados com sucesso!', 'success');
      atualizarCamposParametrosExameNaInterface({
        peso_frequencia: pf,
        peso_exame: pe,
        nota_minima_exame: nm
      });

      // Recarregar pauta de exames para atualizar todos os cálculos
      const turmaId = document.getElementById('exameTurmaSelect')?.value;
      if (turmaId) {
        await carregarPautaExamesTurma();
      }
    } else {
      mostrarToast(res?.message || 'Erro ao guardar parâmetros.', 'danger');
    }
  } catch (err) {
    console.error('Erro ao guardar parâmetros de exame:', err);
    mostrarToast('Erro de comunicação ao guardar parâmetros.', 'danger');
  } finally {
    if (btnSalvar) {
      btnSalvar.disabled = false;
      btnSalvar.innerHTML = `<i class="bi bi-check-circle-fill me-1"></i> Guardar Parâmetros`;
    }
  }
}

async function salvarNotasExame() {
  const turmaId = document.getElementById('exameTurmaSelect')?.value;
  if (!turmaId) {
    mostrarToast('Selecione uma turma de exame primeiro.', 'warning');
    return;
  }

  if (window._sigeNotasExameModificadas.size === 0) {
    mostrarToast('Nenhuma alteração de nota de exame para guardar.', 'info');
    return;
  }

  const anoSelect = document.getElementById('exameAnoSelect');
  const anoLetivo = anoSelect?.value || window.state?.anoLectivoVisualizacao || '2026';
  const notasPayload = Array.from(window._sigeNotasExameModificadas.values());
  const btnSalvar = document.getElementById('btnSalvarNotasExame');
  if (btnSalvar) {
    btnSalvar.disabled = true;
    btnSalvar.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> A guardar...`;
  }

  try {
    const res = await apiFetch(`/api/v1/pautas/exames/turma/${turmaId}/salvar/`, {
      method: 'POST',
      body: JSON.stringify({
        ano_letivo: anoLetivo,
        notas: notasPayload
      })
    });

    if (res && res.success) {
      mostrarToast(res.message || 'Notas de exame guardadas com sucesso na base de dados!', 'success');
      window._sigeNotasExameModificadas.clear();
      if (btnSalvar) {
        btnSalvar.disabled = false;
        btnSalvar.classList.remove('btn-warning');
        btnSalvar.classList.add('btn-primary');
        btnSalvar.innerHTML = `<i class="bi bi-floppy-fill me-1"></i> Guardar Notas de Exame`;
      }
      // Recarregar dados para sincronizar cálculos com o backend
      await carregarPautaExamesTurma();
    } else {
      mostrarToast(res?.message || 'Erro ao guardar notas de exame.', 'danger');
      if (btnSalvar) btnSalvar.disabled = false;
    }
  } catch (err) {
    console.error('Erro ao salvar notas de exame:', err);
    mostrarToast('Erro de comunicação ao salvar notas.', 'danger');
    if (btnSalvar) btnSalvar.disabled = false;
  }
}

async function exportarPautaExamesExcel() {
  const turmaId = document.getElementById('exameTurmaSelect')?.value;
  if (!turmaId) {
    if (typeof mostrarNotificacao === 'function') {
      mostrarNotificacao('Por favor, selecione primeiro uma turma com exame antes de descarregar o Excel.', 'warning');
    } else if (typeof mostrarToast === 'function') {
      mostrarToast('Por favor, selecione primeiro uma turma com exame antes de descarregar o Excel.', 'warning');
    } else {
      alert('Por favor, selecione primeiro uma turma com exame antes de descarregar o Excel.');
    }
    return;
  }
  const anoSelect = document.getElementById('exameAnoSelect');
  const anoLetivo = anoSelect?.value || window.state?.anoLectivoVisualizacao || '2026';
  const nomeTurma = (document.getElementById('exameTurmaSelect')?.selectedOptions[0]?.text || 'Turma').replace(/[^\w\-]/g, '_');
  await downloadFicheiroBinario(`/api/v1/pautas/exames/turma/${turmaId}/xlsx?anoLetivo=${anoLetivo}`, `Pauta_Exames_${nomeTurma}_${anoLetivo}.xlsx`);
}

async function descarregarPautaExamesPdf() {
  const turmaId = document.getElementById('exameTurmaSelect')?.value;
  const anoSelect = document.getElementById('exameAnoSelect');
  const anoLetivo = anoSelect?.value || window.state?.anoLectivoVisualizacao || '2026';
  const nomeTurma = (document.getElementById('exameTurmaSelect')?.selectedOptions[0]?.text || 'Turma').replace(/[^\w\-]/g, '_');

  if (turmaId) {
    const ok = await downloadFicheiroBinario(`/api/v1/pautas/exames/turma/${turmaId}/pdf?anoLetivo=${anoLetivo}`, `Pauta_Exames_${nomeTurma}_${anoLetivo}.pdf`);
    if (ok) return;
  }

  const el = document.getElementById('subViewPautaExames');
  if (el && !el.innerText.includes('Selecione uma turma')) {
    await exportarElementoParaPdf(el, `Pauta_Exames_${nomeTurma}_${anoLetivo}.pdf`, 'landscape');
    return;
  }

  if (typeof mostrarNotificacao === 'function') {
    mostrarNotificacao('Por favor, selecione primeiro uma turma com exame para descarregar o PDF.', 'warning');
  } else if (typeof mostrarToast === 'function') {
    mostrarToast('Por favor, selecione primeiro uma turma com exame para descarregar o PDF.', 'warning');
  } else {
    alert('Por favor, selecione primeiro uma turma com exame para descarregar o PDF.');
  }
}

function imprimirPautaExames() {
  const turmaId = document.getElementById('exameTurmaSelect')?.value;
  if (!turmaId) {
    if (typeof mostrarNotificacao === 'function') {
      mostrarNotificacao('Por favor, selecione primeiro uma turma com exame antes de imprimir.', 'warning');
    }
    return;
  }
  document.body.classList.remove('print-orientacao-portrait');
  document.body.classList.add('print-orientacao-landscape');
  window.print();
}

// Exportar globalmente para chamadas do HTML e navegação SPA
window.carregarExames = carregarExames;
window.filtrarTurmasExamesPorClasse = filtrarTurmasExamesPorClasse;
window.carregarPautaExamesTurma = carregarPautaExamesTurma;
window.aoMudarNotaExame = aoMudarNotaExame;
window.salvarNotasExame = salvarNotasExame;
window.exportarPautaExamesExcel = exportarPautaExamesExcel;
window.descarregarPautaExamesPdf = descarregarPautaExamesPdf;
window.imprimirPautaExames = imprimirPautaExames;
window.abrirModalParametrosExame = abrirModalParametrosExame;
window.aoMudarPesoFrequencia = aoMudarPesoFrequencia;
window.aoMudarPesoExame = aoMudarPesoExame;
window.salvarParametrosExame = salvarParametrosExame;
window.alternarJanelaParametrosExame = alternarJanelaParametrosExame;
window.aoMudarPesoFrequenciaInline = aoMudarPesoFrequenciaInline;
window.aoMudarPesoExameInline = aoMudarPesoExameInline;
window.salvarParametrosExameInline = salvarParametrosExameInline;
window.reporParametrosExamePadraoMEC = reporParametrosExamePadraoMEC;
window.atualizarCamposParametrosExameNaInterface = atualizarCamposParametrosExameNaInterface;


// =====================================================================
// DELEGAÇÃO DE PERMISSÕES DE LANÇAMENTO DE EXAMES (DIRECTOR PEDAGÓGICO)
// SUPORTE A REGIME INTEGRAL E PARCIAL POR GRUPO DE DISCIPLINA E CLASSE
// =====================================================================

// _professoresExameCache: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).
// _classesExameCache: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).
// _disciplinasExameCache: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).
// _autorizacoesExameCache: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).
// _modoPermissaoExames: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).
// _abaAtivaPermissoesExame: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).
// _disciplinaAtivaPermissoes: declarado no js/app.js (nao repetir aqui, senao o ficheiro nao carrega).

function selecionarModoPermissaoExame(modo) {
  _modoPermissaoExames = modo || 'ALGUNS_PROFESSORES';

  const radioDap = document.getElementById('radioModoApenasDap');
  const radioAlguns = document.getElementById('radioModoAlgunsProfessores');
  const radioTodos = document.getElementById('radioModoTodosProfessores');

  if (radioDap) radioDap.checked = (_modoPermissaoExames === 'APENAS_DAP');
  if (radioAlguns) radioAlguns.checked = (_modoPermissaoExames === 'ALGUNS_PROFESSORES');
  if (radioTodos) radioTodos.checked = (_modoPermissaoExames === 'TODOS_PROFESSORES');

  const cardDap = document.getElementById('cardModoApenasDap');
  const cardAlguns = document.getElementById('cardModoAlgunsProfessores');
  const cardTodos = document.getElementById('cardModoTodosProfessores');

  [cardDap, cardAlguns, cardTodos].forEach(c => {
    if (c) {
      c.classList.remove('border-primary', 'bg-primary', 'bg-opacity-10', 'border-danger', 'bg-danger', 'border-success', 'bg-success');
    }
  });

  const containerMatriz = document.getElementById('containerMatrizProfessoresClasses');
  const avisoModo = document.getElementById('avisoModoPermissaoSelecionado');
  const textoModo = document.getElementById('textoModoPermissaoSelecionado');

  if (_modoPermissaoExames === 'APENAS_DAP') {
    if (cardDap) cardDap.classList.add('border-danger', 'bg-danger', 'bg-opacity-10');
    if (containerMatriz) containerMatriz.classList.add('d-none');
    if (avisoModo && textoModo) {
      avisoModo.className = 'alert alert-danger py-2 px-3 small mb-3';
      textoModo.innerHTML = '<strong>Regime Exclusivo:</strong> O lançamento de notas de exame nesta instituição é exclusivo do <strong>Director Pedagógico</strong> e Directoria da Escola. Professores têm apenas acesso para consulta e visualização das pautas.';
      avisoModo.classList.remove('d-none');
    }
  } else if (_modoPermissaoExames === 'TODOS_PROFESSORES') {
    if (cardTodos) cardTodos.classList.add('border-success', 'bg-success', 'bg-opacity-10');
    if (containerMatriz) containerMatriz.classList.add('d-none');
    if (avisoModo && textoModo) {
      avisoModo.className = 'alert alert-success py-2 px-3 small mb-3';
      textoModo.innerHTML = '<strong>Regime Aberto:</strong> Todos os professores ativos da instituição têm permissão para lançar notas de exame em todas as turmas e classes com exame.';
      avisoModo.classList.remove('d-none');
    }
  } else {
    // ALGUNS_PROFESSORES (indicados)
    if (cardAlguns) cardAlguns.classList.add('border-primary', 'bg-primary', 'bg-opacity-10');
    if (containerMatriz) containerMatriz.classList.remove('d-none');
    if (avisoModo) avisoModo.classList.add('d-none');
  }
}

function alternarAbaPermissoesExame(aba) {
  _abaAtivaPermissoesExame = aba || 'disciplina';

  const btnDisc = document.getElementById('btnAbaGrupoDisciplina');
  const btnProf = document.getElementById('btnAbaPorProfessor');
  const painelDisc = document.getElementById('painelPermissaoGrupoDisciplina');
  const painelProf = document.getElementById('painelPermissaoPorProfessor');

  if (_abaAtivaPermissoesExame === 'disciplina') {
    if (btnDisc) {
      btnDisc.className = 'btn btn-primary fw-bold';
    }
    if (btnProf) {
      btnProf.className = 'btn btn-outline-secondary fw-semibold';
    }
    if (painelDisc) painelDisc.classList.remove('d-none');
    if (painelProf) painelProf.classList.add('d-none');
    renderizarPainelGrupoDisciplina();
  } else {
    if (btnDisc) {
      btnDisc.className = 'btn btn-outline-secondary fw-semibold';
    }
    if (btnProf) {
      btnProf.className = 'btn btn-primary fw-bold';
    }
    if (painelDisc) painelDisc.classList.add('d-none');
    if (painelProf) painelProf.classList.remove('d-none');
    renderizarLinhasProfessoresModalExame();
  }
}

async function abrirModalProfessoresExame() {
  const modalEl = document.getElementById('modalProfessoresExame');
  if (!modalEl) return;

  const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
  bsModal.show();

  const tbody = document.getElementById('tbodyProfessoresExameModal');
  const theadRow = document.getElementById('theadProfessoresExameRow');
  const badgesBox = document.getElementById('modalExameBadgesClasses');
  const containerDiscs = document.getElementById('containerBotoesDisciplinasExame');

  if (tbody) {
    tbody.innerHTML = `
      <tr>
        <td colspan="5" class="py-4 text-center text-muted">
          <div class="spinner-border spinner-border-sm text-primary me-2" role="status"></div>
          A carregar professores, disciplinas e classes com exame da instituição...
        </td>
      </tr>
    `;
  }
  if (containerDiscs) {
    containerDiscs.innerHTML = '<div class="spinner-border spinner-border-sm text-primary my-1" role="status"></div>';
  }

  try {
    const data = await apiFetch('/api/v1/pautas/exames/professores-autorizados/');
    if (!data || !data.success) {
      throw new Error(data?.message || 'Falha ao consultar permissões de exames');
    }

    _professoresExameCache = data.professores || [];
    _classesExameCache = data.classes_com_exame || ['10ª Classe', '12ª Classe'];
    _disciplinasExameCache = data.disciplinas_com_exame || [];
    _autorizacoesExameCache.clear();

    const modo = data.modo_permissao || 'ALGUNS_PROFESSORES';
    selecionarModoPermissaoExame(modo);

    const autorizacoes = data.autorizacoes || [];
    autorizacoes.forEach(a => {
      if (a.professor_id && a.ativo !== false) {
        const pId = String(a.professor_id);
        _autorizacoesExameCache.set(pId, {
          professor_id: pId,
          professor_nome: a.professor_nome || '',
          classes: new Set(a.classes || []),
          disciplinas: new Set(a.disciplinas || []),
          ativo: true
        });
      }
    });

    // Renderizar badges das classes com exame detectadas
    if (badgesBox) {
      badgesBox.innerHTML = _classesExameCache.map(c => `
        <span class="badge bg-primary px-2 py-1"><i class="bi bi-mortarboard me-1"></i>${c}</span>
      `).join(' ');
    }

    // Selecionar primeira disciplina com exame
    if (_disciplinasExameCache.length > 0 && !_disciplinaAtivaPermissoes) {
      _disciplinaAtivaPermissoes = _disciplinasExameCache[0].nome;
    }

    // Popular select de docentes para inclusão em grupos
    popularSelectDocentesGrupo();

    // Renderizar cabeçalho da tabela com colunas dinâmicas para cada classe com exame na Matriz por Professor
    if (theadRow) {
      let ths = `
        <th class="text-start ps-3" style="min-width: 170px;">Professor</th>
        <th style="min-width: 110px;">Especialidade</th>
        <th style="min-width: 180px;">Disciplinas com Exame</th>
      `;
      _classesExameCache.forEach(c => {
        ths += `<th class="text-center" style="min-width: 90px;"><i class="bi bi-check2-circle text-primary me-1"></i>${c}</th>`;
      });
      ths += `<th style="min-width: 90px;">Ações</th>`;
      theadRow.innerHTML = ths;
    }

    // Renderizar a aba ativa
    alternarAbaPermissoesExame(_abaAtivaPermissoesExame || 'disciplina');
    atualizarContadoresGlobais();

  } catch (err) {
    console.error('Erro ao abrir modal de professores autorizados:', err);
    if (tbody) {
      tbody.innerHTML = `
        <tr>
          <td colspan="5" class="py-3 text-center text-danger">
            <i class="bi bi-exclamation-triangle-fill me-1"></i> Não foi possível carregar os dados de professores e disciplinas.
          </td>
        </tr>
      `;
    }
  }
}

function popularSelectDocentesGrupo() {
  const sel = document.getElementById('selectAdicionarDocenteGrupo');
  if (!sel) return;

  let opts = '<option value="">Selecionar professor da instituição...</option>';
  _professoresExameCache.forEach(p => {
    opts += `<option value="${p.id}">${p.nome} (${p.especialidade || p.codigo || 'Docente'})</option>`;
  });
  sel.innerHTML = opts;
}

function renderizarPainelGrupoDisciplina() {
  renderizarBotoesDisciplinasExame();
  renderizarGrupoDisciplinaAtiva();
  atualizarContadoresGlobais();
}

function renderizarBotoesDisciplinasExame() {
  const container = document.getElementById('containerBotoesDisciplinasExame');
  if (!container) return;

  if (_disciplinasExameCache.length === 0) {
    container.innerHTML = '<span class="text-muted small">Nenhuma disciplina com exame cadastrada.</span>';
    return;
  }

  let html = '';
  _disciplinasExameCache.forEach(d => {
    const isAtiva = (_disciplinaAtivaPermissoes === d.nome);
    // Calcular quantos professores estão autorizados para esta disciplina
    let countAut = 0;
    _autorizacoesExameCache.forEach(aut => {
      if (aut && (aut.disciplinas.has(d.nome) || aut.disciplinas.size === 0) && aut.classes.size > 0) {
        countAut++;
      }
    });

    const badgeCls = isAtiva ? 'bg-white text-primary' : (countAut > 0 ? 'bg-primary text-white' : 'bg-light text-muted border');
    const btnCls = isAtiva ? 'btn-primary shadow-sm' : 'btn-outline-primary';

    html += `
      <button type="button" class="btn ${btnCls} btn-sm py-1 px-2 text-nowrap d-flex align-items-center gap-1"
        onclick="selecionarDisciplinaPermissoes('${d.nome}')">
        <i class="bi bi-journal-text"></i>
        <span>${d.nome}</span>
        <span class="badge ${badgeCls} rounded-pill" style="font-size: 0.72rem;">${countAut}</span>
      </button>
    `;
  });

  container.innerHTML = html;
}

function selecionarDisciplinaPermissoes(discNome) {
  _disciplinaAtivaPermissoes = discNome;
  renderizarPainelGrupoDisciplina();
}

function renderizarGrupoDisciplinaAtiva() {
  const disc = _disciplinasExameCache.find(d => d.nome === _disciplinaAtivaPermissoes) || _disciplinasExameCache[0];
  if (!disc) return;

  _disciplinaAtivaPermissoes = disc.nome;

  const badgeNome = document.getElementById('badgeNomeDisciplinaAtiva');
  const badgeClasses = document.getElementById('badgeClassesDisciplinaAtiva');
  const tbody = document.getElementById('tbodyGrupoDisciplinaAtiva');
  const contadorInfo = document.getElementById('contadorGrupoDisciplinaInfo');

  if (badgeNome) badgeNome.textContent = disc.nome;
  if (badgeClasses) badgeClasses.textContent = (disc.classes || _classesExameCache).join(', ');

  // Montar lista de professores pertencentes a este grupo:
  // 1. Professores do grupo da disciplina (por especialidade ou alocação)
  const profIdsSet = new Set((disc.professores_ids || []).map(String));

  // 2. Professores já autorizados nesta disciplina
  _autorizacoesExameCache.forEach((aut, pId) => {
    if (aut && aut.disciplinas.has(disc.nome)) {
      profIdsSet.add(String(pId));
    }
  });

  // Converter para objetos completos
  const listaProfsGrupo = _professoresExameCache.filter(p => profIdsSet.has(String(p.id)));

  if (!tbody) return;

  if (listaProfsGrupo.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="4" class="py-4 text-center text-muted">
          <div><i class="bi bi-people fs-4 text-secondary d-block mb-1"></i>Nenhum professor alocado ou com especialidade em ${disc.nome}.</div>
          <small class="text-primary">Utilize o campo abaixo para incluir professores da escola neste grupo de disciplina.</small>
        </td>
      </tr>
    `;
    if (contadorInfo) contadorInfo.textContent = `0 autorizados em ${disc.nome}`;
    return;
  }

  let totalAutorizadosDisc = 0;
  let trs = '';

  listaProfsGrupo.forEach(p => {
    const pId = String(p.id);
    const aut = _autorizacoesExameCache.get(pId);
    const isAutorizadoDisc = Boolean(aut && (aut.disciplinas.has(disc.nome) || aut.disciplinas.size === 0) && aut.classes.size > 0);

    if (isAutorizadoDisc) totalAutorizadosDisc++;

    const classesDaDisc = (disc.classes && disc.classes.length > 0) ? disc.classes : _classesExameCache;
    let checkboxesClasses = '';

    classesDaDisc.forEach(c => {
      const temClasse = Boolean(aut && (aut.classes.has(c) || aut.classes.size === 0));
      checkboxesClasses += `
        <div class="form-check form-check-inline m-0 me-2">
          <input class="form-check-input chk-classe-prof-disc" type="checkbox"
            id="chk_c_${pId}_${disc.nome}_${c}"
            ${temClasse && isAutorizadoDisc ? 'checked' : ''}
            ${!isAutorizadoDisc ? 'disabled' : ''}
            onchange="aoAlternarClasseProfDisciplina('${pId}', '${disc.nome}', '${c}', this.checked)">
          <label class="form-check-label x-small cursor-pointer" for="chk_c_${pId}_${disc.nome}_${c}">
            ${c}
          </label>
        </div>
      `;
    });

    trs += `
      <tr class="${isAutorizadoDisc ? 'table-primary bg-opacity-10' : ''}">
        <td class="text-start ps-3 align-middle">
          <div class="fw-bold text-dark">${p.nome}</div>
          <small class="text-muted font-monospace">${p.codigo || 'Docente'}</small>
        </td>
        <td class="align-middle text-muted small">${p.especialidade || '---'}</td>
        <td class="align-middle">
          <div class="form-check form-switch d-inline-block m-0">
            <input class="form-check-input" type="checkbox" role="switch"
              style="cursor: pointer; width: 34px; height: 18px;"
              id="switch_aut_${pId}_${disc.nome}"
              ${isAutorizadoDisc ? 'checked' : ''}
              onchange="aoAlternarPermissaoProfDisciplina('${pId}', '${disc.nome}', this.checked)">
            <label class="form-check-label small ms-1 ${isAutorizadoDisc ? 'text-primary fw-bold' : 'text-muted'}" for="switch_aut_${pId}_${disc.nome}">
              ${isAutorizadoDisc ? 'Autorizado' : 'Não autorizado'}
            </label>
          </div>
        </td>
        <td class="align-middle text-start ps-2">
          ${checkboxesClasses}
        </td>
      </tr>
    `;
  });

  tbody.innerHTML = trs;

  if (contadorInfo) {
    contadorInfo.innerHTML = `<strong>${totalAutorizadosDisc}</strong> de <strong>${listaProfsGrupo.length}</strong> professor(es) autorizados em ${disc.nome}`;
  }
}

function aoAlternarPermissaoProfDisciplina(pId, discNome, isChecked) {
  const pIdStr = String(pId);
  const prof = _professoresExameCache.find(p => String(p.id) === pIdStr);

  if (!_autorizacoesExameCache.has(pIdStr)) {
    _autorizacoesExameCache.set(pIdStr, {
      professor_id: pIdStr,
      professor_nome: prof?.nome || '',
      classes: new Set(_classesExameCache),
      disciplinas: new Set(),
      ativo: true
    });
  }

  const aut = _autorizacoesExameCache.get(pIdStr);

  if (isChecked) {
    aut.disciplinas.add(discNome);
    if (aut.classes.size === 0) {
      _classesExameCache.forEach(c => aut.classes.add(c));
    }
  } else {
    aut.disciplinas.delete(discNome);
    if (aut.disciplinas.size === 0) {
      _autorizacoesExameCache.delete(pIdStr);
    }
  }

  renderizarPainelGrupoDisciplina();
}

function aoAlternarClasseProfDisciplina(pId, discNome, classe, isChecked) {
  const pIdStr = String(pId);
  const aut = _autorizacoesExameCache.get(pIdStr);
  if (!aut) return;

  if (isChecked) {
    aut.classes.add(classe);
    aut.disciplinas.add(discNome);
  } else {
    aut.classes.delete(classe);
  }

  renderizarPainelGrupoDisciplina();
}

function adicionarProfessorAoGrupoAtivo() {
  const sel = document.getElementById('selectAdicionarDocenteGrupo');
  const profId = sel?.value;
  if (!profId) {
    if (typeof mostrarToast === 'function') mostrarToast('Selecione um professor para incluir.', 'warning');
    return;
  }

  aoAlternarPermissaoProfDisciplina(profId, _disciplinaAtivaPermissoes, true);
  if (sel) sel.value = '';

  const prof = _professoresExameCache.find(p => String(p.id) === String(profId));
  if (typeof mostrarToast === 'function') {
    mostrarToast(`${prof?.nome || 'Professor'} incluído e autorizado para ${_disciplinaAtivaPermissoes}!`, 'success');
  }
}

function marcarTodosProfessoresGrupoAtivo(marcar) {
  const disc = _disciplinasExameCache.find(d => d.nome === _disciplinaAtivaPermissoes);
  if (!disc) return;

  const profIdsSet = new Set((disc.professores_ids || []).map(String));
  _autorizacoesExameCache.forEach((aut, pId) => {
    if (aut && aut.disciplinas.has(disc.nome)) profIdsSet.add(String(pId));
  });

  profIdsSet.forEach(pId => {
    aoAlternarPermissaoProfDisciplina(pId, disc.nome, marcar);
  });

  renderizarPainelGrupoDisciplina();
}

function renderizarLinhasProfessoresModalExame() {
  const tbody = document.getElementById('tbodyProfessoresExameModal');
  if (!tbody) return;

  const termo = (document.getElementById('filtroProfessoresExameInput')?.value || '').toLowerCase().trim();
  const profsFiltrados = _professoresExameCache.filter(p => {
    if (!termo) return true;
    return (p.nome || '').toLowerCase().includes(termo) ||
           (p.codigo || '').toLowerCase().includes(termo) ||
           (p.especialidade || '').toLowerCase().includes(termo);
  });

  if (profsFiltrados.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="${_classesExameCache.length + 4}" class="py-4 text-center text-muted">
          Nenhum professor encontrado com os critérios de pesquisa.
        </td>
      </tr>
    `;
    return;
  }

  let trs = '';
  profsFiltrados.forEach(p => {
    const pId = String(p.id);
    const aut = _autorizacoesExameCache.get(pId);
    const classesAutorizadas = aut ? aut.classes : new Set();
    const discsAutorizadas = aut ? aut.disciplinas : new Set();

    let tdsClasses = '';
    _classesExameCache.forEach(c => {
      const isChecked = classesAutorizadas.has(c);
      tdsClasses += `
        <td class="text-center align-middle">
          <input type="checkbox" class="form-check-input chk-prof-classe shadow-none"
            style="width: 19px; height: 19px; cursor: pointer;"
            data-prof-id="${pId}" data-classe="${c}"
            ${isChecked ? 'checked' : ''}
            onchange="aoAlternarPermissaoClasseProf('${pId}', '${c}', this.checked)">
        </td>
      `;
    });

    // Disciplinas badges ou seletor rápido
    let badgesDiscs = '';
    if (discsAutorizadas.size === 0 && classesAutorizadas.size > 0) {
      badgesDiscs = '<span class="badge bg-success bg-opacity-75">Todas as Disciplinas</span>';
    } else if (discsAutorizadas.size === 0) {
      badgesDiscs = '<span class="text-muted small">Nenhuma disciplina</span>';
    } else {
      badgesDiscs = Array.from(discsAutorizadas).map(d => `
        <span class="badge bg-primary bg-opacity-75 py-1 px-2 m-1" style="font-size: 0.73rem;">${d}</span>
      `).join('');
    }

    trs += `
      <tr id="linha_prof_perm_${pId}">
        <td class="text-start ps-3 align-middle">
          <div class="fw-bold text-dark">${p.nome}</div>
          <small class="text-muted font-monospace">${p.codigo || 'Docente'}</small>
        </td>
        <td class="align-middle text-muted small">${p.especialidade || '---'}</td>
        <td class="align-middle text-center">
          <div class="d-flex flex-wrap justify-content-center align-items-center">
            ${badgesDiscs}
          </div>
        </td>
        ${tdsClasses}
        <td class="align-middle">
          <div class="btn-group btn-group-sm">
            <button type="button" class="btn btn-outline-primary btn-sm py-0 px-2" style="font-size: 0.75rem;" onclick="marcarClassesDoProfessor('${pId}', true)" title="Autorizar em todas as classes com exame">
              Todas
            </button>
            <button type="button" class="btn btn-outline-secondary btn-sm py-0 px-2" style="font-size: 0.75rem;" onclick="marcarClassesDoProfessor('${pId}', false)" title="Revogar de todas as classes">
              Nenhuma
            </button>
          </div>
        </td>
      </tr>
    `;
  });

  tbody.innerHTML = trs;
  atualizarContadoresGlobais();
}

function aoAlternarPermissaoClasseProf(pId, classe, isChecked) {
  const pIdStr = String(pId);
  const prof = _professoresExameCache.find(p => String(p.id) === pIdStr);

  if (!_autorizacoesExameCache.has(pIdStr)) {
    _autorizacoesExameCache.set(pIdStr, {
      professor_id: pIdStr,
      professor_nome: prof?.nome || '',
      classes: new Set(),
      disciplinas: new Set(),
      ativo: true
    });
  }
  const aut = _autorizacoesExameCache.get(pIdStr);
  if (isChecked) {
    aut.classes.add(classe);
  } else {
    aut.classes.delete(classe);
    if (aut.classes.size === 0 && aut.disciplinas.size === 0) {
      _autorizacoesExameCache.delete(pIdStr);
    }
  }
  atualizarContadoresGlobais();
}

function marcarClassesDoProfessor(pId, marcar) {
  const pIdStr = String(pId);
  const prof = _professoresExameCache.find(p => String(p.id) === pIdStr);

  if (!_autorizacoesExameCache.has(pIdStr)) {
    _autorizacoesExameCache.set(pIdStr, {
      professor_id: pIdStr,
      professor_nome: prof?.nome || '',
      classes: new Set(),
      disciplinas: new Set(),
      ativo: true
    });
  }
  const aut = _autorizacoesExameCache.get(pIdStr);
  if (marcar) {
    _classesExameCache.forEach(c => aut.classes.add(c));
  } else {
    aut.classes.clear();
    aut.disciplinas.clear();
    _autorizacoesExameCache.delete(pIdStr);
  }
  renderizarLinhasProfessoresModalExame();
}

function marcarTodosProfessoresTodasClasses(marcar) {
  _professoresExameCache.forEach(p => {
    const pId = String(p.id);
    if (!_autorizacoesExameCache.has(pId)) {
      _autorizacoesExameCache.set(pId, {
        professor_id: pId,
        professor_nome: p.nome,
        classes: new Set(),
        disciplinas: new Set(),
        ativo: true
      });
    }
    const aut = _autorizacoesExameCache.get(pId);
    if (marcar) {
      _classesExameCache.forEach(c => aut.classes.add(c));
    } else {
      aut.classes.clear();
      aut.disciplinas.clear();
      _autorizacoesExameCache.delete(pId);
    }
  });
  renderizarLinhasProfessoresModalExame();
}

function filtrarTabelaProfessoresExame() {
  renderizarLinhasProfessoresModalExame();
}

function atualizarContadoresGlobais() {
  let totalAutorizados = 0;
  let totalComDisciplinaEspecifica = 0;

  _autorizacoesExameCache.forEach(aut => {
    if (aut && (aut.classes.size > 0 || aut.disciplinas.size > 0)) {
      totalAutorizados++;
      if (aut.disciplinas.size > 0) totalComDisciplinaEspecifica++;
    }
  });

  const contadorInfo = document.getElementById('contadorProfessoresAutorizadosInfo');
  if (contadorInfo) {
    contadorInfo.innerHTML = `<strong>${totalAutorizados}</strong> de <strong>${_professoresExameCache.length}</strong> professor(es) com autorização activa.`;
  }

  const badgeDelegadas = document.getElementById('resumoDisciplinasDelegadasInfo');
  if (badgeDelegadas) {
    if (totalComDisciplinaEspecifica > 0) {
      badgeDelegadas.innerHTML = `<i class="bi bi-shield-check me-1"></i>${totalComDisciplinaEspecifica} docente(s) com permissão parcial por disciplina`;
      badgeDelegadas.className = 'badge bg-primary-subtle text-primary border';
    } else {
      badgeDelegadas.innerHTML = `<i class="bi bi-check-all me-1"></i>Autorizações integrais por classe`;
      badgeDelegadas.className = 'badge bg-light text-muted border';
    }
  }
}

async function salvarProfessoresAutorizadosExame() {
  const btn = document.getElementById('btnSalvarProfessoresExame');
  const txtOriginal = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> A guardar...';
  }

  const payloadAutorizacoes = [];
  _autorizacoesExameCache.forEach(aut => {
    if (aut && (aut.classes.size > 0 || aut.disciplinas.size > 0)) {
      payloadAutorizacoes.push({
        professor_id: aut.professor_id,
        professor_nome: aut.professor_nome,
        classes: Array.from(aut.classes),
        disciplinas: Array.from(aut.disciplinas),
        ativo: true
      });
    }
  });

  try {
    const json = await apiFetch('/api/v1/pautas/exames/professores-autorizados/', {
      method: 'POST',
      body: JSON.stringify({
        modo_permissao: _modoPermissaoExames,
        autorizacoes: payloadAutorizacoes
      })
    });

    if (!json || !json.success) {
      throw new Error(json?.message || 'Erro ao guardar permissões de exames.');
    }

    if (typeof mostrarNotificacao === 'function') {
      mostrarNotificacao(json.message || 'Permissões salvas com sucesso!', 'success');
    } else if (typeof mostrarToast === 'function') {
      mostrarToast(json.message || 'Permissões salvas com sucesso!', 'success');
    }

    const modalEl = document.getElementById('modalProfessoresExame');
    if (modalEl) {
      const bsModal = bootstrap.Modal.getInstance(modalEl);
      if (bsModal) bsModal.hide();
    }

    // Recarregar pauta da turma selecionada para aplicar permissões imediatamente
    const turmaId = document.getElementById('exameTurmaSelect')?.value;
    if (turmaId) {
      await carregarPautaExamesTurma();
    }

  } catch (err) {
    console.error('Erro ao salvar permissões de professores de exame:', err);
    if (typeof mostrarNotificacao === 'function') {
      mostrarNotificacao(err.message || 'Erro ao guardar permissões.', 'error');
    } else if (typeof mostrarToast === 'function') {
      mostrarToast(err.message || 'Erro ao guardar permissões.', 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = txtOriginal;
    }
  }
}

window.salvarProfessoresAutorizadosExame = salvarProfessoresAutorizadosExame;
window.alternarAbaPermissoesExame = alternarAbaPermissoesExame;
window.selecionarDisciplinaPermissoes = selecionarDisciplinaPermissoes;
window.aoAlternarPermissaoProfDisciplina = aoAlternarPermissaoProfDisciplina;
window.aoAlternarClasseProfDisciplina = aoAlternarClasseProfDisciplina;
window.adicionarProfessorAoGrupoAtivo = adicionarProfessorAoGrupoAtivo;
window.marcarTodosProfessoresGrupoAtivo = marcarTodosProfessoresGrupoAtivo;



// =====================================================================
// FORMULÁRIO INDIVIDUAL DE LANÇAMENTO DE NOTAS DE EXAME
// Pesquisa, seleção e formulário amigável de lançamento por candidato
// =====================================================================
window._formExameAlunoAtualId = null;
window._formExameListaAlunos = [];

function abrirModalFormularioLancamentoExame() {
  const modalEl = document.getElementById('modalFormularioLancamentoExame');
  if (!modalEl) return;

  const d = window._sigePautaExamesData;
  if (!d || !Array.isArray(d.alunos) || d.alunos.length === 0) {
    if (typeof mostrarToast === 'function') {
      mostrarToast('Por favor, selecione primeiro uma turma com exame que contenha alunos matriculados.', 'warning');
    } else if (typeof mostrarNotificacao === 'function') {
      mostrarNotificacao('Por favor, selecione primeiro uma turma com exame que contenha alunos matriculados.', 'warning');
    }
    return;
  }

  const podeEditar = d.pode_editar !== false;
  const btnSalvar = document.getElementById('btnSalvarFormExame');
  const btnProximo = document.getElementById('btnSalvarEProximoFormExame');
  if (btnSalvar) btnSalvar.style.display = podeEditar ? '' : 'none';
  if (btnProximo) btnProximo.style.display = podeEditar ? '' : 'none';

  // Atualizar badge dos parâmetros no modal
  const params = d.parametros || { peso_frequencia: 50, peso_exame: 50, nota_minima_exame: 10 };
  const badgeParam = document.getElementById('formExameParametrosBadge');
  if (badgeParam) {
    badgeParam.textContent = `Freq: ${params.peso_frequencia || 50}% | Exame: ${params.peso_exame || 50}% | Mín: ${params.nota_minima_exame || 10}`;
  }

  window._formExameListaAlunos = d.alunos;

  const inputBusca = document.getElementById('formExameAlunoSearch');
  if (inputBusca) inputBusca.value = '';

  popularSelectAlunosFormulario(d.alunos);

  // Selecionar primeiro aluno ou o atual se já existir
  const alunoId = window._formExameAlunoAtualId && d.alunos.some(a => a.id === window._formExameAlunoAtualId)
    ? window._formExameAlunoAtualId
    : d.alunos[0].id;

  selecionarAlunoFormularioExame(alunoId);

  const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
  bsModal.show();
}

function popularSelectAlunosFormulario(alunos) {
  const sel = document.getElementById('formExameAlunoSelect');
  if (!sel) return;
  if (!alunos || alunos.length === 0) {
    sel.innerHTML = '<option value="">Nenhum candidato encontrado</option>';
    return;
  }
  sel.innerHTML = alunos.map((a, idx) => `
    <option value="${a.id}">Nº ${a.numero || idx + 1} - ${a.nome}</option>
  `).join('');
}

function filtrarAlunosFormularioExame(termo) {
  const t = (termo || '').toLowerCase().trim();
  const todos = window._sigePautaExamesData?.alunos || [];
  const filtrados = todos.filter(a => {
    if (!t) return true;
    return (a.nome || '').toLowerCase().includes(t) ||
           String(a.numero || '').includes(t) ||
           (a.matricula || '').toLowerCase().includes(t) ||
           (a.candidato || '').toLowerCase().includes(t);
  });

  popularSelectAlunosFormulario(filtrados);
  if (filtrados.length > 0) {
    selecionarAlunoFormularioExame(filtrados[0].id);
  } else {
    const container = document.getElementById('formExameDisciplinasContainer');
    if (container) {
      container.innerHTML = '<div class="alert alert-warning text-center small my-2">Nenhum candidato encontrado com esse nome ou número.</div>';
    }
  }
}

function navegarAlunoFormularioExame(direcao) {
  const lista = window._sigePautaExamesData?.alunos || [];
  if (lista.length === 0) return;

  const curId = window._formExameAlunoAtualId;
  const curIdx = lista.findIndex(a => a.id === curId);
  let novoIdx = curIdx + direcao;

  if (novoIdx < 0) novoIdx = 0;
  if (novoIdx >= lista.length) novoIdx = lista.length - 1;

  const novoAluno = lista[novoIdx];
  if (novoAluno) {
    selecionarAlunoFormularioExame(novoAluno.id);
  }
}

function selecionarAlunoFormularioExame(alunoId) {
  window._formExameAlunoAtualId = alunoId;
  const d = window._sigePautaExamesData;
  if (!d) return;

  const alunos = d.alunos || [];
  const aluno = alunos.find(a => a.id === alunoId);
  if (!aluno) return;

  const sel = document.getElementById('formExameAlunoSelect');
  if (sel && sel.value !== alunoId) sel.value = alunoId;

  // Atualizar Ficha Resumo do Aluno
  const elNome = document.getElementById('formExameAlunoNome');
  const elNum = document.getElementById('formExameAlunoNumero');
  const elCand = document.getElementById('formExameAlunoCandidato');
  const elTurma = document.getElementById('formExameAlunoTurma');
  const elIniciais = document.getElementById('formExameAlunoIniciais');
  const elPosicao = document.getElementById('formExamePosicaoAlunoInfo');

  const alunoIdx = alunos.findIndex(a => a.id === alunoId);
  if (elNome) elNome.textContent = aluno.nome;
  if (elNum) elNum.textContent = aluno.numero || (alunoIdx + 1);
  if (elCand) elCand.textContent = aluno.candidato || aluno.matricula || '--';
  if (elTurma) elTurma.textContent = aluno.turma || d.turma?.nome || '--';

  if (elIniciais) {
    const partes = (aluno.nome || '').trim().split(/\s+/);
    const init = (partes[0]?.[0] || '') + (partes[partes.length - 1]?.[0] || '');
    elIniciais.textContent = init.toUpperCase() || 'AL';
  }

  if (elPosicao) {
    elPosicao.textContent = `Candidato ${alunoIdx + 1} de ${alunos.length}`;
  }

  // Renderizar disciplinas com exame do aluno
  const container = document.getElementById('formExameDisciplinasContainer');
  const podeEditar = d.pode_editar !== false;
  const disciplinasAutorizadas = Array.isArray(d.disciplinas_autorizadas_ids) ? d.disciplinas_autorizadas_ids.map(String) : null;
  const disciplinasComExame = d.disciplinas_com_exame || [];

  if (disciplinasComExame.length === 0) {
    if (container) {
      container.innerHTML = `
        <div class="alert alert-warning small text-center my-2">
          Nenhuma disciplina com exame cadastrada para esta classe/turma.
        </div>
      `;
    }
    return;
  }

  let htmlDiscs = '';
  disciplinasComExame.forEach(disc => {
    const dData = aluno.disciplinas?.[disc.id] || {};
    const chave = `${alunoId}_${disc.id}`;
    const mod = window._sigeNotasExameModificadas.get(chave);

    const rawFreq = (dData.frequencia_decimal !== undefined && dData.frequencia_decimal !== null) ? dData.frequencia_decimal : dData.frequencia;
    const freqNum = (rawFreq !== undefined && rawFreq !== null && rawFreq !== '-' && !isNaN(Number(rawFreq))) ? Number(rawFreq) : null;
    const freqExibicao = (freqNum !== null) ? (freqNum % 1 === 0 ? freqNum : Number(freqNum.toFixed(2))) : (dData.frequencia || '-');
    const isExcluido = (freqNum !== null && freqNum <= 9.4);

    const e1 = (mod && mod.exame_1epoca !== undefined) ? mod.exame_1epoca : dData.exame_1epoca;
    const e2 = (mod && mod.exame_2epoca !== undefined) ? mod.exame_2epoca : dData.exame_2epoca;

    const e1Val = (!isExcluido && e1 !== null && e1 !== undefined && e1 !== '') ? e1 : '';
    const e2Val = (!isExcluido && e2 !== null && e2 !== undefined && e2 !== '') ? e2 : '';

    htmlDiscs += `
      <div class="card p-3 border shadow-none bg-white disc-exame-row" id="formDiscRow_${alunoId}_${disc.id}">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
          <div class="d-flex align-items-center gap-2">
            <span class="badge bg-primary px-2 py-1">${disc.codigo || 'EXAME'}</span>
            <strong class="text-dark fs-6">${disc.nome}</strong>
          </div>
          <div class="d-flex align-items-center gap-2">
            <span class="small text-muted">Média de Frequência:</span>
            <span class="badge bg-light text-dark border font-monospace fs-6 px-2 py-1" id="formDiscFreqBadge_${alunoId}_${disc.id}">${freqExibicao}</span>
          </div>
        </div>

        <div class="row g-2 align-items-center">
          <div class="col-md-4">
            <label class="form-label x-small fw-bold text-muted mb-1">
              <i class="bi bi-pencil me-1"></i>1ª Época (0 a 20)
            </label>
            <input type="number" step="0.01" min="0" max="20"
              class="form-control form-control-sm text-center fw-bold font-monospace form-input-exame"
              id="formInputE1_${alunoId}_${disc.id}"
              placeholder=""
              value="${e1Val}"
              ${(!podeEditar || isExcluido) ? 'disabled readonly' : ''}
              oninput="aoMudarNotaFormularioExame('${alunoId}', '${disc.id}', '1', this.value)"
              onchange="aoMudarNotaFormularioExame('${alunoId}', '${disc.id}', '1', this.value)"
              style="border: 1px solid #cbd5e1; background: transparent; color: ${(e1Val !== '' && !isNaN(Number(e1Val))) ? (Number(e1Val) >= 9.5 ? '#000000' : '#dc2626') : '#000000'}; ${(!podeEditar || isExcluido) ? 'cursor: not-allowed; opacity: 0.6;' : ''}"
              title="${isExcluido ? 'Estudante excluído do exame por ter frequência negativa (≤ 9.4). Não tem direito ao exame.' : (!podeEditar ? 'Lançamento reservado ao Director Pedagógico' : '')}">
          </div>

          <div class="col-md-4">
            <label class="form-label x-small fw-bold text-muted mb-1">
              <i class="bi bi-pencil me-1"></i>2ª Época (se necessária)
            </label>
            <input type="number" step="0.01" min="0" max="20"
              class="form-control form-control-sm text-center fw-bold font-monospace form-input-exame"
              id="formInputE2_${alunoId}_${disc.id}"
              placeholder=""
              value="${e2Val}"
              ${(!podeEditar || isExcluido) ? 'disabled readonly' : ''}
              oninput="aoMudarNotaFormularioExame('${alunoId}', '${disc.id}', '2', this.value)"
              onchange="aoMudarNotaFormularioExame('${alunoId}', '${disc.id}', '2', this.value)"
              style="border: 1px solid #cbd5e1; background: transparent; color: ${(e2Val !== '' && !isNaN(Number(e2Val))) ? (Number(e2Val) >= 9.5 ? '#000000' : '#dc2626') : '#000000'}; ${(!podeEditar || isExcluido) ? 'cursor: not-allowed; opacity: 0.6;' : ''}"
              title="${isExcluido ? 'Estudante excluído do exame por ter frequência negativa (≤ 9.4). Não tem direito ao exame.' : (!podeEditar ? 'Lançamento reservado ao Director Pedagógico' : '')}">
          </div>

          <div class="col-md-4">
            <label class="form-label x-small fw-bold text-muted mb-1">
              <i class="bi bi-calculator me-1"></i>Média Final da Disciplina
            </label>
            <div class="d-flex align-items-center justify-content-between p-1 px-2 border rounded bg-light">
              <span class="font-monospace fw-bold fs-6 ${isExcluido ? 'text-danger' : ''}" id="formDiscMedia_${alunoId}_${disc.id}">${isExcluido ? freqExibicao : '-'}</span>
              <span id="formDiscBadge_${alunoId}_${disc.id}" class="fw-bold fs-6" style="${isExcluido ? 'color: #dc2626; background: transparent; border: none;' : 'background: transparent; border: none;'}">${isExcluido ? 'Excluído' : '---'}</span>
            </div>
          </div>
        </div>
      </div>
    `;
  });

  if (container) container.innerHTML = htmlDiscs;

  recalcularFormularioExame(alunoId);
}

function aoMudarNotaFormularioExame(alunoId, discId, epoca, valor) {
  const d = window._sigePautaExamesData;
  const aluno = (d?.alunos || []).find(a => a.id === alunoId);
  const dData = aluno?.disciplinas?.[discId] || {};
  const rawFreq = (dData.frequencia_decimal !== undefined && dData.frequencia_decimal !== null) ? dData.frequencia_decimal : dData.frequencia;
  const freqNum = (rawFreq !== undefined && rawFreq !== null && rawFreq !== '-' && !isNaN(Number(rawFreq))) ? Number(rawFreq) : null;
  
  // Se frequência <= 9.4, estudante está excluído do exame: não aceita lançar nota!
  if (freqNum !== null && freqNum <= 9.4) {
    const inputEl = document.getElementById(`formInputE${epoca}_${alunoId}_${discId}`);
    if (inputEl) inputEl.value = '';
    return;
  }

  let valStr = String(valor || '').trim().replace(',', '.');
  let valNum = null;

  if (valStr !== '' && !isNaN(Number(valStr))) {
    valNum = Math.max(0, Math.min(20, Number(valStr)));
    valNum = Math.round(valNum * 100) / 100;
  }

  const chave = `${alunoId}_${discId}`;
  if (!window._sigeNotasExameModificadas.has(chave)) {
    window._sigeNotasExameModificadas.set(chave, { aluno_id: alunoId, disciplina_id: discId });
  }
  const obj = window._sigeNotasExameModificadas.get(chave);
  if (epoca === '1') obj.exame_1epoca = valNum;
  if (epoca === '2') obj.exame_2epoca = valNum;

  const inputModalEl = document.getElementById(`formInputE${epoca}_${alunoId}_${discId}`);
  if (inputModalEl) {
    if (valNum !== null) {
      inputModalEl.style.color = (valNum < 9.5) ? '#dc2626' : '#000000';
      inputModalEl.style.fontWeight = 'bold';
    } else {
      inputModalEl.style.color = '#000000';
      inputModalEl.style.fontWeight = 'normal';
    }
    inputModalEl.style.background = 'transparent';
  }

  // Sincronizar input correspondente na tabela principal (se existir)
  const inputTabela = document.querySelector(`input.input-exame-nota[data-aluno="${alunoId}"][data-disc="${discId}"][data-epoca="${epoca}"]`);
  if (inputTabela) {
    inputTabela.value = (valNum !== null) ? valNum : '';
  }

  // Recalcular cálculos na tabela principal
  recalcularLinhaAlunoInterface(alunoId);

  // Recalcular cálculos no modal do formulário
  recalcularFormularioExame(alunoId);

  // Destacar botão de salvar com indicação visual de alteração pendente
  const btnSalvar = document.getElementById('btnSalvarNotasExame');
  if (btnSalvar) {
    btnSalvar.classList.add('btn-warning');
    btnSalvar.classList.remove('btn-primary');
    btnSalvar.innerHTML = `<i class="bi bi-floppy-fill me-1"></i> Guardar Alterações (${window._sigeNotasExameModificadas.size})`;
  }
}

function recalcularFormularioExame(alunoId) {
  const d = window._sigePautaExamesData;
  if (!d) return;

  const aluno = (d.alunos || []).find(a => a.id === alunoId);
  if (!aluno) return;

  const params = d.parametros || { peso_frequencia: 50, peso_exame: 50, nota_minima_exame: 10 };
  const pesoFreq = Number(params.peso_frequencia || 50);
  const pesoExame = Number(params.peso_exame || 50);
  const notaMinima = Number(params.nota_minima_exame || 10);

  const disciplinasComExame = d.disciplinas_com_exame || [];
  const disciplinasSemExame = d.disciplinas_sem_exame || [];
  const sufixoGen = (aluno.genero || 'M').toUpperCase().startsWith('F') ? 'a' : 'o';

  const notasFinais = [];
  const discReprovadas = [];

  disciplinasComExame.forEach(disc => {
    const dId = disc.id;
    const dData = aluno.disciplinas?.[dId] || {};
    const chave = `${alunoId}_${dId}`;
    const mod = window._sigeNotasExameModificadas.get(chave);

    const rawFreq = (dData.frequencia_decimal !== undefined && dData.frequencia_decimal !== null) ? dData.frequencia_decimal : dData.frequencia;
    const freqNum = (rawFreq !== undefined && rawFreq !== null && rawFreq !== '-' && !isNaN(Number(rawFreq))) ? Number(rawFreq) : null;
    const isExcluido = (freqNum !== null && freqNum <= 9.4);

    const e1 = (mod && mod.exame_1epoca !== undefined) ? mod.exame_1epoca : dData.exame_1epoca;
    const e2 = (mod && mod.exame_2epoca !== undefined) ? mod.exame_2epoca : dData.exame_2epoca;

    const e1Num = (!isExcluido && e1 !== null && e1 !== undefined && e1 !== '') ? Number(e1) : null;
    const e2Num = (!isExcluido && e2 !== null && e2 !== undefined && e2 !== '') ? Number(e2) : null;

    let neEfetivo = null;
    if (e1Num !== null && e1Num >= notaMinima) {
      neEfetivo = e1Num;
    } else if (e1Num !== null && e1Num < notaMinima) {
      if (e2Num !== null) neEfetivo = e2Num;
    } else if (e1Num === null && e2Num !== null) {
      neEfetivo = e2Num;
    }

    let mediaFinalDisc = null;

    if (isExcluido) {
      mediaFinalDisc = (freqNum !== null) ? Math.round(freqNum) : 0;
      const inp1 = document.getElementById(`formInputE1_${alunoId}_${dId}`);
      const inp2 = document.getElementById(`formInputE2_${alunoId}_${dId}`);
      if (inp1) { inp1.value = ''; inp1.disabled = true; inp1.readOnly = true; inp1.placeholder = ''; inp1.style.background = '#f8fafc'; inp1.style.cursor = 'not-allowed'; inp1.title = 'Estudante excluído do exame por frequência negativa (≤ 9.4)'; }
      if (inp2) { inp2.value = ''; inp2.disabled = true; inp2.readOnly = true; inp2.placeholder = ''; inp2.style.background = '#f8fafc'; inp2.style.cursor = 'not-allowed'; inp2.title = 'Estudante excluído do exame por frequência negativa (≤ 9.4)'; }
    } else if (neEfetivo !== null) {
      if (freqNum !== null) {
        mediaFinalDisc = Math.round((freqNum * (pesoFreq / 100)) + (neEfetivo * (pesoExame / 100)));
      } else {
        mediaFinalDisc = Math.round(neEfetivo);
      }
    } else {
      mediaFinalDisc = 0;
    }

    const elMedia = document.getElementById(`formDiscMedia_${alunoId}_${dId}`);
    const elBadge = document.getElementById(`formDiscBadge_${alunoId}_${dId}`);
    if (elMedia) {
      elMedia.textContent = isExcluido ? (freqNum !== null ? (freqNum % 1 === 0 ? freqNum : freqNum.toFixed(1)) : '-') : mediaFinalDisc;
      elMedia.className = `font-monospace fw-bold fs-6 ${isExcluido ? 'text-danger' : (mediaFinalDisc >= 9.5 ? 'text-dark' : 'text-danger')}`;
      elMedia.style.color = (mediaFinalDisc >= 9.5 && !isExcluido) ? '#000000' : '#dc2626';
      elMedia.style.background = 'transparent';
    }
    if (elBadge) {
      // NÃO PINTAR OS TEXTOS: Aprovado, Reprovado, Excluído (sem fundo de badge)
      if (isExcluido) {
        elBadge.textContent = 'Excluído';
        elBadge.className = 'fw-bold fs-6';
        elBadge.style.cssText = 'color: #dc2626; background: transparent; border: none;';
      } else if (mediaFinalDisc >= 9.5) {
        elBadge.textContent = 'Aprovado';
        elBadge.className = 'fw-bold fs-6';
        elBadge.style.cssText = 'color: #000000; background: transparent; border: none;';
      } else {
        elBadge.textContent = 'Reprovado';
        elBadge.className = 'fw-bold fs-6';
        elBadge.style.cssText = 'color: #dc2626; background: transparent; border: none;';
      }
    }

    notasFinais.push(mediaFinalDisc);
    if (isExcluido) {
      discReprovadas.push(`${disc.nome} (Excluído)`);
    } else if (mediaFinalDisc < 9.5) {
      discReprovadas.push(disc.nome);
    }
  });

  disciplinasSemExame.forEach(disc => {
    const dData = aluno.disciplinas?.[disc.id] || {};
    const fVal = typeof dData.frequencia === 'number' ? dData.frequencia : 0;
    notasFinais.push(fVal);
    if (fVal < 9.5) discReprovadas.push(disc.nome);
  });

  let resAprov = `Reprovad${sufixoGen}`;
  let mfGlobal = 0;

  if (notasFinais.length > 0) {
    const soma = notasFinais.reduce((acc, v) => acc + v, 0);
    mfGlobal = Math.round(soma / notasFinais.length);
    const aprovadoGeral = (discReprovadas.length === 0 && mfGlobal >= 9.5);
    resAprov = aprovadoGeral ? `Aprovad${sufixoGen}` : `Reprovad${sufixoGen}`;
  }

  const elResGeral = document.getElementById('formExameAlunoResultadoGeral');
  if (elResGeral) {
    elResGeral.textContent = `${resAprov} (MF: ${mfGlobal})`;
    // NÃO PINTAR OS TEXTOS: 'Aprovado' a preto e 'Reprovado' a vermelho
    if (resAprov.includes('Aprovad')) {
      elResGeral.className = 'fw-bold fs-6';
      elResGeral.style.cssText = 'color: #000000; background: transparent; border: none;';
    } else {
      elResGeral.className = 'fw-bold fs-6';
      elResGeral.style.cssText = 'color: #dc2626; background: transparent; border: none;';
    }
  }
}

async function salvarNotasFormularioExame(irParaProximo = false) {
  const btn = irParaProximo ? document.getElementById('btnSalvarEProximoFormExame') : document.getElementById('btnSalvarFormExame');
  const txtOriginal = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> A guardar...';
  }

  try {
    await salvarNotasExame();
    if (irParaProximo) {
      navegarAlunoFormularioExame(1);
    } else if (window._formExameAlunoAtualId) {
      recalcularFormularioExame(window._formExameAlunoAtualId);
    }
  } catch (err) {
    console.error('Erro ao guardar notas via formulário:', err);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = txtOriginal;
    }
  }
}

window.selecionarModoPermissaoExame = selecionarModoPermissaoExame;
window.abrirModalFormularioLancamentoExame = abrirModalFormularioLancamentoExame;
window.filtrarAlunosFormularioExame = filtrarAlunosFormularioExame;
window.selecionarAlunoFormularioExame = selecionarAlunoFormularioExame;
window.navegarAlunoFormularioExame = navegarAlunoFormularioExame;
window.aoMudarNotaFormularioExame = aoMudarNotaFormularioExame;
window.recalcularFormularioExame = recalcularFormularioExame;
window.salvarNotasFormularioExame = salvarNotasFormularioExame;


window.aoClicarBuscarExamesPorAno = async function() {
  const sel = document.getElementById('exameAnoSelect');
  const ano = sel ? sel.value : '';
  if (!ano) {
    if (typeof mostrarToast === 'function') {
      mostrarToast('Por favor, selecione primeiro um Ano Lectivo antes de clicar em Buscar.', 'warning');
    }
    return;
  }
  if (!state.anosPorView) state.anosPorView = {};
  state.anosPorView['exames'] = ano;
  state.anoLectivoVisualizacao = ano;
  const selHeader = document.getElementById('headerSelectAnoLectivo');
  if (selHeader) selHeader.value = ano;

  const dynamicWrap = document.getElementById('exameConteudoDinamico');
  if (dynamicWrap) dynamicWrap.classList.remove('d-none');

  if (typeof setCarregandoBuscaAno === 'function') setCarregandoBuscaAno(true);
  try {
    await carregarExames(ano, true);
  } finally {
    if (typeof setCarregandoBuscaAno === 'function') setCarregandoBuscaAno(false);
  }
};