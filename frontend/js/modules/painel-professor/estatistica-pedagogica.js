/**
 * SIGEIMA - PAINEL-PROFESSOR | Estatística do Aproveitamento Pedagógico
 * - «As minhas disciplinas»: por disciplina que lecciona, por trimestre e turma (preenche o mapa do Delegado).
 * - «Mapa do Director de Classe»: aproveitamento de cada turma da classe (PDF e Excel).
 * - «Mapa do Delegado de Disciplina»: todos os professores da disciplina, com detalhe de cada um (PDF e Excel).
 * As abas do Director de Classe e do Delegado só aparecem se o professor foi nomeado.
 */
let epAno = null;
let epCargos = { directorClasse: [], directorTurma: [], delegado: [], disciplinas: [] };
let epMinhas = [];      // [{disciplina, linhas:[...]}]
let epAba = 'MEUS';
let epCache = {};       // dados dos mapas já pedidos

function epEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;');
}
const epPct = (v) => `${Number(v || 0).toFixed(1).replace('.', ',')}%`;
const epMedia = (v) => (v == null ? '—' : Number(v).toFixed(1).replace('.', ','));

async function carregarEstatisticaPedagogica(ano) {
  epAno = ano || (state.anosPorView && state.anosPorView['estatistica-pedagogica']) || null;
  if (!epAno) return;
  epCache = {};
  try {
    const [rc, rm] = await Promise.all([
      apiFetch(`/api/v1/pedagogico/meus-cargos/?ano=${encodeURIComponent(epAno)}`),
      apiFetch(`/api/v1/pedagogico/estatisticas/professor/?ano=${encodeURIComponent(epAno)}`)
    ]);
    epCargos = (rc && rc.success) ? rc.data : { directorClasse: [], directorTurma: [], delegado: [], disciplinas: [] };
    epMinhas = (rm && rm.success) ? rm.data.disciplinas : [];
  } catch (_) {
    epCargos = { directorClasse: [], directorTurma: [], delegado: [], disciplinas: [] };
    epMinhas = [];
  }
  document.getElementById('epTabDC').classList.toggle('d-none', !epCargos.directorClasse.length);
  document.getElementById('epTabDD').classList.toggle('d-none', !epCargos.delegado.length);
  if ((epAba === 'DC' && !epCargos.directorClasse.length) || (epAba === 'DD' && !epCargos.delegado.length)) epAba = 'MEUS';
  epMudarAba(epAba);
}

function epMudarAba(aba) {
  epAba = aba;
  document.querySelectorAll('#epTabs .nav-link').forEach(b => b.classList.toggle('active', b.dataset.aba === aba));
  const sel = document.getElementById('epAlvo');
  let pares = [];
  let rotulo = 'Disciplina';
  if (aba === 'MEUS') pares = epMinhas.map(b => [b.disciplina, b.disciplina]);
  else if (aba === 'DC') { rotulo = 'Classe'; pares = epCargos.directorClasse.map(c => [c, c]); }
  else pares = epCargos.delegado.map(d => [d, d]);
  document.getElementById('epRotuloAlvo').textContent = rotulo;
  sel.innerHTML = `<option value="">-- ${rotulo} --</option>` + pares.map(([v, t]) => `<option value="${epEsc(v)}">${epEsc(t)}</option>`).join('');
  if (pares.length === 1) sel.value = pares[0][0];
  document.getElementById('epExportar').style.display = aba === 'MEUS' ? 'none' : '';
  const resultado = document.getElementById('epResultado');
  if (!pares.length) {
    resultado.innerHTML = `<div class="p-3 text-muted small">${aba === 'MEUS' ? 'Ainda não lhe foram atribuídas disciplinas neste ano lectivo.' : 'Sem nomeação neste ano lectivo.'}</div>`;
    return;
  }
  epDesenhar();
}

