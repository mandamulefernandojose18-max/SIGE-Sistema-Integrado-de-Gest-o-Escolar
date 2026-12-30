/**
 * SIGEIMA - PAINEL-ESCOLA | Carimbo digital (Definições & Logótipo).
 * Também os logótipos/emblemas da instituição. Tema, fundo e gravação do formulário vivem só no js/app.js:
 * este ficheiro não pode redefinir essas funções (substituía as actuais ao abrir a página).
 */
// ==================== CARIMBO DIGITAL DA ESCOLA ====================
// Configuração (nível A/B/C, aspecto, imagem). A pergunta «com ou sem carimbo» é feita em cada emissão (app.js).
const CARIMBO_AJUDA = {
  IMAGEM: 'Nível A: o carimbo aparece no documento. Não tem código nem verificação.',
  SELO: 'Nível B: carimbo + código único + QR. Quem ler o QR confirma em sigeima.duckdns.org que o documento foi emitido pela escola.',
  ASSINATURA: 'Nível C: como o B, mais uma assinatura digital com a chave própria da escola; a página de verificação deteta qualquer adulteração do registo. Não substitui um certificado digital de entidade certificadora acreditada.'
};
let carimboImagemPendente = null; // data URI escolhido e ainda não guardado
let carimboTemImagemGuardada = false;

function atualizarAjudaCarimbo() {
  const nivel = document.getElementById('carimboNivel')?.value;
  const el = document.getElementById('carimboNivelAjuda');
  if (el) el.textContent = CARIMBO_AJUDA[nivel] || '';
  const btn = document.getElementById('btnRemoverImagemCarimbo');
  if (btn) btn.style.display = (carimboImagemPendente || carimboTemImagemGuardada) ? '' : 'none';
}

async function carregarCarimbo() {
  const card = document.getElementById('cardCarimbo');
  if (!card) return;
  try {
    const res = await apiFetch('/api/v1/certificados/carimbo/?previa=1');
    if (!res || !res.success) { card.style.display = 'none'; return; }
    const d = res.data;
    card.style.display = '';
    document.getElementById('carimboNivel').value = d.nivel;
    document.getElementById('carimboOrigem').value = d.origem;
    carimboTemImagemGuardada = !!d.tem_imagem;
    carimboImagemPendente = null;
    mostrarPreviaCarimbo(d.previa);
    atualizarAjudaCarimbo();
  } catch (_) {
    card.style.display = 'none'; // sem permissão (só director/administrador) ou indisponível
  }
}

function mostrarPreviaCarimbo(dataUri) {
  const img = document.getElementById('carimboPrevia');
  const vazio = document.getElementById('carimboPreviaVazio');
  if (!img || !vazio) return;
  if (dataUri) { img.src = dataUri; img.style.display = 'inline-block'; vazio.style.display = 'none'; }
  else { img.style.display = 'none'; vazio.style.display = ''; vazio.textContent = 'Sem pré-visualização.'; }
}

// Pré-visualização com o que está seleccionado (a imagem nova só entra depois de guardada)
window.previaCarimbo = async function() {
  atualizarAjudaCarimbo();
  const nivel = document.getElementById('carimboNivel')?.value;
  const origem = document.getElementById('carimboOrigem')?.value;
  if (carimboImagemPendente && origem === 'CARREGADO') { mostrarPreviaCarimbo(carimboImagemPendente); return; }
  if (origem === 'CARREGADO' && !carimboTemImagemGuardada) {
    mostrarPreviaCarimbo(null);
    document.getElementById('carimboPreviaVazio').textContent = 'Carregue primeiro a imagem do carimbo.';
    return;
  }
  try {
    const res = await apiFetch(`/api/v1/certificados/carimbo/?previa=1&nivel=${encodeURIComponent(nivel)}`);
    mostrarPreviaCarimbo(res?.data?.previa);
  } catch (_) { mostrarPreviaCarimbo(null); }
};

