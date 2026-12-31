// SIGEIMA — página única do docente cadastrado só para os planos de aula (/docente.html).
// A sessão vem do ecrã de entrada e fica só em memória: actualizar a página volta a pedir o login.
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const E = (v) => String(v === null || v === undefined ? '' : v)
    .replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const base = String((window.SIGE_CONFIG && window.SIGE_CONFIG.API_BASE_URL) || '/api/v1').replace(/\/$/, '');
  let sessao = null;
  let paginaPlanos = 1;
  let paginaPagamentos = 1;
  let relogio = 0;
  let iaActiva = false;
  let disponiveis = 0;

  try {
    sessao = JSON.parse(sessionStorage.getItem('sige_handoff'));
    sessionStorage.removeItem('sige_handoff');
  } catch (_) { sessao = null; }
  if (!sessao || !sessao.token) { window.location.replace('/login'); return; }

  const sair = () => window.location.replace('/login');

  async function renovar() {
    const r = await fetch(`${base}/auth/refresh/`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: sessao.refresh }) });
    if (!r.ok) return false;
    const d = await r.json();
    sessao.token = d.access || (d.data && d.data.accessToken) || sessao.token;
    sessao.refresh = d.refresh || sessao.refresh;
    return true;
  }

  async function pedir(caminho, corpo, metodo, repetido) {
    const cabecalhos = { Authorization: `Bearer ${sessao.token}`, Accept: 'application/json' };
    if (corpo) cabecalhos['Content-Type'] = 'application/json';
    const r = await fetch(`${base}${caminho}`, { method: metodo || (corpo ? 'POST' : 'GET'), headers: cabecalhos,
      body: corpo ? JSON.stringify(corpo) : undefined, cache: 'no-store' });
    if (r.status === 401) {
      if (!repetido && await renovar()) return pedir(caminho, corpo, metodo, true);
      sair();
      throw new Error('A sessão terminou.');
    }
    return r;
  }

  async function json(caminho, corpo, metodo) {
    const r = await pedir(caminho, corpo, metodo);
    let d = null;
    try { d = await r.json(); } catch (_) { /* resposta sem corpo */ }
    if (!r.ok) {
      if (d && d.codigo === 'PRIMEIRO_ACESSO') mostrarTroca();
      const erro = new Error((d && (d.message || d.detail || (d.errors && d.errors.detail))) || (r.status === 429
        ? 'Demasiados pedidos. Aguarde e tente de novo.' : 'Não foi possível concluir.'));
      erro.codigo = d && d.codigo;
      throw erro;
    }
    return d.data !== undefined ? d.data : d;
  }

  function avisar(texto, tipo) {
    const a = $('dcAviso');
    a.className = `alert alert-${tipo || 'danger'}`;
    a.textContent = texto;
    a.scrollIntoView({ block: 'nearest' });
  }
  const limparAviso = () => { $('dcAviso').className = 'alert d-none'; };
  const falhou = (e) => { if (e.codigo !== 'PRIMEIRO_ACESSO') avisar(e.message); };

  const opcoes = (lista, rotulo) => (rotulo ? `<option value="">${E(rotulo)}</option>` : '')
    + lista.map(([v, t]) => `<option value="${E(v)}">${E(t)}</option>`).join('');
  const vazio = (t) => `<div class="alert alert-light border text-muted small mb-0">${E(t)}</div>`;
  const paginacao = (d, nome) => (d.paginas > 1 ? `<div class="d-flex justify-content-end gap-1 align-items-center small">
    <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-${nome}="-1" ${d.pagina <= 1 ? 'disabled' : ''}>‹</button>
    <span>${d.pagina} / ${d.paginas}</span>
    <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-${nome}="1" ${d.pagina >= d.paginas ? 'disabled' : ''}>›</button></div>` : '');

  function mostrarTroca() {
    $('dcConteudo').classList.add('d-none');
    $('dcSenha').classList.remove('d-none');
  }

  // A troca da palavra-passe é facultativa: abre-se pelo botão do cabeçalho e pode ser cancelada.
  function fecharTroca() {
    $('dcSenha').classList.add('d-none');
    $('dcSenha').reset();
    $('dcConteudo').classList.remove('d-none');
  }
  $('dcMudarSenha').addEventListener('click', () => { limparAviso(); mostrarTroca(); });
  $('dcSenhaCancelar').addEventListener('click', () => { limparAviso(); fecharTroca(); });

  const motivoSemGerar = () => (!iaActiva ? 'A geração automática ainda não está activada. Aguarde a activação pelo Super Administrador.'
    : !disponiveis ? 'Não tem planos disponíveis. Adquira um pacote ou aguarde que o Super Administrador lhe atribua planos.' : '');

  function estadoDoBotao() {
    $('dcGerar').disabled = false;      // um botão apagado não diz porquê: o motivo aparece ao clicar
  }

  async function carregarPlanos() {
    clearTimeout(relogio);
    const d = await json(`/planos-docente/planos/?pagina=${paginaPlanos}`);
    const linhas = d.linhas.map((p) => `<tr><td>${E(p.tema)}<div class="small text-muted">${E(p.disciplina)} · ${E(p.classe)}${p.turmas ? ` · turma(s) ${E(p.turmas)}` : ''} · ${E(p.duracao)}'</div></td>
      <td class="text-center">${p.estado === 'PRONTO' ? '<span class="badge bg-success">Pronto</span>'
        : p.estado === 'A_GERAR' ? '<span class="badge bg-warning text-dark"><span class="spinner-border spinner-border-sm me-1"></span>A gerar</span>'
          : `<span class="badge bg-danger">Falhou</span><div class="small text-danger">${E(p.erro)}</div>`}</td>
      <td class="text-end text-nowrap">${p.estado !== 'A_GERAR' ? `<button type="button" class="btn btn-sm btn-outline-danger py-0 float-end ms-1" data-eliminar="${E(p.id)}" data-tema="${E(p.tema)}">Eliminar</button>` : ''}${p.estado === 'PRONTO' ? `
        <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-baixar="${E(p.id)}" data-formato="docx">Word</button>
        <button type="button" class="btn btn-sm btn-outline-secondary py-0" data-baixar="${E(p.id)}" data-formato="pdf">PDF</button>` : ''}</td></tr>`).join('');
    $('dcPlanos').innerHTML = d.total
      ? `<div class="table-responsive"><table class="table table-sm table-striped align-middle mb-1"><tbody>${linhas}</tbody></table></div>${paginacao(d, 'pag-planos')}`
      : vazio('Ainda não há planos de aula.');
    const aGerar = d.linhas.some((p) => p.estado === 'A_GERAR');
    if (!aGerar && $('dcAviso').classList.contains('alert-info')) limparAviso();
    if (aGerar) {
      relogio = setTimeout(() => carregarPlanos().then(carregarAssinatura).catch(falhou), 2000);
    }
  }

  async function carregarAssinatura() {
    const d = await json(`/planos-docente/assinatura/?pagina=${paginaPagamentos}`);
    disponiveis = d.saldo.disponiveis;
    $('dcSaldo').textContent = `Planos disponíveis: ${disponiveis}`;
    $('dcSaldo').className = `badge ${disponiveis ? 'bg-success' : 'bg-danger'}`;
    estadoDoBotao();
    if (!disponiveis) $('dcAssinatura').open = true;
    $('dcInstrucoes').textContent = d.instrucoes;
    $('dcInstrucoes').classList.toggle('d-none', !d.instrucoes);
    const escolhido = $('dcPacote').value;
    $('dcPacote').innerHTML = d.pacotes.length
      ? opcoes(d.pacotes.map((p) => [p.id, `${p.nome}: ${p.n_planos} plano(s) por ${p.preco} MZN`]), 'Seleccione o pacote')
      : opcoes([], 'Aguarde o cadastro dos pacotes pelo Super Administrador');
    $('dcPacote').value = escolhido;
    if (!$('dcMetodo').options.length) $('dcMetodo').innerHTML = opcoes(d.metodos.map((m) => [m.valor, m.nome]), 'Seleccione o método');
    $('dcPagamentos').innerHTML = d.total ? `<div class="table-responsive"><table class="table table-sm table-striped align-middle mb-1">
      <thead><tr><th class="text-center">Data</th><th class="text-center">Pacote</th><th class="text-center">Valor (MZN)</th><th class="text-center">Estado</th></tr></thead>
      <tbody>${d.pagamentos.map((p) => `<tr><td>${E(new Date(p.criado_em).toLocaleDateString('pt-PT'))}</td>
        <td>${E(p.pacote)} (${E(p.n_planos)})</td><td class="text-end">${E(p.valor)}</td>
        <td class="text-center">${E(p.estado_nome)}${p.estado === 'rejeitado' ? `<div class="small text-danger">${E(p.nota)}</div>` : ''}</td></tr>`).join('')}
      </tbody></table></div>${paginacao(d, 'pag-pagamentos')}` : '';
  }

  async function iniciar() {
    const u = sessao.user || {};
    $('dcQuem').textContent = u.nome || '';
    const d = await json('/planos-docente/opcoes/');
    $('dcQuem').textContent = `${d.professor} · ${d.escola}`;
    $('dcDisciplina').innerHTML = opcoes(d.disciplinas.map((x) => [x, x]), 'Seleccione a disciplina');
    $('dcClasse').innerHTML = opcoes(d.classes.map((x) => [x, x]), 'Seleccione a classe');
    $('dcTipo').innerHTML = opcoes(d.tipos_aula.map((x) => [x.valor, x.nome]), 'Seleccione o tipo de aula');
    $('dcDuracao').innerHTML = opcoes(d.duracoes.map((x) => [x, `${x}'`]));
    $('dcDuracao').value = '90';
    iaActiva = d.ia;
    if (!d.ia) avisar('A geração automática ainda não está activada. Aguarde a activação pelo Super Administrador.', 'warning');
    $('dcConteudo').classList.remove('d-none');
    await Promise.all([carregarPlanos(), carregarAssinatura()]);
  }

  async function eliminar(id, tema) {
    if (!window.confirm(`Eliminar o plano «${tema}»? Não se pode recuperar e o plano continua a contar no saldo.`)) return;
    limparAviso();
    await json(`/planos-docente/planos/${id}/`, null, 'DELETE');
    paginaPlanos = 1;
    await carregarPlanos();
  }

  async function descarregar(id, formato) {
    const r = await pedir(`/planos-docente/planos/${id}/${formato}/`);
    if (!r.ok) throw new Error('Não foi possível descarregar o plano.');
    const nome = /filename\*=UTF-8''([^;]+)/.exec(r.headers.get('Content-Disposition') || '');
    const ligacao = document.createElement('a');
    ligacao.href = URL.createObjectURL(await r.blob());
    ligacao.download = nome ? decodeURIComponent(nome[1]) : `Plano_de_aula.${formato}`;
    document.body.appendChild(ligacao);
    ligacao.click();
    ligacao.remove();
    setTimeout(() => URL.revokeObjectURL(ligacao.href), 30000);
  }

  const lerAnexo = (ficheiro) => new Promise((ok, erro) => {
    if (!ficheiro) return ok('');
    if (ficheiro.size > 2 * 1024 * 1024) return erro(new Error('O comprovativo não pode passar de 2 MB.'));
    const leitor = new FileReader();
    leitor.onload = () => ok(leitor.result);
    leitor.onerror = () => erro(new Error('Não foi possível ler o ficheiro.'));
    leitor.readAsDataURL(ficheiro);
  });

  $('dcSair').addEventListener('click', async () => {
    try { await pedir('/auth/logout/', { refresh: sessao.refresh }); } catch (_) { /* sai na mesma */ }
    sair();
  });

  $('dcSenha').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    limparAviso();
    if ($('dcSenhaNova').value !== $('dcSenhaRepete').value) { avisar('As duas palavras-passe novas não coincidem.'); return; }
    try {
      await json('/auth/minha-senha/', { senha_atual: $('dcSenhaActual').value, nova_senha: $('dcSenhaNova').value });
      sessao.user.senha_redefinida = true;
      fecharTroca();
      avisar('Palavra-passe gravada.', 'success');
    } catch (e) { falhou(e); }
  });

  $('dcNovo').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    limparAviso();
    if (!disponiveis) await carregarAssinatura().catch(falhou);     // podem ter sido atribuídos com a página aberta
    const motivo = motivoSemGerar();
    if (motivo) {
      if (iaActiva) $('dcAssinatura').open = true;
      avisar(motivo, 'warning');
      return;
    }
    $('dcGerar').disabled = true;
    try {
      await json('/planos-docente/planos/', { disciplina: $('dcDisciplina').value, classe: $('dcClasse').value,
        tipo_aula: $('dcTipo').value, turmas: $('dcTurmas').value, duracao: $('dcDuracao').value,
        numero_licao: $('dcLicao').value, max_paginas: $('dcPaginas').value, tema: $('dcTema').value });
      $('dcTema').value = '';
      paginaPlanos = 1;
      avisar('O plano está a ser gerado. Demora poucos segundos.', 'info');
      await carregarPlanos();
      await carregarAssinatura();
    } catch (e) { falhou(e); estadoDoBotao(); }
  });

  $('dcPagar').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    limparAviso();
    try {
      const comprovativo = await lerAnexo($('dcAnexo').files[0]);
      await json('/planos-docente/assinatura/', { pacote_id: $('dcPacote').value, metodo: $('dcMetodo').value,
        referencia: $('dcReferencia').value, comprovativo });
      $('dcPagar').reset();
      paginaPagamentos = 1;
      avisar('Pagamento enviado. Os planos ficam disponíveis depois da confirmação.', 'success');
      await carregarAssinatura();
    } catch (e) { falhou(e); }
  });

  document.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    if (b.dataset.eliminar) eliminar(b.dataset.eliminar, b.dataset.tema).catch(falhou);
    else if (b.dataset.baixar) descarregar(b.dataset.baixar, b.dataset.formato).catch(falhou);
    else if (b.dataset.pagPlanos) { paginaPlanos += Number(b.dataset.pagPlanos); carregarPlanos().catch(falhou); }
    else if (b.dataset.pagPagamentos) { paginaPagamentos += Number(b.dataset.pagPagamentos); carregarAssinatura().catch(falhou); }
  });

  iniciar().catch(falhou);
})();
