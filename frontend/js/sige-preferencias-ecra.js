/*
 * SIGEIMA — Preferências de Ecrã (por utilizador/dispositivo)
 *  1. Ajuste de Ecrã: escala do painel (Automático ou 110/100/90/85/80/75 %),
 *     para evitar o zoom manual do navegador.
 *  2. Aparência: modo Claro, Escuro ou igual ao Sistema.
 *
 * Carregado no <head> (antes de desenhar a página) para não haver "piscar".
 * As escolhas ficam no localStorage deste navegador; nenhum dado vai ao servidor.
 */
(function () {
  'use strict';

  var CHAVE_ESCALA = 'sige_ecra_escala';
  var CHAVE_TEMA = 'sige_tema_modo';
  var ESCALAS = [
    { valor: '100', rotulo: '100% (Padrão Normal)' },
    { valor: '90', rotulo: '90% (Laptop / Ecrã Médio)' },
    { valor: '85', rotulo: '85% (Compacto / 1366×768)' },
    { valor: '80', rotulo: '80% (Ultra Compacto)' },
    { valor: '75', rotulo: '75% (Visão Ampla de Tabelas)' },
    { valor: '110', rotulo: '110% (Texto Ampliado)' }
  ];
  var TEMAS = [
    { valor: 'claro', rotulo: 'Claro', icone: 'bi-sun-fill' },
    { valor: 'escuro', rotulo: 'Escuro', icone: 'bi-moon-stars-fill' },
    { valor: 'sistema', rotulo: 'Sistema', icone: 'bi-circle-half' }
  ];

  var raiz = document.documentElement;
  var mqEscuro = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  function ler(chave, padrao) {
    try { var v = localStorage.getItem(chave); return v || padrao; } catch (_) { return padrao; }
  }
  function gravar(chave, valor) {
    try { localStorage.setItem(chave, valor); } catch (_) {}
  }

  /* ---------------- Escala ---------------- */
  // Automático: ecrãs >= 1600 px ficam a 100 %; abaixo disso reduz em proporção
  // (1366 px -> 85 %, 1280 px -> 80 %), nunca abaixo de 75 %.
  // Telemóveis e tablets (< 992 px) usam o layout responsivo a 100 %.
  function escalaAutomatica() {
    var largura = window.innerWidth || raiz.clientWidth || 1600;
    if (largura < 992 || largura >= 1600) return 100;
    return Math.max(75, Math.min(100, Math.round((largura / 1600) * 100)));
  }

  function escalaEfectiva() {
    var pref = ler(CHAVE_ESCALA, 'auto');
    if (pref === 'auto') return escalaAutomatica();
    var n = parseInt(pref, 10);
    return (n >= 50 && n <= 150) ? n : 100;
  }

  function aplicarEscala() {
    var pct = escalaEfectiva();
    var fator = pct / 100;
    raiz.style.setProperty('--sige-zoom', String(fator));
    if (pct === 100) {
      raiz.style.removeProperty('zoom');
      raiz.removeAttribute('data-sige-zoom');
    } else {
      raiz.style.zoom = String(fator);
      raiz.setAttribute('data-sige-zoom', String(pct));
    }
    actualizarMenu();
    return pct;
  }

  /* ---------------- Tema ---------------- */
  function temaEfectivo() {
    var pref = ler(CHAVE_TEMA, 'claro');
    if (pref === 'sistema') return (mqEscuro && mqEscuro.matches) ? 'escuro' : 'claro';
    return pref === 'escuro' ? 'escuro' : 'claro';
  }

  function aplicarTema() {
    var escuro = temaEfectivo() === 'escuro';
    raiz.setAttribute('data-bs-theme', escuro ? 'dark' : 'light');
    raiz.setAttribute('data-sige-tema', escuro ? 'escuro' : 'claro');
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      if (!meta.dataset.corClara) meta.dataset.corClara = meta.getAttribute('content') || '#1e3a8a';
      meta.setAttribute('content', escuro ? '#0b1220' : meta.dataset.corClara);
    }
    if (window.Chart && window.Chart.defaults) {
      window.Chart.defaults.color = escuro ? '#cbd5e1' : '#666';
      window.Chart.defaults.borderColor = escuro ? 'rgba(148,163,184,0.18)' : 'rgba(0,0,0,0.1)';
      try {
        Object.values(window.Chart.instances || {}).forEach(function (c) { c.update('none'); });
      } catch (_) {}
    }
    actualizarMenu();
  }

  /* ---------------- Interface (topbar) ---------------- */
  function rotuloActual() {
    var pref = ler(CHAVE_ESCALA, 'auto');
    return pref === 'auto' ? 'Auto (' + escalaEfectiva() + '%)' : escalaEfectiva() + '%';
  }

  function construirMenu(contentor) {
    var itensEscala = ESCALAS.map(function (e) {
      return '<li><button type="button" class="dropdown-item sige-pref-opcao" data-sige-escala="' + e.valor + '">' +
        '<span>' + e.rotulo + '</span><i class="bi bi-check2 sige-pref-visto" aria-hidden="true"></i></button></li>';
    }).join('');
    var botoesTema = TEMAS.map(function (t) {
      return '<button type="button" class="btn btn-sm sige-pref-tema" data-sige-tema="' + t.valor + '" aria-pressed="false">' +
        '<i class="bi ' + t.icone + '" aria-hidden="true"></i><span>' + t.rotulo + '</span></button>';
    }).join('');

    contentor.innerHTML =
      '<button type="button" class="btn btn-sm sige-pref-alternar" id="sigeBtnAlternarTema" title="Alternar modo Claro/Escuro" aria-label="Alternar modo Claro/Escuro">' +
        '<i class="bi bi-moon-stars-fill" aria-hidden="true"></i></button>' +
      '<div class="dropdown">' +
        '<button type="button" class="btn btn-sm sige-pref-botao text-nowrap" data-bs-toggle="dropdown" data-bs-auto-close="outside" aria-expanded="false" title="Ajuste de Ecrã e Aparência" aria-label="Ajuste de Ecrã e Aparência">' +
          '<i class="bi bi-aspect-ratio" aria-hidden="true"></i><span class="sige-pref-rotulo d-none d-xl-inline ms-1"></span>' +
        '</button>' +
        '<div class="dropdown-menu dropdown-menu-end shadow sige-pref-menu p-0">' +
          '<div class="sige-pref-cabecalho">' +
            '<div class="d-flex align-items-center justify-content-between gap-2">' +
              '<strong><i class="bi bi-arrows-angle-expand me-1" aria-hidden="true"></i>Ajuste de Ecrã</strong>' +
              '<span class="badge sige-pref-badge"></span>' +
            '</div>' +
            '<small>Adapta o tamanho do painel ao seu dispositivo para evitar o zoom manual do navegador.</small>' +
          '</div>' +
          '<ul class="list-unstyled mb-0 py-1">' +
            '<li><button type="button" class="dropdown-item sige-pref-opcao sige-pref-auto" data-sige-escala="auto">' +
              '<span><strong><i class="bi bi-magic me-1" aria-hidden="true"></i>Automático (Recomendado)</strong>' +
              '<small class="d-block">Adapta dinamicamente ao ecrã do seu computador</small></span>' +
              '<i class="bi bi-check2 sige-pref-visto" aria-hidden="true"></i></button></li>' +
            itensEscala +
          '</ul>' +
          '<div class="sige-pref-cabecalho border-top">' +
            '<strong><i class="bi bi-palette me-1" aria-hidden="true"></i>Aparência</strong>' +
            '<div class="sige-pref-temas mt-2" role="group" aria-label="Modo de cores">' + botoesTema + '</div>' +
          '</div>' +
        '</div>' +
      '</div>';

    contentor.addEventListener('click', function (ev) {
      var opEscala = ev.target.closest('[data-sige-escala]');
      if (opEscala) { definirEscala(opEscala.getAttribute('data-sige-escala')); return; }
      var opTema = ev.target.closest('.sige-pref-tema');
      if (opTema) { definirTema(opTema.getAttribute('data-sige-tema')); return; }
      if (ev.target.closest('#sigeBtnAlternarTema')) alternarTema();
    });
    actualizarMenu();
  }

  function actualizarMenu() {
    var cont = document.getElementById('sigePreferenciasEcra');
    if (!cont) return;
    var prefEscala = ler(CHAVE_ESCALA, 'auto');
    var prefTema = ler(CHAVE_TEMA, 'claro');
    var escuro = temaEfectivo() === 'escuro';
    var rotulo = rotuloActual();
    cont.querySelectorAll('.sige-pref-badge, .sige-pref-rotulo').forEach(function (el) { el.textContent = rotulo; });
    cont.querySelectorAll('[data-sige-escala]').forEach(function (el) {
      el.classList.toggle('active', el.getAttribute('data-sige-escala') === prefEscala);
    });
    cont.querySelectorAll('.sige-pref-tema').forEach(function (el) {
      var on = el.getAttribute('data-sige-tema') === prefTema;
      el.classList.toggle('active', on);
      el.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    var alt = document.getElementById('sigeBtnAlternarTema');
    if (alt) {
      alt.innerHTML = '<i class="bi ' + (escuro ? 'bi-sun-fill' : 'bi-moon-stars-fill') + '" aria-hidden="true"></i>';
      alt.title = escuro ? 'Mudar para o modo Claro' : 'Mudar para o modo Escuro';
      alt.setAttribute('aria-label', alt.title);
    }
  }

  /* ---------------- API pública ---------------- */
  function definirEscala(valor) {
    gravar(CHAVE_ESCALA, valor === 'auto' ? 'auto' : String(parseInt(valor, 10) || 100));
    aplicarEscala();
  }
  function definirTema(valor) {
    gravar(CHAVE_TEMA, ['claro', 'escuro', 'sistema'].indexOf(valor) >= 0 ? valor : 'claro');
    aplicarTema();
  }
  function alternarTema() {
    definirTema(temaEfectivo() === 'escuro' ? 'claro' : 'escuro');
  }

  window.SigePreferenciasEcra = {
    definirEscala: definirEscala,
    definirTema: definirTema,
    alternarTema: alternarTema,
    escalaEfectiva: escalaEfectiva,
    temaEfectivo: temaEfectivo
  };

  /* ---------------- Arranque ---------------- */
  aplicarTema();
  aplicarEscala();

  var temporizador = null;
  window.addEventListener('resize', function () {
    if (ler(CHAVE_ESCALA, 'auto') !== 'auto') return;
    clearTimeout(temporizador);
    temporizador = setTimeout(aplicarEscala, 150);
  });
  if (mqEscuro) {
    var aoMudarSistema = function () { if (ler(CHAVE_TEMA, 'claro') === 'sistema') aplicarTema(); };
    if (mqEscuro.addEventListener) mqEscuro.addEventListener('change', aoMudarSistema);
    else if (mqEscuro.addListener) mqEscuro.addListener(aoMudarSistema);
  }
  // Outro separador mudou a preferência: aplicar também aqui.
  window.addEventListener('storage', function (ev) {
    if (ev.key === CHAVE_ESCALA) aplicarEscala();
    if (ev.key === CHAVE_TEMA) aplicarTema();
  });
  // Impressão sempre em claro e a 100 %.
  window.addEventListener('beforeprint', function () {
    raiz.setAttribute('data-bs-theme', 'light');
    raiz.setAttribute('data-sige-tema', 'claro');
    raiz.style.removeProperty('zoom');
  });
  window.addEventListener('afterprint', function () { aplicarTema(); aplicarEscala(); });

  function iniciarInterface() {
    var cont = document.getElementById('sigePreferenciasEcra');
    if (cont && !cont.dataset.pronto) { cont.dataset.pronto = '1'; construirMenu(cont); }
    aplicarTema(); // Chart.js já carregado: acertar as cores dos gráficos
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciarInterface);
  else iniciarInterface();
})();