window.carregarImagemCarimbo = function(input) {
  const f = input.files && input.files[0];
  if (!f) return;
  if (!/^image\/(png|jpeg)$/.test(f.type)) { alert('A imagem do carimbo tem de ser PNG ou JPEG.'); input.value = ''; return; }
  if (f.size > 1500000) { alert('A imagem do carimbo excede 1,5 MB.'); input.value = ''; return; }
  const leitor = new FileReader();
  leitor.onload = () => {
    carimboImagemPendente = leitor.result;
    document.getElementById('carimboOrigem').value = 'CARREGADO';
    mostrarPreviaCarimbo(carimboImagemPendente);
    atualizarAjudaCarimbo();
  };
  leitor.readAsDataURL(f);
};

window.removerImagemCarimbo = async function() {
  if (!confirm('Remover a imagem do carimbo? O sistema passa a usar o carimbo gerado.')) return;
  try {
    const res = await apiFetch('/api/v1/certificados/carimbo/', {
      method: 'PUT', body: JSON.stringify({ remover_imagem: true, origem: 'GERADO' })
    });
    if (res.success) { document.getElementById('carimboFicheiro').value = ''; await carregarCarimbo(); }
  } catch (err) { alert('Não foi possível remover a imagem do carimbo.'); }
};

window.guardarCarimbo = async function() {
  const body = {
    nivel: document.getElementById('carimboNivel').value,
    origem: document.getElementById('carimboOrigem').value
  };
  if (carimboImagemPendente) body.imagem_base64 = carimboImagemPendente;
  try {
    const res = await apiFetch('/api/v1/certificados/carimbo/', { method: 'PUT', body: JSON.stringify(body) });
    if (res.success) {
      if (state.escolaAtual) { state.escolaAtual.carimbo_nivel = res.data.nivel; state.escolaAtual.carimbo_origem = res.data.origem; }
      document.getElementById('carimboFicheiro').value = '';
      await carregarCarimbo();
      alert('Carimbo da escola guardado. Em cada emissão será perguntado se o documento sai com ou sem carimbo.');
    } else {
      alert(res.message || 'Não foi possível guardar o carimbo.');
    }
  } catch (err) {
    alert((err && err.message) || 'Não foi possível guardar o carimbo.');
  }
};

// ==================== LOGÓTIPOS E EMBLEMAS DA INSTITUIÇÃO ====================
// Várias imagens; para cada documento, a do cabeçalho e a da marca de água. O servidor só devolve as da própria escola.
const IDENTIDADE_URL = '/api/v1/escola-admin/identidade-visual';
const EMBLEMA_SRC = 'img/emblema-mocambique.png';
let identidade = null;          // último estado recebido
let identidadeEscolaId = null;  // escola a que esse estado pertence

async function pedirIdentidade(caminho = '/', opcoes = {}) {
  const escolaId = sigeEscolaActivaId();
  try {
    const res = await apiFetch(IDENTIDADE_URL + caminho, { noCache: true, ...opcoes });
    if (sigeEscolaActivaId() !== escolaId) return false; // mudou de escola entretanto
    if (!res || !res.success) { alert(res?.message || 'Não foi possível guardar.'); return false; }
    identidade = res.data;
    identidadeEscolaId = escolaId;
    desenharIdentidade();
    return true;
  } catch (err) {
    alert(err?.message || 'Não foi possível contactar o servidor.');
    return false;
  }
}

