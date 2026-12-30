/**
 * SIGEIMA - Estado de Configuração por sector (Direcção, Sector Pedagógico e Secretaria).
 * Mostra, com dados reais da escola, o que está configurado e o que falta, quem resolve, onde e em que passos.
 * Quem não pode resolver uma etapa vê «Aguarde ... pelo/pela ...» (mesma regra de sigeima-dependencias.js).
 */
let prDados = null;
let prSectorActual = null;
const PR_URL = '/api/v1/escola-admin/prontidao/';

const PR_ESTADOS = {
  OK: { icone: 'bi-check-circle-fill text-success', texto: 'Concluído', badge: 'bg-success' },
  PARCIAL: { icone: 'bi-exclamation-triangle-fill text-warning', texto: 'Incompleto', badge: 'bg-warning text-dark' },
  EM_FALTA: { icone: 'bi-x-circle-fill text-danger', texto: 'Em falta', badge: 'bg-danger' },
  NAO_VERIFICADO: { icone: 'bi-question-circle-fill text-secondary', texto: 'Não verificado', badge: 'bg-secondary' }
};

function prEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function prEl(id) {
  return document.getElementById(id);
}

// A página só se abre por botão se existir no menu do perfil actual (cada painel só vê o que lhe pertence).
function prViewNoMenu(view) {
  try {
    const role = (window.state && state.user && state.user.role) || '';
    const painel = (typeof MAPA_PAINEIS !== 'undefined' && MAPA_PAINEIS[role]) || '';
    const menu = (typeof MENUS_POR_PAINEL !== 'undefined' && MENUS_POR_PAINEL[painel]) || [];
    return menu.some((m) => m.id === view);
  } catch (_) {
    return false;
  }
}

async function carregarProntidao(forcar) {
  const estado = prEl('prEstado');
  if (!estado) return;
  if (forcar || !prDados) {
    estado.style.display = '';
    estado.className = 'alert alert-light border text-muted mb-0';
    estado.textContent = 'A verificar a configuração...';
  }
  try {
    const r = await apiFetch(PR_URL, { noCache: true });
    if (!r || !r.success) throw new Error((r && r.message) || '');
    prDados = r.data;
  } catch (e) {
    prEl('prConteudo').style.display = 'none';
    estado.style.display = '';
    estado.className = 'alert alert-danger mb-0';
    estado.textContent = e.message || 'Não foi possível verificar a configuração agora.';
    return;
  }
  estado.style.display = 'none';
  prEl('prConteudo').style.display = '';
  prEl('prContexto').textContent = `${prDados.escola} · Ano lectivo ${prDados.ano_letivo}`;

  const sel = prEl('prSector');
  if (prDados.sectores.length > 1) {
    sel.innerHTML = prDados.sectores.map((s) => `<option value="${prEsc(s.id)}">${prEsc(s.nome)}</option>`).join('');
    sel.style.display = '';
  } else {
    sel.style.display = 'none';
  }
  if (!prDados.sectores.some((s) => s.id === prSectorActual)) {
    prSectorActual = (prDados.sectores.find((s) => s.id === prDados.o_meu_sector) || prDados.sectores[0]).id;
  }
  sel.value = prSectorActual;
  prDesenhar();
  if (typeof window.sigeProntidaoDefinir === 'function') window.sigeProntidaoDefinir(prDados);
}

function prMudarSector() {
  prSectorActual = prEl('prSector').value;
  prDesenhar();
}

function prEscolherSector(id) {
  prSectorActual = id;
  const sel = prEl('prSector');
  if (sel) sel.value = id;
  prDesenhar();
}

