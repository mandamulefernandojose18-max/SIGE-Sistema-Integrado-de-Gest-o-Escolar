// Horários lectivos: geração pela Direcção, consulta por perfil e exportação.
(function () {
  'use strict';
  const BASE = '/api/v1/turmas/horarios/';
  let opcoes = null;
  let configs = [];
  let seleccionada = null; // aula escolhida para mover

  const $ = (id) => document.getElementById(id);
  const esc = (t) => escapeHtml(t == null ? '' : t);
  const aviso = (m, t) => mostrarNotificacao(m, t || 'info');

  function textoErro(r) {
    const e = r && (r.errors || r.error || r.data);
    if (e && typeof e === 'object') {
      const partes = Object.values(e).flat().filter((x) => typeof x === 'string');
      if (partes.length) return partes.join(' ');
    }
    return (r && r.message) || 'Não foi possível concluir a operação.';
  }

  async function api(caminho, corpo, extra) {
    const r = await apiFetch(BASE + caminho, corpo
      ? { method: 'POST', body: JSON.stringify(corpo), timeout: 180000, ...(extra || {}) }
      : { noCache: true, ...(extra || {}) });
    if (!r || r.success === false) throw new Error(textoErro(r));
    return r;
  }

  const opt = (valor, rotulo) => `<option value="${esc(valor)}">${esc(rotulo)}</option>`;
  const unicos = (lista) => [...new Set(lista)];
  function encher(sel, itens, vazio) {
    const antes = sel.value;
    sel.innerHTML = (vazio ? opt('', vazio) : '') + itens.map(([v, r]) => opt(v, r)).join('');
    if (itens.some(([v]) => v === antes)) sel.value = antes;
  }

  // ---------------------------------------------------------------- filtros em cascata
  function filtrarTurmas() {
    const turmas = opcoes.turmas;
    encher($('horClasse'), unicos(turmas.map((t) => t.classe)).map((c) => [c, c]), 'Seleccione a Classe');
    const daClasse = turmas.filter((t) => t.classe === $('horClasse').value);
    encher($('horArea'), unicos(daClasse.map((t) => t.area)).map((a) => [a, a]), 'Todas');
    const daArea = daClasse.filter((t) => !$('horArea').value || t.area === $('horArea').value);
    encher($('horTurma'), daArea.map((t) => [t.id, t.nome]), 'Seleccione a Turma');
  }

  function alvo() {
    if (opcoes.perfil === 'PROFESSOR') return { ambito: 'professor' };
    if (!opcoes.ve_tudo) return $('horTurma').value ? { ambito: 'turma', turma_id: $('horTurma').value } : { ambito: 'turma' };
    if ($('horAmbito').value === 'professor') return $('horProfessor').value ? { ambito: 'professor', professor_id: $('horProfessor').value } : null;
    return $('horTurma').value ? { ambito: 'turma', turma_id: $('horTurma').value } : null;
  }

  const consulta = (extra) => new URLSearchParams({ ano: opcoes.ano, versao: opcoes.pode_gerir ? $('horVersao').value : 'vigente', ...extra }).toString();

  // ---------------------------------------------------------------- grelha
  function celula(aulas, ambito, editavel, dia, tempo) {
    const corpo = aulas.map((a) => `
      <div class="p-1 rounded ${seleccionada === a.id ? 'bg-warning bg-opacity-50' : 'bg-primary bg-opacity-10'}" ${editavel ? `data-aula="${esc(a.id)}" role="button" tabindex="0"` : ''}>
        <strong class="text-primary d-block">${esc(a.disciplina)}</strong>
        <small class="text-muted d-block">${esc(ambito === 'professor' ? a.turma : (a.professor || 'Sem professor'))}</small>
        ${ambito === 'professor' && a.sala ? `<small class="text-muted d-block">Sala ${esc(a.sala)}</small>` : ''}
        ${editavel ? `<button type="button" class="btn btn-link btn-sm p-0" data-fixar="${esc(a.id)}" data-fixo="${a.fixo ? '1' : ''}" title="${a.fixo ? 'Libertar aula' : 'Fixar aula'}" aria-label="${a.fixo ? 'Libertar aula' : 'Fixar aula'}"><i class="bi ${a.fixo ? 'bi-pin-fill text-danger' : 'bi-pin'}"></i></button>` : ''}
      </div>`).join('') || '<span class="text-muted">—</span>';
    return `<td class="p-1" ${editavel ? `data-destino="${dia}:${tempo}"` : ''}>${corpo}</td>`;
  }

  function desenhar(d) {
    $('horActualizado').textContent = d.actualizado_em ? `Actualizado em ${d.actualizado_em}` : '';
    const editavel = opcoes.pode_gerir && d.versao === 'rascunho' && d.ambito === 'turma';
    const quadros = d.quadros.filter((q) => q.aulas || editavel);
    const choques = (d.choques || []).length ? `<div class="alert alert-danger py-2 small">${d.choques.map(esc).join('<br>')}</div>` : '';
    if (!quadros.length) {
      $('horGrelha').innerHTML = `<div class="alert alert-light border text-muted">${d.versao === 'rascunho' ? 'Não há rascunho nem horário para esta selecção.' : 'Ainda não há horário aprovado.'}</div>`;
      return;
    }
    $('horGrelha').innerHTML = choques + `<div class="fw-bold mb-2">${esc(d.titulo)} ${d.versao === 'rascunho' ? '<span class="badge bg-warning text-dark">Rascunho</span>' : ''}</div>` +
      quadros.map((q) => `
      <div class="card border-0 shadow-sm mb-3"><div class="card-body p-0">
        ${quadros.length > 1 ? `<div class="px-3 pt-2 fw-semibold small">Turno da ${esc(q.turno_nome)}</div>` : ''}
        <div class="table-responsive"><table class="table table-bordered align-middle text-center mb-0 small">
          <thead class="table-light text-uppercase"><tr><th>Tempo</th>${q.dias.map((x) => `<th>${esc(x.nome)}</th>`).join('')}</tr></thead>
          <tbody>${q.tempos.map((t) => `<tr><td class="bg-light fw-semibold text-nowrap">${t.tempo}º<br><span class="text-muted">${esc(t.inicio)}–${esc(t.fim)}</span></td>
            ${q.dias.map((x) => celula(t.celulas[x.n] || [], d.ambito, editavel, x.n, t.tempo)).join('')}</tr>`).join('')}</tbody>
        </table></div>
      </div></div>`).join('');
  }

  async function carregarGrelha() {
    const a = alvo();
    if (!a) {
      $('horActualizado').textContent = '';
      $('horGrelha').innerHTML = `<div class="alert alert-light border text-muted">${$('horAmbito').value === 'professor' ? 'Seleccione o professor.' : 'Seleccione a classe e a turma.'}</div>`;
      return;
    }
    try {
      desenhar((await api('grelha/?' + consulta(a))).data);
    } catch (e) {
      $('horGrelha').innerHTML = `<div class="alert alert-warning">${esc(e.message)}</div>`;
    }
  }

  // ---------------------------------------------------------------- preparação
  async function carregarConfiguracoes() {
    configs = (await api('configuracao/?' + new URLSearchParams({ ano: opcoes.ano }))).data;
    mostrarConfiguracao();
  }

  function mostrarConfiguracao() {
    // a página pode abrir com os selects sem opção escolhida: assume a primeira
    ['horCfgTurno', 'horDispTurno'].forEach((id) => { if (!$(id).value) $(id).value = 'MANHA'; });
    const c = configs.find((x) => x.turno === $('horCfgTurno').value);
    if (!c) return;
    $('horCfgInicio').value = c.hora_inicio;
    $('horCfgDuracao').value = c.duracao_minutos;
    $('horCfgTempos').value = c.tempos_por_dia;
    $('horCfgIntervalos').value = c.intervalos.join(', ');
    $('horCfgDias').innerHTML = Object.entries(opcoes.dias).map(([n, nome]) =>
      `<label class="form-check-label"><input class="form-check-input me-1" type="checkbox" value="${n}" ${c.dias.includes(Number(n)) ? 'checked' : ''}>${esc(nome)}</label>`).join('');
  }

  let blocos = { disciplinas: [], regras: [] };
  function mostrarBlocos() {
    const classe = $('horBlocoClasse').value;
    encher($('horBlocoDisc'), blocos.disciplinas.filter((d) => !classe || d.classes.includes(classe)).map((d) => [d.chave, d.nome]), 'Todas as disciplinas');
    const regra = blocos.regras.find((r) => r.classe === classe && r.disciplina === $('horBlocoDisc').value);
    $('horBlocoTipo').value = regra ? regra.distribuicao : 'DUPLA';
    $('horBlocoTabela').innerHTML = `<thead><tr><th>Classe</th><th>Disciplina</th><th>Distribuição</th></tr></thead><tbody>` +
      (blocos.regras.map((r) => `<tr><td>${esc(r.classe || 'Todas')}</td><td>${esc(r.disciplina ? r.nome : 'Todas')}</td><td>${r.distribuicao === 'SIMPLES' ? 'Aulas simples' : 'Duplas'}</td></tr>`).join('')
        || '<tr><td colspan="3" class="text-muted">Todas as disciplinas em duplas.</td></tr>') + '</tbody>';
  }

  async function carregarBlocos() {
    blocos = (await api('blocos/?' + new URLSearchParams({ ano: opcoes.ano }))).data;
    mostrarBlocos();
  }

  let indisponiveis = [];
  async function carregarDisponibilidade() {
    const id = $('horDispProf').value;
    if (!id) { $('horDispTabela').innerHTML = ''; return; }
    indisponiveis = (await api('indisponibilidades/?' + new URLSearchParams({ professor_id: id }))).data;
    desenharDisponibilidade();
  }

  function desenharDisponibilidade() {
    const turno = $('horDispTurno').value;
    const c = configs.find((x) => x.turno === turno);
    if (!c || !$('horDispProf').value) return;
    const marcado = (dia, tempo) => indisponiveis.some((i) => i.turno === turno && i.dia === dia && (i.tempo === 0 || i.tempo === tempo));
    $('horDispTabela').innerHTML = `<thead><tr><th>Não pode leccionar</th>${c.dias.map((d) => `<th>${esc(opcoes.dias[d])}</th>`).join('')}</tr></thead><tbody>` +
      c.horas.map((h) => `<tr><td class="text-nowrap">${h.tempo}º ${esc(h.inicio)}</td>${c.dias.map((d) =>
        `<td><input type="checkbox" class="form-check-input" data-dia="${d}" data-tempo="${h.tempo}" aria-label="${esc(opcoes.dias[d])} ${h.tempo}º tempo" ${marcado(d, h.tempo) ? 'checked' : ''}></td>`).join('')}</tr>`).join('') + '</tbody>';
  }

  function relatorio(problemas, porColocar, resumo) {
    const itens = [
      ...(porColocar || []).map((p) => ({ bloqueia: true, texto: `Não coube: ${p.turma} · ${p.disciplina}${p.professor ? ' (' + p.professor + ')' : ''}: ${p.tempos} tempo(s).` })),
      ...(problemas || []),
    ];
    const tipo = itens.some((i) => i.bloqueia) ? 'warning' : 'success';
    $('horRelatorio').innerHTML = `<div class="alert alert-${tipo} py-2 small mb-0" style="max-height:220px;overflow:auto"><strong>${esc(resumo)}</strong>${itens.length ? '<ul class="mb-0 mt-1">' + itens.map((i) => `<li class="${i.bloqueia ? 'fw-semibold' : ''}">${esc(i.texto)}</li>`).join('') + '</ul>' : ''}</div>`;
  }

  const ambitoGeracao = () => ({ ano: opcoes.ano, turno: $('horGerTurno').value, classe: $('horGerClasse').value });

  async function descarregar(formato, geral) {
    const a = geral ? { ambito: geral === 'carga' ? 'carga' : 'geral', turno: $('horGerTurno')?.value || '', classe: $('horGerClasse')?.value || '' } : alvo();
    if (!a) return aviso('Seleccione primeiro a turma ou o professor.', 'warning');
    const headers = {};
    const token = state.token || sessionStorage.getItem('sige_token') || localStorage.getItem('sige_token');
    if (token) headers.Authorization = `Bearer ${token}`;
    const tenant = (state.user?.role === 'SUPERADMIN' ? localStorage.getItem('sige_selected_tenant') : null) || state.tenant?.id || state.user?.escola_id;
    if (tenant) headers['X-Tenant-ID'] = tenant;
    // pergunta «com ou sem carimbo» como nos restantes documentos (aluno/encarregado: nunca)
    const url0 = await window.resolverUrlComCarimbo(formatarUrlApi(BASE + 'exportar/?' + consulta({ ...a, formato })));
    if (!url0) return;
    const resp = await fetch(url0, { headers });
    if (!resp.ok) {
      const j = await resp.json().catch(() => null);
      throw new Error(textoErro(j));
    }
    const url = URL.createObjectURL(await resp.blob());
    const link = document.createElement('a');
    link.href = url;
    link.download = `${a.ambito === 'carga' ? 'carga_horaria_professores' : 'horario_' + a.ambito}_${opcoes.ano}.${formato}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  const ACCOES = {
    async verificar() {
      const d = (await api('verificar/', ambitoGeracao())).data;
      relatorio(d.problemas, [], `${d.turmas} turma(s), ${d.tempos} tempo(s) por semana.`);
    },
    async gerar() { await gerarHorario(false); },
    async actualizar() { await gerarHorario(true); },
    async publicar() {
      if (!window.confirm('Aprovar o rascunho deste âmbito? Passa a ser o horário em vigor e os portais são avisados.')) return;
      const r = await api('publicar/', ambitoGeracao());
      aviso(r.message, 'success');
      $('horRelatorio').innerHTML = '';
      $('horVersao').value = 'vigente';
      await carregarGrelha();
      window.sigeHorariosAvisos?.actualizar(true);
    },
    async descartar() {
      if (!window.confirm('Descartar o rascunho deste âmbito? O horário aprovado mantém-se.')) return;
      aviso((await api('descartar/', ambitoGeracao())).message, 'success');
      $('horVersao').value = 'vigente';
      await carregarGrelha();
    },
    async 'guardar-config'() {
      const r = await api('configuracao/', {
        ano: opcoes.ano,
        turno: $('horCfgTurno').value,
        hora_inicio: $('horCfgInicio').value,
        duracao_minutos: $('horCfgDuracao').value,
        tempos_por_dia: $('horCfgTempos').value,
        intervalos: $('horCfgIntervalos').value.split(/[,;\s]+/).filter(Boolean),
        dias: [...$('horCfgDias').querySelectorAll('input:checked')].map((i) => i.value),
      });
      aviso(r.message, 'success');
      await carregarConfiguracoes();
    },
    async 'guardar-blocos'() {
      const r = await api('blocos/', {
        ano: opcoes.ano,
        classe: $('horBlocoClasse').value,
        disciplina: $('horBlocoDisc').value,
        distribuicao: $('horBlocoTipo').value,
      });
      blocos = r.data;
      mostrarBlocos();
      aviso(r.message, 'success');
    },
    async 'guardar-disp'() {
      const id = $('horDispProf').value;
      if (!id) return aviso('Seleccione primeiro o professor.', 'warning');
      const turno = $('horDispTurno').value;
      const itens = indisponiveis.filter((i) => i.turno !== turno)
        .concat([...$('horDispTabela').querySelectorAll('input:checked')].map((i) => ({ turno, dia: Number(i.dataset.dia), tempo: Number(i.dataset.tempo) })));
      const r = await api('indisponibilidades/', { professor_id: id, itens });
      indisponiveis = r.data;
      aviso(r.message, 'success');
    },
    pdf: () => descarregar('pdf'),
    xlsx: () => descarregar('xlsx'),
    'pdf-geral': () => descarregar('pdf', true),
    'xlsx-geral': () => descarregar('xlsx', true),
    'pdf-carga': () => descarregar('pdf', 'carga'),
    'xlsx-carga': () => descarregar('xlsx', 'carga'),
  };

  async function gerarHorario(actualizar) {
    $('horRelatorio').innerHTML = `<div class="alert alert-info py-2 small mb-0"><span class="spinner-border spinner-border-sm me-2"></span>A ${actualizar ? 'actualizar' : 'gerar'} o horário...</div>`;
    const r = await api('gerar/', { ...ambitoGeracao(), actualizar });
    const d = r.data;
    relatorio(d.avisos, d.por_colocar, r.message + (actualizar ? ` ${d.mantidas} tempo(s) mantido(s).` : ''));
    $('horVersao').value = 'rascunho';
    await carregarGrelha();
  }

  async function aoClicar(ev) {
    const botao = ev.target.closest('[data-hor]');
    const fixar = ev.target.closest('[data-fixar]');
    try {
      if (fixar) {
        ev.stopPropagation();
        await api('fixar/', { aula_id: fixar.dataset.fixar, fixo: !fixar.dataset.fixo });
        return carregarGrelha();
      }
      if (botao) {
        const accao = ACCOES[botao.dataset.hor];
        if (!accao) return;
        botao.disabled = true;
        try { await accao(); } finally { botao.disabled = false; }
        return;
      }
      // mover: 1º clique escolhe a aula, 2º escolhe o destino
      const destino = ev.target.closest('[data-destino]');
      if (!destino) return;
      const aula = ev.target.closest('[data-aula]');
      if (!seleccionada) {
        if (!aula) return;
        seleccionada = aula.dataset.aula;
        aula.classList.replace('bg-primary', 'bg-warning');
        aula.classList.replace('bg-opacity-10', 'bg-opacity-50');
        return;
      }
      const [dia, tempo] = destino.dataset.destino.split(':').map(Number);
      const id = seleccionada;
      seleccionada = null;
      if (aula && aula.dataset.aula === id) return carregarGrelha();
      await api('mover/', { aula_id: id, dia, tempo });
      await carregarGrelha();
    } catch (e) {
      aviso(e.message, 'danger');
      if ($('horRelatorio')?.querySelector('.spinner-border')) $('horRelatorio').innerHTML = `<div class="alert alert-danger py-2 small mb-0">${esc(e.message)}</div>`;
      if (seleccionada) seleccionada = null;
    }
  }

  function ligar(view) {
    if (view.dataset.ligado) return;
    view.dataset.ligado = '1';
    view.addEventListener('click', aoClicar);
    view.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' && ev.target.matches('[data-aula]')) ev.target.click(); });
    ['horClasse', 'horArea'].forEach((id) => $(id).addEventListener('change', () => { filtrarTurmas(); carregarGrelha(); }));
    ['horTurma', 'horProfessor', 'horVersao'].forEach((id) => $(id).addEventListener('change', () => { seleccionada = null; carregarGrelha(); }));
    $('horAmbito').addEventListener('change', () => { mostrarFiltros(); carregarGrelha(); });
    $('horCfgTurno').addEventListener('change', mostrarConfiguracao);
    ['horBlocoClasse', 'horBlocoDisc'].forEach((id) => $(id).addEventListener('change', mostrarBlocos));
    $('horDispProf').addEventListener('change', () => carregarDisponibilidade().catch((e) => aviso(e.message, 'danger')));
    $('horDispTurno').addEventListener('change', desenharDisponibilidade);
  }

  function mostrarFiltros() {
    const porProfessor = $('horAmbito').value === 'professor';
    const ver = {
      tipo: opcoes.ve_tudo,
      turma: opcoes.ve_tudo ? !porProfessor : opcoes.turmas.length > 1,
      professor: opcoes.ve_tudo && porProfessor,
      versao: opcoes.pode_gerir,
    };
    document.querySelectorAll('#view-horarios [data-hor-filtro]').forEach((el) => el.classList.toggle('d-none', !ver[el.dataset.horFiltro]));
  }

  async function iniciar() {
    const view = $('view-horarios');
    if (!view) return;
    try {
      opcoes = (await api('opcoes/')).data;
      ligar(view);
      $('horTitulo').textContent = opcoes.perfil === 'PROFESSOR' ? 'O Meu Horário' : (opcoes.ve_tudo ? 'Horários Lectivos' : 'O Meu Horário Escolar');
      $('horGestao').classList.toggle('d-none', !opcoes.pode_gerir);
      $('horPublicar').classList.toggle('d-none', !opcoes.pode_publicar);
      view.querySelectorAll('[data-hor-ve-tudo]').forEach((el) => el.classList.toggle('d-none', !opcoes.ve_tudo));
      view.querySelectorAll('[data-hor-gerir]').forEach((el) => el.classList.toggle('d-none', !opcoes.pode_gerir));
      mostrarFiltros();
      if (opcoes.ve_tudo) {
        filtrarTurmas();
        encher($('horProfessor'), opcoes.professores.map((p) => [p.id, p.nome]), 'Seleccione o Professor');
      } else if (opcoes.turmas.length) {
        // aluno / encarregado: abre directamente a sua turma (o encarregado escolhe o educando)
        $('horClasse').innerHTML = $('horArea').innerHTML = '';
        encher($('horTurma'), opcoes.turmas.map((t) => [t.id, `${t.aluno} — ${t.classe} · ${t.nome}`]));
        document.querySelectorAll('#view-horarios [data-hor-filtro="turma"]').forEach((el) => el.classList.toggle('d-none', opcoes.turmas.length < 2 || !el.querySelector('#horTurma')));
      }
      if (opcoes.pode_gerir) {
        encher($('horGerClasse'), unicos(opcoes.turmas.map((t) => t.classe)).map((c) => [c, c]), 'Todas');
        encher($('horDispProf'), opcoes.professores.map((p) => [p.id, p.nome]), 'Seleccione o Professor');
        encher($('horBlocoClasse'), unicos(opcoes.turmas.map((t) => t.classe)).map((c) => [c, c]), 'Todas');
        await carregarConfiguracoes();
        await carregarBlocos();
        if (opcoes.rascunhos) $('horRelatorio').innerHTML = `<div class="alert alert-warning py-2 small mb-0">${opcoes.rascunhos} turma(s) com rascunho por aprovar.</div>`;
      }
      await carregarGrelha();
      await apiFetch(BASE + 'visto/', { method: 'POST', body: '{}' });
      window.sigeHorariosAvisos?.actualizar(true);
    } catch (e) {
      $('horGrelha').innerHTML = `<div class="alert alert-warning">${esc(e.message)}</div>`;
    }
  }

  // o carregamento do script e a navegação pedem o arranque ao mesmo tempo: corre uma só vez
  let emCurso = null;
  window.horariosCarregar = () => emCurso || (emCurso = iniciar().finally(() => { emCurso = null; }));
  window.horariosCarregar();
})();
