/* SIGEIMA — Indicador de sincronização (ícone ti-refresh na barra superior do painel).
 *
 * Quatro estados, ligados às chamadas reais à API (apiFetch em js/app.js) e à ligação à internet:
 *   a-actualizar  ti-refresh        (azul, a rodar)   há pedidos à API em curso
 *   concluido     ti-circle-check   (verde)           o último lote de pedidos terminou sem erro
 *   falhou        ti-refresh-alert  (vermelho)        um pedido falhou; clicar volta a carregar a página actual
 *   sem-ligacao   ti-cloud-off      (cinzento)        o navegador está sem internet (prevalece sobre os outros)
 *
 * Os ícones são SVG em linha (desenho dos Tabler Icons): não há fonte nem pedido externo a carregar.
 * Este ficheiro mantém-se em JavaScript antigo (como js/pwa.js).
 */
(function () {
  'use strict';

  var SVG_ABRE = '<svg xmlns="http://www.w3.org/2000/svg" class="ti-svg" width="20" height="20" viewBox="0 0 24 24" ' +
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">';
  var REFRESH = '<path d="M20 11a8.1 8.1 0 0 0 -15.5 -2m-.5 -4v4h4"/><path d="M4 13a8.1 8.1 0 0 0 15.5 2m.5 4v-4h-4"/>';

  var ESTADOS = {
    // Nova versão do sistema pronta a instalar: ícone ti-refresh parado, clique para actualizar
    'disponivel': {
      icone: 'ti-refresh',
      rotulo: 'Actualizar',
      dica: 'Há uma nova versão do SIGEIMA. Clique para actualizar.',
      svg: REFRESH
    },
    'a-actualizar': {
      icone: 'ti-refresh',
      rotulo: 'A actualizar',
      dica: 'A sincronizar com o servidor…',
      svg: REFRESH
    },
    'concluido': {
      icone: 'ti-circle-check',
      rotulo: 'Concluído',
      dica: 'Sincronizado com o servidor',
      svg: '<path d="M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0"/><path d="M9 12l2 2l4 -4"/>'
    },
    'falhou': {
      icone: 'ti-refresh-alert',
      rotulo: 'Falhou',
      dica: 'A sincronização falhou. Clique para tentar de novo.',
      svg: REFRESH + '<path d="M12 9v3"/><path d="M12 15v.01"/>'
    },
    'sem-ligacao': {
      icone: 'ti-cloud-off',
      rotulo: 'Sem ligação',
      dica: 'Sem ligação à internet. Aguarde a ligação antes de gravar.',
      svg: '<path d="M3 3l18 18"/><path d="M18 18h-11c-2.598 0 -4.705 -1.998 -4.705 -4.464c0 -2.465 2.107 -4.463 4.705 -4.463' +
        'c.112 -.5 .3 -.977 .554 -1.42m1.957 -1.968c1.156 -.664 2.553 -.936 3.927 -.76c1.963 .252 3.555 1.522 4.165 3.32' +
        'c1.427 0 2.664 .85 3.149 2.124m-.488 3.524"/>'
    }
  };

  // O indicador fica oculto: aparece só durante a sincronização e para mostrar o resultado,
  // escondendo-se depois destes tempos. «Sem ligação» fica visível enquanto não houver internet.
  var OCULTAR_APOS = { 'concluido': 2500, 'falhou': 8000 };

  var pendentes = 0;          // pedidos à API em curso
  var falhaNoLote = false;    // houve uma falha desde que o lote actual começou
  var ultimoEstado = '';
  var temporizador = null;

  function offline() { return navigator.onLine === false; }

  function svgDe(estado) { return SVG_ABRE + ESTADOS[estado].svg + '</svg>'; }

  // No painel o indicador está na barra superior; nas outras páginas (login, página inicial)
  // cria-se um indicador flutuante no canto superior direito.
  function obterBotao() {
    var botao = document.getElementById('sigeSyncIndicador');
    if (botao || !document.body) return botao;
    botao = document.createElement('button');
    botao.type = 'button';
    botao.id = 'sigeSyncIndicador';
    botao.className = 'sige-sync sige-sync-flutuante';
    botao.hidden = true;
    botao.innerHTML = '<span class="sige-sync-icone ti" aria-hidden="true"></span><span class="sige-sync-rotulo"></span>';
    document.body.appendChild(botao);
    return botao;
  }

  function visivelNoEcra(botao) {
    return !!botao && !botao.hidden && botao.getClientRects().length > 0;
  }

  function desenhar(estado) {
    var botao = obterBotao();
    if (!botao) return;
    var info = ESTADOS[estado];
    botao.setAttribute('data-estado', estado);
    botao.title = info.dica;
    botao.setAttribute('aria-label', 'Sincronização: ' + info.rotulo);
    var icone = botao.querySelector('.sige-sync-icone');
    if (icone) {
      icone.className = 'sige-sync-icone ti ' + info.icone;
      icone.innerHTML = svgDe(estado);
    }
    var rotulo = botao.querySelector('.sige-sync-rotulo');
    if (rotulo) rotulo.textContent = info.rotulo;
  }

  // Estado imposto pela actualização para uma nova versão (sobrepõe-se aos pedidos à API)
  var forcado = null;         // { estado, dica, repetir }

  function calcular() {
    if (offline()) return 'sem-ligacao';
    if (forcado) return forcado.estado;
    if (pendentes > 0) return 'a-actualizar';
    return falhaNoLote ? 'falhou' : 'concluido';
  }

  function mostrar(visivel) {
    var botao = obterBotao();
    if (botao) botao.hidden = !visivel;
  }

  // O tempo do resultado só começa a contar quando o indicador está de facto no ecrã
  // (no painel, depois de recarregar, a barra superior só aparece quando a sessão é retomada).
  function ocultarDepois(ms) {
    var espera = 0;
    function verificar() {
      var botao = obterBotao();
      if (!visivelNoEcra(botao) && espera < 120) {   // até 60 s à espera que fique visível
        espera++;
        temporizador = setTimeout(verificar, 500);
        return;
      }
      temporizador = setTimeout(function () {
        temporizador = null;
        mostrar(false);
        if (forcado) { forcado = null; ultimoEstado = ''; }   // volta a seguir os pedidos à API (sem se mostrar)
      }, ms);
    }
    verificar();
  }

  function actualizar() {
    var estado = calcular();
    if (estado === ultimoEstado) return;
    ultimoEstado = estado;
    if (temporizador) { clearTimeout(temporizador); temporizador = null; }
    desenhar(estado);
    if (forcado && forcado.dica && estado === forcado.estado) {
      var botao = obterBotao();
      if (botao) botao.title = forcado.dica;
    }
    mostrar(true);
    if (OCULTAR_APOS[estado]) ocultarDepois(OCULTAR_APOS[estado]);
  }

  function forcar(estado, dica, repetir) {
    forcado = estado ? { estado: estado, dica: dica || '', repetir: repetir || null } : null;
    ultimoEstado = '';
    actualizar();
  }

  // ------------------------------------------------------------------ nova versão do sistema
  // Ao aplicar uma nova versão a página recarrega: o build de partida fica no sessionStorage e,
  // na página recarregada, compara-se com o build actual para mostrar «Concluído» ou «Falhou».
  var CHAVE_VERSAO = 'sige_actualizacao_versao_de';

  function buildActual() {
    var meta = document.querySelector('meta[name="sige-build"]');
    return (meta && meta.getAttribute('content')) || '';
  }

  // Aplica a nova versão: no painel pelo procedimento completo de js/app.js (limpa caches e activa o
  // novo service worker); nas outras páginas, ícone a girar e recarregamento.
  function aplicarNovaVersao() {
    if (typeof window.sigeAplicarActualizacao === 'function') {
      window.sigeAplicarActualizacao();
      return;
    }
    iniciarActualizacaoVersao();
    setTimeout(function () { window.location.reload(); }, 600);
  }

  // Há uma nova versão: mostra só o ícone ti-refresh (sem aviso de texto). O clique chama `aplicar`.
  function novaVersaoDisponivel() {
    if (forcado && forcado.estado !== 'disponivel') return;   // já a actualizar ou a mostrar um resultado
    forcar('disponivel', '', aplicarNovaVersao);
  }

  function iniciarActualizacaoVersao() {
    try { window.sessionStorage.setItem(CHAVE_VERSAO, buildActual()); } catch (e) { /* armazenamento bloqueado */ }
    forcar('a-actualizar', 'A actualizar o SIGEIMA para a nova versão…');
  }

  function resultadoActualizacaoVersao() {
    var de = null;
    try {
      de = window.sessionStorage.getItem(CHAVE_VERSAO);
      window.sessionStorage.removeItem(CHAVE_VERSAO);
    } catch (e) { return; }
    if (de === null) return;
    var actual = buildActual();
    if (actual && actual !== de) {
      forcar('concluido', 'O SIGEIMA foi actualizado para a nova versão.');
    } else {
      forcar('falhou', 'A actualização para a nova versão falhou. Clique para tentar de novo.', aplicarNovaVersao);
    }
  }

  // Um GET que devolve 4xx (ex.: recurso opcional inexistente) não é falha de sincronização;
  // falham os erros de rede/servidor e qualquer gravação (POST, PUT, PATCH, DELETE) recusada.
  function contaComoFalha(metodo, erro) {
    if (offline()) return false;
    var status = erro && erro.status;
    var leitura = !metodo || String(metodo).toUpperCase() === 'GET';
    if (!leitura) return true;
    return !status || status >= 500;
  }

  function inicio() {
    if (pendentes === 0) falhaNoLote = false;
    pendentes++;
    actualizar();
  }

  function fim(ok, metodo, erro) {
    pendentes = Math.max(0, pendentes - 1);
    if (!ok && contaComoFalha(metodo, erro)) falhaNoLote = true;
    actualizar();
  }

  // Acompanha uma promessa de pedido à API (chamado por apiFetch)
  function acompanhar(promessa, metodo) {
    inicio();
    promessa.then(function () { fim(true, metodo); }, function (erro) { fim(false, metodo, erro); });
    return promessa;
  }

  var api = {
    acompanhar: acompanhar,
    estado: function () { return calcular(); },
    svg: function (estado) { return ESTADOS[estado] ? svgDe(estado) : ''; },
    iniciarActualizacaoVersao: iniciarActualizacaoVersao,
    novaVersaoDisponivel: novaVersaoDisponivel,
    aoRepetir: null           // definido por js/app.js: volta a carregar a página actual
  };

  document.addEventListener('click', function (ev) {
    var botao = ev.target && ev.target.closest ? ev.target.closest('#sigeSyncIndicador') : null;
    if (!botao) return;
    var estado = calcular();
    if ((estado === 'falhou' || estado === 'disponivel') && forcado && typeof forcado.repetir === 'function') {
      var repetir = forcado.repetir;
      forcado = null;
      repetir();
      return;
    }
    if (estado === 'falhou' && typeof api.aoRepetir === 'function') {
      falhaNoLote = false;
      api.aoRepetir();
      actualizar();
    }
  });

  window.addEventListener('online', actualizar);
  window.addEventListener('offline', actualizar);

  // Ao abrir: oculto, salvo se já estiver sem ligação ou com pedidos em curso
  // Depois de recarregar por uma nova versão, mostra o resultado dessa actualização.
  function iniciar() {
    resultadoActualizacaoVersao();
    if (!forcado && (offline() || pendentes > 0)) { ultimoEstado = ''; actualizar(); }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();

  window.SIGE_SYNC = api;
})();