// Depois de uma alteração, o resto da aplicação (cabeçalho, exportações) passa a usar o que ficou guardado
async function actualizarEscolaEmMemoria() {
  const escolaId = sigeEscolaActivaId();
  try {
    const res = await apiFetch('/api/v1/escola-admin/info', { noCache: true });
    if (!res?.success || sigeEscolaActivaId() !== escolaId) return;
    const campos = ['usar_emblema_nacional', 'logo_url', 'logo_base64', 'logo_listas', 'modo_uso_logo',
      'marca_dagua_url', 'marca_dagua_modo', 'galeria_logos', 'marca_sistema', 'imagem_fundo_modo'];
    [state.escolaAtual, state.tenant].forEach(alvo => {
      if (alvo) campos.forEach(c => { alvo[c] = res.data[c] ?? null; });
    });
    if (state.tenant && typeof atualizarBadgeTenant === 'function') atualizarBadgeTenant(state.tenant);
    // A marca de água do sistema passa a ver-se logo, sem sair e voltar a entrar
    if (state.tenant && typeof aplicarTemaEFundoInstituicao === 'function') aplicarTemaEFundoInstituicao(state.tenant);
  } catch (_) { /* a próxima abertura da página volta a carregar */ }
}

async function alterarIdentidade(caminho, metodo, corpo) {
  const ok = await pedirIdentidade(caminho, { method: metodo, body: corpo ? JSON.stringify(corpo) : undefined });
  if (ok) await actualizarEscolaEmMemoria();
  else desenharIdentidade(); // repõe o que está realmente guardado
  return ok;
}

window.carregarIdentidadeVisual = async function() {
  if (!document.getElementById('cardIdentidadeVisual')) return;
  if (identidadeEscolaId !== sigeEscolaActivaId()) identidade = null;
  fecharEscolhaIdentidade();
  await pedirIdentidade('/');
};

const imagemPorId = id => identidade?.imagens.find(i => i.id === id);
const srcDe = id => (id === 'emblema' ? EMBLEMA_SRC : imagemPorId(id)?.dados) || '';

function usoDe(id) {
  const conta = papel => Object.values(identidade.efectivo[papel]).filter(v => v === id).length;
  const c = conta('cabecalho'), m = conta('marca_dagua'), s = identidade.efectivo.sistema === id;
  const tc = Object.keys(identidade.efectivo.cabecalho).length, tm = Object.keys(identidade.efectivo.marca_dagua).length;
  if (!c && !m && !s) return 'Sem uso';
  const partes = [];
  if (c) partes.push(c === tc ? 'Todos os documentos' : `${c} documento(s)`);
  if (m) partes.push(m === tm ? 'marca de água em todos' : `marca de água em ${m}`);
  if (s) partes.push('marca de água no sistema');
  return partes.join(' + ');
}

function cartaoIdentidade(id, nome) {
  const proprio = id !== 'emblema';
  const emUso = usoDe(id) !== 'Sem uso';
  const opcoes = [['', 'Utilizar…'], ['docs', 'Em todos os documentos']];
  if (proprio) {
    opcoes.push(['sel', 'Em documentos específicos…'], ['marca', 'Só como marca de água…'],
      ['ambos', 'Marca de água e documentos…']);
  } else {
    opcoes.push(['marcatodos', 'Marca de água em todos']);
  }
  opcoes.push(['sistema', 'Marca de água no sistema'], ['sistema_docs', 'Marca de água no sistema e em documentos…']);
  if (proprio) opcoes.push(['retirar', 'Retirar de todos']);
  return `<div class="col-12 col-sm-6">
    <div class="bg-white border ${emUso ? 'border-primary' : ''} rounded p-2 h-100">
      <div class="d-flex align-items-center gap-2 mb-2">
        <img src="${escapeHtml(srcDe(id))}" alt="" class="border rounded bg-light flex-shrink-0" style="width:52px;height:52px;object-fit:contain;">
        <div class="flex-grow-1 min-w-0">
          <div class="fw-semibold small text-truncate" title="${escapeHtml(nome)}">${escapeHtml(nome)}</div>
          <div class="text-muted" style="font-size:.72rem;">${escapeHtml(usoDe(id))}</div>
        </div>
        ${proprio ? `<button type="button" class="btn btn-sm btn-link p-0 text-secondary" title="Mudar o nome" onclick="renomearImagemIdentidade('${id}')"><i class="bi bi-pencil"></i></button>
        <button type="button" class="btn btn-sm btn-link p-0 text-danger" title="Eliminar" onclick="eliminarImagemIdentidade('${id}')"><i class="bi bi-trash"></i></button>` : ''}
      </div>
      <select class="form-select form-select-sm" aria-label="Utilização de ${escapeHtml(nome)}" onchange="usarImagemIdentidade('${id}', this.value); this.value='';">
        ${opcoes.map(([v, r]) => `<option value="${v}">${r}</option>`).join('')}
      </select>
    </div>
  </div>`;
}

