/* SIGEIMA — Aplicação instalável (PWA): registo do service worker, instalação e aviso de ligação.
 * Partilhado pela página inicial, pelo login e pelo painel. O SIGEIMA funciona exclusivamente online:
 * este módulo não guarda dados nem repete pedidos.
 *
 * Qualquer elemento com o atributo data-pwa-instalar passa a ser um botão de instalação: começa
 * escondido (classe d-none) e só aparece onde a instalação é possível e ainda não foi feita.
 */
(function () {
  'use strict';

  var pedidoInstalacao = null; // evento beforeinstallprompt (Android e Chrome/Edge no computador)
  var instalada = false;
  var registo = null;          // promessa do registo do service worker (uma só por página)

  // ------------------------------------------------------------------ service worker
  function registarServiceWorker() {
    if (registo) return registo;
    if (!('serviceWorker' in navigator) || !window.isSecureContext) {
      registo = Promise.resolve(null);
      return registo;
    }
    registo = new Promise(function (resolver) {
      function registar() {
        var meta = document.querySelector('meta[name="sige-build"]');
        var build = (meta && meta.getAttribute('content')) || '';
        navigator.serviceWorker
          .register('/service-worker.js?v=' + encodeURIComponent(build), { updateViaCache: 'none' })
          .then(resolver, function () { resolver(null); });
      }
      if (document.readyState === 'complete') registar();
      else window.addEventListener('load', registar, { once: true });
    });
    return registo;
  }

  // ------------------------------------------------------------------ aplicação Android (Google Play)
  // O pacote em android/ abre o SIGEIMA com ?app=android. A marca fica só neste separador (sessionStorage):
  // o localStorage é partilhado com o Chrome e esconderia áreas também no navegador normal.
  var PACOTE_ANDROID = 'org.duckdns.sigeima.app';
  var CHAVE_ANDROID = 'sige_app_android';

  function detectarAppAndroid() {
    var detectada = String(document.referrer || '').indexOf('android-app://' + PACOTE_ANDROID) === 0 ||
      /[?&]app=android(&|$)/.test((window.location && window.location.search) || '');
    try {
      if (detectada) window.sessionStorage.setItem(CHAVE_ANDROID, '1');
      else detectada = window.sessionStorage.getItem(CHAVE_ANDROID) === '1';
    } catch (e) { /* armazenamento bloqueado: vale só a detecção desta página */ }
    return detectada;
  }

  var appAndroid = detectarAppAndroid();
  if (appAndroid && document.documentElement) document.documentElement.classList.add('sige-app-android');

  // ------------------------------------------------------------------ plataforma
  function emModoAplicacao() {
    return window.navigator.standalone === true ||
      (!!window.matchMedia && window.matchMedia('(display-mode: standalone), (display-mode: minimal-ui)').matches);
  }

  // 'ios' | 'safari-mac' | null — plataformas que instalam pelo menu do próprio navegador
  function instalacaoManual() {
    var ua = navigator.userAgent || '';
    // iPadOS identifica-se como Macintosh: distingue-se pelo ecrã táctil
    if (/iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return 'ios';
    var safari = /Safari\//.test(ua) && !/Chrome|Chromium|CriOS|Edg|OPR|Firefox/.test(ua);
    var versao = /Version\/(\d+)/.exec(ua);
    if (safari && /Macintosh/.test(ua) && versao && Number(versao[1]) >= 17) return 'safari-mac';
    return null;
  }

  function podeInstalar() {
    return !instalada && !appAndroid && !emModoAplicacao() && (!!pedidoInstalacao || !!instalacaoManual());
  }

  function actualizarBotoes() {
    var mostrar = podeInstalar();
    var botoes = document.querySelectorAll('[data-pwa-instalar]');
    for (var i = 0; i < botoes.length; i++) botoes[i].classList.toggle('d-none', !mostrar);
  }

  // ------------------------------------------------------------------ instalação
  var INSTRUCOES = {
    'ios': {
      titulo: 'Instalar o SIGEIMA no iPhone ou iPad',
      passos: [
        'Toque no botão Partilhar do navegador (quadrado com uma seta para cima).',
        'Escolha «Adicionar ao ecrã principal».',
        'Confirme em «Adicionar». O ícone do SIGEIMA fica no ecrã principal.'
      ]
    },
    'safari-mac': {
      titulo: 'Instalar o SIGEIMA no Mac',
      passos: [
        'No Safari, abra o menu «Ficheiro».',
        'Escolha «Adicionar à Dock».',
        'Confirme em «Adicionar». O SIGEIMA passa a abrir numa janela própria.'
      ]
    },
    'outro': {
      titulo: 'Instalar o SIGEIMA',
      passos: [
        'No Chrome ou no Edge, abra o menu do navegador.',
        'Escolha «Instalar aplicação» ou «Adicionar ao ecrã principal».',
        'Se a opção não aparecer, o SIGEIMA já está instalado ou este navegador não permite instalar.'
      ]
    }
  };

  function elemento(tag, classe, texto) {
    var no = document.createElement(tag);
    if (classe) no.className = classe;
    if (texto) no.textContent = texto;
    return no;
  }

  function mostrarInstrucoes(plataforma) {
    var info = INSTRUCOES[plataforma] || INSTRUCOES.outro;
    var anterior = document.getElementById('sigePwaInstrucoes');
    if (anterior) anterior.remove();

    var janela = elemento('dialog', 'sige-pwa-janela');
    janela.id = 'sigePwaInstrucoes';
    janela.setAttribute('aria-labelledby', 'sigePwaTitulo');
    var titulo = elemento('h2', '', info.titulo);
    titulo.id = 'sigePwaTitulo';
    var lista = elemento('ol');
    info.passos.forEach(function (passo) { lista.appendChild(elemento('li', '', passo)); });
    var nota = elemento('p', 'sige-pwa-nota', 'A aplicação precisa de ligação à internet para funcionar.');
    var fechar = elemento('button', 'sige-pwa-botao', 'Compreendido');
    fechar.type = 'button';
    fechar.addEventListener('click', function () { janela.close(); });
    janela.addEventListener('close', function () { janela.remove(); });
    janela.append(titulo, lista, nota, fechar);
    document.body.appendChild(janela);
    if (typeof janela.showModal === 'function') janela.showModal();
    else janela.setAttribute('open', '');
  }

  function instalar() {
    if (!pedidoInstalacao) {
      mostrarInstrucoes(instalacaoManual() || 'outro');
      return Promise.resolve();
    }
    var pedido = pedidoInstalacao;
    pedidoInstalacao = null; // cada pedido do navegador só pode ser usado uma vez
    pedido.prompt();
    return pedido.userChoice.then(actualizarBotoes, actualizarBotoes);
  }

  window.addEventListener('beforeinstallprompt', function (ev) {
    ev.preventDefault();
    pedidoInstalacao = ev;
    instalada = false;
    actualizarBotoes();
  });

  window.addEventListener('appinstalled', function () {
    instalada = true;
    pedidoInstalacao = null;
    actualizarBotoes();
  });

  document.addEventListener('click', function (ev) {
    var botao = ev.target && ev.target.closest ? ev.target.closest('[data-pwa-instalar]') : null;
    if (!botao) return;
    ev.preventDefault();
    instalar();
  });

  // ------------------------------------------------------------------ ligação à internet
  function actualizarAvisoLigacao() {
    var aviso = document.getElementById('sigeAvisoLigacao');
    if (navigator.onLine !== false) {
      if (aviso) aviso.remove();
      return;
    }
    if (aviso || !document.body) return;
    aviso = elemento('div', 'sige-pwa-aviso',
      'Sem ligação à internet. O SIGEIMA funciona apenas online: aguarde a ligação antes de gravar.');
    aviso.id = 'sigeAvisoLigacao';
    aviso.setAttribute('role', 'alert');
    document.body.appendChild(aviso);
  }

  window.addEventListener('online', actualizarAvisoLigacao);
  window.addEventListener('offline', actualizarAvisoLigacao);

  // ------------------------------------------------------------------ nova versão (login e página inicial)
  // No painel o aviso é o de js/app.js (#sigeBannerActualizacaoPendente); aqui não se duplica.
  var INTERVALO_VERSAO = 60 * 1000;

  function mostrarAvisoVersao() {
    // Com o indicador de sincronização, a nova versão mostra-se só pelo ícone ti-refresh (sem aviso de texto)
    if (window.SIGE_SYNC && window.SIGE_SYNC.novaVersaoDisponivel) {
      window.SIGE_SYNC.novaVersaoDisponivel();
      return;
    }
    if (document.getElementById('sigeAvisoVersao')) return;
    var aviso = elemento('div', 'sige-pwa-versao');
    aviso.id = 'sigeAvisoVersao';
    aviso.setAttribute('role', 'status');
    var texto = elemento('span', '', 'Há uma nova versão do SIGEIMA disponível.');
    var botao = elemento('button', 'sige-pwa-versao-botao', 'Actualizar agora');
    botao.type = 'button';
    botao.addEventListener('click', function () {
      // Indicador de sincronização (js/sigeima-sincronizacao.js): «A actualizar» e, após recarregar, o resultado
      aviso.remove();
      if (window.SIGE_SYNC && window.SIGE_SYNC.iniciarActualizacaoVersao) {
        window.SIGE_SYNC.iniciarActualizacaoVersao();
        setTimeout(function () { window.location.reload(); }, 600);
      } else {
        window.location.reload();
      }
    });
    aviso.append(texto, botao);
    document.body.appendChild(aviso);
  }

  function verificarVersao() {
    var meta = document.querySelector('meta[name="sige-build"]');
    var local = meta && meta.getAttribute('content');
    if (!local || document.getElementById('sigeBannerActualizacaoPendente')) return Promise.resolve(false);
    return fetch('/version.json?_t=' + Date.now(), { cache: 'no-store' })
      .then(function (resposta) { return resposta.ok ? resposta.json() : null; })
      .then(function (dados) {
        if (!dados || !dados.build || dados.build === local) return false;
        mostrarAvisoVersao();
        return true;
      })
      .catch(function () { return false; }); // sem ligação: volta a tentar mais tarde
  }

  function vigiarVersao() {
    setTimeout(verificarVersao, 2500);
    setInterval(verificarVersao, INTERVALO_VERSAO);
    // Ao voltar à aplicação (no telemóvel a página pode ficar dias em memória)
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible') verificarVersao();
    });
  }

  // ------------------------------------------------------------------ telemóveis antigos
  // O SIGEIMA precisa de Chrome 80 (Android) ou Safari 13.4 (iPhone). Abaixo disso o painel não arranca:
  // em vez de um ecrã parado, explica-se o que fazer. Este ficheiro mantém-se em JavaScript antigo.
  function navegadorAntigo() {
    try {
      new Function('var a = {}; return a?.b ?? 1;');
      return false;
    } catch (e) {
      // Só um erro de sintaxe prova que é antigo (uma política de segurança daria EvalError)
      return !!e && e.name === 'SyntaxError';
    }
  }

  function avisarNavegadorAntigo() {
    if (!navegadorAntigo() || !document.body || document.getElementById('sigeAvisoNavegador')) return;
    var aviso = elemento('div', 'sige-pwa-aviso',
      'Este navegador é antigo e o SIGEIMA pode não funcionar. Actualize o Chrome (Android) ou o iOS (iPhone).');
    aviso.id = 'sigeAvisoNavegador';
    aviso.setAttribute('role', 'alert');
    document.body.appendChild(aviso);
  }

  // ------------------------------------------------------------------ arranque
  function iniciar() {
    avisarNavegadorAntigo();
    actualizarBotoes();
    actualizarAvisoLigacao();
    vigiarVersao();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();

  window.SIGE_PWA = {
    registarServiceWorker: registarServiceWorker,
    instalar: instalar,
    emModoAplicacao: emModoAplicacao,
    emAppAndroid: function () { return appAndroid; }
  };

  registarServiceWorker();
})();
