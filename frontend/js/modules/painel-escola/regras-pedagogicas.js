/**
 * SIGE - PAINEL-ESCOLA | Definições de Regras Pedagógicas (Área Pedagógica)
 * Sub-menus: Aprovação (classes com exame), Transição (classes sem exame), Admissão ao exame, Formação de júri por ciclo.
 * Cascata Tipo de regra -> Classe (ou Ciclo) -> formulário; altura constante para qualquer número de classes.
 */
let regAno = null;
let regDados = null;     // resposta de /pedagogico/regras/
let regTipo = 'APROVACAO';

function regEsc(t) {
  const d = document.createElement('div');
  d.textContent = t == null ? '' : String(t);
  return d.innerHTML.replace(/"/g, '&quot;');
}

async function carregarRegrasPedagogicas(ano) {
  regAno = ano || (state.anosPorView && state.anosPorView['regras-pedagogicas']) || null;
  if (!regAno) return;
  try {
    const res = await apiFetch(`/api/v1/pedagogico/regras/?ano=${encodeURIComponent(regAno)}`);
    regDados = res && res.success ? res.data : null;
  } catch (_) { regDados = null; }
  if (!regDados) {
    document.getElementById('regFormulario').innerHTML = '<div class="text-danger small">Não foi possível carregar as regras. Tente novamente.</div>';
    return;
  }
  regMudarTipo(regTipo);
}

function regMudarTipo(tipo) {
  regTipo = tipo;
  document.querySelectorAll('#regTabs .nav-link').forEach(b => b.classList.toggle('active', b.dataset.tipo === tipo));
  if (!regDados) return;
  const sel = document.getElementById('regAlvo');
  const rot = document.getElementById('regRotuloAlvo');
  let opcoes;
  if (tipo === 'JURI') {
    rot.textContent = 'Ciclo';
    opcoes = Object.entries(regDados.ciclos || {});
  } else {
    rot.textContent = 'Classe';
    const lista = tipo === 'TRANSICAO' ? regDados.classes_sem_exame : regDados.classes_com_exame;
    opcoes = (lista || []).map(c => [c, c]);
  }
  sel.innerHTML = `<option value="">-- ${tipo === 'JURI' ? 'Ciclo' : 'Classe'} --</option>` +
    opcoes.map(([v, t]) => `<option value="${regEsc(v)}">${regEsc(t)}</option>`).join('');
  document.getElementById('regAcoes').style.display = 'none';
  document.getElementById('regEstado').textContent = '';
  const vazio = opcoes.length === 0;
  document.getElementById('regFormulario').innerHTML = vazio
    ? `<div class="text-muted small">${tipo === 'TRANSICAO' ? 'Não há classes sem exame com turmas neste ano lectivo.' : tipo === 'JURI' ? 'Sem ciclos disponíveis.' : 'Não há classes com exame com turmas neste ano lectivo (veja o Plano Curricular).'}</div>`
    : '<div class="text-muted small">Seleccione a classe para ver e definir a regra.</div>';
}

function regRegraActual() {
  const alvo = document.getElementById('regAlvo').value;
  return (regDados.regras || []).find(r => r.tipo === regTipo && r.classe === alvo) || null;
}

function regAoMudarAlvo() {
  const alvo = document.getElementById('regAlvo').value;
  const form = document.getElementById('regFormulario');
  if (!alvo) {
    form.innerHTML = '<div class="text-muted small">Seleccione a classe para ver e definir a regra.</div>';
    document.getElementById('regAcoes').style.display = 'none';
    document.getElementById('regEstado').textContent = '';
    return;
  }
  const regra = regRegraActual();
  const cfg = regra ? regra.config : {};
  const pode = !!regDados.pode_editar;
  document.getElementById('regEstado').innerHTML = regra
    ? `<span class="badge bg-success me-1">Regra definida</span> por ${regEsc(regra.atualizado_por || '—')} em ${regEsc((regra.atualizado_em || '').slice(0, 10).split('-').reverse().join('/'))}`
    : '<span class="badge bg-secondary me-1">Regra não definida</span>';
  const campos = regDados.esquema[regTipo] || [];
  form.innerHTML = '<div class="row g-3">' + campos.map(c => regCampoHtml(c, cfg[c.campo], pode)).join('') + '</div>';
  document.getElementById('regAcoes').style.display = pode ? 'block' : 'none';
  if (!pode) form.insertAdjacentHTML('afterbegin', '<div class="small text-muted mb-2">Só a Direcção Pedagógica altera as regras.</div>');
  regRenderInfluentes(cfg.disciplinas_influentes || []);
}

function regCampoHtml(c, valor, pode) {
  const dis = pode ? '' : 'disabled';
  const id = `regC_${c.campo}`;
  const ajuda = '';  // sem textos explicativos nos formulários: as explicações dá-as o Assistente Virtual
  const rotulo = `<label class="form-label small fw-bold mb-1" for="${id}">${regEsc(c.rotulo)}</label>`;
  const v = valor == null ? '' : valor;
  if (c.tipo === 'nota') return `<div class="col-md-6">${rotulo}<input type="number" min="0" max="20" step="0.1" id="${id}" class="form-control form-control-sm" value="${regEsc(v)}" ${dis}>${ajuda}</div>`;
  if (c.tipo === 'inteiro') return `<div class="col-md-6">${rotulo}<input type="number" min="0" step="1" id="${id}" class="form-control form-control-sm" value="${regEsc(v)}" ${dis}>${ajuda}</div>`;
  if (c.tipo === 'texto') return `<div class="col-12">${rotulo}<textarea id="${id}" class="form-control form-control-sm" rows="2" maxlength="1000" ${dis}>${regEsc(v)}</textarea></div>`;
  if (c.tipo === 'bool') return `<div class="col-md-6"><div class="form-check mt-4"><input class="form-check-input" type="checkbox" id="${id}" ${valor ? 'checked' : ''} ${dis}><label class="form-check-label small fw-bold" for="${id}">${regEsc(c.rotulo)}</label></div>${ajuda}</div>`;
  if (c.tipo.startsWith('opcao:')) {
    const nomes = { AREA: 'Área / Secção', TURMA: 'Turma', CLASSE: 'Disciplina (todos os alunos da classe juntos)' };
    const ops = c.tipo.slice(6).split('|').map(o => `<option value="${o}" ${valor === o ? 'selected' : ''}>${regEsc(nomes[o] || o)}</option>`).join('');
    return `<div class="col-md-6">${rotulo}<select id="${id}" class="form-select form-select-sm" ${dis}><option value="">-- Escolha --</option>${ops}</select>${ajuda}</div>`;
  }
  if (c.tipo === 'lista') {
    // Botão abre o selector de disciplinas; ao confirmar o campo fica já separado por vírgulas (é o que se guarda).
    const botao = pode ? `<button type="button" class="btn btn-sm btn-outline-success fw-bold" onclick="regAbrirSeletorDisciplinas('${c.campo}')"><i class="bi bi-list-check me-1"></i>Seleccionar disciplinas</button>` : '';
    return `<div class="col-12">${rotulo}<div class="input-group input-group-sm"><input type="text" id="${id}" class="form-control form-control-sm" readonly value="${regEsc((valor || []).join(', '))}" placeholder="Nenhuma disciplina seleccionada">${botao}</div>${ajuda}</div>`;
  }
  if (c.tipo === 'influentes') return `<div class="col-12">${rotulo}${ajuda}<div id="regInfluentes" class="border rounded p-2 mt-1" style="max-height: 200px; overflow-y: auto;"></div>${pode ? '<button type="button" class="btn btn-sm btn-outline-success mt-2" onclick="regAddInfluente()"><i class="bi bi-plus-lg me-1"></i>Juntar disciplina</button>' : ''}</div>`;
  return '';
}

// Selector de disciplinas (janela com pesquisa e caixas de marcação; altura fixa com deslocamento interno).
let regSeletorCampo = null;
function regAbrirSeletorDisciplinas(campo) {
  const el = document.getElementById(`regC_${campo}`);
  if (!el) return;
  regSeletorCampo = campo;
  const marcadas = new Set(el.value.split(',').map(s => s.trim().toLowerCase()).filter(Boolean));
  const discs = regDados.disciplinas || [];
  const corpo = discs.length ? `
    <input type="search" id="regSelBusca" class="form-control form-control-sm mb-2" placeholder="Pesquisar disciplina..." oninput="regFiltrarSeletor(this.value)">
    <div id="regSelLista" class="border rounded p-2" style="height: 300px; overflow-y: auto;">
      ${discs.map(d => `<div class="form-check regSelItem" data-nome="${regEsc(d.toLowerCase())}"><input class="form-check-input regSelChk" type="checkbox" value="${regEsc(d)}" id="regSel_${regEsc(d)}" ${marcadas.has(d.toLowerCase()) ? 'checked' : ''}><label class="form-check-label small" for="regSel_${regEsc(d)}">${regEsc(d)}</label></div>`).join('')}
    </div>
    <div class="text-end mt-3"><button type="button" class="btn btn-sm btn-secondary me-2" onclick="fecharModal()">Cancelar</button><button type="button" class="btn btn-sm btn-success fw-bold" onclick="regConfirmarSeletor()"><i class="bi bi-check-lg me-1"></i>Confirmar</button></div>`
    : '<div class="text-muted small">Ainda não há disciplinas registadas. Defina-as primeiro no Plano Curricular.</div>';
  abrirModal('Seleccionar disciplinas', corpo);
}
function regFiltrarSeletor(txt) {
  const t = (txt || '').trim().toLowerCase();
  document.querySelectorAll('#regSelLista .regSelItem').forEach(i => { i.style.display = !t || i.dataset.nome.includes(t) ? '' : 'none'; });
}
function regConfirmarSeletor() {
  const el = document.getElementById(`regC_${regSeletorCampo}`);
  if (el) el.value = Array.from(document.querySelectorAll('#regSelLista .regSelChk:checked')).map(c => c.value).join(', ');
  fecharModal();
}

let regInfluentes = [];
function regRenderInfluentes(lista) {
  regInfluentes = (lista || []).map(x => ({ ...x }));
  regDesenharInfluentes();
}
function regDesenharInfluentes() {
  const el = document.getElementById('regInfluentes');
  if (!el) return;
  const pode = !!regDados.pode_editar;
  const dis = pode ? '' : 'disabled';
  const discs = regDados.disciplinas || [];
  if (!regInfluentes.length) { el.innerHTML = '<div class="text-muted small">Nenhuma disciplina definida.</div>'; return; }
  el.innerHTML = regInfluentes.map((it, i) => `
    <div class="row g-1 mb-1 align-items-center">
      <div class="col-5"><select class="form-select form-select-sm" onchange="regInfSet(${i},'disciplina',this.value)" ${dis}>
        <option value="">-- Disciplina --</option>${discs.map(d => `<option ${d === it.disciplina ? 'selected' : ''}>${regEsc(d)}</option>`).join('')}</select></div>
      <div class="col-2"><input type="number" min="0" max="20" step="0.1" class="form-control form-control-sm" value="${regEsc(it.nota_minima ?? '')}" onchange="regInfSet(${i},'nota_minima',this.value)" placeholder="Nota" ${dis}></div>
      <div class="col-4"><select class="form-select form-select-sm" onchange="regInfSet(${i},'efeito',this.value)" ${dis}>
        ${Object.entries(regDados.efeitos || {}).map(([k, t]) => `<option value="${k}" ${it.efeito === k ? 'selected' : ''}>${regEsc(t)}</option>`).join('')}</select></div>
      <div class="col-1 text-end">${pode ? `<button type="button" class="btn btn-sm btn-link text-danger p-0" onclick="regInfDel(${i})" title="Remover"><i class="bi bi-x-lg"></i></button>` : ''}</div>
    </div>`).join('');
}
function regAddInfluente() {
  regInfluentes.push({ disciplina: '', nota_minima: '', efeito: Object.keys(regDados.efeitos || {})[0] || 'NAO_TRANSITA' });
  regDesenharInfluentes();
}
function regInfSet(i, campo, v) { if (regInfluentes[i]) regInfluentes[i][campo] = v; }
function regInfDel(i) { regInfluentes.splice(i, 1); regDesenharInfluentes(); }

function regColherConfig() {
  const cfg = {};
  (regDados.esquema[regTipo] || []).forEach(c => {
    const el = document.getElementById(`regC_${c.campo}`);
    if (c.tipo === 'influentes') {
      cfg[c.campo] = regInfluentes.filter(x => x.disciplina && x.nota_minima !== '');
    } else if (el) {
      cfg[c.campo] = c.tipo === 'bool' ? el.checked : el.value.trim();
    }
  });
  return cfg;
}

async function regGuardar(remover) {
  const alvo = document.getElementById('regAlvo').value;
  if (!alvo) { mostrarToast('Seleccione primeiro a classe.', 'warning'); return; }
  const btn = document.getElementById('regBtnGuardar');
  if (btn) btn.disabled = true;
  try {
    const res = await apiFetch('/api/v1/pedagogico/regras/', {
      method: 'PUT',
      body: JSON.stringify({ tipo: regTipo, classe: alvo, ano_letivo: regAno, config: remover ? {} : regColherConfig() })
    });
    if (res && res.success) {
      mostrarToast(res.message || 'Regra guardada.', 'success');
      await carregarRegrasPedagogicas(regAno);
      document.getElementById('regAlvo').value = alvo;
      regAoMudarAlvo();
    } else {
      mostrarToast((res && res.message) || 'Não foi possível guardar a regra.', 'danger');
    }
  } catch (err) {
    mostrarToast(err.message || 'Não foi possível guardar a regra.', 'danger');
  } finally {
    if (btn) btn.disabled = false;
  }
}

function regLimpar() {
  if (!confirm('Remover esta regra? Ela voltará a aparecer como «não definida».')) return;
  regGuardar(true);
}

window.carregarRegrasPedagogicas = carregarRegrasPedagogicas;
window.regAbrirSeletorDisciplinas = regAbrirSeletorDisciplinas;
window.regFiltrarSeletor = regFiltrarSeletor;
window.regConfirmarSeletor = regConfirmarSeletor;