function desenharIdentidade() {
  const grelha = document.getElementById('identidadeImagens');
  const corpo = document.getElementById('identidadeDocumentos');
  if (!grelha || !corpo || !identidade) return;
  document.getElementById('identidadeContador').textContent = `${identidade.imagens.length} de ${identidade.max_imagens} importadas`;
  grelha.innerHTML = cartaoIdentidade('emblema', 'Emblema Nacional') +
    identidade.imagens.map(i => cartaoIdentidade(i.id, i.nome)).join('');

  const opcoes = (actual, comNenhum) => [
    ...(comNenhum ? [['nenhum', 'Sem marca']] : []),
    ['emblema', 'Emblema'],
    ...identidade.imagens.map(i => [i.id, i.nome])
  ].map(([v, r]) => `<option value="${v}" ${v === actual ? 'selected' : ''}>${escapeHtml(r)}</option>`).join('');

  const celula = (doc, papel) => {
    const actual = identidade.efectivo[papel][doc.chave];
    const src = actual === 'nenhum' ? '' : srcDe(actual);
    return `<div class="d-flex align-items-center gap-1">
      <span class="d-none d-sm-inline-flex flex-shrink-0 align-items-center justify-content-center" style="width:22px;height:22px;">${src ? `<img src="${escapeHtml(src)}" alt="" style="max-width:22px;max-height:22px;">` : ''}</span>
      <select class="form-select form-select-sm" style="min-width:0;font-size:.72rem;padding-left:.35rem;padding-right:1.4rem;background-position:right .35rem center;" aria-label="${escapeHtml(doc.rotulo)}" onchange="definirDocumentoIdentidade('${doc.chave}', '${papel}', this.value)">${opcoes(actual, papel === 'marca_dagua')}</select>
    </div>`;
  };
  corpo.innerHTML = identidade.documentos.map(d => `<tr>
    <td>${escapeHtml(d.rotulo)}
      <button type="button" class="btn btn-sm btn-link p-0 ms-1 align-baseline" title="Ver amostra em PDF" aria-label="Ver amostra em PDF: ${escapeHtml(d.rotulo)}" onclick="verAmostraIdentidade('${d.chave}')"><i class="bi bi-eye"></i></button></td>
    <td>${celula(d, 'cabecalho')}</td>
    <td>${d.marca_dagua ? celula(d, 'marca_dagua') : '<span class="text-muted">—</span>'}</td>
    <td class="text-center">${d.moldura
      ? `<input type="checkbox" class="form-check-input" ${identidade.efectivo.moldura?.[d.chave] ? 'checked' : ''} aria-label="Moldura: ${escapeHtml(d.rotulo)}" onchange="definirMolduraIdentidade('${d.chave}', this.checked)">`
      : '<span class="text-muted">—</span>'}</td>
    <td class="text-center">${celulaCorTitulo(d)}</td>
  </tr>`).join('') + linhaSistema(opcoes);

  const corTodos = document.getElementById('identidadeCorTodos');
  if (corTodos) {
    const cores = [...new Set(identidade.documentos.map(d => corDoTitulo(d).toLowerCase()))];
    if (cores.length === 1) corTodos.value = cores[0];
  }

  const todos = document.getElementById('identidadeMolduraTodos');
  if (todos) {
    const valores = Object.values(identidade.efectivo.moldura || {});
    const com = valores.filter(Boolean).length;
    todos.checked = valores.length > 0 && com === valores.length;
    todos.indeterminate = com > 0 && com < valores.length;
  }
}

