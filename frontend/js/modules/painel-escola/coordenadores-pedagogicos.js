/**
 * SIGEIMA - PAINEL-ESCOLA | Coordenadores de Classes, Turmas e Disciplinas
 * Directores de Classe, Directores de Turma e Delegados de Disciplina, nomeados pela Direcção Pedagógica.
 * Filtros em cascata (Classe -> Secção/Área -> Turma da Secção); lista de nomeações em caixa de altura fixa.
 */
let coordAno = null;
let coordDados = null;      // /pedagogico/coordenadores/
let coordProfessores = [];
let coordCargo = 'DC';

function coordEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;');
}
function coordNumClasse(c) { const m = String(c || '').match(/\d+/); return m ? parseInt(m[0], 10) : 99; }
function coordNomeProf(p) { return `${p.nome} ${p.apelido || ''}`.trim(); }

async function carregarCoordenadoresPedagogicos(ano) {
  coordAno = ano || (state.anosPorView && state.anosPorView['coordenadores-pedagogicos']) || null;
  if (!coordAno) return;
  try {
    const [rc, rp] = await Promise.all([
      apiFetch(`/api/v1/pedagogico/coordenadores/?ano=${encodeURIComponent(coordAno)}`),
      apiFetch('/api/v1/professores')
    ]);
    coordDados = rc && rc.success ? rc.data : null;
    coordProfessores = ((rp && rp.data) || []).filter(p => p.ativo !== false);
  } catch (_) { coordDados = null; coordProfessores = []; }
  if (!coordDados) {
    document.getElementById('coordLista').innerHTML = '<div class="p-3 text-danger small">Não foi possível carregar os coordenadores. Tente novamente.</div>';
    return;
  }
  const sel = document.getElementById('coordProf');
  sel.innerHTML = '<option value="">-- Professor --</option>' +
    coordProfessores.map(p => `<option value="${coordEsc(p.id)}">${coordEsc(coordNomeProf(p))}</option>`).join('');
  document.getElementById('coordAcoes').style.display = coordDados.pode_editar ? '' : 'none';
  coordMudarCargo(coordCargo);
}

function coordPreencher(id, pares, rotulo, desactivar) {
  const el = document.getElementById(id);
  el.innerHTML = `<option value="">-- ${coordEsc(rotulo)} --</option>` + pares.map(([v, t]) => `<option value="${coordEsc(v)}">${coordEsc(t)}</option>`).join('');
  el.disabled = !!desactivar;
}

function coordMudarCargo(cargo) {
  coordCargo = cargo;
  document.querySelectorAll('.nav-link[data-cargo]').forEach(b => b.classList.toggle('active', b.dataset.cargo === cargo));
  const ehDisc = cargo === 'DD';
  document.getElementById('coordColClasse').classList.toggle('d-none', ehDisc);
  document.getElementById('coordColArea').classList.toggle('d-none', cargo !== 'DT');
  document.getElementById('coordColTurma').classList.toggle('d-none', cargo !== 'DT');
  document.getElementById('coordColDisc').classList.toggle('d-none', !ehDisc);
  document.getElementById('coordRotuloProf').textContent = cargo === 'DC' ? 'Director de Classe a nomear' : cargo === 'DT' ? 'Director de Turma a nomear' : 'Delegado a nomear';
  document.getElementById('coordProf').value = '';
  const classes = (coordDados.classes || []).map(c => c.classe).sort((a, b) => coordNumClasse(a) - coordNumClasse(b));
  coordPreencher('coordClasse', classes.map(c => [c, c]), 'Classe', false);
  coordPreencher('coordArea', [], 'Secção / Área', true);
  coordPreencher('coordTurma', [], 'Turma', true);
  coordPreencher('coordDisc', (coordDados.disciplinas || []).map(d => [d, d]), 'Disciplina', false);
  coordAoMudarAlvo();
  coordDesenharLista();
}

