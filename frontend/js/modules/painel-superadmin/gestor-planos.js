/**
 * SIGEIMA - PAINEL-SUPERADMIN | Gestor de plano SaaS
 * Dados reais de /api/v1/saas-admin/pacotes. Os planos nunca são eliminados (regra do sistema):
 * em vez de apagar, o plano é desativado.
 */
(function () {
  'use strict';
  var planos = [];
  var catalogo = [];
  var ICONES = { exames: 'bi-journal-check', estatisticas: 'bi-bar-chart-line', rotina: 'bi-calendar-week', pedagogia: 'bi-mortarboard',
    comunicacao: 'bi-megaphone', material_escolar: 'bi-backpack', portal_aluno: 'bi-person-badge', exportacao: 'bi-file-earmark-excel',
    financas: 'bi-cash-stack', auditoria: 'bi-shield-check', ia_anti_ia: 'bi-robot', gateway: 'bi-chat-dots' };

  function esc(s) { return (typeof escapeHtml === 'function') ? escapeHtml(String(s == null ? '' : s)) : String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }
  function mts(v) { return Number(v || 0).toLocaleString('pt-PT', { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + ' MZN'; }
  function aviso(m, t) { if (typeof mostrarNotificacao === 'function') mostrarNotificacao(m, t || 'info'); else if (typeof mostrarToast === 'function') mostrarToast(m, t || 'info'); else alert(m); }

  async function carregar() {
    var lista = document.getElementById('gpLista'); if (!lista) return;
    lista.innerHTML = '<div class="col-12 text-center py-4"><span class="spinner-border spinner-border-sm text-warning me-2"></span>A carregar planos...</div>';
    try {
      var res = await apiFetch('/api/v1/saas-admin/pacotes');
      if (!res || !res.success) throw new Error((res && res.message) || 'Resposta inválida');
      planos = res.data || []; catalogo = res.catalogo || [];
      limitesDisponiveis = (planos[0] && planos[0].limites_disponiveis) || [];
      render();
    } catch (e) {
      lista.innerHTML = '<div class="col-12 text-center text-danger py-4"><i class="bi bi-exclamation-triangle-fill me-2"></i>Falha ao carregar planos (' + esc(e.message || 'erro') + '). <button class="btn btn-sm btn-outline-primary ms-2" onclick="carregarGestorPlanos()">Recarregar</button></div>';
    }
  }

  function render() {
    var q = (document.getElementById('gpPesquisa').value || '').toLowerCase().trim();
    var est = (document.querySelector('input[name="gpEstado"]:checked') || {}).value || 'todos';
    document.getElementById('gpTotalPlanos').textContent = planos.length;
    document.getElementById('gpTotalEscolas').textContent = planos.reduce(function (a, p) { return a + (p.total_escolas || 0); }, 0);
    var vis = planos.filter(function (p) {
      if (est === 'ativos' && !p.ativo) return false;
      if (est === 'inativos' && p.ativo) return false;
      return !q || (p.nome + ' ' + (p.descricao || '')).toLowerCase().indexOf(q) >= 0;
    });
    var vazio = document.getElementById('gpEstado');
    renderHero(vis);
    document.getElementById('gpLista').innerHTML = vis.map(cartao).join('');
    vazio.style.display = vis.length ? 'none' : '';
    vazio.textContent = planos.length ? 'Nenhum plano corresponde à pesquisa.' : 'Ainda não há planos definidos. Use «Novo plano» para criar o primeiro.';
  }

  // 1.500 / 22.500 (milhares com ponto, como na tabela de preços oficial)
  function fmt(n) {
    n = Number(n || 0);
    var s = (Math.round(n * 100) / 100).toFixed(2).replace(/\.00$/, '');
    var p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return p.join(',');
  }
  var SEM_LIMITE = 100000; // «sem limite» de alunos/professores (o campo do plano é um inteiro >= 1)
  var UNID = { aluno: { sg: 'aluno', pl: 'alunos', ativo: 'alunos activos' }, formando: { sg: 'formando', pl: 'formandos', ativo: 'formandos activos' } };
  var PER_ROT = { mensal: 'mensal', trimestral: 'trimestral', semestral: 'semestral', anual: 'anual' };
  var PER_SUF = { mensal: 'mês', trimestral: 'trimestre', semestral: 'semestre', anual: 'ano' };
  function faixa(e) { return e.ate == null ? fmt(e.de) + ' até ∞' : fmt(e.de) + ' a ' + fmt(e.ate); }
  function periodoActual() { return (document.querySelector('input[name="gpPeriodo"]:checked') || {}).value || 'mensal'; }

  // Painel-resumo: valor inicial por unidade e tarifas mínimas, tudo calculado dos planos reais com escalões.
  function renderHero(vis) {
    var el = document.getElementById('gpHero'); if (!el) return;
    var com = planos.filter(function (p) { return p.ativo && (p.tabela_escaloes || []).length; });
    if (!com.length) { el.style.display = 'none'; el.innerHTML = ''; return; }
    var porUnid = {}, per = periodoActual();
    com.forEach(function (p) {
      // Valores do período escolhido (mensal, trimestral, semestral ou anual), já com o desconto do plano.
      var u = p.unidade_escalao || 'aluno', t = p.tabela_escaloes;
      var ini = t[0].periodos[per].preco_unidade, fim = t[t.length - 1].periodos[per].preco_unidade;
      var g = porUnid[u] || (porUnid[u] = { ini: ini, fim: fim });
      g.ini = Math.min(g.ini, ini); g.fim = Math.min(g.fim, fim);
    });
    var cols = Object.keys(porUnid).map(function (u) {
      return '<div class="gp-hero-col"><h6>' + (u === 'formando' ? 'Centros de formação' : 'Escolas') + '</h6><b>' + fmt(porUnid[u].ini) + ' MZN</b><span>por ' + UNID[u].sg + ' activo por ' + PER_SUF[per] + '</span></div>';
    }).join('');
    var ate = Object.keys(porUnid).map(function (u) { return fmt(porUnid[u].fim) + ' MZN por ' + UNID[u].sg; }).join(' e ');
    el.innerHTML = '<div class="gp-hero-topo">' + cols + '</div><div class="gp-hero-faixa"><strong>O preço unitário diminui à medida que o número de utilizadores aumenta.</strong><small>Tarifas que podem chegar a ' + esc(ate) + '.</small></div>';
    el.style.display = '';
  }

  function cartaoEscaloes(p, per) {
    var u = UNID[p.unidade_escalao] || UNID.aluno, t = p.tabela_escaloes, id = esc(p.id);
    var laranja = p.unidade_escalao === 'formando';
    var ini = t[0].periodos[per].preco_unidade;
    var cab = per === 'mensal' ? ['Por ' + u.sg, 'Mínimo mensal'] : ['Por ' + u.sg + ' /' + PER_SUF[per], 'Mínimo ' + PER_ROT[per]];
    var linhas = t.map(function (e, i) {
      var x = e.periodos[per];
      return '<tr' + (i === t.length - 1 ? ' class="gp-ultimo"' : '') + '><td>' + faixa(e) + '</td><td>' + fmt(x.preco_unidade) + ' MZN</td><td>' + fmt(x.minimo) + ' MZN</td></tr>';
    }).join('');
    var d = (p.precos || {})[per] || {};
    var poupa = d.desconto_percentual > 0 ? '<span class="gp-meta"><i class="bi bi-piggy-bank"></i>Poupa ' + fmt(d.desconto_percentual) + '% no ' + PER_ROT[per] + '</span>' : '';
    var limites = '<span class="gp-meta"><i class="bi bi-people"></i>' + (p.limite_alunos >= SEM_LIMITE ? 'sem limite de ' + u.pl : 'até ' + fmt(p.limite_alunos) + ' ' + u.pl) + '</span><span class="gp-meta"><i class="bi bi-person-workspace"></i>' + (p.limite_professores >= SEM_LIMITE ? 'sem limite de professores' : 'até ' + fmt(p.limite_professores) + ' professores') + '</span>';
    var n = (p.funcionalidades || []).length;
    return '<div class="col-12 col-lg-6"><div class="gp-esc' + (laranja ? ' gp-tom-laranja' : '') + (p.ativo ? '' : ' gp-inactivo') + '">' +
      '<div class="gp-esc-topo"><div><div class="gp-esc-eyebrow">' + esc(((window.SIGE_CONFIG && window.SIGE_CONFIG.NOME_SISTEMA) || 'SIGEIMA') + ' ' + String(p.codigo).replace(/[-_]+/g, ' ')) +
        '<span class="gp-pilula">' + (p.ativo ? 'Activo' : 'Inactivo') + '</span>' + (p.recomendado ? '<span class="gp-pilula gp-rec"><i class="bi bi-star-fill me-1"></i>Recomendado</span>' : '') + '</div>' +
        '<h3 class="gp-esc-nome">' + esc(p.nome) + '</h3>' + (p.descricao ? '<p class="gp-esc-desc">' + esc(p.descricao) + '</p>' : '') + '</div>' +
        '<div class="gp-esc-inicial"><b>' + fmt(ini) + ' MZN</b><span>valor inicial por ' + u.sg + (per !== 'mensal' ? ' /' + PER_SUF[per] : '') + '</span></div></div>' +
      '<div class="gp-esc-corpo"><table class="gp-tab"><thead><tr><th>' + u.ativo.toUpperCase() + '</th><th>' + esc(cab[0]) + '</th><th>' + esc(cab[1]) + '</th></tr></thead><tbody>' + linhas + '</tbody></table>' +
        '<div class="gp-esc-nota">Mensalidade = o maior valor entre a tarifa do escalão × ' + u.ativo + ' e o mínimo.</div></div>' +
      '<div class="gp-esc-rodape"><div class="gp-esc-meta">' + limites + poupa + '<span class="gp-meta"><i class="bi bi-check2-circle"></i>' + n + ' recurso(s)</span><span class="gp-meta"><i class="bi bi-buildings"></i>' + (p.total_escolas || 0) + ' escola(s)</span></div>' +
        '<button class="btn gp-btn-simular" onclick="gpSimular(\'' + id + '\')"><i class="bi bi-calculator me-2"></i>Calcular para ' + (laranja ? 'o centro' : 'a escola') + '</button>' +
        '<div class="gp-esc-accoes">' +
          '<button class="btn gp-btn-verde" onclick="gpEditar(\'' + id + '\')"><i class="bi bi-pencil"></i> Editar</button>' +
          '<button class="btn gp-btn-azul" onclick="gpPermissoes(\'' + id + '\')"><i class="bi bi-shield-lock"></i> Permissões</button>' +
          '<button class="btn ' + (p.ativo ? 'gp-btn-ambar' : 'gp-btn-activar') + '" onclick="gpAlternar(\'' + id + '\')"><i class="bi ' + (p.ativo ? 'bi-pause-circle' : 'bi-play-circle') + '"></i> ' + (p.ativo ? 'Desactivar' : 'Activar') + '</button>' +
          '<button class="btn gp-btn-vermelho" onclick="gpEliminar(\'' + id + '\')"><i class="bi bi-trash"></i> Eliminar</button>' +
        '</div></div></div></div>';
  }

  function cartao(p) {
    var per = periodoActual();
    if ((p.tabela_escaloes || []).length) return cartaoEscaloes(p, per);
    var pr = (p.precos || {})[per] || { preco: p.preco_mensal, meses: 1, desconto_percentual: 0, preco_mensal_equivalente: p.preco_mensal };
    var SUF = { mensal: '/mês', trimestral: '/trimestre', semestral: '/semestre', anual: '/ano' };
    var incl = p.funcionalidades || [];
    var id = esc(p.id);
    var quadro = function (n, rotulo) { return '<div class="gp-quadro"><b>' + Number(n).toLocaleString('pt-PT') + '</b><span>' + esc(rotulo) + '</span></div>'; };
    var limites = quadro(p.limite_alunos, 'alunos') + quadro(p.limite_professores, 'professores') +
      (p.limites || []).map(function (l) { return quadro(l.valor, String(l.rotulo).toLowerCase()); }).join('');
    var perms = catalogo.filter(function (c) { return incl.indexOf(c.chave) >= 0; }).map(function (c) {
      return '<div class="gp-recurso"><i class="bi bi-check-circle-fill"></i><span>' + esc(c.rotulo) + '</span></div>';
    }).join('');
    var desc = pr.desconto_percentual > 0 ? ' <span class="badge rounded-pill" style="background:#d5f0e3;color:#0c6850">poupa ' + Number(pr.desconto_percentual).toLocaleString('pt-PT') + '%</span>' : '';
    var equivale = per !== 'mensal' ? '<div class="gp-equivale">equivale a <strong>' + mts(pr.preco_mensal_equivalente) + '</strong>/mês' + desc + '</div>' : '';
    return '<div class="col-12 col-md-6 col-xl-4"><div class="gp-cartao' + (p.recomendado ? ' gp-recomendado' : '') + (p.ativo ? '' : ' gp-inactivo') + '">' +
      '<div class="gp-topo"><div class="gp-linha-topo"><span class="gp-pilula">' + (p.ativo ? 'Activo' : 'Inactivo') + '</span>' +
        (p.recomendado ? '<span class="gp-pilula gp-rec"><i class="bi bi-star-fill me-1"></i>Recomendado</span>' : '') +
        '<span class="gp-codigo ms-auto">' + esc(p.codigo) + '</span></div>' +
        '<div class="gp-nome">' + esc(p.nome) + '</div>' +
        (p.descricao ? '<p class="gp-desc">' + esc(p.descricao) + '</p>' : '') + '</div>' +
      '<div class="gp-conteudo">' +
        '<div class="gp-caixa-preco"><div class="gp-preco">' + mts(pr.preco).replace(' MZN', '') + ' <small>MZN' + SUF[per] + '</small></div>' + equivale + '</div>' +
        '<div class="gp-titulo-sec">Limites</div><div class="gp-grelha">' + limites + '</div>' +
        '<div class="gp-titulo-sec">Recursos inclusos</div>' +
        (perms ? '<div class="gp-recursos">' + perms + '</div>' : '<div class="gp-vazio">Núcleo oficial do MEC</div>') +
      '</div>' +
      '<div class="gp-rodape"><div class="gp-escolas"><i class="bi bi-buildings"></i>' + (p.total_escolas || 0) + ' escola(s) neste plano</div>' +
        '<div class="gp-accoes">' +
        '<button class="btn gp-btn-verde" onclick="gpEditar(\'' + id + '\')"><i class="bi bi-pencil me-1"></i>Editar</button>' +
        '<button class="btn gp-btn-azul" onclick="gpPermissoes(\'' + id + '\')"><i class="bi bi-shield-lock me-1"></i>Permissões</button>' +
        '<button class="btn ' + (p.ativo ? 'gp-btn-ambar' : 'gp-btn-activar') + '" onclick="gpAlternar(\'' + id + '\')"><i class="bi ' + (p.ativo ? 'bi-pause-circle' : 'bi-play-circle') + ' me-1"></i>' + (p.ativo ? 'Desactivar' : 'Activar') + '</button>' +
        '<button class="btn gp-btn-vermelho" onclick="gpEliminar(\'' + id + '\')"><i class="bi bi-trash me-1"></i>Eliminar</button>' +
        '</div></div>' +
      '</div></div>';
  }
  // Sugestões de permissões (iguais aos pacotes de origem do sistema).
  var SUGESTOES = {
    essencial: [],
    pedagogico: ['exames', 'estatisticas', 'rotina', 'pedagogia', 'comunicacao', 'material_escolar', 'portal_aluno', 'exportacao',
      'folha_resposta', 'correcao_provas', 'mapas_estatistica', 'documentos_pdf', 'importacao', 'perfis_departamento', 'app_movel',
      'painel_pedagogico', 'painel_professor', 'painel_secretaria'],
    completo: null // null = todas
  };
  function contarFuncs() {
    var n = document.querySelectorAll('.gp-func:checked').length;
    var el = document.getElementById('gpContaPerm'); if (el) el.textContent = n + '/' + catalogo.length;
  }
  function montarFuncs(sel) {
    document.getElementById('gpFuncionalidades').innerHTML = catalogo.map(function (c) {
      return '<div class="form-check form-switch py-1 border-bottom"><input class="form-check-input gp-func" type="checkbox" role="switch" id="gpf_' + esc(c.chave) + '" value="' + esc(c.chave) + '"' + (sel.indexOf(c.chave) >= 0 ? ' checked' : '') + ' onchange="gpContarFuncs()">' +
        '<label class="form-check-label" for="gpf_' + esc(c.chave) + '"><span class="fw-semibold small">' + esc(c.rotulo) + '</span><span class="d-block small text-muted">' + esc(c.descricao || '') + '</span></label></div>';
    }).join('');
    contarFuncs();
  }
  window.gpContarFuncs = contarFuncs;
  var limitesDisponiveis = [];
  function linhaLimite(l) {
    l = l || {};
    var opcoes = limitesDisponiveis.map(function (d) { return '<option value="' + esc(d.chave) + '"' + (d.chave === l.chave ? ' selected' : '') + '>' + esc(d.rotulo) + '</option>'; }).join('');
    return '<div class="row g-1 mb-1 gp-limite align-items-center">' +
      '<div class="col-6"><select class="form-select form-select-sm gpl-chave">' + opcoes + '</select></div>' +
      '<div class="col-5"><input type="number" min="1" class="form-control form-control-sm gpl-valor" placeholder="Limite máximo" value="' + esc(l.valor == null ? '' : l.valor) + '"></div>' +
      '<div class="col-1 text-end"><button type="button" class="btn btn-sm btn-outline-danger" title="Remover" onclick="this.closest(\'.gp-limite\').remove()"><i class="bi bi-x-lg"></i></button></div></div>';
  }
  function montarLimites(lista) { document.getElementById('gpLimites').innerHTML = (lista || []).map(linhaLimite).join(''); }
  function lerLimites() {
    return Array.prototype.map.call(document.querySelectorAll('#gpLimites .gp-limite'), function (r) {
      return { chave: r.querySelector('.gpl-chave').value, valor: r.querySelector('.gpl-valor').value };
    });
  }
  window.gpAddLimite = function () {
    var usados = lerLimites().map(function (l) { return l.chave; });
    var livre = limitesDisponiveis.filter(function (d) { return usados.indexOf(d.chave) < 0; })[0];
    if (!livre) return aviso('Todos os limites disponíveis já estão neste plano.', 'info');
    document.getElementById('gpLimites').insertAdjacentHTML('beforeend', linhaLimite({ chave: livre.chave }));
  };  window.gpMarcarFuncs = function (marcar) {
    document.querySelectorAll('.gp-func').forEach(function (e) { e.checked = marcar; }); contarFuncs();
  };
  window.gpSugestao = function (nome) {
    var lista = SUGESTOES[nome];
    var chaves = catalogo.map(function (c) { return c.chave; });
    document.querySelectorAll('.gp-func').forEach(function (e) { e.checked = lista === null ? true : lista.indexOf(e.value) >= 0 && chaves.indexOf(e.value) >= 0; });
    contarFuncs();
  };
  function erroForm(msg) { var e = document.getElementById('gpErro'); if (!e) return; e.textContent = msg || ''; e.style.display = msg ? '' : 'none'; }  function abrir() { erroForm(''); bootstrap.Modal.getOrCreateInstance(document.getElementById('gpModal')).show(); }
  function v(id) { return document.getElementById(id).value; }

  // ---- Editor de escalões (estado local; «de» é sempre calculado a partir do fim do escalão anterior) ----
  var escEd = [];
  function escLer() {
    // Só as linhas de dados: a linha de cabeçalho (gp-ed-cab) tem a mesma grelha mas não tem campos.
    var linhas = document.querySelectorAll('#gpEscaloes .gp-ed-linha:not(.gp-ed-cab)');
    Array.prototype.forEach.call(linhas, function (r, i) {
      if (!escEd[i]) return;
      var ate = r.querySelector('.gpe-ate'), preco = r.querySelector('.gpe-preco'), min = r.querySelector('.gpe-min');
      if (!preco || !min) return;
      escEd[i].ate = ate ? ate.value : '';
      escEd[i].preco_unidade = preco.value;
      escEd[i].minimo_mensal = min.value;
    });
  }
  function escRender() {
    var u = UNID[v('gpUnidade')] || UNID.aluno, de = 1;
    var tit = document.getElementById('gpEscTitulo'); if (tit) tit.textContent = 'Escalões de volume (preço por ' + u.sg + ')';
    var rotA = document.getElementById('gpLimAlunosRot'); if (rotA) rotA.textContent = 'Máx. ' + u.pl;
    var cabEd = escEd.length ? '<div class="gp-ed-linha gp-ed-cab small fw-semibold text-muted text-uppercase"><div>Início</div><div>Fim</div><div>Preço por ' + u.sg + '</div><div>Mínimo mensal</div><div></div></div>' : '';
    document.getElementById('gpEscaloes').innerHTML = cabEd + escEd.map(function (e, i) {
      var ultimo = i === escEd.length - 1;
      var html = '<div class="gp-ed-linha"><div class="gp-ed-de">' + fmt(de) + (ultimo ? ' <span class="gp-ed-ou">até ∞</span>' : ' a') + '</div>' +
        (ultimo ? '<div class="gp-ed-ou">' + esc(u.ativo) + '</div>' : '<input type="number" min="' + de + '" class="form-control form-control-sm gpe-ate" onchange="gpEscRender()" placeholder="Até" value="' + esc(e.ate == null ? '' : e.ate) + '">') +
        '<input type="number" min="0" step="0.01" class="form-control form-control-sm gpe-preco" placeholder="Preço por ' + u.sg + '" value="' + esc(e.preco_unidade == null ? '' : e.preco_unidade) + '">' +
        '<input type="number" min="0" step="0.01" class="form-control form-control-sm gpe-min" placeholder="Mínimo mensal" value="' + esc(e.minimo_mensal == null ? '' : e.minimo_mensal) + '">' +
        '<button type="button" class="btn btn-sm btn-outline-danger"' + (ultimo ? '' : ' disabled') + ' title="' + (ultimo ? 'Remover o último escalão' : 'Só se remove o último') + '" onclick="gpEscRemover()"><i class="bi bi-x-lg"></i></button></div>';
      de = e.ate === '' || e.ate == null ? de : Number(e.ate) + 1;
      return html;
    }).join('') || '<div class="gp-vazio">Sem escalões: o plano usa o preço mensal fixo.</div>';
  }
  window.gpEscRender = function () { escLer(); escRender(); };
  window.gpEscAdd = function () {
    escLer();
    var ult = escEd[escEd.length - 1];
    if (ult && (ult.ate === '' || ult.ate == null)) {
      // O escalão que deixa de ser o último precisa de um fim: o utilizador preenche-o a seguir.
      escEd.push({ ate: null, preco_unidade: '', minimo_mensal: '' }); escRender();
      var campos = document.querySelectorAll('#gpEscaloes .gpe-ate'); if (campos.length) campos[campos.length - 1].focus();
      return;
    }
    escEd.push({ ate: null, preco_unidade: '', minimo_mensal: '' }); escRender();
  };
  window.gpEscRemover = function () { escLer(); escEd.pop(); if (escEd.length) escEd[escEd.length - 1].ate = null; escRender(); };
  function escValidar() {
    escLer();
    var de = 1;
    if (!escEd.length) return 'Defina pelo menos um escalão de preço (use «Novo escalão»).';
    for (var i = 0; i < escEd.length; i++) {
      var e = escEd[i], ultimo = i === escEd.length - 1;
      if (e.preco_unidade === '' || e.minimo_mensal === '' || Number(e.preco_unidade) < 0 || Number(e.minimo_mensal) < 0) return 'Escalão ' + (i + 1) + ': indique o preço por unidade e o mínimo mensal (valores iguais ou superiores a 0).';
      if (!ultimo) {
        if (e.ate === '' || e.ate == null || !(Number(e.ate) >= de)) return 'Escalão ' + (i + 1) + ': o fim deve ser um número igual ou superior a ' + de + '.';
        de = Number(e.ate) + 1;
      }
    }
    return '';
  }
  function escPreparar() {
    var de = 1;
    return escEd.map(function (e, i) {
      var ultimo = i === escEd.length - 1, ate = ultimo ? null : Number(e.ate);
      var o = { de: de, ate: ate, preco_unidade: Number(e.preco_unidade), minimo_mensal: Number(e.minimo_mensal) };
      de = ate == null ? de : ate + 1; return o;
    });
  }

  window.carregarGestorPlanos = carregar;
  window.gpRender = render;
  window.gpNovoPlano = function () {
    document.getElementById('gpModalTitulo').textContent = 'Novo plano';
    ['gpId', 'gpNome', 'gpCodigo', 'gpDescricao'].forEach(function (i) { document.getElementById(i).value = ''; });
    document.getElementById('gpCodigo').disabled = false;
    document.getElementById('gpPreco').value = 0; document.getElementById('gpLimAlunos').value = ''; document.getElementById('gpLimProf').value = '';
    document.getElementById('gpDescTri').value = 0; document.getElementById('gpDescSem').value = 0; document.getElementById('gpDescAnu').value = 0;
    document.getElementById('gpRecomendado').checked = false;
    document.getElementById('gpUnidade').value = 'aluno'; escEd = [{ ate: null, preco_unidade: '', minimo_mensal: '' }]; escRender();
    montarLimites([]); montarFuncs([]); abrir();
  };
  window.gpEditar = function (id) {
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    var d = p.descontos || {};
    document.getElementById('gpModalTitulo').textContent = 'Editar plano ' + p.nome;
    document.getElementById('gpId').value = p.id; document.getElementById('gpNome').value = p.nome;
    document.getElementById('gpCodigo').value = p.codigo; document.getElementById('gpCodigo').disabled = true;
    document.getElementById('gpDescricao').value = p.descricao || ''; document.getElementById('gpPreco').value = p.preco_mensal;
    document.getElementById('gpLimAlunos').value = p.limite_alunos >= SEM_LIMITE ? '' : p.limite_alunos; document.getElementById('gpLimProf').value = p.limite_professores >= SEM_LIMITE ? '' : p.limite_professores;
    document.getElementById('gpDescTri').value = d.trimestral || 0; document.getElementById('gpDescSem').value = d.semestral || 0; document.getElementById('gpDescAnu').value = d.anual || 0;
    document.getElementById('gpRecomendado').checked = !!p.recomendado;
    document.getElementById('gpUnidade').value = p.unidade_escalao || 'aluno';
    escEd = (p.escaloes || []).map(function (e) { return { ate: e.ate, preco_unidade: e.preco_unidade, minimo_mensal: e.minimo_mensal }; }); escRender();
    montarLimites(p.limites || []); montarFuncs(p.funcionalidades || []); abrir();
  };
  window.gpGuardar = async function () {
    var id = v('gpId');
    var nome = v('gpNome').trim();
    // Limites vazios = sem limite (valor alto interno); o preço mensal de referência é o mínimo do 1.º escalão.
    var la = v('gpLimAlunos') === '' ? SEM_LIMITE : parseInt(v('gpLimAlunos'), 10), lp = v('gpLimProf') === '' ? SEM_LIMITE : parseInt(v('gpLimProf'), 10);
    var dt = Number(v('gpDescTri') || 0), ds = Number(v('gpDescSem') || 0), da = Number(v('gpDescAnu') || 0);
    if (!nome) return erroForm('Indique o nome do plano.');
    if (!(la >= 1) || !(lp >= 1)) return erroForm('Os limites de alunos e de professores, quando indicados, devem ser pelo menos 1.');
    if ([dt, ds, da].some(function (d) { return !isFinite(d) || d < 0 || d > 90; })) return erroForm('Os descontos devem estar entre 0 e 90%.');
    var duplicado = planos.some(function (p) { return p.id !== id && p.nome.trim().toLowerCase() === nome.toLowerCase(); });
    if (duplicado) return erroForm('Já existe um plano com este nome.');
    var limites = lerLimites();
    if (limites.some(function (l) { return l.valor === '' || !(Number(l.valor) >= 1); })) return erroForm('Cada limite adicional precisa de um valor igual ou superior a 1.');
    if (new Set(limites.map(function (l) { return l.chave; })).size !== limites.length) return erroForm('Há limites repetidos: cada item só pode ter um limite.');
    var erroEsc = escValidar(); if (erroEsc) return erroForm(erroEsc);
    var escaloes = escPreparar();
    var corpo = {
      escaloes: escaloes, unidade_escalao: v('gpUnidade'),
      limites: limites, nome: nome, descricao: v('gpDescricao').trim(), preco_mensal: escaloes[0].minimo_mensal,
      limite_alunos: la, limite_professores: lp,
      descontos: { mensal: 0, trimestral: dt, semestral: ds, anual: da },
      recomendado: document.getElementById('gpRecomendado').checked,
      funcionalidades: Array.prototype.map.call(document.querySelectorAll('.gp-func:checked'), function (e) { return e.value; })
    };
    if (!id) {
      corpo.codigo = v('gpCodigo').trim().toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '');
      if (!corpo.codigo) return erroForm('Indique o código do plano (letras e números, sem espaços).');
      if (planos.some(function (p) { return p.codigo === corpo.codigo; })) return erroForm('Já existe um plano com este código.');
    } else {
      var atual = planos.filter(function (p) { return p.id === id; })[0];
      var perdidas = atual ? (atual.funcionalidades || []).filter(function (k) { return corpo.funcionalidades.indexOf(k) < 0; }) : [];
      if (perdidas.length && atual.total_escolas > 0 &&
          !confirm('Vai bloquear ' + perdidas.length + ' permissão(ões) para ' + atual.total_escolas + ' escola(s) deste plano. Continuar?')) return;
    }
    var btn = document.getElementById('gpBtnGuardar'); erroForm('');
    if (btn) { btn.disabled = true; btn.textContent = 'A guardar...'; }
    try {
      var res = await apiFetch(id ? '/api/v1/saas-admin/pacotes/' + id : '/api/v1/saas-admin/pacotes', { method: id ? 'PATCH' : 'POST', body: JSON.stringify(corpo) });
      if (!res || !res.success) throw new Error((res && res.message) || 'Não foi possível guardar.');
      bootstrap.Modal.getOrCreateInstance(document.getElementById('gpModal')).hide();
      aviso('Plano guardado.', 'success'); carregar();
    } catch (e) {
      erroForm(e.message || 'Erro ao guardar o plano.');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = 'Guardar plano'; }
    }
  };  // Exportação apenas em PDF e Excel (os planos visíveis, segundo a pesquisa e o filtro activos).
  window.gpExportar = async function (formato) {
    var q = (document.getElementById('gpPesquisa').value || '').toLowerCase().trim();
    var est = (document.querySelector('input[name="gpEstado"]:checked') || {}).value || 'todos';
    var vis = planos.filter(function (p) {
      if (est === 'ativos' && !p.ativo) return false;
      if (est === 'inativos' && p.ativo) return false;
      return !q || (p.nome + ' ' + (p.descricao || '')).toLowerCase().indexOf(q) >= 0;
    });
    if (!vis.length) return aviso('Não há planos para exportar.', 'warning');
    var rot = {}; catalogo.forEach(function (c) { rot[c.chave] = c.rotulo; });
    var cabecalhos = ['Plano', 'Estado', 'Escalões (activos: por unidade · mínimo mensal, MZN)', 'Máx. alunos', 'Máx. professores', 'Escolas', 'Permissões & recursos inclusos'];
    var linhas = vis.map(function (p) {
      var escTxt = (p.escaloes || []).map(function (e) { return faixa(e) + ': ' + fmt(e.preco_unidade) + ' · ' + fmt(e.minimo_mensal); }).join('; ') || ('Preço fixo ' + fmt(p.preco_mensal));
      var sl = function (n) { return n >= SEM_LIMITE ? 'Sem limite' : n; };
      return [p.nome, p.ativo ? 'Ativo' : 'Inativo', escTxt, sl(p.limite_alunos), sl(p.limite_professores), p.total_escolas || 0,
        (p.funcionalidades || []).map(function (k) { return rot[k] || k; }).join('; ') || 'Núcleo oficial do MEC'];
    });
    var base = { titulo: 'Gestor de Planos SaaS', subtitulo: 'Planos de pagamento do SIGEIMA (valores em Meticais)', cabecalhos: cabecalhos, linhas: linhas, orientacao: 'landscape' };
    try {
      if (formato === 'pdf') await window.SigeExport.exportarPdf(Object.assign({ nomeFicheiro: 'Gestor_de_Planos_SaaS.pdf' }, base));
      else await window.SigeExport.exportarExcel(Object.assign({ nomeFicheiro: 'Gestor_de_Planos_SaaS.xlsx' }, base));
    } catch (e) { aviso(e.message || 'Não foi possível exportar.', 'danger'); }
  };
  // ---- Simulador: alunos activos lidos do sistema; número manual só quando a escola ainda não tem alunos activos ----
  var simTemporizador = null, simUltimo = null, escolasCarregadas = false;
  async function carregarEscolasSim() {
    if (escolasCarregadas) return;
    try {
      var res = await apiFetch('/api/v1/saas-admin/escolas-opcoes');
      if (res && res.success && Array.isArray(res.data)) {
        document.getElementById('gpSimEscola').insertAdjacentHTML('beforeend', res.data.map(function (e) {
          return '<option value="' + esc(e.id) + '">' + esc(e.codigo ? e.codigo + ' — ' : '') + esc(e.nome) + '</option>';
        }).join(''));
        escolasCarregadas = true;
      }
    } catch (e) { /* o simulador continua a funcionar com o número manual */ }
  }
  window.gpSimular = function (id) {
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    var u = UNID[p.unidade_escalao] || UNID.aluno;
    document.getElementById('gpSimId').value = id;
    document.getElementById('gpSimTitulo').textContent = 'Calcule a mensalidade · ' + p.nome;
    document.getElementById('gpSimRotulo').textContent = 'Número de ' + u.ativo;
    document.getElementById('gpSimEscola').value = '';
    var campo = document.getElementById('gpSimAlunos'); campo.value = ''; campo.readOnly = false;
    document.getElementById('gpSimAjuda').textContent = 'Escolha a instituição para ler automaticamente os ' + u.ativo + ' do sistema, ou indique o número à mão.';
    document.getElementById('gpSimHorizonte').value = periodoActual();
    document.getElementById('gpSimRes').innerHTML = ''; simUltimo = null; gpSimPintar();
    carregarEscolasSim();
    bootstrap.Modal.getOrCreateInstance(document.getElementById('gpModalSim')).show();
  };
  window.gpSimEscolaMudou = function () { var c = document.getElementById('gpSimAlunos'); c.value = ''; c.readOnly = false; calcularSim(); };
  window.gpSimAgendar = function () { clearTimeout(simTemporizador); simTemporizador = setTimeout(calcularSim, 250); };
  async function calcularSim() {
    var id = v('gpSimId'), escola = v('gpSimEscola'), manual = v('gpSimAlunos');
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    var u = UNID[p.unidade_escalao] || UNID.aluno;
    if (!escola && manual === '') { document.getElementById('gpSimRes').innerHTML = ''; simUltimo = null; gpSimPintar(); return; }
    var q = [];
    if (escola) q.push('escola=' + encodeURIComponent(escola));
    if (manual !== '' && !document.getElementById('gpSimAlunos').readOnly) q.push('alunos=' + encodeURIComponent(manual));
    try {
      var res = await apiFetch('/api/v1/saas-admin/pacotes/' + id + '/simular/?' + q.join('&'));
      if (!res || !res.success) throw new Error((res && res.message) || 'Não foi possível calcular.');
      var d = res.data, campo = document.getElementById('gpSimAlunos'), ajuda = document.getElementById('gpSimAjuda');
      simUltimo = d;
      if (d.origem === 'automatico') {
        campo.value = d.alunos; campo.readOnly = true;
        ajuda.innerHTML = '<i class="bi bi-lightning-charge-fill text-success me-1"></i>Lido automaticamente do sistema: <strong>' + fmt(d.alunos_activos_sistema) + '</strong> ' + u.ativo + ' em ' + esc(d.escola) + '. Havendo ' + u.ativo + ' no sistema, o cálculo é sempre automático.';
      } else if (escola) {
        campo.readOnly = false;
        ajuda.textContent = 'Esta instituição ainda não tem ' + u.ativo + ' no sistema: indique o número à mão para simular.';
      } else { campo.readOnly = false; ajuda.textContent = 'Número indicado à mão (sem instituição escolhida).'; }
      gpSimPintar();
    } catch (e) { document.getElementById('gpSimRes').innerHTML = '<div class="text-danger small">' + esc(e.message || 'Erro ao calcular.') + '</div>'; simUltimo = null; }
  }
  window.gpSimPintar = function () {
    var res = document.getElementById('gpSimRes'), orc = document.getElementById('gpSimOrcValor');
    var d = simUltimo, per = v('gpSimHorizonte') || 'mensal';
    var p = planos.filter(function (x) { return x.id === v('gpSimId'); })[0];
    if (!d || !p) { res.innerHTML = ''; orc.textContent = '—'; return; }
    var u = UNID[p.unidade_escalao] || UNID.aluno;
    var e = d.escalao;
    res.innerHTML = '<div class="gp-resumo">' +
      '<div><small>Escalão</small><b>' + faixa(e) + ' ' + u.pl + '</b></div>' +
      '<div><small>Tarifa por pessoa</small><b>' + fmt(e.preco_unidade) + ' MZN</b></div>' +
      '<div><small>Mínimo mensal</small><b>' + fmt(e.minimo_mensal) + ' MZN</b></div>' +
      '<div class="gp-prevista"><small>Mensalidade prevista</small><b>' + fmt(d.mensal) + ' MZN</b></div>' +
      '<div><small>Acesso</small><b>' + esc(p.nome) + '</b></div></div>' +
      '<div class="gp-explica">' + (d.aplicado_minimo
        ? 'Aplica-se o mínimo mensal: ' + fmt(d.alunos) + ' ' + u.pl + ' × ' + fmt(e.preco_unidade) + ' MZN = ' + fmt(d.alunos * e.preco_unidade) + ' MZN, abaixo do mínimo.'
        : 'O valor resulta de ' + fmt(d.alunos) + ' ' + u.pl + ' multiplicados por ' + fmt(e.preco_unidade) + ' MZN.') + '</div>';
    var meses = d.periodos[per].meses;
    orc.textContent = fmt(d.periodos[per].total) + ' MZN para ' + meses + (meses === 1 ? ' mês' : ' meses');
  };

  // Janela única de permissões do plano: um interruptor por permissão (Ativa / Bloqueada), decidido pelo SuperAdmin.
  window.gpPermissoes = function (id) {
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    document.getElementById('gpPermId').value = p.id;
    document.getElementById('gpPermTitulo').textContent = 'Permissões do plano ' + p.nome;
    document.getElementById('gpPermAviso').textContent = p.total_escolas ? ('Afecta ' + p.total_escolas + ' escola(s) deste plano, logo após guardar.') : 'Nenhuma escola usa este plano de momento.';
    var sel = p.funcionalidades || [];
    document.getElementById('gpPermLista').innerHTML = catalogo.map(function (c) {
      return '<div class="form-check form-switch py-1 border-bottom"><input class="form-check-input gp-perm" type="checkbox" role="switch" id="gpp_' + esc(c.chave) + '" value="' + esc(c.chave) + '"' + (sel.indexOf(c.chave) >= 0 ? ' checked' : '') + '>' +
        '<label class="form-check-label" for="gpp_' + esc(c.chave) + '"><span class="fw-semibold">' + esc(c.rotulo) + '</span><span class="d-block small text-muted">' + esc(c.descricao || '') + '</span></label></div>';
    }).join('');
    bootstrap.Modal.getOrCreateInstance(document.getElementById('gpModalPerm')).show();
  };
  window.gpPermissoesTodas = function (marcar) {
    document.querySelectorAll('.gp-perm').forEach(function (e) { e.checked = marcar; });
  };
  window.gpPermissoesGuardar = async function () {
    var id = v('gpPermId');
    var lista = Array.prototype.map.call(document.querySelectorAll('.gp-perm:checked'), function (e) { return e.value; });
    try {
      var res = await apiFetch('/api/v1/saas-admin/pacotes/' + id, { method: 'PATCH', body: JSON.stringify({ funcionalidades: lista }) });
      if (!res || !res.success) throw new Error((res && res.message) || 'Não foi possível guardar.');
      bootstrap.Modal.getOrCreateInstance(document.getElementById('gpModalPerm')).hide();
      aviso('Permissões do plano actualizadas.', 'success'); carregar();
    } catch (e) { aviso(e.message || 'Erro ao guardar as permissões.', 'danger'); }
  };  window.gpEliminar = async function (id) {
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    if (p.total_escolas > 0) return aviso('O plano «' + p.nome + '» é usado por ' + p.total_escolas + ' escola(s). Mude-as para outro plano antes de eliminar, ou desative o plano.', 'warning');
    if (!confirm('Eliminar o plano «' + p.nome + '»? Esta acção não pode ser desfeita.')) return;
    try {
      var res = await apiFetch('/api/v1/saas-admin/pacotes/' + id, { method: 'DELETE' });
      if (!res || !res.success) throw new Error((res && res.message) || 'Não foi possível eliminar.');
      aviso('Plano eliminado.', 'success'); carregar();
    } catch (e) { aviso(e.message || 'Erro ao eliminar o plano.', 'danger'); }
  };  window.gpAlternar = async function (id) {
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    var acao = p.ativo ? 'desactivar' : 'activar';
    if (p.ativo && p.total_escolas > 0 && !confirm('O plano «' + p.nome + '» tem ' + p.total_escolas + ' escola(s). Desactivar impede novas atribuições. Continuar?')) return;
    if (!p.ativo || p.total_escolas === 0) { if (!confirm('Pretende ' + acao + ' o plano «' + p.nome + '»?')) return; }
    try {
      var res = await apiFetch('/api/v1/saas-admin/pacotes/' + id, { method: 'PATCH', body: JSON.stringify({ ativo: !p.ativo }) });
      if (!res || !res.success) throw new Error((res && res.message) || 'Falhou.');
      carregar();
    } catch (e) { aviso(e.message || 'Erro.', 'danger'); }
  };

  if (document.getElementById('view-gestor-planos')) carregar();
})();
