// Manuais & Documentação: uma linha por portal (altura constante), só para o Super Administrador.
window.materialCarregar = async function () {
  const corpo = document.getElementById('materialPortaisCorpo');
  if (!corpo) return;
  try {
    const res = await apiFetch('/api/v1/material-portais/', { noCache: true });
    const grupos = new Map();
    (res?.data || []).forEach(i => { if (!grupos.has(i.grupo)) grupos.set(i.grupo, []); grupos.get(i.grupo).push(i); });
    const rotulo = i => i.tipo === 'Documentação' ? (i.formato === 'DOCX' ? 'Word' : 'PDF') : i.tipo;
    corpo.innerHTML = [...grupos].map(([grupo, itens]) => `<tr><td class="fw-semibold">${escapeHtml(grupo)}</td>
      <td class="text-end">${itens.map(i => `<button type="button" class="btn btn-sm btn-outline-primary ms-1 mb-1" data-material="${escapeHtml(i.id)}" data-nome="${escapeHtml(i.ficheiro)}">
        <i class="bi ${i.formato === 'DOCX' ? 'bi-file-earmark-word' : 'bi-file-earmark-pdf'} me-1"></i>${escapeHtml(rotulo(i))}</button>`).join('')}</td></tr>`).join('')
      || '<tr><td colspan="2" class="text-center text-muted py-4">Sem documentos disponíveis.</td></tr>';
    corpo.querySelectorAll('[data-material]').forEach(b => b.addEventListener('click', () => materialDescarregar(b)));
  } catch (e) {
    corpo.innerHTML = `<tr><td colspan="2" class="text-center text-danger py-4">${escapeHtml(e.message || 'Não foi possível carregar.')}</td></tr>`;
  }
};

window.materialDescarregar = async function (botao) {
  botao.disabled = true;
  try {
    const token = state.token || sessionStorage.getItem('sige_token');
    const resp = await fetch(formatarUrlApi(`/api/v1/material-portais/descarregar/?id=${encodeURIComponent(botao.dataset.material)}`),
      { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!resp.ok) throw new Error(`Erro ${resp.status} ao descarregar`);
    const url = URL.createObjectURL(await resp.blob());
    const a = document.createElement('a');
    a.href = url;
    a.download = botao.dataset.nome;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  } catch (e) {
    mostrarToast(e.message || 'Não foi possível descarregar.', 'danger');
  } finally {
    botao.disabled = false;
  }
};