function coordAoMudarClasse() {
  const classe = document.getElementById('coordClasse').value;
  if (coordCargo === 'DT') {
    const areas = [...new Set((coordDados.turmas || []).filter(t => t.classe === classe).map(t => t.area))].sort();
    coordPreencher('coordArea', areas.map(a => [a, a]), 'Secção / Área', !classe);
    coordPreencher('coordTurma', [], 'Turma', true);
  }
  coordAoMudarAlvo();
}

function coordAoMudarArea() {
  const classe = document.getElementById('coordClasse').value;
  const area = document.getElementById('coordArea').value;
  const turmas = (coordDados.turmas || []).filter(t => t.classe === classe && t.area === area);
  coordPreencher('coordTurma', turmas.map(t => [t.id, t.nome]), 'Turma', !area);
  coordAoMudarAlvo();
}

function coordAlvoActual() {
  if (coordCargo === 'DC') {
    const classe = document.getElementById('coordClasse').value;
    const c = (coordDados.classes || []).find(x => x.classe === classe);
    return classe ? { chave: classe, actual: c ? c.director_classe : null, texto: `Classe ${classe}` } : null;
  }
  if (coordCargo === 'DT') {
    const id = document.getElementById('coordTurma').value;
    const t = (coordDados.turmas || []).find(x => x.id === id);
    return t ? { chave: id, actual: t.director_turma, texto: `${t.classe} · ${t.area} · ${t.nome}` } : null;
  }
  const disc = document.getElementById('coordDisc').value;
  const d = (coordDados.delegados || []).find(x => x.disciplina.toLowerCase() === disc.toLowerCase());
  return disc ? { chave: disc, actual: d ? { nome: d.professor, professor_id: d.professor_id, id: d.id, estado: d.estado } : null, texto: disc } : null;
}

function coordAoMudarAlvo() {
  const alvo = coordAlvoActual();
  const el = document.getElementById('coordActual');
  const pode = !!(coordDados && coordDados.pode_editar);
  document.getElementById('coordBtnNomear').disabled = !alvo || !pode;
  document.getElementById('coordBtnRetirar').disabled = !alvo || !alvo.actual || !pode;
  if (!alvo) { el.textContent = 'Escolha o local para ver quem está nomeado.'; return; }
  el.innerHTML = alvo.actual
    ? `<strong>${coordEsc(alvo.texto)}</strong>: nomeado(a) <strong>${coordEsc(alvo.actual.nome)}</strong>${alvo.actual.estado === 'HOMOLOGADO' ? ' <span class="badge bg-success">homologado</span>' : alvo.actual.estado ? ' <span class="badge bg-warning text-dark">a aguardar homologação</span>' : ''}`
    : `<strong>${coordEsc(alvo.texto)}</strong>: ainda sem nomeação.`;
}

function coordDesenharLista() {
  const el = document.getElementById('coordLista');
  const tit = document.getElementById('coordTituloLista');
  let linhas = [];
  if (coordCargo === 'DC') {
    tit.innerHTML = '<i class="bi bi-list-check me-1"></i>Directores de Classe nomeados';
    linhas = (coordDados.classes || []).filter(c => c.director_classe).sort((a, b) => coordNumClasse(a.classe) - coordNumClasse(b.classe))
      .map(c => [c.classe, c.director_classe.nome, c.director_classe.estado, `${c.turmas} turma(s)`]);
  } else if (coordCargo === 'DT') {
    tit.innerHTML = '<i class="bi bi-list-check me-1"></i>Directores de Turma nomeados';
    linhas = (coordDados.turmas || []).filter(t => t.director_turma)
      .sort((a, b) => coordNumClasse(a.classe) - coordNumClasse(b.classe) || a.nome.localeCompare(b.nome))
      .map(t => [`${t.classe} · ${t.area} · ${t.nome}`, t.director_turma.nome, t.director_turma.estado, '']);
  } else {
    tit.innerHTML = '<i class="bi bi-list-check me-1"></i>Delegados de Disciplina nomeados';
    linhas = (coordDados.delegados || []).sort((a, b) => a.disciplina.localeCompare(b.disciplina)).map(d => [d.disciplina, d.professor, d.estado, '']);
  }
  if (!linhas.length) { el.innerHTML = '<div class="p-3 text-muted small">Ainda não há nomeações neste ano lectivo.</div>'; return; }
  el.innerHTML = '<table class="table table-sm table-striped mb-0 small align-middle"><thead><tr><th>Local</th><th>Nomeado(a)</th><th>Estado</th></tr></thead><tbody>' +
    linhas.map(([local, nome, estado, extra]) => `<tr><td>${coordEsc(local)}${extra ? ` <span class="text-muted">(${coordEsc(extra)})</span>` : ''}</td><td>${coordEsc(nome)}</td><td>${estado === 'HOMOLOGADO' ? '<span class="badge bg-success">homologado</span>' : estado ? '<span class="badge bg-warning text-dark">a aguardar homologação</span>' : '<span class="badge bg-primary">nomeado</span>'}</td></tr>`).join('') +
    '</tbody></table>';
}