function epLinhaMeus(ln, t) {
  const d = ln.trimestres[t];
  return `<tr><td>${epEsc(ln.classe)}</td><td>${epEsc(ln.turma)}</td>
    <td class="text-center">${d.efectivo.h}/${d.efectivo.m}/${d.efectivo.total}</td>
    <td class="text-center">${d.avaliados.h}/${d.avaliados.m}/${d.avaliados.total}</td>
    <td class="text-center">${d.positivas.total}</td><td class="text-center">${epPct(d.positivas.pct)}</td>
    <td class="text-center ${d.negativas.total ? 'text-danger fw-bold' : ''}">${d.negativas.total}</td><td class="text-center">${epPct(d.negativas.pct)}</td>
    <td class="text-center">${epMedia(d.media)}</td></tr>`;
}

const EP_CABECALHO_LINHA = '<thead class="table-primary"><tr class="text-center"><th>Classe</th><th>Turma</th><th title="Homens/Mulheres/Total">Efectivo H/M/T</th><th title="Homens/Mulheres/Total">Avaliados H/M/T</th><th>Positivas</th><th>% Pos.</th><th>Negativas</th><th>% Neg.</th><th>Média</th></tr></thead>';

function epTotal(linhas, t) {
  const acc = { av: 0, pos: 0, neg: 0, soma: 0, n: 0 };
  linhas.forEach(ln => {
    const d = ln.trimestres[t];
    acc.av += d.avaliados.total; acc.pos += d.positivas.total; acc.neg += d.negativas.total;
    if (d.media != null && d.avaliados.total) { acc.soma += d.media * d.avaliados.total; acc.n += d.avaliados.total; }
  });
  return `<tr class="fw-bold table-light"><td colspan="3">TOTAL</td><td class="text-center">${acc.av}</td><td class="text-center">${acc.pos}</td>
    <td class="text-center">${acc.av ? epPct(acc.pos * 100 / acc.av) : '—'}</td><td class="text-center">${acc.neg}</td>
    <td class="text-center">${acc.av ? epPct(acc.neg * 100 / acc.av) : '—'}</td><td class="text-center">${acc.n ? epMedia(acc.soma / acc.n) : '—'}</td></tr>`;
}

async function epDesenhar() {
  const alvo = document.getElementById('epAlvo').value;
  const t = document.getElementById('epTrimestre').value;
  const el = document.getElementById('epResultado');
  if (!alvo) { el.innerHTML = '<div class="p-3 text-muted small">Escolha o item para ver o aproveitamento.</div>'; return; }
  if (epAba === 'MEUS') {
    const bloco = epMinhas.find(b => b.disciplina === alvo);
    const linhas = bloco ? bloco.linhas : [];
    el.innerHTML = `<table class="table table-sm table-striped mb-0 small align-middle">${EP_CABECALHO_LINHA}<tbody>${linhas.map(l => epLinhaMeus(l, t)).join('')}${epTotal(linhas, t)}</tbody></table>`;
    return;
  }
  el.innerHTML = '<div class="p-3 text-muted small">A carregar...</div>';
  try {
    if (epAba === 'DC') {
      epDesenharClasse(epCache[`DC|${alvo}|${t}`] || (await epPedirClasse(alvo, t)));
    } else {
      const chave = `DD|${alvo}`;
      if (!epCache[chave]) {
        const r = await apiFetch(`/api/v1/pedagogico/estatisticas/delegado/?disciplina=${encodeURIComponent(alvo)}&ano=${encodeURIComponent(epAno)}`);
        epCache[chave] = r.data.professores;
      }
      epDesenharDelegado(epCache[chave], t);
    }
  } catch (err) {
    el.innerHTML = `<div class="p-3 text-danger small">${epEsc(err.message || 'Não foi possível carregar o mapa.')}</div>`;
  }
}

async function epPedirClasse(classe, t) {
  const r = await apiFetch(`/api/v1/pedagogico/estatisticas/classe/?classe=${encodeURIComponent(classe)}&ano=${encodeURIComponent(epAno)}&periodo=${t === '1' ? 'T1' : t === '2' ? 'T2' : 'T3'}`);
  epCache[`DC|${classe}|${t}`] = r.data;
  return r.data;
}

