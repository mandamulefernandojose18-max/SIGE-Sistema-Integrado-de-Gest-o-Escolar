// SIGEIMA — Dependências entre campos (orientação automática).
// Regra: um campo que depende de outro (Classe → Secção → Turma → Disciplina...) não aceita interacção
// enquanto o campo de que depende estiver vazio; em vez disso reorienta de imediato o utilizador:
//   · «Seleccione primeiro a Classe.»  (o campo-pai fica em destaque e recebe o foco);
//   · «Ainda não há Turmas. Cadastre primeiro em ...» (com botão) se o utilizador pode cadastrar;
//   · «Aguarde o cadastro das Turmas pelo Sector Pedagógico.» se o cadastro é de outro portal.
// O bloqueio é avaliado NO MOMENTO da interacção (nunca fica preso por um estado antigo) e só actua
// sobre campos registados em REGISTO (ou marcados com data-sige-depende), por isso é seguro por omissão.
(function () {
  'use strict';
  if (window.SIGE_DEP) return;

  // ---------------------------------------------------------------------------------------------
  // 1. Fontes de dados: quem cadastra cada tipo de registo e onde.
  // ---------------------------------------------------------------------------------------------
  const DIRECAO_PED = ['painel-direcao', 'painel-pedagogico'];
  const FONTES = {
    classes:     { nome: 'Classes', plural: 'as Classes',      de: 'das Classes',      verbo: 'cadastro', pela: 'pela Direcção da Escola ou pelo Sector Pedagógico', view: 'plano-curricular', registam: DIRECAO_PED },
    disciplinas: { nome: 'Disciplinas', plural: 'as Disciplinas',  de: 'das Disciplinas',  verbo: 'cadastro', pela: 'pela Direcção da Escola ou pelo Sector Pedagógico', view: 'plano-curricular', registam: DIRECAO_PED },
    turmas:      { nome: 'Turmas', plural: 'as Turmas',       de: 'das Turmas',       verbo: 'cadastro', pela: 'pelo Sector Pedagógico ou pela Direcção da Escola', view: 'turmas',           registam: DIRECAO_PED },
    alunos:      { nome: 'Alunos', plural: 'os Alunos',       de: 'dos Alunos',       verbo: 'cadastro', pela: 'pela Secretaria',                                   view: 'alunos',           registam: ['painel-direcao', 'painel-secretaria'] },
    professores: { nome: 'Professores', plural: 'os Professores', de: 'dos Professores',  verbo: 'cadastro', pela: 'pela Secretaria',                                   view: 'cadastro-professores', registam: ['painel-secretaria'] },
    escolas:     { nome: 'Escolas', plural: 'as Escolas',      de: 'das Escolas',      verbo: 'cadastro', pela: 'pelo Super Administrador',                          view: 'saas',             registam: ['painel-superadmin'] },
    // Visão do professor: as turmas, classes e disciplinas que vê são as que lhe foram atribuídas.
    atribuicoes: { nome: 'Turmas e Disciplinas atribuídas', plural: 'as Turmas e Disciplinas atribuídas', de: 'das Turmas e Disciplinas', verbo: 'atribuição', pela: 'pelo Sector Pedagógico', view: 'professores', registam: DIRECAO_PED }
  };
  // Para o perfil PROFESSOR, estas fontes passam a ser a atribuição feita pela direcção pedagógica.
  const FONTE_DO_PROFESSOR = { turmas: 'atribuicoes', classes: 'atribuicoes', disciplinas: 'atribuicoes' };

  // ---------------------------------------------------------------------------------------------
  // 2. Catálogo de dependências: campo (id) → de que campos depende e de que fonte vêm as suas opções.
  //    Só entram cascatas em que o valor vazio significa mesmo «ainda não escolhido» (nunca «Todas»).
  // ---------------------------------------------------------------------------------------------
  const dep = (id, nome, opcional) => ({ id, nome, opcional: !!opcional });
  const REGISTO = {};
  function reg(campo, depende, fonte, nome) { REGISTO[campo] = { depende: depende || [], fonte: fonte || null, nome: nome || null }; }

  // Percurso do aluno e planos de aula
  reg('percClasse', [], 'turmas');
  reg('percTurma', [dep('percClasse', 'a Classe')], 'turmas');
  reg('percAluno', [dep('percTurma', 'a Turma')], 'alunos');
  reg('paClasse', [], 'turmas');
  reg('paTurma', [dep('paClasse', 'a Classe')], 'turmas');
  reg('paDisciplina', [dep('paTurma', 'a Turma')], 'disciplinas');
  // Presenças (consulta e lançamento)
  reg('presClasse', [], 'turmas', 'as Classes');
  reg('presArea', [dep('presClasse', 'a Classe')]);
  reg('presTurma', [dep('presClasse', 'a Classe'), dep('presArea', 'a Secção / Área', true)], 'turmas');
  reg('presDisciplina', [dep('presTurma', 'a Turma')]);
  reg('presAulas', [dep('presDisciplina', 'a Disciplina')]);
  reg('pgClasse', [], 'turmas');
  reg('pgArea', [dep('pgClasse', 'a Classe')]);
  reg('pgTurma', [dep('pgClasse', 'a Classe'), dep('pgArea', 'a Secção / Área', true)], 'turmas');
  // Folha de resposta personalizada
  reg('frClasse', [], 'turmas');
  reg('frArea', [dep('frClasse', 'a Classe')]);
  reg('frTurma', [dep('frClasse', 'a Classe')], 'turmas');
  reg('frAluno', [dep('frTurma', 'a Turma')], 'alunos');
  // Correcção de provas (professor)
  reg('cpClasse', [], 'turmas');
  reg('cpArea', [dep('cpClasse', 'a Classe')]);
  reg('cpTurma', [dep('cpClasse', 'a Classe')], 'turmas');
  reg('cpDisciplina', [dep('cpTurma', 'a Turma')], 'disciplinas');
  reg('cpProva', [dep('cpDisciplina', 'a Disciplina')]);
  // Estatística do início do ano (Turma)
  reg('eiaTurmaClasse', [], 'turmas');
  reg('eiaTurmaArea', [dep('eiaTurmaClasse', 'a Classe')]);
  reg('eiaTurmaTurma', [dep('eiaTurmaClasse', 'a Classe')], 'turmas');
  // Caderneta (escola e professor)
  reg('selectCadernetaClasse', [], 'turmas');
  reg('selectCadernetaArea', [dep('selectCadernetaClasse', 'a Classe')]);
  reg('selectCadernetaAlocacao', [dep('selectCadernetaClasse', 'a Classe'), dep('selectCadernetaArea', 'a Secção / Área', true)], 'turmas');
  // Coordenadores de Classes, Turmas e Disciplinas
  reg('coordClasse', [], 'classes');
  reg('coordArea', [dep('coordClasse', 'a Classe')]);
  reg('coordTurma', [dep('coordClasse', 'a Classe'), dep('coordArea', 'a Secção / Área', true)], 'turmas');
  reg('coordDisc', [dep('coordClasse', 'a Classe')], 'disciplinas');
  // CRM
  reg('crmTurma', [dep('crmClasse', 'a Classe')], 'turmas');
  // Material escolar
  reg('filtroMaterialDisciplinaSelect', [dep('filtroMaterialClasseSelect', 'a Classe')], 'disciplinas');
  reg('matUploadDisciplina', [dep('matUploadClasse', 'a Classe')], 'disciplinas');
  // Calendário de exames
  reg('calExDisc', [dep('calExClasse', 'a Classe')], 'disciplinas');
  // Termos de Exame (Secretaria)
  reg('termoClasse', [], 'turmas');
  reg('termoTurma', [dep('termoClasse', 'a Classe')], 'turmas');
  reg('termoCandidato', [dep('termoTurma', 'a Turma')]);
  // Blindagem anti-IA / folhas personalizadas
  reg('escudoFolhaArea', [dep('escudoFolhaClasse', 'a Classe')]);
  reg('escudoFolhaTurma', [dep('escudoFolhaClasse', 'a Classe')], 'turmas');
  // Janelas (modais) de cadastro e edição
  reg('maClasse', [], 'classes');
  reg('maArea', [dep('maClasse', 'a Classe')]);
  reg('maTurma', [dep('maClasse', 'a Classe')], 'turmas');
  reg('meClasse', [], 'classes');
  reg('meArea', [dep('meClasse', 'a Classe')]);
  reg('meTurma', [dep('meClasse', 'a Classe')], 'turmas');
  reg('malocProf', [], 'professores');
  reg('malocClasse', [dep('malocProf', 'o Professor')], 'classes');
  reg('malocTurma', [dep('malocProf', 'o Professor'), dep('malocClasse', 'a Classe')], 'turmas');
  reg('malocDisc', [dep('malocProf', 'o Professor'), dep('malocClasse', 'a Classe')], 'disciplinas');
  reg('mtransfClasse', [], 'classes');
  reg('mtransfTurma', [dep('mtransfClasse', 'a Classe')], 'turmas');
  reg('mtransfDisc', [dep('mtransfClasse', 'a Classe')], 'disciplinas');
  reg('mdClasse', [], 'classes');
  reg('mdArea', [dep('mdClasse', 'a Classe')]);
  reg('cmClasse', [], 'classes');
  reg('cmTurma', [dep('cmClasse', 'a Classe')], 'turmas');
  reg('mpautTurma', [], 'turmas');
  reg('mpautPeriodo', [dep('mpautTurma', 'a Turma')]);
  reg('mlnAluno', [], 'alunos');
  reg('mlnPeriodo', [dep('mlnAluno', 'o Aluno')]);
  reg('mcertAluno', [], 'alunos');
  reg('mcertTipo', [dep('mcertAluno', 'o Aluno')]);
  reg('mpagAluno', [], 'alunos');
  reg('mlotTurma', [], 'turmas');
  // Exames, desbloqueio, cargos pedagógicos, gateway e pagamentos
  reg('exameClasseFilter', [], 'turmas');
  reg('exameTurmaSelect', [dep('exameClasseFilter', 'a Classe')], 'turmas');
  reg('desbloqueioTurma', [], 'turmas');
  reg('atrClasse', [dep('atrCargo', 'o Cargo')], 'classes');
  reg('atrLocal', [dep('atrCargo', 'o Cargo'), dep('atrClasse', 'a Classe')],
    () => (document.getElementById('atrCargo')?.value === 'DELEGADO_DISCIPLINA' ? 'disciplinas' : 'turmas'));
  reg('atrProfessor', [], 'professores');
  reg('coordProf', [], 'professores');
  reg('smsTurmaId', [], 'turmas');
  reg('pagManualAlunoSelect', [], 'alunos');
  reg('eiaClasseClasse', [], 'turmas');
  // Superadmin: a escola de destino escolhe-se antes de tudo o que dela depende
  REGISTO.maClasse.depende.unshift(dep('maEscola', 'a Escola'));
  // Localização (Província → Distrito)
  reg('cadEscolaDistrito', [dep('cadEscolaProvincia', 'a Província')]);
  reg('editEscolaDistrito', [dep('editEscolaProvincia', 'a Província')]);
  reg('confEscolaDistrito', [dep('confEscolaProvincia', 'a Província')]);
  reg('meDistrito', [dep('meProvincia', 'a Província')]);
  reg('maDistrito', [dep('maProvincia', 'a Província')]);
  reg('mpDistrito', [dep('mpProvincia', 'a Província')]);
  reg('mpeDistrito', [dep('mpeProvincia', 'a Província')]);

  // ---------------------------------------------------------------------------------------------
  // 3. Utilitários de estado
  // ---------------------------------------------------------------------------------------------
  // Ids gerados com prefixo (fichas pessoais: <prefixo>_naturalidade depende de <prefixo>_naturalidade_provincia).
  const PADROES = [
    { seletor: '[id$="_naturalidade"]', re: /^(.+)_naturalidade$/,
      fazer: (m) => ({ depende: [dep(m[1] + '_naturalidade_provincia', 'a Província')], fonte: null, nome: null }) }
  ];
  function entradaPorPadrao(id) {
    if (!id) return null;
    for (const p of PADROES) { const m = p.re.exec(id); if (m) return p.fazer(m); }
    return null;
  }

  const TODAS = new Set(['', 'TODAS', 'TODOS']);
  const ehCampo = (el) => !!el && /^(SELECT|INPUT|TEXTAREA)$/.test(el.tagName);
  const porId = (id) => (id ? document.getElementById(id) : null);

  function appState() { try { return (typeof state !== 'undefined' && state) || window.state || null; } catch (_) { return window.state || null; } }
  function painelActual() {
    const s = appState();
    const role = s?.user?.role || '';
    if (role === 'SUPERADMIN' || s?.user?.is_superuser) return 'SUPER';
    try { if (typeof MAPA_PAINEIS !== 'undefined') return MAPA_PAINEIS[role] || ''; } catch (_) { /* sem mapa */ }
    return '';
  }
  function viewActual() { const s = appState(); return s?.currentView || ''; }
  function tituloDoMenu(view) {
    try {
      const lista = (typeof MENUS_POR_PAINEL !== 'undefined' && MENUS_POR_PAINEL[painelActual()]) || [];
      return lista.find((m) => m.id === view)?.titulo || '';
    } catch (_) { return ''; }
  }

  // Valor «vazio» = ainda não escolhido/preenchido.
  function vazio(el) {
    if (!el) return false;
    if (el.tagName === 'SELECT') return el.selectedIndex < 0 || el.value === '';
    if (el.type === 'checkbox') return !el.checked;
    if (el.type === 'radio') {
      const g = el.name ? document.querySelectorAll(`input[type="radio"][name="${CSS.escape(el.name)}"]`) : [el];
      return !Array.from(g).some((r) => r.checked);
    }
    if (el.type === 'file') return !(el.files && el.files.length);
    return String(el.value || '').trim() === '';
  }
  // Opções reais = escolhas possíveis (sem marcadores «-- Escolha --», «Todas», nem opções desactivadas).
  function opcoesReais(sel) {
    let n = 0;
    for (const o of sel.options) { if (!o.disabled && !TODAS.has(String(o.value).toUpperCase())) n++; }
    return n;
  }

  // Pedidos à API em curso: enquanto houver, uma lista vazia pode ainda estar a carregar (não é «sem dados»).
  const rede = { activos: 0, fim: 0 };
  if (typeof window.fetch === 'function' && !window.fetch.__sigeDep) {
    const original = window.fetch.bind(window);
    const envolvido = function () {
      rede.activos++;
      let p;
      try { p = original.apply(null, arguments); } catch (e) { rede.activos--; rede.fim = Date.now(); throw e; }
      const acabar = () => { rede.activos = Math.max(0, rede.activos - 1); rede.fim = Date.now(); };
      p.then(acabar, acabar);
      return p;
    };
    envolvido.__sigeDep = true;
    window.fetch = envolvido;
  }
  const marcas = new WeakMap(); // select → { visto, assinatura, mudou }
  function actualizarMarca(sel) {
    const agora = Date.now();
    const ass = sel.options.length + '|' + (sel.options[0]?.text || '') + '|' + (sel.options[sel.options.length - 1]?.text || '');
    let m = marcas.get(sel);
    if (!m) { m = { visto: agora, assinatura: ass, mudou: agora }; marcas.set(sel, m); }
    else if (m.assinatura !== ass) { m.assinatura = ass; m.mudou = agora; }
    return m;
  }
  // A lista só se diz «sem dados» quando está estável: nada a carregar e sem alterações recentes.
  function listaEstavel(sel) {
    const agora = Date.now();
    const m = actualizarMarca(sel);
    if (rede.activos > 0 || agora - rede.fim < 600) return false;
    if (document.querySelector('.btn-sige-buscar-ano:disabled')) return false;
    return agora - m.visto > 1200 && agora - m.mudou > 700;
  }

  // ---------------------------------------------------------------------------------------------
  // 4. Avaliação: um campo está livre ou bloqueado (e porquê)
  // ---------------------------------------------------------------------------------------------
  function entradaDe(el) {
    if (!el) return null;
    if (el.id && REGISTO[el.id]) return REGISTO[el.id];
    const porPadrao = entradaPorPadrao(el.id);
    if (porPadrao) return porPadrao;
    const attr = el.getAttribute && el.getAttribute('data-sige-depende');
    if (!attr) return null;
    const nomes = (el.getAttribute('data-sige-depende-nome') || '').split('|');
    return {
      depende: attr.split(',').map((s, i) => dep(s.trim(), (nomes[i] || 'o campo anterior').trim())),
      fonte: el.getAttribute('data-sige-fonte') || null,
      nome: null
    };
  }
  function fonteEfectiva(chave) {
    if (typeof chave === 'function') { try { chave = chave(); } catch (_) { chave = null; } }
    if (!chave) return null;
    const role = appState()?.user?.role;
    const k = role === 'PROFESSOR' && FONTE_DO_PROFESSOR[chave] ? FONTE_DO_PROFESSOR[chave] : chave;
    return FONTES[k] ? { chave: k, ...FONTES[k] } : null;
  }
  // «Para esta selecção» só faz sentido quando a lista é filtrada pelo campo-pai (turmas, disciplinas, alunos).
  function listaFiltradaPeloPai(fonte) {
    let k = fonte;
    if (typeof k === 'function') { try { k = k(); } catch (_) { k = null; } }
    return ['turmas', 'disciplinas', 'alunos'].includes(k);
  }
  function podeCadastrar(f) {
    const p = painelActual();
    if (p === 'SUPER') return true;
    if (!f.registam.includes(p)) return false;
    return !!tituloDoMenu(f.view);
  }
  // Não há nada para escolher: ou o utilizador pode cadastrar (indica onde), ou tem de aguardar quem cadastra.
  function semDados(campoEl, entrada, contexto) {
    const f = fonteEfectiva(entrada?.fonte);
    if (!f) return null;
    const pode = podeCadastrar(f);
    const aqui = viewActual() === f.view;
    const falta = f.verbo === 'atribuição'
      ? (contexto === 'selecao' ? `Não tem ${f.nome} para esta selecção.` : `Ainda não tem ${f.nome}.`)
      : (contexto === 'selecao' ? `Não há ${f.nome} para esta selecção.` : `Ainda não há ${f.nome}.`);
    let texto, accao = null;
    if (pode) {
      texto = `${falta} ${f.verbo === 'atribuição' ? 'Faça primeiro a atribuição' : 'Cadastre primeiro ' + f.plural}${aqui ? ' nesta página.' : '.'}`;
      if (!aqui) accao = { rotulo: 'Abrir ' + tituloDoMenu(f.view), view: f.view };
    } else {
      texto = `${falta} Aguarde ${f.verbo === 'atribuição' ? 'a atribuição' : 'o cadastro'} ${f.de} ${f.pela}.`;
    }
    return { tipo: pode ? 'cadastrar' : 'aguardar', campo: campoEl, alvo: campoEl, texto, accao, notificar: pode ? null : f.chave };
  }

  // Devolve null (livre) ou { tipo, campo, alvo, texto, accao }.
  function avaliar(el, fundo) {
    const entrada = entradaDe(el);
    if (!entrada || !ehCampo(el)) return null;
    fundo = fundo || { n: 0, vistos: new Set() };
    if (fundo.n > 10 || fundo.vistos.has(el)) return null; // protecção contra ciclos
    fundo.vistos.add(el); fundo.n++;

    for (const d of entrada.depende) {
      const pai = porId(d.id);
      if (!pai || pai === el) continue;                    // pai ausente: não se bloqueia por desconhecimento
      const bloqueioPai = avaliar(pai, fundo);             // a causa mais a montante vem primeiro
      if (bloqueioPai) return bloqueioPai;
      if (!vazio(pai)) continue;
      if (d.opcional) continue;
      if (pai.tagName === 'SELECT' && opcoesReais(pai) === 0) {
        if (!listaEstavel(pai)) return null;               // ainda a carregar: não bloquear
        const ep = entradaDe(pai);
        const sd = semDados(pai, ep && ep.fonte ? ep : entrada, ep && ep.fonte ? 'geral' : (listaFiltradaPeloPai(entrada.fonte) ? 'selecao' : 'geral'));
        if (sd) return sd;
      }
      const verbo = pai.tagName === 'SELECT' || pai.type === 'checkbox' || pai.type === 'radio' ? 'Seleccione' : 'Preencha';
      return { tipo: 'primeiro', campo: el, alvo: pai, texto: `${verbo} primeiro ${d.nome}.`, accao: null };
    }
    // Pais satisfeitos: o próprio campo não tem nada para escolher?
    if (el.tagName === 'SELECT' && entrada.fonte && opcoesReais(el) === 0 && listaEstavel(el)) {
      return semDados(el, entrada, entrada.depende.length && listaFiltradaPeloPai(entrada.fonte) ? 'selecao' : 'geral');
    }
    return null;
  }

  // ---------------------------------------------------------------------------------------------
  // 5. Reorientação: balão junto ao campo + destaque e foco no campo de que depende
  // ---------------------------------------------------------------------------------------------
  let balao = null, balaoTimer = null, balaoCampo = null, balaoQuando = 0;
  function fecharBalao() {
    if (balaoTimer) { clearTimeout(balaoTimer); balaoTimer = null; }
    if (balao) { balao.remove(); balao = null; }
    balaoCampo = null;
  }
  function destacar(alvo) {
    if (!alvo || !alvo.classList) return;
    alvo.classList.remove('sige-dep-destaque');
    void alvo.offsetWidth; // reinicia a animação
    alvo.classList.add('sige-dep-destaque');
    setTimeout(() => alvo.classList && alvo.classList.remove('sige-dep-destaque'), 2600);
    try {
      const r = alvo.getBoundingClientRect();
      if (r.top < 60 || r.bottom > (window.innerHeight || 700) - 40) alvo.scrollIntoView({ block: 'center', behavior: 'smooth' });
    } catch (_) { /* sem scroll */ }
    try { alvo.focus({ preventScroll: true }); } catch (_) { /* sem foco */ }
  }
  function mostrarBalao(ancora, b) {
    fecharBalao();
    const el = document.createElement('div');
    el.className = 'sige-dep-balao sige-dep-' + b.tipo;
    el.setAttribute('role', 'status');
    el.setAttribute('aria-live', 'polite');
    const ic = document.createElement('i');
    ic.className = 'bi ' + (b.tipo === 'aguardar' ? 'bi-hourglass-split' : b.tipo === 'cadastrar' ? 'bi-plus-circle' : 'bi-arrow-up-circle');
    ic.setAttribute('aria-hidden', 'true');
    const tx = document.createElement('span');
    tx.className = 'sige-dep-texto';
    tx.textContent = b.texto;
    el.appendChild(ic); el.appendChild(tx);
    if (b.accao && typeof window.navegarPara === 'function') {
      const bt = document.createElement('button');
      bt.type = 'button'; bt.className = 'sige-dep-botao'; bt.textContent = b.accao.rotulo;
      bt.addEventListener('click', (ev) => {
        ev.preventDefault();
        fecharBalao();
        try { if (typeof window.fecharModal === 'function') window.fecharModal(); } catch (_) { /* sem modal */ }
        window.navegarPara(b.accao.view);
      });
      el.appendChild(bt);
    }
    if (b.notificar && window.sigeAvisosSector) {
      const nt = document.createElement('button');
      nt.type = 'button'; nt.className = 'sige-dep-botao'; nt.textContent = 'Notificar';
      nt.setAttribute('data-sige-notificar', b.notificar);
      el.appendChild(nt);
    }
    document.body.appendChild(el);
    const r = (ancora || document.body).getBoundingClientRect();
    const largura = Math.min(340, (window.innerWidth || 360) - 16);
    el.style.width = 'max-content';
    el.style.maxWidth = largura + 'px';
    const larguraReal = el.offsetWidth || largura;
    let x = Math.max(8, Math.min(r.left, (window.innerWidth || 360) - larguraReal - 8));
    let y = r.bottom + 6;
    const alt = el.offsetHeight || 48;
    if (y + alt > (window.innerHeight || 700) - 8) y = Math.max(8, r.top - alt - 6);
    el.style.left = x + 'px'; el.style.top = y + 'px';
    balao = el;
    balaoTimer = setTimeout(fecharBalao, b.tipo === 'primeiro' ? 5000 : b.notificar ? 15000 : 8000);
  }
  function reorientar(campo, b) {
    const agora = Date.now();
    if (balaoCampo === campo && agora - balaoQuando < 350) return; // evita repetir no mesmo toque
    balaoCampo = campo; balaoQuando = agora;
    mostrarBalao(campo, b);
    if (b.tipo === 'primeiro') destacar(b.alvo);
    else if (b.alvo && b.alvo !== campo) destacar(b.alvo);
  }

  // API pública para outras partes do sistema (ex.: aviso do botão Buscar sem ano lectivo).
  function orientar(alvo, texto, opcoes) {
    const o = opcoes || {};
    const ancora = o.ancora || alvo;
    mostrarBalao(ancora, { tipo: o.tipo || 'primeiro', texto, accao: null });
    if (alvo) destacar(alvo);
  }

  // ---------------------------------------------------------------------------------------------
  // 6. Interceptação das interacções (captura, antes de qualquer outro código da página)
  // ---------------------------------------------------------------------------------------------
  const TECLAS_LIVRES = new Set(['Tab', 'Shift', 'Control', 'Alt', 'Meta', 'Escape', 'CapsLock', 'F5']);
  function campoDoEvento(e) {
    let t = e.target;
    if (!t || !t.closest) return null;
    const lab = t.closest('label[for]');
    if (lab && !ehCampo(t)) { const c = porId(lab.getAttribute('for')); if (c) return c; }
    const c = ehCampo(t) ? t : t.closest('select,input,textarea');
    return c || null;
  }
  function bloqueioDe(campo) {
    if (!campo || campo.dataset?.sigeDepLivre === '1') return null;
    try { return avaliar(campo); } catch (_) { return null; } // nunca deixar um erro nosso trancar o formulário
  }
  function interceptar(e) {
    if (e.type === 'keydown' && (TECLAS_LIVRES.has(e.key) || e.ctrlKey || e.metaKey || /^F\d+$/.test(e.key))) return;
    let campo = campoDoEvento(e);
    let b = null;
    if (campo && entradaDe(campo)) b = bloqueioDe(campo);
    // Campos desactivados pela própria página não geram eventos: acerta-se pelo ponto do toque.
    if (!b && e.type !== 'keydown' && typeof e.clientX === 'number') {
      for (const c of document.querySelectorAll('.sige-dep-bloqueado:disabled')) {
        const r = c.getBoundingClientRect();
        if (r.width && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) {
          const bb = bloqueioDe(c);
          if (bb) { campo = c; b = bb; break; }
        }
      }
    }
    if (!b) {
      if (balao && !(e.target.closest && e.target.closest('.sige-dep-balao'))) fecharBalao();
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'keydown' || e.type === 'pointerdown' || e.type === 'mousedown' || e.type === 'touchstart' || e.type === 'click') {
      reorientar(campo, b);
      agendar();
    }
  }
  ['pointerdown', 'mousedown', 'touchstart', 'click', 'keydown'].forEach((t) =>
    document.addEventListener(t, interceptar, { capture: true, passive: false }));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') fecharBalao(); }, true);
  window.addEventListener('scroll', () => { if (balao) fecharBalao(); }, true);
  window.addEventListener('resize', fecharBalao);

  // ---------------------------------------------------------------------------------------------
  // 7. Aspecto: campos bloqueados ficam esbatidos (e com dica ao passar o rato)
  // ---------------------------------------------------------------------------------------------
  let agendado = 0;
  function agendar() { if (agendado) return; agendado = setTimeout(refrescar, 160); }
  function refrescar() {
    agendado = 0;
    const ids = Object.keys(REGISTO);
    const extra = document.querySelectorAll('[data-sige-depende],' + PADROES.map((p) => p.seletor).join(','));
    const marcar = (el) => {
      if (!ehCampo(el)) return;
      if (el.tagName === 'SELECT') actualizarMarca(el); // regista quando o campo apareceu e quando a lista mudou
      let b = null;
      try { b = avaliar(el); } catch (_) { b = null; }
      const ja = el.classList.contains('sige-dep-bloqueado');
      if (b && !ja) {
        el.classList.add('sige-dep-bloqueado');
        el.setAttribute('aria-disabled', 'true');
        el.dataset.sigeDepTitulo = el.title || '';
      }
      if (b) el.title = b.texto;
      if (!b && ja) {
        el.classList.remove('sige-dep-bloqueado');
        el.removeAttribute('aria-disabled');
        if (el.dataset.sigeDepTitulo) el.title = el.dataset.sigeDepTitulo; else el.removeAttribute('title');
        delete el.dataset.sigeDepTitulo;
      }
    };
    for (const id of ids) { const el = porId(id); if (el) marcar(el); }
    extra.forEach(marcar);
  }
  const obs = new MutationObserver(agendar);
  function arrancar() {
    obs.observe(document.body, { childList: true, subtree: true });
    document.addEventListener('change', agendar, true);
    document.addEventListener('input', agendar, true);
    agendar();
    // Rede de segurança: as listas podem ficar estáveis sem nenhum evento (fim de um carregamento).
    setInterval(() => { if (!document.hidden) refrescar(); }, 2500);
  }
  if (document.body) arrancar(); else document.addEventListener('DOMContentLoaded', arrancar);

  window.SIGE_DEP = { REGISTO, FONTES, avaliar, orientar, refrescar, registar: reg, fecharBalao };
})();