// Cor da barra de título (PDF): cada documento pode ter a sua; sem escolha mantém a cor de origem
const corDoTitulo = d => identidade.efectivo.cor_titulo?.[d.chave] || d.cor_padrao;

function celulaCorTitulo(d) {
  const cor = corDoTitulo(d);
  const deOrigem = cor.toUpperCase() === d.cor_padrao.toUpperCase();
  return `<div class="d-flex align-items-center justify-content-center gap-1">
    <input type="color" class="form-control form-control-color p-0 border" style="width:30px;height:24px;" value="${escapeHtml(cor.toLowerCase())}"
      title="Cor da barra de título" aria-label="Cor do título: ${escapeHtml(d.rotulo)}" onchange="definirCorTituloIdentidade('${d.chave}', this.value)">
    ${deOrigem ? '<span class="d-inline-block" style="width:18px;"></span>'
      : `<button type="button" class="btn btn-sm btn-link p-0 text-secondary" style="width:18px;" title="Repor a cor de origem" aria-label="Repor a cor de origem: ${escapeHtml(d.rotulo)}" onclick="definirCorTituloIdentidade('${d.chave}', null)"><i class="bi bi-arrow-counterclockwise"></i></button>`}
  </div>`;
}

// Última linha da tabela: a marca de água do próprio sistema (fundo dos ecrãs desta instituição)
function linhaSistema(opcoes) {
  const actual = identidade.efectivo.sistema || 'predefinido';
  const src = ['predefinido', 'nenhum'].includes(actual) ? '' : srcDe(actual);
  const escolhas = opcoes(actual, true).replace('<option value="nenhum"',
    `<option value="predefinido" ${actual === 'predefinido' ? 'selected' : ''}>Fundo do sistema (predefinido)</option><option value="nenhum"`);
  return `<tr class="table-light">
    <td>Sistema (fundo dos ecrãs)</td>
    <td><span class="text-muted">—</span></td>
    <td><div class="d-flex align-items-center gap-1">
      <span class="d-none d-sm-inline-flex flex-shrink-0 align-items-center justify-content-center" style="width:22px;height:22px;">${src ? `<img src="${escapeHtml(src)}" alt="" style="max-width:22px;max-height:22px;">` : ''}</span>
      <select class="form-select form-select-sm" style="min-width:0;font-size:.72rem;padding-left:.35rem;padding-right:1.4rem;background-position:right .35rem center;" aria-label="Marca de água do sistema" onchange="definirDocumentoIdentidade('sistema', 'marca_dagua', this.value)">${escolhas}</select>
    </div></td>
    <td class="text-center"><span class="text-muted">—</span></td>
    <td class="text-center"><span class="text-muted">—</span></td>
  </tr>`;
}

function fecharEscolhaIdentidade() {
  const painel = document.getElementById('identidadeEscolha');
  if (painel) { painel.classList.add('d-none'); painel.innerHTML = ''; }
}

