// SIGEIMA — Planos de Aula: o professor cria, revê, emite e descarrega; a Direcção consulta e gere o catálogo.
(function () {
  'use strict';
  const API = '/api/v1/planos-aula';
  const E = (v) => escapeHtml(v === null || v === undefined ? '' : v);
  const $ = (id) => document.getElementById(id);
  const ehProfessor = () => state.user?.role === 'PROFESSOR';
  const ehSuper = () => state.user?.role === 'SUPERADMIN';
  const ehAutor = () => ehProfessor() || ehSuper();
  // Na vista própria do Super Admin não há escola aberta: escolhe-se neste ecrã e segue em cada pedido
  const semEscolaAberta = () => ehSuper() && !localStorage.getItem('sige_selected_tenant') && !state.tenant?.id;
  let escolaSA = '';
  const geraCatalogo = () => ['SUPERADMIN', 'ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP'].includes(state.user?.role);
  const COLUNAS = [['objectivos', 'Objectivos específicos'], ['metodo', 'Método'], ['professor', 'Actividades do professor'],
    ['aluno', 'Actividades do aluno'], ['competencias', 'Competências']];
  let opc = null;          // opções do professor
  let plano = null;        // plano aberto no editor
  let catalogo = [];
  let classes = [];
  let pagina = 1;
  let termo = '';
  let chave = '';          // idempotência da criação

  const vazio = (t) => `<div class="alert alert-light border text-muted mb-0">${E(t)}</div>`;
  const opcoes = (lista, rotulo) => `<option value="">${E(rotulo)}</option>` + lista.map(([v, t]) => `<option value="${E(v)}">${E(t)}</option>`).join('');
  const unicos = (pares) => [...new Map(pares.map((p) => [p[0], p])).values()];
  const campo = (id, rotulo, valor, col, extra = '') => `<div class="col-md-${col}"><label class="form-label small fw-bold mb-1" for="${id}">${E(rotulo)}</label>
    <input id="${id}" class="form-control form-control-sm" value="${E(valor)}" ${extra}></div>`;
  const area = (id, rotulo, valor, linhas = 3, col = 12) => `<div class="col-md-${col}"><label class="form-label small fw-bold mb-1" for="${id}">${E(rotulo)}</label>
    <textarea id="${id}" class="form-control form-control-sm" rows="${linhas}">${E(valor)}</textarea></div>`;

  async function executar(accao, sucesso) {
    try {
      const r = await accao();
      if (sucesso) mostrarNotificacao(sucesso, 'success');
      return r;
    } catch (e) {
      mostrarNotificacao(e.message || 'Não foi possível concluir.', 'danger');
      const lista = e.dados?.detalhes;
      if (Array.isArray(lista) && $('paErros')) {
        $('paErros').innerHTML = `<div class="alert alert-danger small"><ul class="mb-0">${lista.map((x) => `<li>${E(x)}</li>`).join('')}</ul></div>`;
        $('paErros').scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      return null;
    }
  }
  const cabecalhos = () => (semEscolaAberta() && escolaSA ? { 'X-Tenant-ID': escolaSA } : {});
  const obter = (url) => apiFetch(url, { noCache: true, headers: cabecalhos() });
  const enviar = (url, corpo, method = 'POST', extra = {}) => apiFetch(url, { method, body: JSON.stringify(corpo || {}), headers: cabecalhos(), ...extra });

  window.carregarPlanosDeAula = async function () {
    plano = null;
    pagina = 1;
    termo = '';
    $('paEditor').innerHTML = '';
    $('paAviso').classList.add('d-none');
    $('paProfessor').textContent = '';
    $('paCatalogo').classList.add('d-none');
    $('paEscola').classList.add('d-none');
    $('paLista').innerHTML = '';
    if (ehSuper()) carregarDocentes();
    if (semEscolaAberta()) {
      await desenharEscolas();
      if (!escolaSA) return;
    }
    await carregarEscola();
  };

  // Super Admin: docentes com acesso próprio, pacotes e pagamentos (módulo carregado só quando é preciso)
  function carregarDocentes() {
    if (window.carregarDocentesPlanos) return window.carregarDocentesPlanos();
    if ($('paModuloDocentes')) return null;
    const s = document.createElement('script');
    s.id = 'paModuloDocentes';
    s.src = `/js/modules/painel-superadmin/docentes-planos.js?v=${encodeURIComponent(window.SIGE_BUILD || '20261231_6000')}`;
    s.onload = () => window.carregarDocentesPlanos();
    document.body.appendChild(s);
    return null;
  }

  async function carregarEscola() {
    if (ehAutor()) {
      const r = await executar(() => obter(`${API}/opcoes/`));
      if (!r) return;
      opc = r.data;
      $('paProfessor').textContent = opc.professor || 'Perfil sem nome completo';
      if (opc.aviso_nome) { $('paAviso').textContent = opc.aviso_nome; $('paAviso').classList.remove('d-none'); }
    }
    if (geraCatalogo()) await carregarCatalogo();
    await carregarLista();
  }

  // Super Admin: a escola de cujo cadastro saem as classes, disciplinas, turmas e o logótipo do documento
  async function desenharEscolas() {
    const r = await executar(() => apiFetch('/api/v1/saas-admin/escolas', { noCache: true }));
    const escolas = r?.data || [];
    if (!escolas.some((e) => e.id === escolaSA)) escolaSA = '';
    const caixa = $('paEscola');
    caixa.classList.remove('d-none');
    caixa.innerHTML = escolas.length
      ? `<div class="row g-2"><div class="col-md-6"><label class="form-label small fw-bold mb-1" for="paEscolaSA">Escola</label>
        <select id="paEscolaSA" class="form-select form-select-sm">${opcoes(escolas.map((e) => [e.id, e.nome]), 'Seleccione a escola')}</select></div></div>`
      : vazio('Ainda não há escolas cadastradas.');
    if ($('paEscolaSA')) $('paEscolaSA').value = escolaSA;
  }

  async function mudarEscola(id) {
    escolaSA = id;
    plano = null;
    opc = null;
    pagina = 1;
    $('paEditor').innerHTML = '';
    $('paLista').innerHTML = '';
    $('paProfessor').textContent = '';
    $('paCatalogo').classList.add('d-none');
    $('paAviso').classList.add('d-none');
    if (id) await carregarEscola();
  }

  // ---------------------------------------------------------------- lista
  async function carregarLista() {
    const r = await executar(() => obter(`${API}/?pagina=${pagina}&q=${encodeURIComponent(termo)}`));
    if (!r) return;
    const d = r.data;
    const linhas = d.linhas.map((p) => {
      const v = p.versoes[p.versoes.length - 1];
      return `<tr><td>${E(p.tema)}</td><td>${E(p.disciplina)}</td><td>${E(p.classe)} ${E(p.turma)}</td>
        <td class="text-center"><span class="badge ${p.estado === 'EMITIDO' ? 'bg-success' : 'bg-secondary'}">${p.estado === 'EMITIDO' ? 'Emitido' : 'Rascunho'}</span></td>
        <td class="text-end text-nowrap">
          <button type="button" class="btn btn-sm btn-outline-primary py-0" data-pa-abrir="${E(p.id)}">Abrir</button>
          ${v ? `<button type="button" class="btn btn-sm btn-outline-secondary py-0" data-pa-baixar="${E(p.id)}" data-versao="${v.numero}" data-formato="docx">Word</button>
          <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-pa-baixar="${E(p.id)}" data-versao="${v.numero}" data-formato="pdf">PDF</button>` : ''}
          ${p.meu && ehAutor() ? `<button type="button" class="btn btn-sm btn-outline-danger py-0" data-pa-eliminar="${E(p.id)}" data-tema="${E(p.tema)}">Eliminar</button>` : ''}
        </td></tr>`;
    }).join('');
    $('paLista').innerHTML = `
      <div class="d-flex justify-content-between flex-wrap gap-2 mb-2">
        <div class="input-group input-group-sm" style="max-width:320px"><input id="paBusca" class="form-control" placeholder="Tema" value="${E(termo)}">
          <button type="button" class="btn btn-outline-secondary" id="paBuscar"><i class="bi bi-search"></i></button></div>
        ${ehAutor() ? '<button type="button" class="btn btn-sm btn-primary" id="paNovo"><i class="bi bi-plus-lg me-1"></i>Novo plano</button>' : ''}
      </div>
      ${d.total ? `<div class="table-responsive"><table class="table table-sm table-striped align-middle mb-1">
        <thead><tr><th class="text-center">Tema</th><th class="text-center">Disciplina</th><th class="text-center">Classe / Turma</th><th class="text-center">Estado</th><th></th></tr></thead>
        <tbody>${linhas}</tbody></table></div>
        <div class="d-flex justify-content-end"><div class="btn-group btn-group-sm">
          <button type="button" class="btn btn-outline-secondary" data-pa-pag="-1" ${d.pagina <= 1 ? 'disabled' : ''}>‹</button>
          <span class="btn btn-outline-secondary disabled">${d.pagina} / ${d.paginas}</span>
          <button type="button" class="btn btn-outline-secondary" data-pa-pag="1" ${d.pagina >= d.paginas ? 'disabled' : ''}>›</button></div></div>`
        : vazio('Ainda não há planos de aula.')}`;
  }

  // ---------------------------------------------------------------- editor
  function cabecalhoNovo() {
    const a = opc.atribuicoes;
    if (!a.length) return vazio(ehSuper() ? 'Aguarde o cadastro das disciplinas desta escola pelo Sector Pedagógico.' : 'Aguarde a atribuição de turmas e disciplinas pelo Sector Pedagógico.');
    return `<div class="row g-2">
      <div class="col-md-3"><label class="form-label small fw-bold mb-1" for="paClasse">Classe</label>
        <select id="paClasse" class="form-select form-select-sm">${opcoes(unicos(a.map((x) => [x.classe, x.classe])), 'Seleccione a classe')}</select></div>
      <div class="col-md-3"><label class="form-label small fw-bold mb-1" for="paTurma">Turma</label>
        <select id="paTurma" class="form-select form-select-sm">${opcoes([], 'Seleccione primeiro a Classe')}</select></div>
      <div class="col-md-6"><label class="form-label small fw-bold mb-1" for="paDisciplina">Disciplina</label>
        <select id="paDisciplina" class="form-select form-select-sm">${opcoes([], 'Seleccione primeiro a Turma')}</select></div>
    </div>`;
  }

  const TIPOS_AULA = ['Nova (Introdutória)', 'Continuação'];
  const automatico = () => !!opc?.ia;     // com IA activa o professor só indica o essencial

  // O que o professor escolhe sempre
  function essenciais(p) {
    const tipos = p.tipo_aula && !TIPOS_AULA.includes(p.tipo_aula) ? [...TIPOS_AULA, p.tipo_aula] : TIPOS_AULA;
    return `${campo('paTema', 'Tema *', p.tema, 12, 'maxlength="200"')}
      <div class="col-md-2"><label class="form-label small fw-bold mb-1" for="paDuracao">Duração</label>
        <select id="paDuracao" class="form-select form-select-sm">${opc.duracoes.map((m) => `<option value="${m}" ${m === (p.duracao || 90) ? 'selected' : ''}>${m}'</option>`).join('')}</select></div>
      ${campo('paLicao', 'Lição n.º', p.numero_licao || '', 3, 'type="number" min="1"')}
      ${campo('paMaxPag', 'Máx. de páginas', p.conteudo?.max_paginas || '', 3, 'type="number" min="1" max="30"')}
      <div class="col-md-4"><label class="form-label small fw-bold mb-1" for="paTipo">Tipo de aula</label>
        <select id="paTipo" class="form-select form-select-sm">${tipos.map((t) => `<option value="${E(t)}" ${t === p.tipo_aula ? 'selected' : ''}>${E(t)}</option>`).join('')}</select></div>`;
  }

  // O resto do cabeçalho: gerado pela IA; escreve-se à mão só quando não há IA activada
  function textosDaAula(p) {
    const obr = automatico() ? '' : ' *';
    return `${campo('paUnidade', `Unidade temática${obr}`, p.unidade_tematica, 12, 'maxlength="200"')}
      ${area('paObjectivos', `Objectivos gerais${obr}`, p.objectivos_gerais, 2)}
      ${[0, 1, 2].map((i) => area(`paEsp${i}`, `Objectivo específico ${i + 1}${obr}`, p.conteudo?.objectivos_especificos?.[i], 2, 4)).join('')}
      ${campo('paMeios', 'Meios', p.meios, 6, 'maxlength="300"')}
      ${campo('paPre', 'Pré-requisitos', p.pre_requisitos, 6, 'maxlength="300"')}
      ${campo('paContexto', 'Contexto escolar', p.contexto, 12, 'maxlength="2000"')}`;
  }

  function corpoEditor(novo) {
    if (!automatico()) {
      return `<div class="row g-2 mt-1">${essenciais(plano)}${textosDaAula(plano)}</div>${novo ? '' : conteudoEditor(plano.conteudo)}`;
    }
    return `<div class="row g-2 mt-1">${essenciais(plano)}</div>${novo ? '' : `
      <details class="border rounded p-2 mt-2" id="paRever"><summary class="fw-bold">Rever o texto gerado (opcional)</summary>
        <div class="row g-2 mt-1">${textosDaAula(plano)}</div>${conteudoEditor(plano.conteudo)}</details>`}`;
  }

  function conteudoEditor(c) {
    const fixos = indicesFixos(c.momentos);
    const momentos = c.momentos.map((m, i) => `
      <details class="border rounded p-2 mb-2" data-pa-momento="${i}"><summary class="fw-bold">${E(m.funcao || 'Função didáctica')}</summary>
        <div class="row g-2 mt-1 align-items-end">
          ${campo(`paM${i}funcao`, 'Função didáctica', m.funcao, 8, fixos.has(i) ? 'maxlength="120" readonly' : 'maxlength="120"')}
          ${campo(`paM${i}tempo`, 'Minutos', m.tempo, 2, 'type="number" min="1" data-pa-minutos')}
          <div class="col-md-2">${fixos.has(i) ? '' : `<button type="button" class="btn btn-sm btn-outline-danger w-100" data-pa-retirar="${i}">Retirar</button>`}</div>
          ${COLUNAS.map(([k, r]) => area(`paM${i}${k}`, r, m[k], 2, 6)).join('')}
        </div></details>`).join('') + `
      <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
        ${c.momentos.length < opc.max_momentos ? '<button type="button" class="btn btn-sm btn-outline-secondary" id="paMaisMomento"><i class="bi bi-plus-lg me-1"></i>Acrescentar função didáctica</button>' : '<span></span>'}
        <span id="paTotal" class="badge"></span>
      </div>`;
    const exemplos = c.exemplos.map((e, i) => `
      <details class="border rounded p-2 mb-2"><summary class="fw-bold">Exemplo ${i + 1}</summary>
        <div class="row g-2 mt-1">${campo(`paE${i}titulo`, 'Título', e.titulo, 8)}
          <div class="col-md-4 d-flex align-items-end"><div class="form-check"><input class="form-check-input" type="checkbox" id="paE${i}quot" ${e.quotidiano ? 'checked' : ''}>
            <label class="form-check-label small" for="paE${i}quot">Problema do quotidiano</label></div></div>
          ${area(`paE${i}dados`, 'Dados', e.dados, 2, 4)}${area(`paE${i}resolucao`, 'Fórmula e resolução', e.resolucao, 4, 8)}</div></details>`).join('');
    const botoes = (lista, rotulo, [minimo, maximo] = opc.limites[lista]) => `<div class="col-12 d-flex gap-2">
        ${c[lista].length < maximo ? `<button type="button" class="btn btn-sm btn-outline-secondary" data-pa-lista="${lista}" data-pa-delta="1">Acrescentar ${rotulo}</button>` : ''}
        ${c[lista].length > minimo ? `<button type="button" class="btn btn-sm btn-outline-secondary" data-pa-lista="${lista}" data-pa-delta="-1">Retirar o último ${rotulo}</button>` : ''}
      </div>`;
    const grupo = (titulo, corpo) => `<details class="border rounded p-2 mb-2"><summary class="fw-bold">${E(titulo)}</summary><div class="row g-2 mt-1">${corpo}</div></details>`;
    return `<h6 class="fw-bold mt-3">Funções didácticas</h6>${momentos}
      ${grupo('1. Resumo Teórico e Dedução Científica', area('paResumo', 'Texto', c.resumo, 8))}
      <h6 class="fw-bold mt-3">2. Exemplos</h6>${exemplos}
      <div class="row g-2 mb-2">${botoes('exemplos', 'exemplo')}</div>
      ${grupo('3. Prática Autónoma', c.pratica.map((v, i) => area(`paP${i}`, `Exercício ${i + 1}`, v, 2, 6)).join('')
        + botoes('pratica', 'exercício')
        + c.problemas.map((v, i) => area(`paQ${i}`, `Problema do quotidiano ${i + 1}`, v, 3, 6)).join('')
        + botoes('problemas', 'problema'))}
      ${grupo('4. Desafio contextualizado', area('paDesafio', 'Texto', c.desafio, 3))}
      ${grupo('5. Bilhete de Saída', c.bilhete.map((v, i) => area(`paB${i}`, `Questão ${i + 1}`, v, 2, 4)).join(''))}
      ${grupo('6. Trabalho para Casa', area('paTpc', 'Texto', c.tpc, 3))}
      ${grupo('7. Gabarito do Professor Completo', area('paGabarito', 'Texto', c.gabarito, 8))}
      ${grupo('8. Nota Metodológica ao Docente', area('paNota', 'Texto', c.nota_metodologica, 3))}`;
  }

  function desenharEditor() {
    if (!plano) { $('paEditor').innerHTML = ''; return; }
    if (!ehAutor() || (ehSuper() && plano.id && !plano.meu)) {
      $('paEditor').innerHTML = `<div class="border rounded p-3 mt-3"><strong>${E(plano.tema)}</strong>
        <div class="small text-muted">${E(plano.disciplina)} · ${E(plano.classe)} ${E(plano.turma)}</div>
        <div class="mt-2">${versoes()}</div></div>`;
      return;
    }
    const novo = !plano.id;
    const aRever = !!$('paRever')?.open;
    $('paEditor').innerHTML = `<div class="border rounded p-3 mt-3">
      <div class="d-flex justify-content-between mb-2"><strong>${novo ? 'Novo plano' : E(`${plano.disciplina} · ${plano.classe} ${plano.turma}`)}</strong>
        <button type="button" class="btn-close" id="paFechar" aria-label="Fechar"></button></div>
      ${novo ? cabecalhoNovo() : ''}${corpoEditor(novo)}
      <div id="paErros" class="mt-2"></div>
      <div class="d-flex flex-wrap gap-2 mt-2">
        ${novo && automatico() ? '<button type="button" class="btn btn-sm btn-primary" id="paGerar"><i class="bi bi-stars me-1"></i>Gerar plano</button>'
          : `<button type="button" class="btn btn-sm btn-primary" id="paGravar"><i class="bi bi-save me-1"></i>${novo ? 'Criar rascunho' : 'Guardar'}</button>`}
        ${!novo && opc.ia ? '<button type="button" class="btn btn-sm btn-outline-primary" id="paIA"><i class="bi bi-stars me-1"></i>Gerar de novo</button>' : ''}
        ${novo ? '' : '<button type="button" class="btn btn-sm btn-success" id="paEmitir"><i class="bi bi-file-earmark-check me-1"></i>Emitir Word e PDF</button>'}
      </div>
      ${novo ? '' : `<div class="mt-2">${versoes()}</div>`}
    </div>`;
    if (aRever && $('paRever')) $('paRever').open = true;
    mostrarTotal();
  }

  // As funções didácticas obrigatórias são as primeiras com o nome oficial
  function indicesFixos(momentos) {
    return new Set(opc.momentos.map((nome) => momentos.findIndex((m) => m.funcao === nome)).filter((i) => i >= 0));
  }

  // Os minutos dos momentos somam sempre a duração escolhida (45' ou 90')
  function mostrarTotal() {
    const selo = $('paTotal');
    if (!selo) return;
    const total = [...document.querySelectorAll('[data-pa-minutos]')].reduce((s, x) => s + (Number(x.value) || 0), 0);
    const duracao = Number(valor('paDuracao'));
    selo.textContent = `Total: ${total} de ${duracao} min`;
    selo.className = `badge ${total === duracao ? 'bg-success' : 'bg-danger'}`;
  }

  function ajustarDuracao() {
    const campos = [...document.querySelectorAll('[data-pa-minutos]')];
    const duracao = Number(valor('paDuracao'));
    const antes = campos.reduce((s, x) => s + (Number(x.value) || 0), 0);
    if (campos.length && antes) {
      const novos = campos.map((x) => Math.max(1, Math.round((Number(x.value) || 0) * duracao / antes)));
      const maior = novos.indexOf(Math.max(...novos));
      novos[maior] += duracao - novos.reduce((s, v) => s + v, 0);
      campos.forEach((x, i) => { x.value = novos[i]; });
    }
    mostrarTotal();
  }

  // Acrescentar tira metade ao momento mais longo; retirar devolve os minutos ao vizinho
  function alterarMomentos(retirar) {
    const abertos = [...document.querySelectorAll('[data-pa-momento][open]')].map((x) => Number(x.dataset.paMomento));
    const actual = lerCampos();
    const lista = actual.conteudo.momentos.map((m) => ({ ...m, tempo: Number(m.tempo) || 0 }));
    let abrirNovo = null;
    if (retirar === null) {
      const maior = lista.reduce((k, m, i) => (m.tempo > lista[k].tempo ? i : k), 0);
      const metade = Math.floor(lista[maior].tempo / 2);
      lista[maior].tempo -= metade;
      const ultima = lista.map((m) => m.funcao).lastIndexOf(opc.momentos[opc.momentos.length - 1]);
      abrirNovo = ultima < 0 ? lista.length : ultima;      // antes do Controle e Avaliação
      lista.splice(abrirNovo, 0, { funcao: '', tempo: metade, objectivos: '', metodo: '', professor: '', aluno: '', competencias: '' });
    } else {
      const [fora] = lista.splice(retirar, 1);
      lista[Math.max(0, retirar - 1)].tempo += fora.tempo;
    }
    actual.conteudo.momentos = lista;
    plano = { ...plano, ...actual, duracao: Number(actual.duracao) };
    desenharEditor();
    abertos.filter((i) => retirar === null || i < retirar).map((i) => (retirar === null && i >= abrirNovo ? i + 1 : i))
      .concat(abrirNovo === null ? [] : [abrirNovo])
      .forEach((i) => document.querySelector(`[data-pa-momento="${i}"]`)?.setAttribute('open', ''));
  }
  // Acrescenta ou retira no fim de uma lista, mantendo abertas as secções que o professor tinha abertas
  function alterarLista(lista, delta) {
    const abertas = new Set([...document.querySelectorAll('#paEditor details[open] > summary')].map((s) => s.textContent));
    const actual = lerCampos();
    if (delta > 0) actual.conteudo[lista].push(lista === 'exemplos' ? { titulo: '', dados: '', resolucao: '', quotidiano: false } : '');
    else actual.conteudo[lista].pop();
    plano = { ...plano, ...actual };
    desenharEditor();
    document.querySelectorAll('#paEditor details > summary').forEach((s) => { if (abertas.has(s.textContent)) s.parentElement.open = true; });
  }

  const versoes = () => (plano.versoes || []).slice().reverse().map((v) => `
    <div class="d-flex align-items-center gap-2 small mb-1"><span>Versão ${v.numero} · ${E(new Date(v.emitido_em).toLocaleString('pt-PT'))}</span>
      <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-pa-baixar="${E(plano.id)}" data-versao="${v.numero}" data-formato="docx">Word</button>
      <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-pa-baixar="${E(plano.id)}" data-versao="${v.numero}" data-formato="pdf">PDF</button></div>`).join('');

  const valor = (id) => ($(id) ? $(id).value : '');

  function lerCampos() {
    const d = { unidade_tematica: valor('paUnidade'), tema: valor('paTema'), objectivos_gerais: valor('paObjectivos'),
      duracao: valor('paDuracao'), numero_licao: valor('paLicao'), tipo_aula: valor('paTipo'), meios: valor('paMeios'),
      pre_requisitos: valor('paPre'), contexto: valor('paContexto') };
    const geral = { max_paginas: valor('paMaxPag'), objectivos_especificos: [0, 1, 2].map((i) => valor(`paEsp${i}`)) };
    if (!plano.id) d.conteudo = geral;
    else {
      const c = plano.conteudo;
      d.conteudo = {
        ...geral,
        momentos: c.momentos.map((_, i) => Object.fromEntries([['funcao', valor(`paM${i}funcao`)], ['tempo', valor(`paM${i}tempo`)], ...COLUNAS.map(([k]) => [k, valor(`paM${i}${k}`)])])),
        resumo: valor('paResumo'),
        exemplos: c.exemplos.map((_, i) => ({ titulo: valor(`paE${i}titulo`), dados: valor(`paE${i}dados`), resolucao: valor(`paE${i}resolucao`),
          quotidiano: !!$(`paE${i}quot`)?.checked })),
        pratica: c.pratica.map((_, i) => valor(`paP${i}`)), problemas: c.problemas.map((_, i) => valor(`paQ${i}`)), desafio: valor('paDesafio'), bilhete: c.bilhete.map((_, i) => valor(`paB${i}`)),
        tpc: valor('paTpc'), gabarito: valor('paGabarito'), nota_metodologica: valor('paNota')
      };
    }
    return d;
  }

  async function gravar(silencioso) {
    const corpo = lerCampos();
    if (!plano.id) {
      corpo.turma_id = valor('paTurma');
      corpo.disciplina_id = valor('paDisciplina');
      corpo.chave_idempotencia = chave;
      if (!corpo.turma_id || !corpo.disciplina_id) { mostrarNotificacao('Seleccione a classe, a turma e a disciplina.', 'warning'); return false; }
    }
    const r = await executar(() => enviar(plano.id ? `${API}/${plano.id}/` : `${API}/`, corpo, plano.id ? 'PUT' : 'POST'),
      silencioso ? '' : 'Plano gravado.');
    if (!r) return false;
    plano = r.data;
    desenharEditor();
    carregarLista();
    return true;
  }

  const redigirComIA = () => executar(() => enviar(`${API}/${plano.id}/rascunho-ia/`, {}, 'POST', { timeout: 600000 }));

  // Um só clique: cria o plano, a IA escreve-o e saem o Word e o PDF. Se um passo falhar, o rascunho fica aberto.
  async function gerarAutomatico() {
    if (!valor('paTema').trim()) return mostrarNotificacao('Indique o tema.', 'warning');
    if (!(await gravar(true))) return null;
    const r = await redigirComIA();
    if (!r) return null;
    plano = r.data;
    desenharEditor();
    return emitir();
  }

  async function emitir() {
    const id = plano.id;
    const r = await executar(() => enviar(`${API}/${id}/emitir/`, {}), 'Plano pronto em Word e PDF.');
    if (r) { await abrir(id); carregarLista(); }
    return r;
  }

  async function abrir(id) {
    const r = await executar(() => obter(`${API}/${id}/`));
    if (!r) return;
    plano = r.data;
    desenharEditor();
    $('paEditor').scrollIntoView({ behavior: 'smooth' });
  }

  async function comEspera(botao, texto, accao) {
    const antes = botao.innerHTML;
    botao.disabled = true;
    botao.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>${E(texto)}`;
    try { await accao(); } finally { if (botao.isConnected) { botao.disabled = false; botao.innerHTML = antes; } }
  }

  // ---------------------------------------------------------------- catálogo (Direcção / Sector Pedagógico)
  async function carregarCatalogo() {
    const [c, cfg] = await Promise.all([executar(() => obter(`${API}/catalogo/`)), executar(() => obter('/api/v1/percurso/config/'))]);
    catalogo = c?.data || [];
    classes = (cfg?.data?.classes || []).map((x) => x.classe);
    const caixa = $('paCatalogo');
    caixa.classList.remove('d-none');
    caixa.innerHTML = `<details class="border rounded p-2"><summary class="fw-bold">Catálogo de disciplinas para planos de aula</summary>
      ${catalogo.length ? `<div class="row g-2 mt-1"><div class="col-md-5"><label class="form-label small fw-bold mb-1" for="paCatDisc">Disciplina</label>
        <select id="paCatDisc" class="form-select form-select-sm">${opcoes(catalogo.map((d) => [d.id, d.nome]), 'Seleccione a disciplina')}</select></div></div>
        <div id="paCatForm"></div>` : `<div class="mt-2">${vazio('Cadastre primeiro as disciplinas no Plano Curricular.')}</div>`}</details>`;
  }

  function formCatalogo() {
    const d = catalogo.find((x) => x.id === valor('paCatDisc'));
    if (!d) { $('paCatForm').innerHTML = ''; return; }
    const sel = (id, rotulo, lista, v, col) => `<div class="col-md-${col}"><label class="form-label small fw-bold mb-1" for="${id}">${E(rotulo)}</label>
      <select id="${id}" class="form-select form-select-sm">${lista.map(([a, b]) => `<option value="${a}" ${a === v ? 'selected' : ''}>${E(b)}</option>`).join('')}</select></div>`;
    $('paCatForm').innerHTML = `<div class="row g-2 mt-1">
      ${campo('paCatCodigo', 'Código', d.codigo, 2, 'maxlength="20"')}
      ${sel('paCatArea', 'Área', [['COMUM', 'Comum'], ['CIENCIAS', 'Ciências'], ['LETRAS', 'Letras']], d.area_plano, 2)}
      ${sel('paCatTipo', 'Tipo de plano', [['', 'Seleccione'], ['A', 'A: com cálculo e dedução'], ['B', 'B: casos, textos ou esquemas']], d.tipo_plano, 3)}
      ${sel('paCatMat', 'Usa matemática', [['SIM', 'Sim'], ['NAO', 'Não'], ['OCASIONAL', 'Ocasional']], d.usa_matematica, 2)}
      ${campo('paCatFig', 'Figuras características', d.figuras, 3, 'maxlength="200"')}
      <div class="col-12"><span class="small fw-bold d-block">Classes em que se lecciona</span>
        ${classes.map((c, i) => `<div class="form-check form-check-inline"><input class="form-check-input" type="checkbox" id="paCatC${i}" data-pa-classe="${E(c)}" ${d.classes.includes(c) ? 'checked' : ''}>
          <label class="form-check-label small" for="paCatC${i}">${E(c)}</label></div>`).join('')}</div>
      <div class="col-12"><div class="form-check"><input class="form-check-input" type="checkbox" id="paCatActiva" ${d.activa ? 'checked' : ''}>
        <label class="form-check-label small" for="paCatActiva">Disciplina activa</label></div></div>
      <div class="col-md-3"><button type="button" class="btn btn-sm btn-primary" id="paCatGravar"><i class="bi bi-save me-1"></i>Gravar</button></div></div>`;
  }

  async function gravarCatalogo() {
    const id = valor('paCatDisc');
    const corpo = { codigo: valor('paCatCodigo'), area_plano: valor('paCatArea'), tipo_plano: valor('paCatTipo'),
      usa_matematica: valor('paCatMat'), figuras: valor('paCatFig'), activa: $('paCatActiva').checked,
      classes: [...document.querySelectorAll('[data-pa-classe]:checked')].map((x) => x.dataset.paClasse) };
    const r = await executar(() => enviar(`${API}/catalogo/${id}/`, corpo, 'PUT'), 'Catálogo gravado.');
    if (r) catalogo = catalogo.map((d) => (d.id === id ? r.data : d));
  }

  // ---------------------------------------------------------------- eventos
  document.addEventListener('change', (ev) => {
    const id = ev.target.id;
    if (id === 'paClasse') {
      const classe = ev.target.value;
      const turmas = unicos(opc.atribuicoes.filter((a) => a.classe === classe).map((a) => [a.turma_id, a.turma]));
      $('paTurma').innerHTML = opcoes(turmas, classe ? 'Seleccione a turma' : 'Seleccione primeiro a Classe');
      $('paDisciplina').innerHTML = opcoes([], 'Seleccione primeiro a Turma');
    } else if (id === 'paTurma') {
      const turma = ev.target.value;
      const lista = opc.atribuicoes.filter((a) => a.turma_id === turma && a.classe === valor('paClasse'))
        .map((a) => [a.disciplina_id, a.configurada ? a.disciplina : `${a.disciplina} (aguarde o cadastro pela Direcção)`]);
      $('paDisciplina').innerHTML = opcoes(lista, turma ? 'Seleccione a disciplina' : 'Seleccione primeiro a Turma');
    } else if (id === 'paEscolaSA') mudarEscola(ev.target.value);
    else if (id === 'paCatDisc') formCatalogo();
    else if (id === 'paDuracao') ajustarDuracao();
  });

  document.addEventListener('input', (ev) => {
    if (ev.target.matches('#view-planos-de-aula [data-pa-minutos]')) mostrarTotal();
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.target.id === 'paBusca' && ev.key === 'Enter') { ev.preventDefault(); $('paBuscar').click(); }
  });

  document.addEventListener('click', async (ev) => {
    const b = ev.target.closest && ev.target.closest('#view-planos-de-aula button');
    if (!b) return;
    const d = b.dataset;
    if (d.paAbrir) return abrir(d.paAbrir);
    if (d.paEliminar) {
      if (!window.confirm(`Eliminar o plano «${d.tema}» e os documentos emitidos? Não se pode recuperar.`)) return;
      if (!await executar(() => apiFetch(`${API}/${d.paEliminar}/`, { method: 'DELETE', headers: cabecalhos() }), 'Plano eliminado.')) return;
      plano = null;
      $('paEditor').innerHTML = '';
      pagina = 1;
      return carregarLista();
    }
    if (d.paPag) { pagina += Number(d.paPag); return carregarLista(); }
    if (d.paBaixar) {
      let url = `${API}/${d.paBaixar}/versoes/${d.versao}/${d.formato}/`;
      if (semEscolaAberta()) {      // o descarregamento não leva cabeçalho de escola: vai no endereço, com a escolha do carimbo
        const carimbo = await perguntarCarimboDocumento();
        if (!carimbo) return;
        url += `?escola_id=${encodeURIComponent(escolaSA)}&carimbo=${carimbo}`;
      }
      return downloadFicheiroBinario(url, `Plano_de_aula.${d.formato}`);
    }
    if (b.id === 'paBuscar') { termo = valor('paBusca').trim(); pagina = 1; return carregarLista(); }
    if (b.id === 'paNovo') {
      chave = `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      plano = { duracao: 90 };
      return desenharEditor();
    }
    if (b.id === 'paFechar') { plano = null; return desenharEditor(); }
    if (b.id === 'paMaisMomento') return alterarMomentos(null);
    if (d.paRetirar !== undefined) return alterarMomentos(Number(d.paRetirar));
    if (b.id === 'paGravar') return comEspera(b, 'A gravar', () => gravar(false));
    if (d.paLista) return alterarLista(d.paLista, Number(d.paDelta));
    if (b.id === 'paIA') {
      if (!window.confirm('O novo texto da IA substitui o conteúdo actual deste plano. Continuar?')) return;
      return comEspera(b, 'A gerar', async () => {
        if (!(await gravar(true))) return;
        const r = await redigirComIA();
        if (!r) return;
        plano = r.data;
        desenharEditor();
        await emitir();
      });
    }
    if (b.id === 'paGerar') return comEspera(b, 'A gerar', gerarAutomatico);
    if (b.id === 'paEmitir') {
      return comEspera(b, 'A emitir', async () => {
        if (await gravar(true)) await emitir();
      });
    }
    if (b.id === 'paCatGravar') return gravarCatalogo();
  });
})();
