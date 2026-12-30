/**
 * SIGEIMA - PAINEL-ESCOLA | Homologação pelo Director da Escola
 * Reúne o que vem do Sector Pedagógico (nomeações de Directores de Classe e de Turma, horários, calendário)
 * e da Secretaria (transferências e anulações de matrícula). Cada decisão chama o endpoint do próprio item.
 */
let homDados = { total: 0, sectores: [] };

const HOM_TIPOS = {
  DIRECTOR_CLASSE: 'Directores de Classe', DIRECTOR_TURMA: 'Directores de Turma', HORARIO: 'Horários',
  TRANSACAO: 'Receitas e despesas', FOLHA: 'Folha de salários', PATRIMONIO: 'Património', DELEGADO: 'Delegados de Disciplina', CALENDARIO: 'Calendário escolar', TRANSFERENCIA: 'Transferências e anulações'
};

const HOM_SECTORES = { PEDAGOGICO: 'Sector Pedagógico', SECRETARIA: 'Secretaria', FINANCAS: 'Finanças' };

function homEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;');
}

async function carregarHomologacao() {
  try {
    const r = await apiFetch('/api/v1/pedagogico/homologacao/', { noCache: true });
    homDados = r && r.success ? r.data : { total: 0, sectores: [] };
  } catch (_) {
    document.getElementById('homLista').innerHTML = '<div class="p-3 text-danger small">Não foi possível carregar. Só o Director da Escola acede a esta página.</div>';
    return;
  }
  document.getElementById('homTotal').textContent = homDados.total;
  document.getElementById('homTotal').className = 'badge fs-6 ' + (homDados.total ? 'bg-danger' : 'bg-success');
  if (window._sigeHomolog) { window._sigeHomolog.total = homDados.total; window._sigeHomolog.porSector = homDados.por_sector || {}; window.sigePintarBadgeHomologacao && window.sigePintarBadgeHomologacao(); window.sigeAvisoHomologacao && window.sigeAvisoHomologacao(homDados.total); }
  const guarda = document.getElementById('homSector').value;
  const sel = document.getElementById('homSector');
  sel.innerHTML = '<option value="">Todos os sectores</option>' +
    homDados.sectores.map(s => `<option value="${homEsc(s.id)}">${homEsc(s.nome)} (${s.itens.length})</option>`).join('');
  sel.value = guarda;
  homAoMudarSector();
  if (document.getElementById('homAbaDecididos')?.classList.contains('active')) homMostrarAba('decididos');
  else homAtualizarContagemDecididos();
}

// «Já decididos»: o que o Director já homologou/aprovou ou rejeitou, SEPARADO por sector (Pedagógico, Secretaria, Finanças).
function homGarantirDecididos() {
  return new Promise((resolve) => {
    if (window.hdMontar) return resolve();
    const s = document.createElement('script');
    s.src = '/js/modules/painel-escola/respostas-homologacao.js?v=' + encodeURIComponent((typeof sigeCurrentBuild === 'function' && sigeCurrentBuild()) || Date.now());
    s.onload = () => resolve();
    s.onerror = () => resolve();
    document.head.appendChild(s);
  });
}

async function homAtualizarContagemDecididos() {
  try {
    const r = await apiFetch('/api/v1/pedagogico/homologacao/decididos/?limite=1', { noCache: true });
    const total = r && r.success ? (r.data.sectores || []).reduce((n, s) => n + s.total, 0) : 0;
    const el = document.getElementById('homDecididosTotal');
    if (el) el.textContent = total;
  } catch (_) { /* extra: nunca interrompe a página */ }
}

