/**
 * SIGE - PAINEL-SUPERADMIN | Gestor de plano SaaS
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
  function mts(v) { return Number(v || 0).toLocaleString('pt-PT', { minimumFractionDigits: 0, maximumFractionDigits: 2 }) + ' Mts'; }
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
    document.getElementById('gpLista').innerHTML = vis.map(cartao).join('');
    vazio.style.display = vis.length ? 'none' : '';
    vazio.textContent = planos.length ? 'Nenhum plano corresponde à pesquisa.' : 'Ainda não há planos definidos. Use «Novo plano» para criar o primeiro.';
  }

  function cartao(p) {
    var per = (document.querySelector('input[name="gpPeriodo"]:checked') || {}).value || 'mensal';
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
        '<div class="gp-caixa-preco"><div class="gp-preco">' + mts(pr.preco).replace(' Mts', '') + ' <small>Mts' + SUF[per] + '</small></div>' + equivale + '</div>' +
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

  window.carregarGestorPlanos = carregar;
  window.gpRender = render;
  window.gpNovoPlano = function () {
    document.getElementById('gpModalTitulo').textContent = 'Novo plano';
    ['gpId', 'gpNome', 'gpCodigo', 'gpDescricao'].forEach(function (i) { document.getElementById(i).value = ''; });
    document.getElementById('gpCodigo').disabled = false;
    document.getElementById('gpPreco').value = 0; document.getElementById('gpLimAlunos').value = 500; document.getElementById('gpLimProf').value = 50;
    document.getElementById('gpDescTri').value = 0; document.getElementById('gpDescSem').value = 0; document.getElementById('gpDescAnu').value = 0;
    document.getElementById('gpRecomendado').checked = false;
    montarLimites([]); montarFuncs([]); abrir();
  };
  window.gpEditar = function (id) {
    var p = planos.filter(function (x) { return x.id === id; })[0]; if (!p) return;
    var d = p.descontos || {};
    document.getElementById('gpModalTitulo').textContent = 'Editar plano ' + p.nome;
    document.getElementById('gpId').value = p.id; document.getElementById('gpNome').value = p.nome;
    document.getElementById('gpCodigo').value = p.codigo; document.getElementById('gpCodigo').disabled = true;
    document.getElementById('gpDescricao').value = p.descricao || ''; document.getElementById('gpPreco').value = p.preco_mensal;
    document.getElementById('gpLimAlunos').value = p.limite_alunos; document.getElementById('gpLimProf').value = p.limite_professores;
    document.getElementById('gpDescTri').value = d.trimestral || 0; document.getElementById('gpDescSem').value = d.semestral || 0; document.getElementById('gpDescAnu').value = d.anual || 0;
    document.getElementById('gpRecomendado').checked = !!p.recomendado;
    montarLimites(p.limites || []); montarFuncs(p.funcionalidades || []); abrir();
  };
  window.gpGuardar = async function () {
    var id = v('gpId');
    var nome = v('gpNome').trim();
    var preco = Number(v('gpPreco') === '' ? NaN : v('gpPreco'));
    var la = parseInt(v('gpLimAlunos'), 10), lp = parseInt(v('gpLimProf'), 10);
    var dt = Number(v('gpDescTri') || 0), ds = Number(v('gpDescSem') || 0), da = Number(v('gpDescAnu') || 0);
    if (!nome) return erroForm('Indique o nome do plano.');
    if (!isFinite(preco) || preco < 0) return erroForm('O preço mensal deve ser um valor igual ou superior a 0.');
    if (!(la >= 1) || !(lp >= 1)) return erroForm('Os limites de alunos e de professores devem ser pelo menos 1.');
    if ([dt, ds, da].some(function (d) { return !isFinite(d) || d < 0 || d > 90; })) return erroForm('Os descontos devem estar entre 0 e 90%.');
    var duplicado = planos.some(function (p) { return p.id !== id && p.nome.trim().toLowerCase() === nome.toLowerCase(); });
    if (duplicado) return erroForm('Já existe um plano com este nome.');
    var limites = lerLimites();
    if (limites.some(function (l) { return l.valor === '' || !(Number(l.valor) >= 1); })) return erroForm('Cada limite adicional precisa de um valor igual ou superior a 1.');
    if (new Set(limites.map(function (l) { return l.chave; })).size !== limites.length) return erroForm('Há limites repetidos: cada item só pode ter um limite.');
    var corpo = {
      limites: limites, nome: nome, descricao: v('gpDescricao').trim(), preco_mensal: preco,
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
    var cabecalhos = ['Plano', 'Estado', 'Preço mensal (Mts)', 'Preço anual (Mts)', 'Máx. alunos', 'Máx. professores', 'Escolas', 'Permissões & recursos inclusos'];
    var linhas = vis.map(function (p) {
      var anual = p.precos && p.precos.anual ? p.precos.anual.preco : '';
      return [p.nome, p.ativo ? 'Ativo' : 'Inativo', p.preco_mensal, anual, p.limite_alunos, p.limite_professores, p.total_escolas || 0,
        (p.funcionalidades || []).map(function (k) { return rot[k] || k; }).join('; ') || 'Núcleo oficial do MEC'];
    });
    var base = { titulo: 'Gestor de Planos SaaS', subtitulo: 'Planos de pagamento do SIGE (valores em Meticais)', cabecalhos: cabecalhos, linhas: linhas, orientacao: 'landscape' };
    try {
      if (formato === 'pdf') await window.SigeExport.exportarPdf(Object.assign({ nomeFicheiro: 'Gestor_de_Planos_SaaS.pdf' }, base));
      else await window.SigeExport.exportarExcel(Object.assign({ nomeFicheiro: 'Gestor_de_Planos_SaaS.xlsx' }, base));
    } catch (e) { aviso(e.message || 'Não foi possível exportar.', 'danger'); }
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