function epDesenharClasse(d) {
  const el = document.getElementById('epResultado');
  if (!d || !d.turmas.length) { el.innerHTML = '<div class="p-3 text-muted small">Esta classe ainda não tem turmas com alunos neste ano lectivo.</div>'; return; }
  const linha = (t) => `<tr><td>${epEsc(t.turmaNome)}</td><td>${epEsc(t.directorTurma)}</td><td class="text-center">${t.inscritos.h}/${t.inscritos.m}/${t.inscritos.total}</td>
    <td class="text-center">${t.avaliados.total}</td><td class="text-center">${t.aprovados.total}</td><td class="text-center">${epPct(t.aprovados.pct)}</td>
    <td class="text-center ${t.reprovados.total ? 'text-danger fw-bold' : ''}">${t.reprovados.total}</td><td class="text-center">${epPct(t.reprovados.pct)}</td></tr>`;
  const s = d.total;
  el.innerHTML = `<table class="table table-sm table-striped mb-0 small align-middle"><thead class="table-primary"><tr class="text-center"><th>Turma</th><th>Director de Turma</th><th>Inscritos H/M/T</th><th>Avaliados</th><th>Aprovados</th><th>% Aprov.</th><th>Reprovados</th><th>% Reprov.</th></tr></thead>
    <tbody>${d.turmas.map(linha).join('')}
    <tr class="fw-bold table-light"><td colspan="2">TOTAL DA CLASSE (${s.turmas} turmas)</td><td class="text-center">${s.inscritos.h}/${s.inscritos.m}/${s.inscritos.total}</td><td class="text-center">${s.avaliados.total}</td>
    <td class="text-center">${s.aprovados.total}</td><td class="text-center">${epPct(s.aprovados.pct)}</td><td class="text-center">${s.reprovados.total}</td><td class="text-center">${epPct(s.reprovados.pct)}</td></tr></tbody></table>`;
}

function epDesenharDelegado(professores, t) {
  const el = document.getElementById('epResultado');
  if (!professores.length) { el.innerHTML = '<div class="p-3 text-muted small">Nenhum professor lecciona esta disciplina neste ano lectivo.</div>'; return; }
  el.innerHTML = professores.map(p => `
    <div class="px-2 pt-2 fw-bold small text-primary"><i class="bi bi-person-badge me-1"></i>${epEsc(p.professor)}</div>
    <table class="table table-sm table-striped mb-2 small align-middle">${EP_CABECALHO_LINHA}<tbody>${p.linhas.map(l => epLinhaMeus(l, t)).join('')}${epTotal(p.linhas, t)}</tbody></table>`).join('');
}

async function epExportar(formato) {
  const alvo = document.getElementById('epAlvo').value;
  const t = document.getElementById('epTrimestre').value;
  if (!alvo) { mostrarToast('Escolha primeiro o item a exportar.', 'warning'); return; }
  const ext = formato === 'xlsx' ? 'xlsx' : 'pdf';
  if (epAba === 'DC') {
    const per = t === '1' ? 'T1' : t === '2' ? 'T2' : 'T3';
    await downloadFicheiroBinario(`/api/v1/pedagogico/estatisticas/classe/?classe=${encodeURIComponent(alvo)}&ano=${encodeURIComponent(epAno)}&periodo=${per}&formato=${ext}`,
      `Aproveitamento_Classe_${alvo.replace(/\s+/g, '_')}_${epAno}.${ext}`);
  } else if (epAba === 'DD') {
    await downloadFicheiroBinario(`/api/v1/pedagogico/estatisticas/delegado/?disciplina=${encodeURIComponent(alvo)}&ano=${encodeURIComponent(epAno)}&trimestre=${t}&formato=${ext}`,
      `Aproveitamento_Disciplina_${alvo.replace(/\s+/g, '_')}_${epAno}_T${t}.${ext}`);
  }
}

window.carregarEstatisticaPedagogica = carregarEstatisticaPedagogica;
