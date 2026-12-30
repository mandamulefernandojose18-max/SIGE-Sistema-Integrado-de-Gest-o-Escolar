// SIGEIMA — Percurso do Aluno: certificado (aptidão), matrícula por ano, resultado da classe, pendentes, vagas e ciclos.
(function () {
  'use strict';
  const API = '/api/v1/percurso';
  const E = (v) => escapeHtml(v === null || v === undefined ? '' : v);
  const $ = (id) => document.getElementById(id);
  const perfil = () => (state.user?.role === 'SUPERADMIN' ? 'ADMIN_ESCOLA' : state.user?.role);
  const podeSecretaria = () => ['ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'CHEFE_SECRETARIA', 'SECRETARIA'].includes(perfil());
  const podeConfigurar = () => ['ADMIN_ESCOLA', 'DIRECTOR_ESCOLA', 'DAP'].includes(perfil());
  let cfg = { classes: [], certificado: {}, ano_activo: '' };
  let turmas = [];
  let atual = null;            // aluno aberto
  let pagina = 1;

  const vazio = (texto) => `<div class="alert alert-light border text-muted mb-0">${E(texto)}</div>`;
  const opcoes = (lista, rotulo) => `<option value="">${E(rotulo)}</option>` +
    lista.map(([v, t]) => `<option value="${E(v)}">${E(t)}</option>`).join('');
  const tabela = (cabecalhos, linhas) => `<div class="table-responsive"><table class="table table-sm table-striped align-middle mb-0">
    <thead><tr>${cabecalhos.map((c) => `<th class="text-center">${E(c)}</th>`).join('')}</tr></thead>
    <tbody>${linhas.join('')}</tbody></table></div>`;

  async function pedir(url, corpo, metodo) {
    const r = await apiFetch(url, corpo ? { method: metodo || 'POST', body: JSON.stringify(corpo) } : { noCache: true, ...(metodo ? { method: metodo } : {}) });
    return r;
  }

  async function executar(accao, sucesso) {
    try {
      const r = await accao();
      if (sucesso) mostrarNotificacao(sucesso, 'success');
      return r;
    } catch (e) {
      mostrarNotificacao(e.message || 'Não foi possível concluir.', 'danger');
      return null;
    }
  }

  // ---------------------------------------------------------------- arranque e cascata Classe → Turma → Aluno
  window.carregarPercurso = async function () {
    atual = null;
    $('percFicha').innerHTML = '';
    $('percCodigo').value = '';
    const [c, t] = await Promise.all([
      executar(() => pedir(`${API}/config/`)),
      executar(() => pedir('/api/v1/escola-admin/turmas'))
    ]);
    if (!c) return;
    cfg = c.data;
    turmas = (t?.data || []).filter((x) => String(x.ano_letivo || '') === String(cfg.ano_activo));
    const classes = cfg.classes.map((x) => [x.classe, x.classe]);
    $('percClasse').innerHTML = opcoes(classes, classes.length ? 'Seleccione a classe' : 'Sem classes cadastradas');
    $('percPendClasse').innerHTML = opcoes(classes, 'Todas as classes');
    $('percTurma').innerHTML = opcoes([], 'Seleccione primeiro a Classe');
    $('percAluno').innerHTML = opcoes([], 'Seleccione primeiro a Turma');
    document.querySelector('[data-perc-aba="config"]').parentElement.classList.toggle('d-none', !podeConfigurar() && !podeSecretaria());
    mudarAba('aluno');
  };

  function mudarAba(aba) {
    document.querySelectorAll('[data-perc-aba]').forEach((b) => b.classList.toggle('active', b.dataset.percAba === aba));
    document.querySelectorAll('[data-perc-painel]').forEach((p) => p.classList.toggle('d-none', p.dataset.percPainel !== aba));
    if (aba === 'pendentes') { pagina = 1; carregarPendentes(); }
    if (aba === 'vagas') carregarVagas();
    if (aba === 'config') desenharConfig();
  }

  function escolherClasse() {
    const classe = $('percClasse').value;
    const lista = turmas.filter((t) => t.grau_ano === classe).map((t) => [t.id, t.nome]);
    $('percTurma').innerHTML = opcoes(lista, !classe ? 'Seleccione primeiro a Classe' : (lista.length ? 'Seleccione a turma' : 'Sem turmas nesta classe'));
    $('percAluno').innerHTML = opcoes([], 'Seleccione primeiro a Turma');
    $('percFicha').innerHTML = '';
  }

  async function escolherTurma() {
    const id = $('percTurma').value;
    $('percFicha').innerHTML = '';
    if (!id) { $('percAluno').innerHTML = opcoes([], 'Seleccione primeiro a Turma'); return; }
    const r = await executar(() => pedir(`/api/v1/alunos?turma_id=${encodeURIComponent(id)}`));
    const lista = (r?.data || []).map((a) => [a.id, a.nome_completo || `${a.nome || ''} ${a.apelido || ''}`.trim()]);
    $('percAluno').innerHTML = opcoes(lista, lista.length ? 'Seleccione o aluno' : 'Sem alunos nesta turma');
  }

  // ---------------------------------------------------------------- ficha do aluno
  async function abrirAluno(parametro) {
    $('percFicha').innerHTML = vazio('A carregar...');
    const h = await executar(() => pedir(`${API}/historico/?${parametro}`));
    if (!h) { $('percFicha').innerHTML = vazio('Aluno não encontrado nesta escola.'); return; }
    const id = h.data.aluno.id;
    const [apt, reg] = await Promise.all([
      executar(() => pedir(`/api/v1/certificados/aptidao/${id}/`)),
      podeSecretaria() || perfil() === 'DAP' ? executar(() => pedir(`${API}/alunos/${id}/registos/`)) : null
    ]);
    atual = { ...h.data, aptidao: apt?.data || null, registos: reg?.data || [] };
    desenharFicha();
  }

  function desenharFicha() {
    const a = atual.aluno;
    const anos = atual.anos;
    const doAno = anos.find((x) => x.id && x.ano_lectivo === cfg.ano_activo && x.estado === 'ACTIVA');
    const classeAtual = doAno?.classe || $('percClasse').value || atual.aptidao?.classe || '';
    const c = cfg.classes.find((x) => x.classe === classeAtual);
    const resultados = c?.tem_exame ? [['APROVADO', 'Aprovado'], ['REPROVADO', 'Reprovado']] : [['TRANSITA', 'Transita'], ['NAO_TRANSITA', 'Não transita']];
    const historico = anos.length ? tabela(['Ano', 'Classe', 'Turma', 'Matrícula', 'Estado', 'Resultado', ''], anos.map((m) => `
      <tr><td class="text-center">${E(m.ano_lectivo)}</td><td>${E(m.classe)}</td><td>${E(m.turma)}</td><td>${E(m.tipo_nome)}</td>
      <td>${E(m.estado_nome)}</td><td>${E(m.resultado_nome)}</td><td class="text-end">${
        podeSecretaria() && m.id && m.estado === 'ACTIVA' && m.tipo === 'DEFINITIVA' && !m.turma_id
          ? `<button type="button" class="btn btn-sm btn-outline-primary py-0" data-perc-turma="${E(m.id)}" data-classe="${E(m.classe)}" data-ano="${E(m.ano_lectivo)}">Colocar em turma</button>` : ''}</td></tr>`))
      : vazio('Sem matrículas registadas por ano lectivo.');

    const acoes = podeSecretaria() ? `
      <div class="row g-2 align-items-end my-2">
        <div class="col-md-3"><button type="button" class="btn btn-sm btn-outline-primary w-100" id="percRenovar"><i class="bi bi-arrow-repeat me-1"></i>Renovar matrícula</button></div>
        <div class="col-md-3"><label class="form-label small fw-bold mb-1" for="percResultado">Resultado ${E(cfg.ano_activo)}</label>
          <select id="percResultado" class="form-select form-select-sm">${opcoes(resultados, 'Seleccione')}</select></div>
        <div class="col-md-3"><button type="button" class="btn btn-sm btn-primary w-100" id="percLancar"><i class="bi bi-check2-circle me-1"></i>Lançar resultado</button></div>
      </div>` : '';

    const ap = atual.aptidao;
    let cert = '';
    if (ap) {
      const disponivel = ap.estado === 'DISPONIVEL';
      cert = `<h6 class="fw-bold mt-3">Certificado ${E(ap.ciclo)}:
          <span class="badge ${disponivel && ap.classe_emite ? 'bg-success' : 'bg-secondary'}">${!ap.classe_emite ? 'Classe sem certificado' : disponivel ? 'Disponível' : 'Bloqueado'}</span>
          ${ap.ano_conclusao ? `<span class="small text-muted ms-2">Ano de conclusão: ${E(ap.ano_conclusao)}</span>` : ''}</h6>
        ${ap.disciplinas.length ? tabela(['Disciplina', 'Classe', 'Nota', 'Ano', 'Situação'], ap.disciplinas.map((d) => `
          <tr><td>${E(d.nome)}</td><td>${E(d.classe)}</td><td class="text-center ${Number(d.notaFinal) < 10 ? 'text-danger' : ''}">${E(d.notaFinal)}</td>
          <td class="text-center">${E(d.ano)}</td><td>${E(d.situacao)}</td></tr>`)) : vazio('Sem plano curricular para esta classe.')}
        <div class="mt-2 d-flex gap-2 flex-wrap">
          ${disponivel && ap.classe_emite && (ap.pode_emitir || ap.emitido) ? `<button type="button" class="btn btn-sm btn-success" id="percCert"><i class="bi bi-award me-1"></i>${ap.emitido ? '2.ª via' : 'Emitir certificado'}</button>` : ''}
          ${ap.emitido && ap.pode_emitir ? `<button type="button" class="btn btn-sm btn-outline-danger" id="percAnularCert">Anular certificado</button>` : ''}
        </div>`;
    }

    const registos = podeSecretaria() ? `
      <details class="mt-3"><summary class="fw-bold">Aprovações de anos anteriores, transferência ou dispensa (${atual.registos.length})</summary>
        <div class="row g-2 mt-1">
          <div class="col-md-3"><input id="percRegDisc" class="form-control form-control-sm" placeholder="Disciplina" maxlength="100" list="percRegDiscs">
            <datalist id="percRegDiscs">${[...new Set((atual.aptidao?.disciplinas || []).map((x) => x.nome))].map((n) => `<option value="${E(n)}"></option>`).join('')}</datalist></div>
          <div class="col-md-2"><select id="percRegClasse" class="form-select form-select-sm">${opcoes(cfg.classes.map((x) => [x.classe, x.classe]), 'Classe')}</select></div>
          <div class="col-md-1"><input id="percRegAno" class="form-control form-control-sm" placeholder="Ano" inputmode="numeric" maxlength="4"></div>
          <div class="col-md-1"><input id="percRegNota" type="number" min="0" max="20" class="form-control form-control-sm" placeholder="Nota"></div>
          <div class="col-md-2"><select id="percRegSituacao" class="form-select form-select-sm">
            <option value="APROVADO">Aprovado</option><option value="REPROVADO">Reprovado</option><option value="DISPENSADO">Dispensado</option></select></div>
          <div class="col-md-3"><select id="percRegTipo" class="form-select form-select-sm">
            <option value="FREQUENCIA">Frequência</option><option value="EXAME">Exame</option><option value="RECURSO">Recurso</option>
            <option value="EQUIVALENCIA">Equivalência</option><option value="DISPENSA">Dispensa</option></select></div>
          <div class="col-md-9"><input id="percRegDoc" class="form-control form-control-sm" placeholder="Documento comprovativo (pauta, guia, despacho e número)" maxlength="200"></div>
          <div class="col-md-3"><button type="button" class="btn btn-sm btn-primary w-100" id="percRegGravar">Registar</button></div>
        </div>
        ${atual.registos.length ? `<div class="mt-2">${tabela(['Disciplina', 'Classe', 'Ano', 'Nota', 'Situação', 'Documento', ''], atual.registos.map((r) => `
          <tr class="${r.anulado ? 'text-decoration-line-through text-muted' : ''}"><td>${E(r.disciplina_nome)}</td><td>${E(r.classe)}</td>
          <td class="text-center">${E(r.ano_lectivo)}</td><td class="text-center">${E(r.nota)}</td><td>${E(r.situacao)}</td><td>${E(r.documento)}</td>
          <td class="text-end">${r.anulado ? '' : `<button type="button" class="btn btn-sm btn-outline-danger py-0" data-perc-anular="${E(r.id)}">Anular</button>`}</td></tr>`))}</div>` : ''}
      </details>` : '';

    $('percFicha').innerHTML = `<div class="border rounded p-3">
      <div class="d-flex justify-content-between flex-wrap gap-2 mb-2"><div><strong>${E(a.nome)}</strong> <span class="text-muted small">${E(a.codigo)}</span></div>
      <span class="badge bg-light text-dark border">${E(a.situacao)}</span></div>
      ${historico}${acoes}<div id="percAviso"></div><div id="percColocar"></div>${cert}${registos}</div>`;
  }

  const recarregar = () => abrirAluno(`aluno=${encodeURIComponent(atual.aluno.id)}`);

  async function lancar() {
    const resultado = $('percResultado').value;
    if (!resultado) { mostrarNotificacao('Seleccione o resultado.', 'warning'); return; }
    const r = await executar(() => pedir(`${API}/alunos/${atual.aluno.id}/resultado/`, { resultado }), 'Resultado gravado.');
    if (!r) return;
    await recarregar();
    (r.data.alertas || []).forEach((t) => mostrarNotificacao(t, 'warning'));
  }

  async function certificado() {
    const id = atual.aluno.id;
    if (!atual.aptidao.emitido) {
      const r = await executar(() => pedir('/api/v1/certificados/', { aluno: id, tipo: 'CONCLUSAO' }), 'Certificado emitido e registado.');
      if (!r) return;
      await recarregar();
    }
    await downloadFicheiroBinario(`/api/v1/impressao/certificado/${id}/pdf`, 'Certificado.pdf');
  }

  async function anularCertificado() {
    const motivo = window.prompt('Motivo da anulação do certificado:');
    if (!motivo) return;
    const r = await executar(() => pedir(`/api/v1/certificados/${atual.aptidao.emitido.id}/anular/`, { motivo }), 'Certificado anulado.');
    if (r) recarregar();
  }

  function colocar(botao) {
    const lista = turmas.concat([]);
    executar(() => pedir('/api/v1/escola-admin/turmas')).then((r) => {
      const todas = (r?.data || lista).filter((t) => t.grau_ano === botao.dataset.classe && String(t.ano_letivo) === botao.dataset.ano);
      $('percColocar').innerHTML = todas.length ? `<div class="row g-2 my-1"><div class="col-md-4">
          <select id="percNovaTurma" class="form-select form-select-sm">${opcoes(todas.map((t) => [t.id, t.nome]), 'Seleccione a turma')}</select></div>
          <div class="col-md-3"><button type="button" class="btn btn-sm btn-primary" data-perc-confirmar="${E(botao.dataset.percTurma)}">Confirmar</button></div></div>`
        : vazio(`Aguarde o cadastro pela Direcção: ainda não há turmas da ${botao.dataset.classe} em ${botao.dataset.ano}.`);
    });
  }

  // ---------------------------------------------------------------- pendentes e vagas
  async function carregarPendentes() {
    const classe = $('percPendClasse').value;
    const r = await executar(() => pedir(`${API}/pendentes/?classe=${encodeURIComponent(classe)}&pagina=${pagina}`));
    if (!r) return;
    const d = r.data;
    $('percPendentes').innerHTML = d.total ? `${tabela(['Código', 'Nome', 'Classe', 'Turma', ''], d.linhas.map((l) => `
        <tr><td>${E(l.codigo)}</td><td>${E(l.nome)}</td><td>${E(l.classe)}</td><td>${E(l.turma)}</td>
        <td class="text-end"><button type="button" class="btn btn-sm btn-outline-primary py-0" data-perc-abrir="${E(l.aluno_id)}">Abrir</button></td></tr>`))}
      <div class="d-flex justify-content-between align-items-center mt-2 small"><span>${d.total} aluno(s) sem resultado em ${E(cfg.ano_activo)}</span>
        <div class="btn-group btn-group-sm"><button type="button" class="btn btn-outline-secondary" data-perc-pag="-1" ${d.pagina <= 1 ? 'disabled' : ''}>‹</button>
        <span class="btn btn-outline-secondary disabled">${d.pagina} / ${d.paginas}</span>
        <button type="button" class="btn btn-outline-secondary" data-perc-pag="1" ${d.pagina >= d.paginas ? 'disabled' : ''}>›</button></div></div>`
      : vazio('Não há alunos sem resultado lançado.');
  }

  async function carregarVagas() {
    const r = await executar(() => pedir(`${API}/vagas/`));
    if (!r) return;
    $('percVagas').innerHTML = r.data.classes.length ? `<div class="small fw-bold mb-1">Ano lectivo ${E(r.data.ano)}</div>` +
      tabela(['Classe', 'Capacidade', 'Definitivas', 'Reservadas', 'Disponíveis'], r.data.classes.map((v) => `
        <tr><td>${E(v.classe)}</td><td class="text-center">${v.capacidade}</td><td class="text-center">${v.definitivas}</td>
        <td class="text-center">${v.reservadas}</td><td class="text-center ${v.disponiveis < 0 ? 'text-danger fw-bold' : ''}">${v.disponiveis}</td></tr>`))
      : vazio('Sem classes cadastradas.');
  }

  // ---------------------------------------------------------------- ciclos e regras do certificado
  function desenharConfig() {
    const bloqueado = podeConfigurar() ? '' : 'disabled';
    const r = cfg.certificado;
    if (!cfg.classes.length) { $('percConfig').innerHTML = vazio('Cadastre primeiro as classes no Plano Curricular.'); return; }
    $('percConfig').innerHTML = `${tabela(['Classe', 'Exame', 'Ciclo', 'Fecha o ciclo', 'Classe seguinte'], cfg.classes.map((c, i) => `
      <tr data-perc-linha="${i}"><td>${E(c.classe)}</td><td class="text-center">${c.tem_exame ? 'Sim' : 'Não'}</td>
      <td><input class="form-control form-control-sm" data-campo="ciclo" maxlength="50" value="${E(c.ciclo)}" ${bloqueado}></td>
      <td class="text-center"><input type="checkbox" class="form-check-input" data-campo="fecha_ciclo" ${c.fecha_ciclo ? 'checked' : ''} ${bloqueado}></td>
      <td><select class="form-select form-select-sm" data-campo="proxima_classe" ${bloqueado}>
        <option value="">Fim do percurso</option>${cfg.classes.map((o) => `<option ${o.classe === c.proxima_classe ? 'selected' : ''}>${E(o.classe)}</option>`).join('')}</select></td></tr>`))}
      <div class="row g-2 mt-2">
        <div class="col-md-4"><label class="form-label small fw-bold mb-1" for="percExigir">Aprovação exigida</label>
          <select id="percExigir" class="form-select form-select-sm" ${bloqueado}>
            <option value="CADA_CLASSE">Em cada classe do ciclo</option><option value="CLASSE_TERMINAL">Na última classe de cada disciplina</option></select></div>
        <div class="col-md-4"><label class="form-label small fw-bold mb-1" for="percCriterio">Duas aprovações: usar</label>
          <select id="percCriterio" class="form-select form-select-sm" ${bloqueado}>
            <option value="MAIS_RECENTE">A mais recente</option><option value="NOTA_MAIS_ALTA">A nota mais alta</option></select></div>
        <div class="col-md-4 pt-md-4">
          <div class="form-check form-check-inline"><input class="form-check-input" type="checkbox" id="percRecurso" ${r.conta_recurso ? 'checked' : ''} ${bloqueado}><label class="form-check-label small" for="percRecurso">Conta recurso</label></div>
          <div class="form-check form-check-inline"><input class="form-check-input" type="checkbox" id="percDispensa" ${r.conta_dispensa ? 'checked' : ''} ${bloqueado}><label class="form-check-label small" for="percDispensa">Conta dispensa / equivalência</label></div>
        </div>
      </div>
      ${podeConfigurar() ? '<button type="button" class="btn btn-sm btn-primary mt-3" id="percGravarConfig"><i class="bi bi-save me-1"></i>Gravar</button>' : ''}`;
    $('percExigir').value = r.exigir;
    $('percCriterio').value = r.criterio;
  }

  async function gravarConfig() {
    const classes = [...document.querySelectorAll('[data-perc-linha]')].map((tr) => ({
      classe: cfg.classes[Number(tr.dataset.percLinha)].classe,
      ciclo: tr.querySelector('[data-campo="ciclo"]').value,
      fecha_ciclo: tr.querySelector('[data-campo="fecha_ciclo"]').checked,
      proxima_classe: tr.querySelector('[data-campo="proxima_classe"]').value
    }));
    const certificadoCfg = { exigir: $('percExigir').value, criterio: $('percCriterio').value,
      conta_recurso: $('percRecurso').checked, conta_dispensa: $('percDispensa').checked };
    const r = await executar(() => pedir(`${API}/config/`, { classes, certificado: certificadoCfg }, 'PUT'), 'Configuração gravada.');
    if (r) { cfg = r.data; desenharConfig(); }
  }

  // ---------------------------------------------------------------- eventos
  document.addEventListener('change', (ev) => {
    const id = ev.target.id;
    if (id === 'percClasse') escolherClasse();
    else if (id === 'percTurma') escolherTurma();
    else if (id === 'percAluno') { if (ev.target.value) abrirAluno(`aluno=${encodeURIComponent(ev.target.value)}`); else $('percFicha').innerHTML = ''; }
    else if (id === 'percPendClasse') { pagina = 1; carregarPendentes(); }
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.target.id === 'percCodigo' && ev.key === 'Enter') { ev.preventDefault(); $('percBuscarCodigo').click(); }
  });

  document.addEventListener('click', async (ev) => {
    const b = ev.target.closest && ev.target.closest('#view-percurso button');
    if (!b) return;
    const d = b.dataset;
    if (d.percAba) return mudarAba(d.percAba);
    if (d.percPag) { pagina += Number(d.percPag); return carregarPendentes(); }
    if (d.percAbrir) { mudarAba('aluno'); return abrirAluno(`aluno=${encodeURIComponent(d.percAbrir)}`); }
    if (d.percTurma) return colocar(b);
    if (d.percConfirmar) {
      const turma_id = $('percNovaTurma').value;
      if (!turma_id) return mostrarNotificacao('Seleccione a turma.', 'warning');
      const r = await executar(() => pedir(`${API}/matriculas/${d.percConfirmar}/turma/`, { turma_id }), 'Aluno colocado na turma.');
      if (r) recarregar();
      return;
    }
    if (d.percAnular) {
      const motivo = window.prompt('Motivo da anulação do registo:');
      if (!motivo) return;
      const r = await executar(() => pedir(`${API}/registos/${d.percAnular}/anular/`, { motivo }), 'Registo anulado.');
      if (r) recarregar();
      return;
    }
    if (b.id === 'percBuscarCodigo') {
      const codigo = $('percCodigo').value.trim();
      if (!codigo) return mostrarNotificacao('Indique o código do aluno.', 'warning');
      return abrirAluno(`codigo=${encodeURIComponent(codigo)}`);
    }
    if (b.id === 'percRenovar') {
      const r = await executar(() => pedir(`${API}/alunos/${atual.aluno.id}/renovar/`, {}), 'Matrícula renovada.');
      if (r) recarregar();
      return;
    }
    if (b.id === 'percLancar') return lancar();
    if (b.id === 'percCert') return certificado();
    if (b.id === 'percAnularCert') return anularCertificado();
    if (b.id === 'percGravarConfig') return gravarConfig();
    if (b.id === 'percRegGravar') {
      const nota = $('percRegNota').value;
      const corpo = { disciplina_nome: $('percRegDisc').value.trim(), classe: $('percRegClasse').value, ano_lectivo: $('percRegAno').value.trim(),
        nota: nota === '' ? null : Number(nota), situacao: $('percRegSituacao').value, tipo_avaliacao: $('percRegTipo').value,
        documento: $('percRegDoc').value.trim() };
      const r = await executar(() => pedir(`${API}/alunos/${atual.aluno.id}/registos/`, corpo), 'Aprovação registada.');
      if (r) recarregar();
    }
  });
})();