function prDesenhar() {
  if (!prDados) return;
  const sector = prDados.sectores.find((s) => s.id === prSectorActual) || prDados.sectores[0];
  if (!sector) return;

  // Resumo dos sectores (no máximo 4, só para a Direcção)
  const resumo = prEl('prResumoSectores');
  if (prDados.sectores.length > 1) {
    resumo.innerHTML = prDados.sectores.map((s) => {
      const cor = s.pronto ? 'success' : (s.percentagem >= 50 ? 'warning' : 'danger');
      return `<div class="col-sm-6 col-lg">
        <button type="button" class="btn w-100 text-start border ${s.id === sector.id ? 'border-' + cor + ' border-2' : ''} bg-white" data-pr-sector="${prEsc(s.id)}">
          <div class="d-flex justify-content-between align-items-center">
            <strong>${prEsc(s.nome)}</strong>
            <span class="badge bg-${cor}${cor === 'warning' ? ' text-dark' : ''}">${s.pronto ? 'Pronto' : s.pendentes + ' por concluir'}</span>
          </div>
          <div class="progress mt-2" style="height:6px" role="progressbar" aria-valuenow="${s.percentagem}" aria-valuemin="0" aria-valuemax="100">
            <div class="progress-bar bg-${cor}" style="width:${s.percentagem}%"></div>
          </div>
        </button></div>`;
    }).join('');
    resumo.style.display = '';
  } else {
    resumo.style.display = 'none';
    resumo.innerHTML = '';
  }

  // Faixa de estado do sector
  const cor = sector.pronto ? 'success' : 'warning';
  const rec = sector.recomendacoes ? ` ${sector.recomendacoes} recomendação(ões) por tratar.` : '';
  prEl('prBanner').innerHTML = sector.pronto
    ? `<div class="alert alert-success d-flex align-items-center gap-2 mb-0"><i class="bi bi-patch-check-fill fs-4"></i>
        <div><strong>${prEsc(sector.nome)}: pronto a funcionar.</strong> As ${sector.total} etapas obrigatórias estão concluídas.${prEsc(rec)}</div></div>`
    : `<div class="alert alert-${cor} mb-0">
        <div class="d-flex justify-content-between flex-wrap gap-2"><strong>${prEsc(sector.nome)}: ${sector.concluidas} de ${sector.total} etapas obrigatórias concluídas.</strong>
        <span>${sector.percentagem}%</span></div>
        <div class="progress mt-2" style="height:8px" role="progressbar" aria-valuenow="${sector.percentagem}" aria-valuemin="0" aria-valuemax="100">
          <div class="progress-bar bg-success" style="width:${sector.percentagem}%"></div></div>
        ${rec ? `<div class="small mt-2">${prEsc(rec.trim())}</div>` : ''}</div>`;

  // Próximo passo (destacado, com os passos à vista)
  const alvo = sector.proximo_passo && sector.itens.find((i) => i.id === sector.proximo_passo.id);
  prEl('prProximo').innerHTML = alvo
    ? `<div class="border border-primary rounded p-3 bg-light">
        <div class="small text-primary fw-bold mb-1"><i class="bi bi-signpost-2-fill me-1"></i>Próximo passo · etapa ${alvo.etapa}</div>
        ${prCorpoItem(alvo, true)}</div>`
    : '';

  // Lista de etapas
  const filtro = prEl('prFiltro').value;
  const lista = sector.itens.filter((i) => {
    if (filtro === 'pendentes') return i.obrigatoria && i.estado !== 'OK';
    if (filtro === 'recomendadas') return !i.obrigatoria && i.estado !== 'OK';
    if (filtro === 'concluidas') return i.estado === 'OK';
    return true;
  });
  prEl('prLista').innerHTML = lista.length
    ? lista.map((i) => prLinha(i)).join('')
    : '<div class="alert alert-light border text-muted mb-0">Nenhuma etapa neste filtro.</div>';
}

function prLinha(i) {
  const e = PR_ESTADOS[i.estado] || PR_ESTADOS.NAO_VERIFICADO;
  return `<details class="border rounded mb-2 bg-white">
    <summary class="d-flex align-items-center gap-2 flex-wrap p-2" style="cursor:pointer">
      <span class="badge bg-light text-dark border">${i.etapa}</span>
      <i class="bi ${e.icone}"></i>
      <strong class="me-auto">${prEsc(i.titulo)}</strong>
      <span class="badge ${i.obrigatoria ? 'bg-primary' : 'bg-secondary'}">${i.obrigatoria ? 'Obrigatória' : 'Recomendada'}</span>
      <span class="badge ${e.badge}">${e.texto}</span>
    </summary>
    <div class="p-3 border-top">${prCorpoItem(i, false)}</div>
  </details>`;
}

function prCorpoItem(i, comTitulo) {
  const e = PR_ESTADOS[i.estado] || PR_ESTADOS.NAO_VERIFICADO;
  const partes = [];
  if (comTitulo) partes.push(`<div class="fw-bold"><i class="bi ${e.icone} me-1"></i>${prEsc(i.titulo)}</div>`);
  partes.push(`<div class="mb-2">${prEsc(i.detalhe)}</div>`);
  if (i.estado === 'OK') return partes.join('');

  if (i.exemplos && i.exemplos.length && !String(i.detalhe || '').includes(i.exemplos[0])) {
    const mais = i.em_falta > i.exemplos.length ? ` e mais ${i.em_falta - i.exemplos.length}` : '';
    partes.push(`<div class="small text-muted mb-2">Em falta: ${prEsc(i.exemplos.join(' · '))}${prEsc(mais)}.</div>`);
  }
  if (i.bloqueado_por && i.bloqueado_por.length) {
    partes.push(`<div class="alert alert-secondary py-2 mb-2"><i class="bi bi-lock-fill me-1"></i>Complete primeiro: <strong>${prEsc(i.bloqueado_por.join(', '))}</strong>.</div>`);
  }
  if (!i.pode_resolver) {
    partes.push(`<div class="alert alert-info py-2 mb-2"><i class="bi bi-hourglass-split me-1"></i>${prEsc(i.aguarde)} ${window.sigeAvisosSector ? window.sigeAvisosSector.botaoHtml('prontidao:' + i.id) : ''}</div>`);
  }
  if (i.passos && i.passos.length) {
    partes.push(`<ol class="mb-2 ps-3">${i.passos.map((p) => `<li>${prEsc(p)}</li>`).join('')}</ol>`);
  }
  if (i.pode_resolver && i.onde && prViewNoMenu(i.onde.view)) {
    partes.push(`<button type="button" class="btn btn-sm btn-primary" data-pr-ir="${prEsc(i.onde.view)}"><i class="bi bi-box-arrow-up-right me-1"></i>Abrir ${prEsc(i.onde.titulo)}</button>`);
  }
  return partes.join('');
}

// Botões criados dinamicamente: um só ouvinte para o sector e para «Abrir página».
document.addEventListener('click', (ev) => {
  const sec = ev.target.closest && ev.target.closest('[data-pr-sector]');
  if (sec) { prEscolherSector(sec.getAttribute('data-pr-sector')); return; }
  const ir = ev.target.closest && ev.target.closest('[data-pr-ir]');
  if (ir && typeof navegarPara === 'function') navegarPara(ir.getAttribute('data-pr-ir'));
});

window.carregarProntidao = carregarProntidao;
