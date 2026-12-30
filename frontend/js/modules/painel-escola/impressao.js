/**
 * SIGEIMA - Central de Impressão: extensões sobre a lógica base do js/app.js.
 * Filtro Classe/Geral → Turma → Destinatário, certificado só em classes com exame, caderneta por disciplina e
 * pré-visualização/impressão com o mesmo PDF oficial do servidor.
 *
 * Usado pelos painéis de escola e financeiro. NÃO copiar para aqui funções do app.js: este ficheiro apenas
 * acrescenta funções ou envolve as existentes (declarar de novo uma constante do app.js impede o ficheiro de carregar).
 */
(function () {
  'use strict';
  if (window.__sigeImpressaoLigada) return;
  window.__sigeImpressaoLigada = true;

  const base = {
    preparar: window.prepararCentralImpressao,
    aoSelecionarTurma: window.aoSelecionarTurmaImpressao,
    alternarCampos: window.alternarCamposImpressao,
    visualizar: window.carregarVisualizacaoImpressao,
    imprimir: window.imprimirDocumentoCentral,
    pdf: window.descarregarPdfCentral,
    docx: window.descarregarDocxCentral,
    xlsx: window.descarregarXlsxCentral,
    zip: window.descarregarZipCentral
  };

  // Pautas, actas, cadernetas, estatísticas e fichas são gerados no servidor: o impresso é igual ao descarregado.
  const TIPOS_PDF_SERVIDOR = ['PAUTA_TURMA', 'PAUTA_EXAME', 'ACTA_CONSELHO', 'CADERNETA', 'ESTATISTICAS', 'FICHA', 'MATRICULA'];
  // Documentos com modelo importado em uso também se vêem e imprimem a partir do servidor
  let comModeloImportado = [];
  const usaPdfServidor = (t) => TIPOS_PDF_SERVIDOR.includes(t) || comModeloImportado.includes(t);
  document.addEventListener('sige:modelos', (e) => {
    comModeloImportado = Object.values(e.detail || {}).filter(m => m.modo === 'IMPORTADO').map(m => m.tipo);
  });

  const elClasse = () => document.getElementById('printSelectClasse');
  const tipoDoc = () => document.getElementById('printTipoDoc')?.value || 'BOLETIM';
  const anoSeleccionado = () => document.getElementById('impressaoAnoSelect')?.value || String(new Date().getFullYear());

  function aviso(msg) {
    if (typeof mostrarNotificacao === 'function') mostrarNotificacao(msg, 'warning');
    else alert(msg);
  }

  // ---- Filtro Classe/Geral e regra do certificado ----
  function classeTemExame(classe) {
    const c = (window.__impClasses || []).find(x => x.classe === classe);
    return !!(c && c.tem_exame);
  }

  function popularTurmas() {
    const selClasse = elClasse();
    const selTurma = document.getElementById('printSelectTurma');
    if (!selClasse || !selTurma) return;
    const classe = selClasse.value;
    const anterior = selTurma.value;
    if (!classe) {
      selTurma.innerHTML = '<option value="">Seleccione primeiro a classe ou Geral...</option>';
      return;
    }
    let turmas = window.__impTurmas || [];
    if (classe !== 'GERAL') turmas = turmas.filter(t => (t.grau_ano || '').trim() === classe);
    const ano = document.getElementById('impressaoAnoSelect')?.value || '';
    if (ano) turmas = turmas.filter(t => !t.ano_letivo || String(t.ano_letivo) === ano);
    if (tipoDoc() === 'CERTIFICADO') turmas = turmas.filter(t => classeTemExame((t.grau_ano || '').trim()));
    selTurma.innerHTML = '<option value="">Selecione uma turma...</option>' +
      turmas.map(t => `<option value="${escapeHtml(t.id)}">${escapeHtml(t.nome)} (${escapeHtml(t.grau_ano || '')})</option>`).join('');
    if (turmas.length === 1) selTurma.value = turmas[0].id;
    else if (turmas.some(t => String(t.id) === anterior)) selTurma.value = anterior;
  }

  function atualizarOpcaoCertificado() {
    const selTipo = document.getElementById('printTipoDoc');
    const selClasse = elClasse();
    const opt = selTipo && selTipo.querySelector('option[value="CERTIFICADO"]');
    if (!opt || !selClasse) return;
    const classe = selClasse.value;
    const indisponivel = !!classe && classe !== 'GERAL' && !classeTemExame(classe);
    opt.disabled = indisponivel;
    opt.hidden = indisponivel;
    if (indisponivel && selTipo.value === 'CERTIFICADO') {
      selTipo.value = 'BOLETIM';
      window.alternarCamposImpressao('BOLETIM');
    }
  }

  function exigirClasse() {
    const sel = elClasse();
    if (!sel || sel.value) return true;
    aviso('Seleccione a classe ou "Geral" antes de visualizar, imprimir ou descarregar o documento.');
    return false;
  }

  function limparPreview() {
    const preview = document.getElementById('printAreaPreview');
    if (!preview) return;
    preview.innerHTML = '';
    preview.style.display = 'none';
    preview.classList.remove('p-2');
    preview.classList.add('p-5');
  }

  // No modo Caderneta o "Destinatário" passa a listar as disciplinas (alocações) da turma
  async function carregarAlocacoesCaderneta() {
    const sel = document.getElementById('printSelectAluno');
    if (!sel) return;
    sel.disabled = false;
    const turmaId = document.getElementById('printSelectTurma')?.value;
    if (!turmaId) {
      sel.innerHTML = '<option value="">Seleccione primeiro a turma...</option>';
      return;
    }
    sel.innerHTML = '<option value="">A carregar disciplinas da turma...</option>';
    try {
      const res = await apiFetch('/api/v1/professores/minhas-turmas');
      const alocs = (res.data || []).filter(a => String(a.turma?.id || a.turma) === String(turmaId));
      sel.innerHTML = alocs.length
        ? alocs.map(a => `<option value="${escapeHtml(a.id)}">${escapeHtml(a.disciplina_nome)} — ${escapeHtml(a.professor_nome || 'Professor')}</option>`).join('')
        : '<option value="">Sem disciplinas atribuídas a professores nesta turma</option>';
    } catch (err) {
      sel.innerHTML = '<option value="">Não foi possível carregar as disciplinas</option>';
    }
  }

  // ---- PDF oficial do servidor ----
  function pdfDoServidor(tipo, turmaId, alunoId, orientacao) {
    const ano = anoSeleccionado();
    if (tipo === 'PAUTA_TURMA') return `/api/v1/pautas/turma/${turmaId}/pdf?anoLetivo=${ano}&orientacao=${orientacao}`;
    if (tipo === 'PAUTA_EXAME') return `/api/v1/pautas/exames/turma/${turmaId}/pdf?anoLetivo=${ano}&orientacao=${orientacao}`;
    if (tipo === 'ACTA_CONSELHO') {
      let sessao = {};
      try { sessao = JSON.parse(localStorage.getItem(`sige_sessao_acta_${turmaId}`) || '{}'); } catch (_) {}
      const params = new URLSearchParams({ anoLetivo: ano, orientacao });
      if (sessao.presidente) params.append('presidente', sessao.presidente);
      if (sessao.data) params.append('data', sessao.data);
      return `/api/v1/pautas/turma/${turmaId}/acta-pdf?${params.toString()}`;
    }
    if (tipo === 'CADERNETA') return `/api/v1/professores/caderneta/${alunoId}/pdf?orientacao=${orientacao}`;
    if (tipo === 'ESTATISTICAS') return `/api/v1/pautas/estatisticas-gerais/pdf?anoLetivo=${ano}&periodo=GLOBAL&orientacao=${orientacao}`;
    const rota = { MATRICULA: 'matricula', DECLARACAO: 'declaracao', CERTIFICADO: 'certificado', RECIBO: 'recibo' }[tipo];
    if (rota) {
      return (alunoId && alunoId !== 'TODOS')
        ? `/api/v1/impressao/${rota}/${alunoId}/pdf?orientacao=${orientacao}${anoNoPedidoImpressao()}`
        : `/api/v1/impressao/lote/turma/${turmaId}/pdf?tipo=${tipo}&orientacao=${orientacao}`;
    }
    return (alunoId && alunoId !== 'TODOS')
      ? `/api/v1/impressao/ficha/${alunoId}/pdf?orientacao=${orientacao}${anoNoPedidoImpressao()}`
      : `/api/v1/impressao/lote/turma/${turmaId}/pdf?tipo=FICHA&orientacao=${orientacao}`;
  }

  async function obterBlobPdf(url) {
    url = await resolverUrlComCarimbo(url);
    if (url === null) throw new Error('Emissão cancelada: não foi indicado se o documento sai com ou sem carimbo.');
    const montarHeaders = () => {
      const h = {};
      if (state.token) h['Authorization'] = `Bearer ${state.token}`;
      const tenantId = (state.user?.role === 'SUPERADMIN' ? localStorage.getItem('sige_selected_tenant') : null)
        || state.tenant?.id || state.user?.escola_id;
      if (tenantId) h['X-Tenant-ID'] = tenantId;
      return h;
    };
    const fullUrl = formatarUrlApi(url);
    let res = await fetch(fullUrl, { headers: montarHeaders() });
    if (res.status === 401 && await renovarTokenAcesso()) res = await fetch(fullUrl, { headers: montarHeaders() });
    if (!res.ok) {
      let msg = null;
      try {
        if ((res.headers.get('content-type') || '').includes('application/json')) {
          const e = await res.json();
          msg = e.error || e.detail || e.message;
        }
      } catch (_) {}
      if (!msg) {
        if (res.status === 403) msg = 'Acesso negado: sem permissão para este documento.';
        else if (res.status === 404) msg = 'Documento não encontrado.';
        else msg = `Falha ao gerar o documento (HTTP ${res.status}).`;
      }
      throw new Error(msg);
    }
    return new Blob([await res.arrayBuffer()], { type: 'application/pdf' });
  }

  // Mostra o PDF oficial na pré-visualização; devolve o iframe já carregado (ou null)
  async function visualizarPdf(tipo) {
    const preview = document.getElementById('printAreaPreview');
    if (!preview) return null;
    const orientacao = obterOrientacaoAtiva(tipo);
    const alunoId = document.getElementById('printSelectAluno')?.value;
    const turmaId = document.getElementById('printSelectTurma')?.value;
    if (tipo !== 'ESTATISTICAS' && !turmaId) { aviso('Por favor, selecione primeiro uma turma.'); return null; }
    if (tipo === 'CADERNETA' && (!alunoId || alunoId === 'TODOS')) {
      aviso('Seleccione a disciplina (caderneta) da turma em "Destinatário".');
      return null;
    }
    preview.style.display = 'block';
    preview.classList.remove('p-5');
    preview.classList.add('p-2');
    preview.innerHTML = '<div class="text-center py-4"><div class="spinner-border text-primary"></div><p class="small text-muted mt-2">A processar documento oficial...</p></div>';
    atualizarOrientacaoDocumentoCentral(orientacao);
    try {
      const blob = await obterBlobPdf(pdfDoServidor(tipo, turmaId, alunoId, orientacao));
      if (window.__sigePdfPreviewUrl) URL.revokeObjectURL(window.__sigePdfPreviewUrl);
      window.__sigePdfPreviewUrl = URL.createObjectURL(blob);
      return await new Promise(resolve => {
        const frame = document.createElement('iframe');
        frame.id = 'printPdfFrame';
        frame.title = 'Pré-visualização do documento oficial';
        frame.style.cssText = 'width:100%;height:78vh;border:1px solid #e2e8f0;border-radius:8px;background:#fff;';
        frame.onload = () => resolve(frame);
        frame.src = window.__sigePdfPreviewUrl;
        preview.innerHTML = '';
        preview.appendChild(frame);
        setTimeout(() => resolve(frame), 4000);
      });
    } catch (err) {
      preview.innerHTML = `<div class="alert alert-danger text-center mb-0">${escapeHtml(err.message || 'Erro ao processar documento')}</div>`;
      return null;
    }
  }

  // Mudar o ano lectivo muda as turmas e os alunos disponíveis
  async function aoMudarAnoImpressao() {
    if (!elClasse() || !window.__impTurmas) return;
    limparPreview();
    popularTurmas();
    await window.aoSelecionarTurmaImpressao();
  }
  document.addEventListener('change', (e) => { if (e.target?.id === 'impressaoAnoSelect') aoMudarAnoImpressao(); });
  document.addEventListener('click', (e) => {
    if (e.target?.closest?.('#view-impressao .btn-sige-buscar-ano')) aoMudarAnoImpressao();
  });

  // ---- Funções usadas pela página (substituem ou envolvem as do app.js) ----
  window.prepararCentralImpressao = async function () {
    if (!elClasse()) return base.preparar();
    apiFetch('/api/v1/impressao/modelos', { noCache: true })
      .then(r => { comModeloImportado = ((r && r.data) || []).filter(m => m.modo === 'IMPORTADO').map(m => m.tipo); })
      .catch(() => {});
    try {
      const [resTurmas, resClasses] = await Promise.all([
        apiFetch('/api/v1/escola-admin/turmas'),
        apiFetch('/api/v1/impressao/classes').catch(() => ({ data: [] }))
      ]);
      window.__impTurmas = (resTurmas && resTurmas.data) || [];
      window.__impClasses = (resClasses && resClasses.data) || [];
      // Filtro obrigatório: nada é pré-seleccionado.
      elClasse().innerHTML = '<option value="">-- Seleccione a classe ou Geral --</option>' +
        '<option value="GERAL">Geral (todas as classes)</option>' +
        window.__impClasses.map(c => `<option value="${escapeHtml(c.classe)}">${escapeHtml(c.classe)}${c.tem_exame ? ' (com exame)' : ''}</option>`).join('');
      atualizarOpcaoCertificado();
      popularTurmas();
      await window.aoSelecionarTurmaImpressao();
    } catch (err) {
      console.warn('[IMPRESSAO] Falha ao preparar central de impressão:', err);
      aviso('Não foi possível carregar as classes e turmas da Central de Impressão.');
    }
  };

  window.aoMudarClasseImpressao = async function () {
    limparPreview();
    atualizarOpcaoCertificado();
    popularTurmas();
    await window.aoSelecionarTurmaImpressao();
  };

  window.aoSelecionarTurmaImpressao = function () {
    if (tipoDoc() === 'CADERNETA') return carregarAlocacoesCaderneta();
    return base.aoSelecionarTurma();
  };

  window.alternarCamposImpressao = function (tipo) {
    limparPreview();
    popularTurmas();
    base.alternarCampos(tipo);
    if (tipo === 'CADERNETA') return carregarAlocacoesCaderneta();
  };

  window.carregarVisualizacaoImpressao = async function () {
    if (!exigirClasse()) return;
    if (usaPdfServidor(tipoDoc())) { await visualizarPdf(tipoDoc()); return; }
    const preview = document.getElementById('printAreaPreview');
    if (preview) { preview.classList.remove('p-2'); preview.classList.add('p-5'); }
    return base.visualizar();
  };

  window.imprimirDocumentoCentral = function () {
    if (!exigirClasse()) return;
    if (!usaPdfServidor(tipoDoc())) return base.imprimir();
    return visualizarPdf(tipoDoc()).then(frame => {
      if (!frame) return;
      try {
        frame.contentWindow.focus();
        frame.contentWindow.print();
      } catch (err) {
        // Alguns navegadores bloqueiam a impressão do visualizador interno: abre o PDF num separador
        window.open(window.__sigePdfPreviewUrl, '_blank');
      }
    });
  };

  window.descarregarPdfCentral = function () { if (exigirClasse()) return base.pdf(); };
  window.descarregarDocxCentral = function () { if (exigirClasse()) return base.docx(); };
  window.descarregarXlsxCentral = function () { if (exigirClasse()) return base.xlsx(); };
  window.descarregarZipCentral = function () {
    if (!exigirClasse()) return;
    if (tipoDoc() === 'CADERNETA' || tipoDoc() === 'ESTATISTICAS') {
      aviso('O pacote ZIP não está disponível para este documento. Use PDF ou Excel.');
      return;
    }
    return base.zip();
  };
})();
