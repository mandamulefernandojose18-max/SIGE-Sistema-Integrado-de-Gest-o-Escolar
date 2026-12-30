/**
 * SIGEIMA — Ferramentas: Script da Página do Prompt do Gateway
 * Ficheiro estático autónomo e compatível com políticas CSP rigorosas (sem scripts inline).
 * Fornece cópia acessível com fallback (navigator.clipboard -> Range + execCommand)
 * e gestão da região acessível aria-live.
 */
(function () {
  'use strict';

  function inicializarPromptGateway() {
    const btnCopiar = document.getElementById('btnCopiarPrompt');
    const preElemento = document.getElementById('conteudoPrompt');
    const statusCopiado = document.getElementById('statusCopiado');
    const linkDownload = document.getElementById('btnDescarregarPrompt');

    if (!btnCopiar || !preElemento) return;

    // O download envia o token no cabeçalho Authorization (nunca na URL: o endereço ficaria nos registos do servidor,
    // no histórico e no Referer). Descarrega-se como ficheiro através de um blob.
    if (linkDownload) {
      linkDownload.addEventListener('click', async function (ev) {
        let token = '';
        try { token = sessionStorage.getItem('sige_token') || ''; } catch (_) {}
        if (!token) return;                       // sem sessão: segue o link normal (o servidor responde 401)
        ev.preventDefault();
        try {
          const res = await fetch(linkDownload.getAttribute('href') || '/ferramentas/prompt-gateway/descarregar', {
            headers: { Authorization: 'Bearer ' + token }
          });
          if (!res.ok) throw new Error('HTTP ' + res.status);
          const blob = await res.blob();
          const cd = res.headers.get('content-disposition') || '';
          const nome = (/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd) || [])[1] || 'prompt-gateway.txt';
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = decodeURIComponent(nome);
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
        } catch (_) { /* o botão Copiar continua disponível */ }
      });
    }

    let timeoutAviso = null;

    function exibirFeedbackCopiado() {
      if (!statusCopiado) return;
      if (timeoutAviso) {
        clearTimeout(timeoutAviso);
      }

      statusCopiado.textContent = 'Copiado!';
      statusCopiado.classList.remove('visually-hidden');
      statusCopiado.setAttribute('aria-hidden', 'false');

      if (btnCopiar) {
        btnCopiar.classList.remove('btn-primary');
        btnCopiar.classList.add('btn-success');
        const icone = btnCopiar.querySelector('i');
        if (icone) {
          icone.className = 'bi bi-check2-circle me-1';
        }
      }

      timeoutAviso = setTimeout(function () {
        statusCopiado.textContent = '';
        statusCopiado.classList.add('visually-hidden');
        statusCopiado.setAttribute('aria-hidden', 'true');
        if (btnCopiar) {
          btnCopiar.classList.remove('btn-success');
          btnCopiar.classList.add('btn-primary');
          const icone = btnCopiar.querySelector('i');
          if (icone) {
            icone.className = 'bi bi-clipboard me-1';
          }
        }
      }, 2500);
    }

    async function copiarTextoPrompt() {
      const texto = preElemento.textContent || '';
      if (!texto) return;

      // 1. Abordagem primária: navigator.clipboard.writeText
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        try {
          await navigator.clipboard.writeText(texto);
          exibirFeedbackCopiado();
          return;
        } catch (errClipboard) {
          console.warn('[PROMPT GATEWAY] navigator.clipboard indisponível ou rejeitado, a recorrer a fallback:', errClipboard);
        }
      }

      // 2. Abordagem alternativa: Selecção Range + execCommand('copy')
      try {
        const selecao = window.getSelection();
        if (selecao) {
          const range = document.createRange();
          range.selectNodeContents(preElemento);
          selecao.removeAllRanges();
          selecao.addRange(range);

          const copiadoComSucesso = document.execCommand('copy');
          selecao.removeAllRanges();

          if (copiadoComSucesso) {
            exibirFeedbackCopiado();
            return;
          }
        }
      } catch (errRange) {
        console.warn('[PROMPT GATEWAY] Fallback Range + execCommand falhou:', errRange);
      }

      // 3. Abordagem de reserva extrema: elemento textarea temporário
      try {
        const textareaTemp = document.createElement('textarea');
        textareaTemp.value = texto;
        textareaTemp.setAttribute('readonly', '');
        textareaTemp.style.position = 'fixed';
        textareaTemp.style.top = '-9999px';
        textareaTemp.style.left = '-9999px';
        document.body.appendChild(textareaTemp);
        textareaTemp.select();
        const sucessoTextarea = document.execCommand('copy');
        document.body.removeChild(textareaTemp);

        if (sucessoTextarea) {
          exibirFeedbackCopiado();
        }
      } catch (errFinal) {
        console.error('[PROMPT GATEWAY] Não foi possível copiar o texto:', errFinal);
      }
    }

    btnCopiar.addEventListener('click', copiarTextoPrompt);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', inicializarPromptGateway);
  } else {
    inicializarPromptGateway();
  }

  // Exportar para utilização modular no ecossistema SPA do SIGEIMA
  if (typeof window !== 'undefined') {
    window.inicializarPromptGateway = inicializarPromptGateway;
  }
})();