async function homMostrarAba(aba) {
  const dec = aba === 'decididos';
  document.getElementById('homPainelPendentes').style.display = dec ? 'none' : '';
  document.getElementById('homPainelDecididos').style.display = dec ? '' : 'none';
  document.getElementById('homAbaPendentes').classList.toggle('active', !dec);
  document.getElementById('homAbaDecididos').classList.toggle('active', dec);
  if (dec) {
    await homGarantirDecididos();
    if (window.hdMontar) window.hdMontar('hdRaizDirector', true, (d) => {
      const el = document.getElementById('homDecididosTotal');
      if (el) el.textContent = (d.sectores || []).reduce((n, s) => n + s.total, 0);
    });
  }
}
window.homMostrarAba = homMostrarAba;

function homItensDoSector() {
  const s = document.getElementById('homSector').value;
  return homDados.sectores.filter(x => !s || x.id === s).flatMap(x => x.itens);
}

function homAoMudarSector() {
  const tipos = [...new Set(homItensDoSector().map(i => i.tipo))];
  const sel = document.getElementById('homTipo');
  const guarda = sel.value;
  sel.innerHTML = '<option value="">Todos os tipos</option>' +
    tipos.map(t => `<option value="${t}">${homEsc(HOM_TIPOS[t] || t)} (${homItensDoSector().filter(i => i.tipo === t).length})</option>`).join('');
  sel.value = tipos.includes(guarda) ? guarda : '';
  homDesenhar();
}

function homDesenhar() {
  const tipo = document.getElementById('homTipo').value;
  const itens = homItensDoSector().filter(i => !tipo || i.tipo === tipo);
  window._homItens = itens;
  const todos = document.getElementById('homTodos'); if (todos) todos.checked = false;
  setTimeout(homContarSel, 0);
  const el = document.getElementById('homLista');
  if (!itens.length) {
    el.innerHTML = '<div class="p-4 text-center text-muted"><i class="bi bi-check2-circle text-success fs-3 d-block mb-2"></i>Nada à espera de homologação.</div>';
    return;
  }
  const dt = (d) => (d ? new Date(d).toLocaleDateString('pt-MZ') : '—');
  el.innerHTML = `<table class="table table-sm table-striped align-middle mb-0 small"><thead class="table-light"><tr><th style="width:28px"></th><th>Item</th><th>Detalhe</th><th>Submetido por</th><th>Data</th><th class="text-end">Decisão</th></tr></thead><tbody>` +
    itens.map((i, n) => `<tr>
      <td><input class="form-check-input" type="checkbox" data-n="${n}" onchange="homContarSel()"></td>
      <td><span class="badge bg-light text-dark border me-1">${homEsc({ SECRETARIA: 'Secretaria', FINANCAS: 'Finanças' }[i.sector] || 'Pedagógico')}</span>${homEsc(i.titulo)}</td>
      <td>${homEsc(i.detalhe)}</td><td>${homEsc(i.proposto_por || '—')}</td><td>${dt(i.data)}</td>
      <td class="text-end text-nowrap">
        <button type="button" class="btn btn-sm btn-success" onclick="homDecidir(${n}, true)"><i class="bi bi-check2 me-1"></i>Homologar</button>
        ${i.rejeitar ? `<button type="button" class="btn btn-sm btn-outline-danger ms-1" onclick="homDecidir(${n}, false)"><i class="bi bi-x-lg me-1"></i>Rejeitar</button>` : ''}
      </td></tr>`).join('') + '</tbody></table>';
}

async function homDecidir(n, homologar) {
  const i = (window._homItens || [])[n];
  if (!i) return;
  const accao = homologar ? i.homologar : i.rejeitar;
  if (!accao) return;
  let corpo = { ...(accao.corpo || {}) };
  if (!homologar) {
    if (i.rejeitar_pede_motivo) {
      const motivo = prompt('Motivo da rejeição (mínimo 5 caracteres):');
      if (motivo === null) return;
      corpo.motivo = motivo.trim();
    } else {
      // motivo opcional: o sector que submeteu vê-o na resposta
      const motivo = prompt(`Rejeitar «${i.titulo}»?\nMotivo (opcional — o ${HOM_SECTORES[i.sector] || 'sector'} vê-o na resposta):`);
      if (motivo === null) return;
      corpo.motivo = motivo.trim();
    }
  } else if (!confirm(`Homologar «${i.titulo}»?`)) {
    return;
  }
  try {
    const r = await apiFetch(accao.url, { method: 'POST', body: JSON.stringify(corpo) });
    if (r && r.success !== false) {
      mostrarToast((r.message || (homologar ? 'Homologado.' : 'Rejeitado.')) + ` Resposta enviada ao ${HOM_SECTORES[i.sector] || 'sector'}.`, 'success');
    } else {
      mostrarToast((r && r.message) || 'Não foi possível concluir.', 'danger');
    }
  } catch (err) {
    mostrarToast(err.message || 'Não foi possível concluir.', 'danger');
  }
  await carregarHomologacao();
}