async function coordEnviar(url, corpo, metodo) {
  try {
    const res = await apiFetch(url, { method: metodo || 'POST', body: corpo ? JSON.stringify(corpo) : undefined });
    if (res && res.success) {
      mostrarToast(res.message || 'Feito.', 'success');
      const guarda = { c: document.getElementById('coordClasse').value, a: document.getElementById('coordArea').value, t: document.getElementById('coordTurma').value, d: document.getElementById('coordDisc').value };
      await carregarCoordenadoresPedagogicos(coordAno);
      document.getElementById('coordClasse').value = guarda.c;
      coordAoMudarClasse();
      document.getElementById('coordArea').value = guarda.a;
      if (guarda.a) coordAoMudarArea();
      document.getElementById('coordTurma').value = guarda.t;
      document.getElementById('coordDisc').value = guarda.d;
      coordAoMudarAlvo();
    } else {
      mostrarToast((res && res.message) || 'Operação não concluída.', 'danger');
    }
  } catch (err) {
    mostrarToast(err.message || 'Operação não concluída.', 'danger');
  }
}

function coordNomear() {
  const alvo = coordAlvoActual();
  const prof = document.getElementById('coordProf').value;
  if (!alvo) { mostrarToast('Escolha primeiro o local.', 'warning'); return; }
  if (!prof) { mostrarToast('Escolha o professor a nomear.', 'warning'); return; }
  if (coordCargo === 'DC') coordEnviar('/api/v1/pedagogico/coordenadores/director-classe/', { classe: alvo.chave, ano_letivo: coordAno, professor_id: prof });
  else if (coordCargo === 'DT') coordEnviar('/api/v1/pedagogico/coordenadores/director-turma/', { turma_id: alvo.chave, professor_id: prof });
  else coordEnviar('/api/v1/pedagogico/coordenadores/delegado/', { disciplina_nome: alvo.chave, ano_letivo: coordAno, professor_id: prof });
}

function coordRetirar() {
  const alvo = coordAlvoActual();
  if (!alvo || !alvo.actual) return;
  if (!confirm(`Retirar ${alvo.actual.nome} de «${alvo.texto}»?`)) return;
  if (coordCargo === 'DC') coordEnviar('/api/v1/pedagogico/coordenadores/director-classe/', { classe: alvo.chave, ano_letivo: coordAno, professor_id: null });
  else if (coordCargo === 'DT') coordEnviar('/api/v1/pedagogico/coordenadores/director-turma/', { turma_id: alvo.chave, professor_id: null });
  else coordEnviar(`/api/v1/pedagogico/coordenadores/delegado/?id=${encodeURIComponent(alvo.actual.id)}`, null, 'DELETE');
}

async function coordExportar(formato) {
  const nomes = { DC: 'Directores_de_Classe', DT: 'Directores_de_Turma', DD: 'Delegados_de_Disciplina' };
  await downloadFicheiroBinario(`/api/v1/pedagogico/coordenadores/exportar/?tipo=${coordCargo}&ano=${encodeURIComponent(coordAno)}&formato=${formato}`, `Coordenadores_${nomes[coordCargo]}_${coordAno}.${formato}`);
}

window.coordExportar = coordExportar;
window.carregarCoordenadoresPedagogicos = carregarCoordenadoresPedagogicos;
