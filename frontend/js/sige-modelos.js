// SIGEIMA - Modelos de documentos: «Automático» ou «Importado» (Word/PDF da escola).
// Qualquer página abre o componente com um botão data-sige-modelos="TIPO[,TIPO]".
(function () {
  const NOMES = {
    MATRICULA: 'Boletim de Matrícula', FICHA: 'Ficha do Aluno', RECIBO: 'Recibo de Pagamento',
    DECLARACAO: 'Declaração', CERTIFICADO: 'Certificado'
  };
  const URL_BASE = '/api/v1/impressao/modelos';
  let tipos = [];
  let tipo = '';
  let modelos = {};
  let ultimaImportacao = null;

  const esc = (t) => escapeHtml(String(t ?? ''));
  const corpo = () => document.getElementById('sigeModeloCorpo');
  const falha = (e) => mostrarNotificacao((e && e.message) || 'Não foi possível concluir a operação.', 'danger');

  async function carregar() {
    const res = await apiFetch(URL_BASE, { noCache: true });
    modelos = Object.fromEntries(((res && res.data) || []).map(m => [m.tipo, m]));
    document.dispatchEvent(new CustomEvent('sige:modelos', { detail: modelos }));
  }

  const chips = (lista, cor) => lista.map(n => `<span class="badge ${cor} me-1 mb-1">${esc(n)}</span>`).join('');

  function seccaoImportar(rotulo) {
    return `
      <div class="input-group input-group-sm mb-2">
        <input type="file" class="form-control" id="sigeModeloFicheiro" accept=".docx,.pdf" aria-label="Ficheiro do modelo (Word ou PDF)">
        <button type="button" class="btn btn-primary" data-acao="importar"><i class="bi bi-upload me-1"></i>${rotulo}</button>
      </div>`;
  }

  function desenhar() {
    const el = corpo();
    if (!el) return;
    if (tipo === 'AUTO') { el.innerHTML = seccaoImportar('Importar (PDF ou Word)'); return; }
    const m = modelos[tipo];
    if (!m) { el.innerHTML = '<div class="text-muted small text-center py-3">Modelo indisponível.</div>'; return; }
    const imp = m.importado;
    const usaImportado = m.modo === 'IMPORTADO';
    const feita = ultimaImportacao && ultimaImportacao.tipo === tipo ? ultimaImportacao : null;
    const pode = m.pode_gerir;

    el.innerHTML = `
      <div class="btn-group w-100 mb-3" role="group" aria-label="Modelo em uso">
        <button type="button" class="btn btn-sm ${usaImportado ? 'btn-outline-primary' : 'btn-primary'}" data-acao="automatico" ${pode ? '' : 'disabled'}>
          <i class="bi bi-magic me-1"></i>Automático</button>
        <button type="button" class="btn btn-sm ${usaImportado ? 'btn-primary' : 'btn-outline-primary'}" data-acao="importado" ${pode ? '' : 'disabled'}>
          <i class="bi bi-file-earmark-arrow-up me-1"></i>Importado</button>
      </div>
      ${imp ? `
        <div class="border rounded p-2 mb-3">
          <div class="d-flex justify-content-between align-items-center gap-2 flex-wrap mb-2">
            <div class="small fw-semibold text-break">
              <i class="bi ${imp.formato === 'pdf' ? 'bi-file-earmark-pdf text-danger' : 'bi-file-earmark-word text-primary'} me-1"></i>${esc(imp.nome_ficheiro)}
            </div>
            ${pode ? `<div class="btn-group btn-group-sm">
              <button type="button" class="btn btn-outline-secondary" data-acao="previsualizar"><i class="bi bi-eye me-1"></i>Pré-visualizar</button>
              <button type="button" class="btn btn-outline-danger" data-acao="remover" title="Remover o modelo importado"><i class="bi bi-trash"></i></button>
            </div>` : ''}
          </div>
          <div class="small text-muted mb-1">Campos reconhecidos: ${imp.campos.length}</div>
          <div>${chips(imp.campos.map(c => c.rotulo),'bg-success-subtle text-success-emphasis border border-success-subtle')}${feita && feita.tabela_disciplinas ? chips(['Tabela de disciplinas'], 'bg-primary-subtle text-primary-emphasis border border-primary-subtle') : ''}</div>
          ${feita && feita.nao_reconhecidos.length ? `
            <div class="small text-muted mt-2 mb-1">Não reconhecidos (ficam em branco):</div>
            <div>${chips(feita.nao_reconhecidos, 'bg-warning-subtle text-warning-emphasis border border-warning-subtle')}</div>` : ''}
          ${feita && feita.titulo_sugere ? `<div class="alert alert-warning py-1 px-2 small mt-2 mb-0">O título do ficheiro indica «${esc(feita.titulo_sugere)}».</div>` : ''}
        </div>` : ''}
      ${pode ? `
        ${seccaoImportar(imp ? 'Substituir' : 'Importar')}
        <button type="button" class="btn btn-link btn-sm px-0" data-acao="base"><i class="bi bi-file-earmark-word me-1"></i>Descarregar modelo base (Word)</button>` : ''}`;
  }

  async function importar() {
    const ficheiro = document.getElementById('sigeModeloFicheiro')?.files?.[0];
    if (!ficheiro) { document.getElementById('sigeModeloFicheiro')?.click(); return; }
    const fd = new FormData();
    fd.append('ficheiro', ficheiro, ficheiro.name);
    const res = await apiFetch(`${URL_BASE}/${tipo}`, { method: 'POST', body: fd, timeout: 180000 });
    ultimaImportacao = res.data;
    await carregar();
    tipo = res.data.tipo;
    const sel = document.getElementById('sigeModeloTipo');
    if (sel) sel.value = tipo;
    desenhar();
    mostrarNotificacao(res.message || 'Modelo importado.', 'success');
  }

  async function accao(nome) {
    const m = modelos[tipo] || {};
    if (nome === 'importar') return importar();
    if (nome === 'base') return downloadFicheiroBinario(`${URL_BASE}/${tipo}/base`, `Modelo base - ${NOMES[tipo]}.docx`);
    if (nome === 'previsualizar') return downloadFicheiroBinario(`${URL_BASE}/${tipo}/previsualizar`, `Pre-visualizacao - ${NOMES[tipo]}.pdf`);
    if (nome === 'remover') {
      if (!window.confirm(`Remover o modelo importado de ${NOMES[tipo]}? O documento volta a sair com o modelo automático.`)) return;
      await apiFetch(`${URL_BASE}/${tipo}`, { method: 'DELETE' });
    } else {
      // «Importado» sem ficheiro ainda: abre logo a escolha do ficheiro
      if (nome === 'importado' && !m.importado) { document.getElementById('sigeModeloFicheiro')?.click(); return; }
      const activo = nome === 'importado';
      if (!m.importado || (m.modo === 'IMPORTADO') === activo) return;
      await apiFetch(`${URL_BASE}/${tipo}`, { method: 'PATCH', body: JSON.stringify({ activo }) });
    }
    ultimaImportacao = null;
    await carregar();
    desenhar();
  }

  window.abrirModelosDocumento = async function (pedidos) {
    tipos = (Array.isArray(pedidos) ? pedidos : [pedidos]).filter(t => NOMES[t]);
    if (!tipos.length) return;
    tipo = tipos[0];
    ultimaImportacao = null;
    try {
      await carregar();
    } catch (e) {
      return falha(e);
    }
    const escolha = tipos.length > 1 ? `
      <label class="form-label small fw-semibold" for="sigeModeloTipo">Documento</label>
      <select class="form-select form-select-sm mb-3" id="sigeModeloTipo">
        ${tipos.map(t => `<option value="${t}">${NOMES[t]}</option>`).join('')}
        <option value="AUTO">Detectar pelo ficheiro</option>
      </select>` : '';
    abrirModal(tipos.length > 1 ? 'Modelos de documentos' : `Modelo — ${NOMES[tipo]}`,
      `<div id="sigeModelos">${escolha}<div id="sigeModeloCorpo"></div></div>`);
    const raiz = document.getElementById('sigeModelos');
    raiz.querySelector('#sigeModeloTipo')?.addEventListener('change', (e) => {
      tipo = e.target.value;
      desenhar();
    });
    raiz.addEventListener('click', async (e) => {
      const botao = e.target.closest('[data-acao]');
      if (!botao || botao.disabled) return;
      botao.disabled = true;
      try { await accao(botao.dataset.acao); } catch (err) { falha(err); }
      botao.disabled = false;
    });
    // escolher o ficheiro importa logo
    raiz.addEventListener('change', async (e) => {
      if (e.target.id !== 'sigeModeloFicheiro' || !e.target.files.length) return;
      try { await importar(); } catch (err) { falha(err); e.target.value = ''; }
    });
    desenhar();
  };

  document.addEventListener('click', (e) => {
    const botao = e.target.closest('[data-sige-modelos]');
    if (botao) window.abrirModelosDocumento(botao.dataset.sigeModelos.split(','));
  });
})();
