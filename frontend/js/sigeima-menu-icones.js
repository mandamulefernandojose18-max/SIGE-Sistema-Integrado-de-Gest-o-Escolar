// SIGEIMA — Catálogo único de ícones e cores do menu lateral.
// A cor indica a família; a forma identifica o item. Página nova no menu: acrescentar uma linha em ICONES.
// Não altera a estrutura do menu: decora cada entrada depois de desenhada (painel.html ou app.js).
(function () {
  'use strict';

  var ICONES = {
    // Visão e gestão
    'dashboard': ['gestao', 'speedometer2'],
    'sintese': ['gestao', 'speedometer2'],
    'saas': ['gestao', 'buildings-fill'],
    'gestor-planos': ['gestao', 'layers-fill'],
    'administradores-escolas': ['gestao', 'person-badge-fill'],
    'escola': ['gestao', 'building-gear'],
    'assinatura-escola': ['gestao', 'credit-card-2-front-fill'],
    'homologacao': ['gestao', 'patch-check-fill'],
    'prontidao': ['gestao', 'clipboard-check-fill'],
    'respostas-homologacao': ['gestao', 'reply-all-fill'],
    'usuarios-senhas': ['gestao', 'key-fill'],
    'auditoria': ['gestao', 'fingerprint'],
    'acessos': ['gestao', 'fingerprint'],
    'material-portais': ['gestao', 'journal-arrow-down'],
    'perfil': ['gestao', 'person-gear'],
    'instalar': ['gestao', 'download'],

    // Organização pedagógica
    'area-pedagogica': ['pedagogico', 'mortarboard-fill'],
    'turmas': ['pedagogico', 'grid-3x3-gap-fill'],
    'horarios': ['pedagogico', 'clock-history'],
    'plano-alunos': ['pedagogico', 'graph-up-arrow'],
    'calendario': ['pedagogico', 'calendar3'],
    'aluno-calendario': ['pedagogico', 'calendar-week-fill'],
    'professores': ['pedagogico', 'person-video3'],
    'cadastro-professores': ['pedagogico', 'person-plus-fill'],
    'professor-perfil': ['pedagogico', 'person-lines-fill'],
    'coordenadores-pedagogicos': ['pedagogico', 'diagram-2-fill'],
    'atribuicoes-cargos': ['pedagogico', 'person-rolodex'],
    'director-turma': ['pedagogico', 'person-workspace'],
    'director-classe': ['pedagogico', 'person-square'],
    'minhas-atividades': ['pedagogico', 'list-check'],
    'regras-pedagogicas': ['pedagogico', 'sliders'],
    'plano-curricular': ['pedagogico', 'diagram-3-fill'],
    'sumarios': ['pedagogico', 'journal-text'],
    'material-escolar': ['pedagogico', 'book-half'],

    // Notas e resultados
    'caderneta': ['notas', 'journal-bookmark-fill'],
    'pautas': ['notas', 'table'],
    'aluno-notas': ['notas', 'card-checklist'],
    'desbloqueio': ['notas', 'unlock-fill'],
    'estatisticas-aproveitamento': ['notas', 'bar-chart-line-fill'],
    'estatistica-pedagogica': ['notas', 'graph-up-arrow'],
    'estatistica-inicio-ano': ['notas', 'calendar-check-fill'],
    'estatistica-inicio-turma': ['notas', 'pie-chart-fill'],
    'estatistica-inicio-classe': ['notas', 'bar-chart-steps'],
    'estatistica-inicio-escola': ['notas', 'clipboard-data-fill'],

    // Exames e provas
    'exames': ['exames', 'file-earmark-text-fill'],
    'calendario-exames': ['exames', 'calendar-event-fill'],
    'provas-anti-ia': ['exames', 'qr-code-scan'],
    'folha-resposta': ['exames', 'ui-radios-grid'],
    'correcao-provas': ['exames', 'pencil-square'],
    'termos-exame': ['exames', 'journal-check'],
    'inscricoes-online': ['gestao', 'person-plus-fill'],

    // Alunos e secretaria
    'alunos': ['alunos', 'people-fill'],
    'aluno-perfil': ['alunos', 'person-vcard-fill'],
    'aluno-faltas': ['alunos', 'calendar-x-fill'],
    'presencas': ['alunos', 'person-check-fill'],
    'ocorrencias': ['alunos', 'exclamation-octagon-fill'],
    'transferencias': ['alunos', 'arrow-left-right'],
    'certificados': ['alunos', 'award-fill'],
    'percurso': ['alunos', 'signpost-2-fill'],
    'planos-de-aula': ['pedagogico', 'journal-richtext'],
    'guias-marcha': ['alunos', 'signpost-split-fill'],
    'impressao': ['alunos', 'printer-fill'],
    'funcionarios-secretaria': ['alunos', 'person-vcard-fill'],
    'categorias-deficiencias': ['alunos', 'universal-access'],

    // Finanças
    'pagamentos': ['financas', 'cash-coin'],
    'contas-pagamento': ['financas', 'bank'],
    'despesas': ['financas', 'wallet-fill'],
    'aluno-pagamentos': ['financas', 'receipt'],
    'pagamentos-saas': ['financas', 'bank2'],
    'prompt-gateway': ['financas', 'broadcast-pin'],

    // Comunicação e apoio
    'comunicados': ['comunicacao', 'megaphone-fill'],
    'crm': ['comunicacao', 'chat-heart-fill'],
    'assistente': ['comunicacao', 'robot'],
    'assistente-relatorio': ['comunicacao', 'chat-square-text-fill'],

    // Acções do rodapé
    'lixeira': ['neutro', 'trash3-fill'],
    'sair': ['sair', 'box-arrow-right']
  };

  function chaveDaEntrada(link) {
    var href = link.getAttribute('href') || '';
    if (href.indexOf('#/') === 0) return href.slice(2);
    if (link.id === 'nav-area-pedagogica') return 'area-pedagogica';
    if (link.id === 'subnav-estatistica-inicio-ano') return 'estatistica-inicio-ano';
    if (link.id === 'nav-logout-sidebar') return 'sair';
    if (link.id === 'nav-instalar-app') return 'instalar';
    var accao = link.getAttribute('onclick') || '';
    if (accao.indexOf('modalRedefinirMinhaSenha') >= 0) return 'perfil';
    if (accao.indexOf('sigeAbrirLixeira') >= 0) return 'lixeira';
    return '';
  }

  function decorarEntrada(link) {
    var icone = link.querySelector('i.bi:not([class*="bi-chevron"])');
    if (!icone || icone.getAttribute('data-sige-ic')) return;
    var def = ICONES[chaveDaEntrada(link)];
    if (!def) return;   // entrada desconhecida: mantém o ícone original
    icone.className = 'bi bi-' + def[1] + ' sige-ic sige-fam-' + def[0];
    icone.setAttribute('data-sige-ic', def[0]);
    icone.setAttribute('aria-hidden', 'true');
    // Nome completo ao passar o cursor, para os títulos que terminam em reticências.
    if (!link.title) link.title = link.textContent.replace(/\s+/g, ' ').trim();
  }

  function aplicar() {
    var menu = document.getElementById('sidebarNavItems');
    if (!menu) return;
    menu.querySelectorAll('.nav-link').forEach(decorarEntrada);
  }

  function iniciar() {
    var menu = document.getElementById('sidebarNavItems');
    if (!menu) return;
    aplicar();
    // O menu é redesenhado conforme o perfil e o plano: voltar a decorar quando o conteúdo muda.
    new MutationObserver(aplicar).observe(menu, { childList: true, subtree: true });
  }

  window.SIGE_MENU_ICONES = ICONES;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();
