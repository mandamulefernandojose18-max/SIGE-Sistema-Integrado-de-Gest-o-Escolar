// SIGEIMA — Destaque animado do menu lateral (estilos em css/sigeima-menu-interacao.css).
// Faz três coisas, sem alterar a estrutura do menu nem o app.js:
//   1. etiqueta cada entrada com a família (cor) e com a indicação de levar ou não a seta «Entrar»;
//   2. leva o holofote de luz atrás do cursor (--mx/--my);
//   3. ao clicar, lança a onda, a barra de progresso e o estado «a entrar».
(function () {
  'use strict';

  var EASE = 'cubic-bezier(.22, 1, .36, 1)';
  var menu = document.getElementById('sidebarNavItems');
  if (!menu) return;

  var reduz = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

  // ---- 1. Etiquetas por entrada ------------------------------------------------------------------
  var etiquetaPendente = false;

  function etiquetar() {
    etiquetaPendente = false;
    var ligacoes = menu.querySelectorAll('.nav-link');
    for (var i = 0; i < ligacoes.length; i++) {
      var link = ligacoes[i];
      var icone = link.querySelector('i[data-sige-ic]');
      var fam = icone ? icone.getAttribute('data-sige-ic') : '';
      if (fam && link.getAttribute('data-sige-fam') !== fam) link.setAttribute('data-sige-fam', fam);
      // Contador (homologação, alertas) e grupos com seta própria não levam a seta «Entrar».
      var seta = link.querySelector('.badge, i[class*="bi-chevron"], i[class*="bi-caret"]') ? '0' : '1';
      if (link.getAttribute('data-sige-seta') !== seta) link.setAttribute('data-sige-seta', seta);
    }
  }

  function agendarEtiquetas() {
    if (etiquetaPendente) return;
    etiquetaPendente = true;
    window.requestAnimationFrame(etiquetar);
  }

  // ---- 2. Holofote que segue o cursor ------------------------------------------------------------
  var quadroPendente = false, ultimo = null;

  function moverHolofote() {
    quadroPendente = false;
    if (!ultimo) return;
    var r = ultimo.link.getBoundingClientRect();
    ultimo.link.style.setProperty('--mx', Math.round(ultimo.x - r.left) + 'px');
    ultimo.link.style.setProperty('--my', Math.round(ultimo.y - r.top) + 'px');
  }

  function aoMover(e) {
    if (reduz || e.pointerType === 'touch') return;
    var link = e.target.closest ? e.target.closest('.nav-link') : null;
    if (!link || !menu.contains(link)) return;
    ultimo = { link: link, x: e.clientX, y: e.clientY };
    if (!quadroPendente) {
      quadroPendente = true;
      window.requestAnimationFrame(moverHolofote);
    }
  }

  // ---- 3. Efeito de clique -----------------------------------------------------------------------
  function removerEfeitos(link) {
    var antigos = link.querySelectorAll('sige-fx');
    for (var i = 0; i < antigos.length; i++) antigos[i].remove();
  }

  function onda(link, x, y) {
    if (reduz || !link.animate) return;
    var r = link.getBoundingClientRect();
    var cx = x - r.left, cy = y - r.top;
    var raio = Math.ceil(Math.hypot(Math.max(cx, r.width - cx), Math.max(cy, r.height - cy)));

    removerEfeitos(link);
    var fx = document.createElement('sige-fx');
    fx.setAttribute('aria-hidden', 'true');
    var circulo = document.createElement('sige-onda');
    circulo.style.cssText = 'width:' + raio * 2 + 'px;height:' + raio * 2 + 'px;left:' + (cx - raio) + 'px;top:' + (cy - raio) + 'px';
    var barra = document.createElement('sige-barra');
    fx.appendChild(circulo);
    fx.appendChild(barra);
    link.appendChild(fx);

    circulo.animate([{ transform: 'scale(0)', opacity: 0.9 }, { transform: 'scale(1)', opacity: 0 }],
      { duration: 650, easing: EASE, fill: 'forwards' });
    barra.animate([{ transform: 'scaleX(0)', opacity: 1 }, { transform: 'scaleX(1)', opacity: 1, offset: 0.7 }, { transform: 'scaleX(1)', opacity: 0 }],
      { duration: 800, easing: EASE, fill: 'forwards' });
    window.setTimeout(function () { if (fx.parentNode) fx.remove(); }, 900);
  }

  function aoPremir(e) {
    if (e.button > 0) return;   // só o botão principal (ou o toque)
    var link = e.target.closest ? e.target.closest('.nav-link') : null;
    if (link && menu.contains(link)) onda(link, e.clientX, e.clientY);
  }

  function aoClicar(e) {
    var link = e.target.closest ? e.target.closest('.nav-link') : null;
    if (!link || !menu.contains(link)) return;
    if (e.detail === 0) {   // Enter ou espaço no teclado: sem posição do cursor, a onda sai do centro
      var r = link.getBoundingClientRect();
      onda(link, r.left + r.width / 2, r.top + r.height / 2);
    }
    link.classList.add('sige-entrando');
    window.clearTimeout(link._sigeEntrando);
    link._sigeEntrando = window.setTimeout(function () { link.classList.remove('sige-entrando'); }, 800);
  }

  function iniciar() {
    etiquetar();
    // O menu é redesenhado conforme o perfil e o plano, e os ícones são decorados por js/sigeima-menu-icones.js.
    new MutationObserver(agendarEtiquetas).observe(menu, {
      childList: true, subtree: true, attributes: true, attributeFilter: ['data-sige-ic']
    });
    menu.addEventListener('pointermove', aoMover, { passive: true });
    menu.addEventListener('pointerdown', aoPremir, { passive: true });
    menu.addEventListener('click', aoClicar);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();
