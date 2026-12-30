// SIGEIMA — Secção / Área do aluno. O sistema nunca adivinha: preenche só quando há uma única resposta;
// nos outros casos pede a escolha. Inclui a lista «Sem área / A confirmar» e o histórico com reposição.
(function () {
  'use strict';
  if (window.SigeArea) return;

  const GERAIS = ['', 'geral', 'ensino geral', 'tronco comum', 'tronco comum / geral', 'ensino geral (tronco comum)', 'none', 'null'];
  const geral = (v) => GERAIS.includes(String(v || '').trim().toLowerCase());
  const igual = (a, b) => String(a || '').trim().toLowerCase() === String(b || '').trim().toLowerCase();
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const rotulo = (a) => (typeof window.obterDescricaoAmigavelArea === 'function' ? window.obterDescricaoAmigavelArea(a) : a);
  const el = (id) => document.getElementById(id);

  // Classe de exame do 1.º Ciclo (7.ª–9.ª): o aluno faz todas as áreas (CCS, MCN e AP), não há uma a escolher.
  function todasAsAreas(classe) {
    const c = classe && typeof window.planoClasse === 'function' ? window.planoClasse(classe) : null;
    const n = Number((String(classe || '').match(/\d+/) || [])[0]);
    return !!(c && c.tem_exame) && !/n[ií]vel/i.test(classe) && n >= 7 && n <= 9;
  }

  // A classe tem Secções / Áreas? Manda o Plano Curricular; sem plano, a 11ª e a 12ª têm sempre.
  function exige(classe) {
    if (!classe || todasAsAreas(classe)) return false;
    if (typeof window.planoClasses === 'function' && window.planoClasses().length) {
      const c = window.planoClasse(classe);
      return !!(c && c.areas && c.areas.length);
    }
    return /(^|\D)1[12](\D|$)/.test(String(classe));
  }

  function listaDaClasse(classe) {
    const lista = classe && typeof window.obterTodasAreasOficiais === 'function' ? window.obterTodasAreasOficiais(classe) : [];
    return exige(classe) ? lista.filter((a) => !geral(a)) : lista;
  }

  // Preenche o campo Secção / Área. `atual` (o que o aluno já tem ou o da turma) nunca se perde.
  function preencher(sel, classe, atual) {
    if (!sel) return;
    if (todasAsAreas(classe)) {
      sel.innerHTML = '<option value="Ensino Geral">CCS, MCN, AP</option>';
      sel.value = 'Ensino Geral';
      sel.required = false;
      return;
    }
    const obriga = exige(classe);
    const opcoes = listaDaClasse(classe);
    if (!geral(atual) && !opcoes.some((a) => igual(a, atual))) opcoes.unshift(atual);
    if (classe && !obriga && !opcoes.length) opcoes.push('Geral');
    let escolhida = opcoes.find((a) => igual(a, atual)) || '';
    if (!escolhida && classe && (!obriga || opcoes.length === 1)) escolhida = opcoes[0] || '';
    sel.innerHTML = (escolhida ? '' : `<option value="">-- Escolha ${classe ? 'a Secção / Área' : 'a Classe primeiro'} --</option>`)
      + opcoes.map((a) => `<option value="${esc(a)}">${esc(rotulo(a))}</option>`).join('');
    sel.value = escolhida;
    sel.required = obriga;
    // Os nomes das categorias do 2.º Ciclo são compridos: o campo alarga para se lerem por inteiro
    const coluna = sel.closest('.col-md-3, .col-md-6');
    if (coluna) {
      const larga = opcoes.some((a) => String(a).length > 30);
      coluna.classList.toggle('col-md-6', larga);
      coluna.classList.toggle('col-md-3', !larga);
    }
  }

  // ------------------------------------------------------------------ contador e lista na página Alunos
  let dados = { sem_area: [], suspeitos: [], areas: {} };

  async function contar() {
    const botao = el('btnAreaPendente');
    if (!botao) return;
    try {
      const res = await apiFetch('/api/v1/alunos/area-pendentes');
      if (!res.success) throw new Error(res.message || '');
      dados = res.data;
    } catch (_) {
      botao.classList.add('d-none'); // sem permissão ou servidor indisponível: não mostrar contagem falsa
      return;
    }
    el('contagemSemArea').textContent = dados.sem_area.length;
    el('contagemAreaConfirmar').textContent = dados.suspeitos.length;
    el('rotuloAreaConfirmar').classList.toggle('d-none', !dados.suspeitos.length);
    botao.classList.toggle('d-none', !(dados.sem_area.length || dados.suspeitos.length));
  }

  const linhas = () => (el('sapSituacao')?.value === 'suspeitos' ? dados.suspeitos : dados.sem_area);
  const filtradas = () => linhas().filter((a) => a.classe === el('sapClasse').value
    && (!el('sapTurma').value || (a.turma_id || 'SEM') === el('sapTurma').value));
  const marcados = () => Array.from(document.querySelectorAll('.sap-aluno:checked')).map((c) => c.value);

  function opcoes(sel, lista, primeira) {
    const antes = sel.value;
    sel.innerHTML = `<option value="">${esc(primeira)}</option>` + lista.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
    if (lista.some(([v]) => v === antes)) sel.value = antes;
  }

  function filtrar(nivel) {
    const selClasse = el('sapClasse');
    if (!selClasse) return;
    if (nivel <= 1) {
      const classes = [...new Set(linhas().map((a) => a.classe))].sort((a, b) => a.localeCompare(b, 'pt', { numeric: true }));
      opcoes(selClasse, classes.map((c) => [c, c]), '-- Escolha a Classe --');
      if (classes.length === 1) selClasse.value = classes[0];
    }
    if (nivel <= 2) {
      const turmas = new Map(linhas().filter((a) => a.classe === selClasse.value)
        .map((a) => [a.turma_id || 'SEM', a.turma || 'Sem turma']));
      opcoes(el('sapTurma'), [...turmas], 'Todas as turmas');
      const areas = (dados.areas[selClasse.value] || []).length ? dados.areas[selClasse.value] : listaDaClasse(selClasse.value);
      opcoes(el('sapArea'), areas.filter((a) => !geral(a)).map((a) => [a, rotulo(a)]), '-- Secção / Área a atribuir --');
    }
    const suspeitos = el('sapSituacao').value === 'suspeitos';
    el('sapConfirmar').classList.toggle('d-none', !suspeitos);
    const lista = selClasse.value ? filtradas() : [];
    el('sapTodos').checked = false;
    el('sapLista').innerHTML = lista.length ? lista.map((a) => `
      <tr>
        <td><input type="checkbox" class="form-check-input sap-aluno" value="${esc(a.id)}" aria-label="Seleccionar ${esc(a.nome)}"></td>
        <td><strong>${esc(a.nome)}</strong><div class="small text-muted">${esc(a.matricula)}</div></td>
        <td>${esc(a.turma || 'Sem turma')}</td>
        <td>${a.area ? esc(a.area) : '<span class="badge bg-warning text-dark">Área por definir</span>'}${a.motivo ? `<div class="small text-muted">${esc(a.motivo)}</div>` : ''}</td>
      </tr>`).join('')
      : `<tr><td colspan="4" class="text-center text-muted py-3">${selClasse.value || !linhas().length ? 'Nenhum aluno nesta situação.' : 'Seleccione a Classe.'}</td></tr>`;
  }

  async function enviar(url, corpo) {
    try {
      const res = await apiFetch(url, { method: 'POST', body: JSON.stringify(corpo) });
      if (!res.success) return alert(res.message || 'Não foi possível guardar.');
      alert(res.message);
      await contar();
      filtrar(1);
      if (typeof window.carregarAlunos === 'function') window.carregarAlunos();
    } catch (err) {
      alert(err.message || 'Não foi possível guardar.');
    }
  }

  function atribuir() {
    const ids = marcados();
    const area = el('sapArea').value;
    if (!ids.length) return alert('Seleccione os alunos.');
    if (!area) return alert('Escolha a Secção / Área.');
    return enviar('/api/v1/alunos/atribuir-area', { aluno_ids: ids, area });
  }

  function confirmarAreas() {
    const ids = marcados();
    if (!ids.length) return alert('Seleccione os alunos.');
    return enviar('/api/v1/alunos/confirmar-area', { aluno_ids: ids });
  }

  async function abrir() {
    await contar();
    abrirModal('Secção / Área dos Alunos', `
      <div class="row g-2 mb-2">
        <div class="col-md-4"><label class="form-label small fw-semibold" for="sapSituacao">Situação</label>
          <select id="sapSituacao" data-sem-placeholder class="form-select form-select-sm">
            <option value="sem_area">Sem área (${dados.sem_area.length})</option>
            <option value="suspeitos">A confirmar (${dados.suspeitos.length})</option>
          </select></div>
        <div class="col-md-4"><label class="form-label small fw-semibold" for="sapClasse">Classe</label>
          <select id="sapClasse" data-sem-placeholder class="form-select form-select-sm"></select></div>
        <div class="col-md-4"><label class="form-label small fw-semibold" for="sapTurma">Turma</label>
          <select id="sapTurma" data-sem-placeholder class="form-select form-select-sm"></select></div>
      </div>
      <div class="table-responsive border rounded" style="max-height: 45vh; overflow-y: auto;">
        <table class="table table-sm table-hover align-middle mb-0">
          <thead class="table-light sticky-top"><tr>
            <th style="width: 2rem;"><input type="checkbox" class="form-check-input" id="sapTodos" aria-label="Seleccionar todos"></th>
            <th>Aluno</th><th>Turma</th><th>Secção / Área</th></tr></thead>
          <tbody id="sapLista"></tbody>
        </table>
      </div>
      <div class="d-flex gap-2 flex-wrap align-items-center mt-3">
        <select id="sapArea" data-sem-placeholder class="form-select form-select-sm w-auto flex-grow-1" aria-label="Secção / Área a atribuir"></select>
        <button type="button" class="btn btn-primary btn-sm" id="sapAtribuir"><i class="bi bi-check2-circle me-1"></i> Atribuir aos seleccionados</button>
        <button type="button" class="btn btn-outline-success btn-sm d-none" id="sapConfirmar"><i class="bi bi-check2-all me-1"></i> Está certa: confirmar</button>
      </div>`);
    if (!dados.sem_area.length && dados.suspeitos.length) el('sapSituacao').value = 'suspeitos';
    el('sapSituacao').addEventListener('change', () => filtrar(1));
    el('sapClasse').addEventListener('change', () => filtrar(2));
    el('sapTurma').addEventListener('change', () => filtrar(3));
    el('sapTodos').addEventListener('change', (e) => document.querySelectorAll('.sap-aluno').forEach((c) => { c.checked = e.target.checked; }));
    el('sapAtribuir').addEventListener('click', atribuir);
    el('sapConfirmar').addEventListener('click', confirmarAreas);
    filtrar(1);
  }

  // ------------------------------------------------------------------ histórico na edição do aluno
  const colocacao = (c) => c ? [c.classe, c.area || 'Área por definir', c.turma || 'Sem turma'].filter(Boolean).join(' · ') : '';

  function historicoHtml() {
    return `<div class="col-12">
      <button type="button" class="btn btn-link btn-sm p-0" id="meVerHistorico"><i class="bi bi-clock-history me-1"></i> Histórico de Classe, Área e Turma</button>
      <div id="meHistorico" class="border rounded p-2 mt-1 small d-none" style="max-height: 180px; overflow-y: auto;"></div>
    </div>`;
  }

  async function mostrarHistorico(alunoId) {
    const caixa = el('meHistorico');
    if (!caixa.classList.toggle('d-none')) {
      caixa.textContent = 'A carregar…';
      try {
        const res = await apiFetch(`/api/v1/alunos/${alunoId}/historico-colocacao`);
        if (!res.success) throw new Error(res.message);
        caixa.innerHTML = res.data.length ? res.data.map((r) => `
          <div class="d-flex justify-content-between gap-2 border-bottom py-1">
            <div><strong>${esc(new Date(r.quando).toLocaleString('pt-PT'))}</strong> · ${esc(r.quem)}<br>
              ${r.confirmacao ? esc(r.descricao) : `${esc(colocacao(r.antes))} → ${esc(colocacao(r.depois))}`}</div>
            ${r.confirmacao || !r.antes ? '' : `<button type="button" class="btn btn-outline-secondary btn-sm align-self-center" data-repor="${esc(r.id)}">Repor anterior</button>`}
          </div>`).join('') : 'Ainda não há mudanças registadas.';
      } catch (err) {
        caixa.textContent = err.message || 'Histórico indisponível.';
      }
    }
  }

  async function repor(alunoId, registoId) {
    if (!confirm('Repor a Classe, a Área e a Turma anteriores a esta mudança?')) return;
    try {
      const res = await apiFetch(`/api/v1/alunos/${alunoId}/repor-colocacao`, { method: 'POST', body: JSON.stringify({ registo_id: registoId }) });
      if (!res.success) return alert(res.message || 'Não foi possível repor.');
      alert(res.message);
      fecharModal();
      if (typeof window.carregarAlunos === 'function') await window.carregarAlunos();
      window.modalEditarAluno(alunoId);
    } catch (err) {
      alert(err.message || 'Não foi possível repor.');
    }
  }

  function ligarHistorico(alunoId) {
    el('meVerHistorico')?.addEventListener('click', () => mostrarHistorico(alunoId));
    el('meHistorico')?.addEventListener('click', (e) => {
      const botao = e.target.closest('[data-repor]');
      if (botao) repor(alunoId, botao.dataset.repor);
    });
  }

  window.SigeArea = { exige, preencher, contar, abrir, historicoHtml, ligarHistorico };
})();