function homMarcados() {
  return [...document.querySelectorAll('#homLista input[type=checkbox][data-n]:checked')].map(c => parseInt(c.dataset.n, 10));
}
function homContarSel() {
  const n = homMarcados().length;
  document.getElementById('homContaSel').textContent = `${n} seleccionado(s)`;
  const total = document.querySelectorAll('#homLista input[type=checkbox][data-n]').length;
  const todos = document.getElementById('homTodos');
  if (todos) todos.checked = total > 0 && n === total;
}
function homSeleccionarTodos(marcar) {
  document.querySelectorAll('#homLista input[type=checkbox][data-n]').forEach(c => { c.checked = marcar; });
  homContarSel();
}

// Homologar / rejeitar vários de uma vez: os marcados, ou todos os do filtro actual («todos» = true).
async function homDecidirLote(decisao, todos) {
  const homologar = decisao === 'HOMOLOGAR';
  const itens = window._homItens || [];
  const indices = todos ? itens.map((_, n) => n) : homMarcados();
  const alvo = indices.map(n => itens[n]).filter(i => i && (homologar ? i.homologar : i.rejeitar));
  if (!alvo.length) { mostrarToast(todos ? 'Não há itens neste filtro.' : 'Marque primeiro os itens a decidir.', 'warning'); return; }
  const verbo = homologar ? 'Homologar' : 'Rejeitar';
  if (!confirm(`${verbo} ${alvo.length} item(ns)${todos ? ' (todos os do filtro actual)' : ''}? Esta decisão aplica-se a cada um deles.`)) return;
  let motivo = '';
  if (!homologar) {
    const exige = alvo.some(i => i.rejeitar_pede_motivo);
    const m = prompt(exige ? 'Motivo da rejeição (mínimo 5 caracteres nas transferências; os sectores vêem-no na resposta):'
                           : 'Motivo da rejeição (opcional — os sectores vêem-no na resposta):');
    if (m === null) return;
    motivo = m.trim();
  }
  let feitos = 0; const falhas = [];
  for (const i of alvo) {
    const accao = homologar ? i.homologar : i.rejeitar;
    const corpo = { ...(accao.corpo || {}) };
    if (!homologar && motivo) corpo.motivo = motivo;
    try {
      const r = await apiFetch(accao.url, { method: 'POST', body: JSON.stringify(corpo) });
      if (r && r.success !== false) feitos++; else falhas.push(`${i.titulo}: ${(r && r.message) || 'não concluído'}`);
    } catch (err) {
      falhas.push(`${i.titulo}: ${err.message || 'não concluído'}`);
    }
  }
  mostrarToast(`${verbo === 'Homologar' ? 'Homologados' : 'Rejeitados'}: ${feitos} de ${alvo.length}.`, falhas.length ? 'warning' : 'success');
  if (falhas.length) alert('Alguns itens não foram concluídos:\n\n' + falhas.slice(0, 10).join('\n') + (falhas.length > 10 ? `\n... e mais ${falhas.length - 10}` : ''));
  await carregarHomologacao();
}
window.homDecidirLote = homDecidirLote;
window.homSeleccionarTodos = homSeleccionarTodos;
window.homContarSel = homContarSel;
window.carregarHomologacao = carregarHomologacao;
