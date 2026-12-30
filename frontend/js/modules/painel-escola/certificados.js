/**
 * SIGEIMA - PAINEL-ESCOLA | Certificados Oficiais
 * Ficheiro de código independente do menu: certificados.js
 * Isolamento estrito de painel: Nenhuma ligação entre painéis de níveis distintos.
 */
// ==================== 9. CERTIFICADOS (QR CODE) ====================
// carregarCertificados: usa-se a versao do js/app.js.

function verQrCodeGrande(qrSrc, codigo) {
  abrirModal('Autenticação Digital por QR Code', `
    <div class="text-center p-3">
      <img src="${qrSrc}" width="220" height="220" class="img-fluid border rounded p-2 mb-3 shadow-sm">
      <p class="font-monospace small text-muted">${codigo}</p>
      <div class="alert alert-info small mb-0">
        Qualquer cidadão ou instituição pode ler este QR Code com a câmara do telemóvel para certificar a autenticidade deste documento emitido pelo SIGEIMA.
      </div>
    </div>
  `);
}

// modalEmitirCertificado: usa-se a versao do js/app.js.

