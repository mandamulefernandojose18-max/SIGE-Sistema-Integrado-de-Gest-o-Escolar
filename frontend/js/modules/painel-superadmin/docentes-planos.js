// SIGEIMA — Planos de Aula, Super Administrador: docentes com acesso próprio, pacotes e pagamentos.
(function () {
  'use strict';
  const API = '/api/v1/planos-docente';
  const E = (v) => escapeHtml(v === null || v === undefined ? '' : v);
  const $ = (id) => document.getElementById(id);
  const valor = (id) => ($(id) ? $(id).value : '');
  const obter = (url) => apiFetch(url, { noCache: true });
  const enviar = (url, corpo, method = 'POST') => apiFetch(url, { method, body: JSON.stringify(corpo || {}) });
  const METODOS = [['mpesa', 'M-Pesa'], ['emola', 'e-Mola'], ['transferencia', 'Transferência bancária'], ['deposito', 'Depósito bancário'],
    ['numerario', 'Numerário'], ['outro', 'Outro']];
  let docentes = [];
  let pacotes = [];
  let pagina = 1;
  let paginaPag = 1;
  let termo = '';

  const opcoes = (lista, rotulo, escolhido = '') => (rotulo ? `<option value="">${E(rotulo)}</option>` : '')
    + lista.map(([v, t]) => `<option value="${E(v)}" ${v === escolhido ? 'selected' : ''}>${E(t)}</option>`).join('');
  const vazio = (t) => `<div class="alert alert-light border text-muted small mb-0">${E(t)}</div>`;
  const campo = (id, rotulo, v, col, extra = '') => `<div class="col-md-${col}"><label class="form-label small fw-bold mb-1" for="${id}">${E(rotulo)}</label>
    <input id="${id}" class="form-control form-control-sm" value="${E(v)}" ${extra}></div>`;
  const paginacao = (d, nome) => (d.paginas > 1 ? `<div class="d-flex justify-content-end gap-1 align-items-center small">
    <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-dp-${nome}="-1" ${d.pagina <= 1 ? 'disabled' : ''}>‹</button>
    <span>${d.pagina} / ${d.paginas}</span>
    <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-dp-${nome}="1" ${d.pagina >= d.paginas ? 'disabled' : ''}>›</button></div>` : '');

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

  window.carregarDocentesPlanos = async function () {
    const caixa = $('paDocentes');
    if (!caixa) return;
    caixa.classList.remove('d-none');
    pagina = 1;
    paginaPag = 1;
    termo = '';
    caixa.innerHTML = `
      <details class="border rounded p-2 mb-2" open><summary class="fw-bold">Docentes com acesso próprio</summary>
        <div class="d-flex justify-content-between flex-wrap gap-2 my-2">
          <div class="input-group input-group-sm" style="max-width:320px"><input id="dpBusca" class="form-control" placeholder="Nome, escola ou código">
            <button type="button" class="btn btn-outline-secondary" id="dpBuscar"><i class="bi bi-search"></i></button></div>
          <button type="button" class="btn btn-sm btn-primary" id="dpNovo"><i class="bi bi-person-plus me-1"></i>Cadastrar docente</button>
        </div>
        <div id="dpForm"></div><div id="dpLista"></div></details>
      <details class="border rounded p-2 mb-2"><summary class="fw-bold">Pagamentos <span id="dpPendentes" class="badge bg-warning text-dark"></span></summary>
        <div id="dpPagamentos" class="mt-2"></div></details>
      <details class="border rounded p-2 mb-2"><summary class="fw-bold">Pacotes e instruções de pagamento</summary>
        <div id="dpPacotes" class="mt-2"></div></details>`;
    await Promise.all([carregarDocentes(), carregarPacotes(), carregarPagamentos()]);
  };

  async function carregarDocentes() {
    const r = await executar(() => obter(`${API}/docentes/?pagina=${pagina}&q=${encodeURIComponent(termo)}`));
    if (!r) return;
    const d = r.data;
    docentes = d.linhas;
    const linhas = docentes.map((x) => `<tr class="${x.activo ? '' : 'text-muted'}">
      <td>${E(x.nome)}<div class="small text-muted">${E(x.escola)} · ${E(x.telefone)}</div></td>
      <td class="text-center">${E(x.codigo)}</td>
      <td class="text-center">${x.senha_inicial ? `<code>${E(x.senha_inicial)}</code>` : '<span class="small text-muted">alterada</span>'}</td>
      <td class="text-center">${E(x.saldo)}</td><td class="text-center">${E(x.planos)}</td>
      <td class="text-end text-nowrap">
        <button type="button" class="btn btn-sm btn-outline-success py-0" data-dp-dar="${E(x.id)}">Planos</button>
        <button type="button" class="btn btn-sm btn-outline-primary py-0" data-dp-editar="${E(x.id)}">Editar</button>
        <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-dp-senha="${E(x.id)}">Nova senha</button>
        <button type="button" class="btn btn-sm btn-outline-${x.activo ? 'danger' : 'success'} py-0" data-dp-activar="${E(x.id)}">${x.activo ? 'Desactivar' : 'Activar'}</button>
      </td></tr>`).join('');
    $('dpLista').innerHTML = d.total ? `<div class="table-responsive"><table class="table table-sm table-striped align-middle mb-1">
      <thead><tr><th class="text-center">Docente</th><th class="text-center">Código</th><th class="text-center">Senha inicial</th>
      <th class="text-center">Disponíveis</th><th class="text-center">Pedidos</th><th></th></tr></thead><tbody>${linhas}</tbody></table></div>${paginacao(d, 'pag')}`
      : vazio('Ainda não há docentes cadastrados.');
  }

  // Província → Distrito → Escola. A escola escolhe-se na lista das cadastradas no distrito ou escreve-se.
  let geografia = null;
  const lista = (nomes) => nomes.map((n) => [n, n]);

  function encadear() {
    const provincia = valor('dpProvincia');
    const distrito = valor('dpDistrito');
    $('dpDistrito').disabled = !provincia;
    $('dpEscola').disabled = !distrito;
    $('dpEscola').placeholder = distrito ? 'Seleccione na lista ou escreva' : 'Seleccione primeiro o distrito';
  }

  async function carregarEscolas() {
    $('dpEscolas').innerHTML = '';
    if (!valor('dpDistrito')) return;
    const r = await executar(() => obter(`${API}/catalogo/?provincia=${encodeURIComponent(valor('dpProvincia'))}&distrito=${encodeURIComponent(valor('dpDistrito'))}`));
    if (r && $('dpEscolas')) $('dpEscolas').innerHTML = r.data.escolas.map((n) => `<option value="${E(n)}"></option>`).join('');
  }

  function preencherDistritos(escolhido = '') {
    const provincia = valor('dpProvincia');
    $('dpDistrito').innerHTML = opcoes(lista(geografia.distritos[provincia] || []),
      provincia ? 'Seleccione' : 'Seleccione primeiro a província', escolhido);
  }

  async function formDocente(x = {}) {
    if (!geografia) {
      const r = await executar(() => obter(`${API}/catalogo/`));
      if (!r) return;
      geografia = r.data;
    }
    $('dpForm').innerHTML = `<div class="border rounded p-2 mb-2"><div class="row g-2">
      <div class="col-md-6"><label class="form-label small fw-bold mb-1" for="dpProvincia">Província *</label>
        <select id="dpProvincia" class="form-select form-select-sm">${opcoes(lista(geografia.provincias), 'Seleccione', x.provincia)}</select></div>
      <div class="col-md-6"><label class="form-label small fw-bold mb-1" for="dpDistrito">Distrito *</label>
        <select id="dpDistrito" class="form-select form-select-sm"></select></div>
      ${campo('dpEscola', 'Escola *', x.escola, 6, 'maxlength="200" list="dpEscolas" autocomplete="off"')}
      <datalist id="dpEscolas"></datalist>
      ${campo('dpNome', 'Nome do docente *', x.nome, 6, 'maxlength="255"')}
      <div class="col-md-3"><label class="form-label small fw-bold mb-1" for="dpGenero">Género *</label>
        <select id="dpGenero" class="form-select form-select-sm">${opcoes([['M', 'Masculino'], ['F', 'Feminino']], 'Seleccione', x.genero)}</select></div>
      ${campo('dpTelefone', 'Contacto / celular *', x.telefone, 3, 'maxlength="50" inputmode="tel"')}
      ${campo('dpEmail', 'E-mail', x.email, 6, 'maxlength="254" type="email"')}
      </div><div class="d-flex gap-2 mt-2"><button type="button" class="btn btn-sm btn-primary" id="dpGravar" data-dp-id="${E(x.id || '')}">
      <i class="bi bi-save me-1"></i>${x.id ? 'Guardar' : 'Cadastrar e gerar credenciais'}</button>
      <button type="button" class="btn btn-sm btn-outline-secondary" data-dp-fechar>Fechar</button></div></div>`;
    preencherDistritos(x.distrito);
    encadear();
    await carregarEscolas();
  }

  function mostrarCredenciais(x) {
    $('dpForm').innerHTML = `<div class="alert alert-success d-flex justify-content-between align-items-start gap-2">
      <div><strong>${E(x.nome)}</strong><br>Código: <code>${E(x.codigo)}</code> · Senha inicial: <code>${E(x.senha_inicial)}</code></div>
      <button type="button" class="btn-close" data-dp-fechar aria-label="Fechar"></button></div>`;
  }

  async function gravarDocente(id) {
    if (!valor('dpProvincia') || !valor('dpDistrito')) return mostrarNotificacao('Seleccione a província e o distrito.', 'danger');
    const corpo = { escola: valor('dpEscola'), nome: valor('dpNome'), genero: valor('dpGenero'), telefone: valor('dpTelefone'),
      email: valor('dpEmail'), provincia: valor('dpProvincia'), distrito: valor('dpDistrito') };
    const r = await executar(() => enviar(id ? `${API}/docentes/${id}/` : `${API}/docentes/`, corpo, id ? 'PUT' : 'POST'),
      id ? 'Docente guardado.' : 'Docente cadastrado.');
    if (!r) return;
    if (id) $('dpForm').innerHTML = '';
    else mostrarCredenciais(r.data);
    await carregarDocentes();
  }

  function formPlanos(x) {
    $('dpForm').innerHTML = `<div class="border rounded p-2 mb-2"><div class="fw-bold small mb-1">Registar planos para ${E(x.nome)}</div><div class="row g-2">
      <div class="col-md-4"><label class="form-label small fw-bold mb-1" for="dpDarPacote">Pacote</label>
        <select id="dpDarPacote" class="form-select form-select-sm">${opcoes(pacotes.map((p) => [p.id, `${p.nome} (${p.n_planos}) — ${p.preco} MZN`]), 'Avulso')}</select></div>
      ${campo('dpDarN', 'N.º de planos (avulso)', '', 2, 'type="number" min="1"')}
      ${campo('dpDarValor', 'Valor em MZN (avulso)', '', 3, 'type="number" min="0" step="0.01"')}
      <div class="col-md-3"><label class="form-label small fw-bold mb-1" for="dpDarMetodo">Método</label>
        <select id="dpDarMetodo" class="form-select form-select-sm">${opcoes(METODOS, 'Seleccione')}</select></div>
      ${campo('dpDarRef', 'Referência', '', 4, 'maxlength="100"')}
      ${campo('dpDarObs', 'Observação *', '', 8, 'maxlength="300"')}
      </div><div class="d-flex gap-2 mt-2"><button type="button" class="btn btn-sm btn-success" id="dpRegistar" data-dp-id="${E(x.id)}">Registar e confirmar</button>
      <button type="button" class="btn btn-sm btn-outline-secondary" data-dp-fechar>Fechar</button></div></div>`;
  }

  async function registarPlanos(id) {
    const corpo = { docente_id: id, pacote_id: valor('dpDarPacote'), n_planos: valor('dpDarN'), valor: valor('dpDarValor'),
      metodo: valor('dpDarMetodo'), referencia: valor('dpDarRef'), observacao: valor('dpDarObs') };
    if (!await executar(() => enviar(`${API}/pagamentos/`, corpo), 'Planos registados.')) return;
    $('dpForm').innerHTML = '';
    await Promise.all([carregarDocentes(), carregarPagamentos()]);
  }

  async function carregarPagamentos() {
    const r = await executar(() => obter(`${API}/pagamentos/?pagina=${paginaPag}`));
    if (!r) return;
    const d = r.data;
    $('dpPendentes').textContent = d.por_confirmar ? String(d.por_confirmar) : '';
    $('dpPagamentos').innerHTML = d.total ? `<div class="table-responsive"><table class="table table-sm table-striped align-middle mb-1">
      <thead><tr><th class="text-center">Docente</th><th class="text-center">Pacote</th><th class="text-center">Valor (MZN)</th>
      <th class="text-center">Método / Referência</th><th class="text-center">Estado</th><th></th></tr></thead><tbody>
      ${d.linhas.map((p) => `<tr><td>${E(p.docente)}<div class="small text-muted">${E(p.escola)}</div></td>
        <td>${E(p.pacote)} (${E(p.n_planos)})</td><td class="text-end">${E(p.valor)}</td><td>${E(p.metodo)}<div class="small">${E(p.referencia)}</div></td>
        <td class="text-center">${E(p.estado_nome)}${p.nota ? `<div class="small text-muted">${E(p.nota)}</div>` : ''}</td>
        <td class="text-end text-nowrap">${p.tem_comprovativo ? `<button type="button" class="btn btn-sm btn-outline-secondary py-0" data-dp-anexo="${E(p.id)}">Comprovativo</button>` : ''}
        ${p.estado === 'enviado' ? `<button type="button" class="btn btn-sm btn-success py-0" data-dp-decidir="${E(p.id)}" data-decisao="confirmar">Confirmar</button>
          <button type="button" class="btn btn-sm btn-outline-danger py-0" data-dp-decidir="${E(p.id)}" data-decisao="rejeitar">Rejeitar</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>${paginacao(d, 'pagpag')}` : vazio('Ainda não há pagamentos.');
  }

  async function carregarPacotes() {
    const r = await executar(() => obter(`${API}/pacotes/`));
    if (!r) return;
    pacotes = r.data.pacotes;
    $('dpPacotes').innerHTML = `<div class="row g-2 align-items-end">
      <div class="col-md-3"><label class="form-label small fw-bold mb-1" for="dpPacoteId">Pacote</label>
        <select id="dpPacoteId" class="form-select form-select-sm">${opcoes(pacotes.map((p) => [p.id, `${p.nome}${p.ativo ? '' : ' (inactivo)'}`]), 'Novo pacote')}</select></div>
      ${campo('dpPacNome', 'Nome *', '', 3, 'maxlength="60"')}
      ${campo('dpPacN', 'N.º de planos *', '', 2, 'type="number" min="1"')}
      ${campo('dpPacPreco', 'Preço em MZN *', '', 2, 'type="number" min="1" step="0.01"')}
      <div class="col-md-2"><div class="form-check"><input type="checkbox" class="form-check-input" id="dpPacActivo" checked>
        <label class="form-check-label small" for="dpPacActivo">À venda</label></div>
        <button type="button" class="btn btn-sm btn-primary w-100" id="dpPacGravar">Gravar pacote</button></div>
      <div class="col-12"><label class="form-label small fw-bold mb-1" for="dpInstrucoes">Instruções de pagamento (mostradas ao docente)</label>
        <textarea id="dpInstrucoes" class="form-control form-control-sm" rows="3" maxlength="1000">${E(r.data.instrucoes)}</textarea></div>
      <div class="col-md-3"><button type="button" class="btn btn-sm btn-outline-primary" id="dpInsGravar">Gravar instruções</button></div></div>`;
  }

  document.addEventListener('change', (ev) => {
    if (ev.target.id === 'dpProvincia' || ev.target.id === 'dpDistrito') {
      if (ev.target.id === 'dpProvincia') preencherDistritos();
      $('dpEscola').value = '';
      encadear();
      carregarEscolas();
      return;
    }
    if (ev.target.id !== 'dpPacoteId') return;
    const p = pacotes.find((x) => x.id === ev.target.value);
    $('dpPacNome').value = p ? p.nome : '';
    $('dpPacN').value = p ? p.n_planos : '';
    $('dpPacPreco').value = p ? p.preco : '';
    $('dpPacActivo').checked = p ? p.ativo : true;
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.target.id === 'dpBusca' && ev.key === 'Enter') { ev.preventDefault(); $('dpBuscar').click(); }
  });

  document.addEventListener('click', async (ev) => {
    const b = ev.target.closest && ev.target.closest('#paDocentes button');
    if (!b) return;
    const d = b.dataset;
    const achar = (id) => docentes.find((x) => x.id === id);
    if (b.id === 'dpNovo') return formDocente();
    if (d.dpFechar !== undefined) { $('dpForm').innerHTML = ''; return; }
    if (b.id === 'dpGravar') return gravarDocente(d.dpId);
    if (b.id === 'dpRegistar') return registarPlanos(d.dpId);
    if (b.id === 'dpBuscar') { termo = valor('dpBusca').trim(); pagina = 1; return carregarDocentes(); }
    if (d.dpPag) { pagina += Number(d.dpPag); return carregarDocentes(); }
    if (d.dpPagpag) { paginaPag += Number(d.dpPagpag); return carregarPagamentos(); }
    if (d.dpEditar) return formDocente(achar(d.dpEditar));
    if (d.dpDar) return formPlanos(achar(d.dpDar));
    if (d.dpSenha) {
      if (!window.confirm('Gerar uma nova senha? A actual deixa de funcionar.')) return;
      const r = await executar(() => enviar(`${API}/docentes/${d.dpSenha}/nova-senha/`));
      if (r) { mostrarCredenciais(r.data); await carregarDocentes(); }
      return;
    }
    if (d.dpActivar) {
      const x = achar(d.dpActivar);
      if (x.activo && !window.confirm(`Desactivar o acesso de ${x.nome}?`)) return;
      if (await executar(() => enviar(`${API}/docentes/${x.id}/`, { activo: !x.activo }, 'PUT'))) await carregarDocentes();
      return;
    }
    if (d.dpAnexo) return downloadFicheiroBinario(`${API}/pagamentos/${d.dpAnexo}/comprovativo/`, 'comprovativo');
    if (d.dpDecidir) {
      let nota = '';
      if (d.decisao === 'rejeitar') {
        nota = window.prompt('Motivo da rejeição:') || '';
        if (!nota) return;
      } else if (!window.confirm('Confirmar que o pagamento foi recebido?')) return;
      await executar(() => enviar(`${API}/pagamentos/${d.dpDecidir}/${d.decisao}/`, { nota }), 'Pagamento actualizado.');
      return Promise.all([carregarPagamentos(), carregarDocentes()]);
    }
    if (b.id === 'dpPacGravar') {
      const corpo = { id: valor('dpPacoteId'), nome: valor('dpPacNome'), n_planos: valor('dpPacN'), preco: valor('dpPacPreco'), ativo: $('dpPacActivo').checked };
      if (await executar(() => enviar(`${API}/pacotes/`, corpo), 'Pacote gravado.')) await carregarPacotes();
      return;
    }
    if (b.id === 'dpInsGravar') return executar(() => enviar(`${API}/instrucoes/`, { instrucoes: valor('dpInstrucoes') }, 'PUT'), 'Instruções gravadas.');
  });
})();