// Painel com os documentos a seleccionar: 'sel' (cabeçalho), 'marca' (só marca de água) ou 'ambos'
function abrirEscolhaIdentidade(id, modo) {
  const painel = document.getElementById('identidadeEscolha');
  if (!painel || !identidade) return;
  const soMarca = modo === 'marca' || modo === 'sistema_docs';
  const papeis = modo === 'sel' ? ['cabecalho'] : soMarca ? ['marca_dagua'] : ['cabecalho', 'marca_dagua'];
  const nomes = { cabecalho: 'Cabeçalho', marca_dagua: 'Marca de água' };
  const titulos = { sel: 'Em documentos específicos', marca: 'Só como marca de água', ambos: 'Marca de água e documentos',
    sistema_docs: 'Marca de água no sistema e nos documentos seleccionados' };
  const marcado = (papel, chave) => {
    const algum = Object.values(identidade.efectivo[papel]).includes(id);
    if (algum) return identidade.efectivo[papel][chave] === id;
    return modo !== 'sel'; // ainda sem uso: começa tudo marcado (excepto na escolha de documentos)
  };
  painel.innerHTML = `
    <div class="d-flex justify-content-between align-items-center mb-1">
      <span class="small fw-bold">${titulos[modo]} — ${escapeHtml(imagemPorId(id)?.nome || '')}</span>
      <button type="button" class="btn-close" aria-label="Fechar" onclick="fecharEscolhaIdentidade()"></button>
    </div>
    <table class="table table-sm mb-2" style="font-size:.78rem;">
      <thead><tr><th>Documento</th>${papeis.map(p => `<th class="text-center">
        <label class="form-check-label">${nomes[p]}<br><input type="checkbox" class="form-check-input" title="Marcar todos" onchange="document.querySelectorAll('#identidadeEscolha input[data-papel=${p}]').forEach(c => c.checked = this.checked)"></label></th>`).join('')}</tr></thead>
      <tbody>${identidade.documentos.map(d => `<tr><td>${escapeHtml(d.rotulo)}</td>${papeis.map(p => `<td class="text-center">${
        p === 'marca_dagua' && !d.marca_dagua ? '—' :
        `<input type="checkbox" class="form-check-input" data-papel="${p}" value="${d.chave}" ${marcado(p, d.chave) ? 'checked' : ''} aria-label="${nomes[p]}: ${escapeHtml(d.rotulo)}">`
      }</td>`).join('')}</tr>`).join('')}</tbody>
    </table>
    <div class="text-end"><button type="button" class="btn btn-sm btn-primary fw-semibold" onclick="guardarEscolhaIdentidade('${id}', '${modo}')"><i class="bi bi-check-lg me-1"></i>Guardar escolha</button></div>`;
  painel.classList.remove('d-none');
  painel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

window.fecharEscolhaIdentidade = fecharEscolhaIdentidade;

window.guardarEscolhaIdentidade = async function(id, modo) {
  const corpo = {};
  ['cabecalho', 'marca_dagua'].forEach(papel => {
    const caixas = [...document.querySelectorAll(`#identidadeEscolha input[data-papel="${papel}"]`)];
    if (!caixas.length) return;
    const marcadas = caixas.filter(c => c.checked).map(c => c.value);
    corpo[papel] = !marcadas.length ? null : marcadas.length === caixas.length ? 'todos' : marcadas;
  });
  if (modo === 'marca' || modo === 'sistema_docs') corpo.cabecalho = null; // «só como marca de água»
  if (modo === 'sistema_docs') corpo.sistema = true;                       // e também a do próprio sistema
  if (await alterarIdentidade(`/${id}/`, 'PUT', corpo)) fecharEscolhaIdentidade();
};

window.usarImagemIdentidade = function(id, accao) {
  fecharEscolhaIdentidade();
  if (accao === 'docs') return alterarIdentidade(`/${id}/`, 'PUT', { cabecalho: 'todos' });
  if (accao === 'marcatodos') return alterarIdentidade(`/${id}/`, 'PUT', { marca_dagua: 'todos' });
  if (accao === 'sistema') return alterarIdentidade(`/${id}/`, 'PUT', { cabecalho: null, marca_dagua: null, sistema: true });
  if (accao === 'retirar') return alterarIdentidade(`/${id}/`, 'PUT', { cabecalho: null, marca_dagua: null, sistema: false });
  if (accao) abrirEscolhaIdentidade(id, accao);
};

window.verAmostraIdentidade = function(documento) {
  return downloadFicheiroBinario(`${IDENTIDADE_URL}/previa/?documento=${encodeURIComponent(documento)}`, 'Amostra.pdf');
};

window.definirDocumentoIdentidade = function(documento, papel, imagem) {
  fecharEscolhaIdentidade();
  return alterarIdentidade('/', 'PUT', { documento, papel, imagem });
};

// Moldura da página (PDF): cada documento leva-a ou não; o cabeçalho da tabela marca/desmarca todos de uma vez
window.definirMolduraIdentidade = function(documento, leva) {
  fecharEscolhaIdentidade();
  return alterarIdentidade('/moldura/', 'PUT', { documentos: { [documento]: !!leva } });
};

window.definirMolduraDeTodos = function(leva) {
  if (!identidade) return;
  const documentos = {};
  identidade.documentos.filter(d => d.moldura).forEach(d => { documentos[d.chave] = !!leva; });
  fecharEscolhaIdentidade();
  return alterarIdentidade('/moldura/', 'PUT', { documentos });
};

// Cor da barra de título (PDF): uma só (null repõe a de origem) ou a mesma em todos os documentos de uma vez
window.definirCorTituloIdentidade = function(documento, cor) {
  fecharEscolhaIdentidade();
  return alterarIdentidade('/cor-titulo/', 'PUT', { documentos: { [documento]: cor } });
};

window.definirCorTituloDeTodos = function(cor) {
  if (!identidade) return;
  const documentos = {};
  identidade.documentos.forEach(d => { documentos[d.chave] = cor; });
  fecharEscolhaIdentidade();
  return alterarIdentidade('/cor-titulo/', 'PUT', { documentos });
};

window.reporCoresTituloIdentidade = function() {
  if (!identidade) return;
  const documentos = {};
  identidade.documentos.forEach(d => { documentos[d.chave] = null; });
  fecharEscolhaIdentidade();
  return alterarIdentidade('/cor-titulo/', 'PUT', { documentos });
};

window.retirarMarcaDaguaDeTodos = function() {
  if (!confirm('Retirar a marca de água de todos os documentos desta instituição?')) return;
  fecharEscolhaIdentidade();
  return alterarIdentidade('/nenhum/', 'PUT', { marca_dagua: 'todos' });
};

window.renomearImagemIdentidade = function(id) {
  const nome = prompt('Nome da imagem:', imagemPorId(id)?.nome || '');
  if (nome && nome.trim()) return alterarIdentidade(`/${id}/`, 'PUT', { nome: nome.trim() });
};

window.eliminarImagemIdentidade = function(id) {
  if (!confirm(`Eliminar «${imagemPorId(id)?.nome}»? Os documentos que a usam passam ao Emblema Nacional.`)) return;
  fecharEscolhaIdentidade();
  return alterarIdentidade(`/${id}/`, 'DELETE');
};

window.importarImagensIdentidade = async function() {
  const campo = document.getElementById('identidadeFicheiro');
  const ficheiros = [...(campo?.files || [])];
  if (!ficheiros.length) { alert('Escolha primeiro um ou mais ficheiros de imagem.'); return; }
  const botao = document.getElementById('btnImportarIdentidade');
  botao.disabled = true;
  try {
    for (const f of ficheiros) {
      if (!/^image\/(png|jpeg|webp)$/.test(f.type)) { alert(`${f.name}: só PNG, JPG ou WebP.`); continue; }
      if (f.size > 2 * 1024 * 1024) { alert(`${f.name}: excede 2 MB.`); continue; }
      const dados = await new Promise((resolve, reject) => {
        const leitor = new FileReader();
        leitor.onload = () => resolve(leitor.result);
        leitor.onerror = reject;
        leitor.readAsDataURL(f);
      });
      if (!await alterarIdentidade('/', 'POST', { nome: f.name.replace(/\.[^.]+$/, ''), dados })) break;
    }
    campo.value = '';
  } finally {
    botao.disabled = false;
  }
};
