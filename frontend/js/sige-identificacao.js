/**
 * SIGE - Documentos de identificação e fotografia meio corpo (alunos, professores e funcionários).
 *
 *   SigeId.bloco(prefixo, titular, id)   HTML do campo (titular: 'aluno' | 'professor' | 'funcionario' | 'eu')
 *   SigeId.montar(prefixo)               carrega a lista (depois de o HTML estar na página)
 *   SigeId.enviarPendentes(prefixo, id)  no cadastro novo: envia os ficheiros escolhidos quando já há id
 *   SigeId.fotoHtml(prefixo, temFoto) / SigeId.fotoValor(prefixo) / SigeId.validarFoto(dataUrl)
 */
(function () {
  'use strict';
  var API = '/api/v1/documentos-identificacao';
  var TIPOS = ['Bilhete de Identidade', 'Passaporte', 'DIRE', 'Cédula Pessoal', 'Certidão de Nascimento',
    'Cartão de Eleitor', 'Carta de Condução', 'NUIT', 'Outro'];
  var blocos = {}, fotos = {};

  function esc(t) {
    var d = document.createElement('div');
    d.textContent = t == null ? '' : String(t);
    return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function el(id) { return document.getElementById(id); }
  function aviso(msg, tipo) {
    if (typeof mostrarToast === 'function') mostrarToast(msg, tipo || 'info'); else alert(msg);
  }

  function bloco(prefixo, titular, id) {
    blocos[prefixo] = { titular: titular, id: id || null, pendentes: [] };
    var exportar = id || titular === 'eu'
      ? '<button type="button" class="btn btn-outline-secondary btn-sm" onclick="SigeId.exportar(\'' + prefixo + '\')"><i class="bi bi-file-earmark-zip me-1"></i>Exportar</button>'
      : '';
    return '<div class="border rounded p-2" data-sige-docs="' + prefixo + '">' +
      '<div class="d-flex justify-content-between align-items-center mb-1">' +
      '<span class="fw-bold small">Documentos de identificação <span class="text-muted fw-normal">(opcional)</span></span>' + exportar + '</div>' +
      '<div id="' + prefixo + '_docs_lista" class="small mb-1"></div>' +
      '<div class="row g-2">' +
      '<div class="col-sm-5"><select id="' + prefixo + '_docs_tipo" class="form-select form-select-sm">' +
      TIPOS.map(function (t) { return '<option>' + esc(t) + '</option>'; }).join('') + '</select></div>' +
      '<div class="col-sm-7"><input type="file" id="' + prefixo + '_docs_ficheiro" class="form-control form-control-sm" accept=".pdf,.jpg,.jpeg,.png" onchange="SigeId.escolher(\'' + prefixo + '\', this)"></div>' +
      '</div></div>';
  }

  function linha(prefixo, rotulo, acoes) {
    return '<div class="d-flex justify-content-between align-items-center border-bottom py-1 gap-2">' +
      '<span class="text-truncate">' + rotulo + '</span><span class="text-nowrap">' + acoes + '</span></div>';
  }

  function desenharPendentes(prefixo) {
    var lista = el(prefixo + '_docs_lista');
    if (!lista) return;
    lista.innerHTML = blocos[prefixo].pendentes.map(function (p, i) {
      return linha(prefixo, esc(p.tipo) + ' · ' + esc(p.ficheiro.name),
        '<button type="button" class="btn btn-link btn-sm text-danger p-0" onclick="SigeId.retirar(\'' + prefixo + '\',' + i + ')"><i class="bi bi-trash"></i></button>');
    }).join('');
  }

  function montar(prefixo) {
    var b = blocos[prefixo], lista = el(prefixo + '_docs_lista');
    if (!b || !lista) return Promise.resolve();
    if (!b.id && b.titular !== 'eu') { desenharPendentes(prefixo); return Promise.resolve(); }
    var q = '?titular=' + b.titular + (b.id ? '&id=' + encodeURIComponent(b.id) : '');
    return apiFetch(API + q, { noCache: true }).then(function (r) {
      var docs = (r && r.data) || [];
      lista.innerHTML = docs.length ? docs.map(function (d) {
        return linha(prefixo, esc(d.tipo) + ' · ' + esc(d.nome),
          '<button type="button" class="btn btn-link btn-sm p-0 me-2" title="Descarregar" onclick="SigeId.descarregar(\'' + esc(d.id) + '\', \'' + esc(d.nome) + '\')"><i class="bi bi-download"></i></button>' +
          '<button type="button" class="btn btn-link btn-sm text-danger p-0" title="Apagar" onclick="SigeId.apagar(\'' + prefixo + '\', \'' + esc(d.id) + '\')"><i class="bi bi-trash"></i></button>');
      }).join('') : '<span class="text-muted">Nenhum documento carregado.</span>';
    }).catch(function (e) {
      lista.innerHTML = '<span class="text-danger">' + esc((e && e.message) || 'Não foi possível carregar os documentos.') + '</span>';
    });
  }

  function enviar(titular, id, tipo, ficheiro) {
    var f = new FormData();
    f.append('titular', titular);
    if (id) f.append('id', id);
    f.append('tipo', tipo);
    f.append('ficheiro', ficheiro);
    return apiFetch(API + '/', { method: 'POST', body: f, timeout: 120000 }).then(function (r) {
      if (!r || !r.success) throw new Error((r && r.message) || 'Não foi possível carregar o documento.');
      return r;
    });
  }

  function escolher(prefixo, input) {
    var b = blocos[prefixo], ficheiro = input.files && input.files[0];
    if (!b || !ficheiro) return;
    input.value = '';
    if (!/\.(pdf|jpe?g|png)$/i.test(ficheiro.name)) return aviso('Carregue o documento em PDF, JPG ou PNG.', 'danger');
    if (ficheiro.size > 5 * 1024 * 1024) return aviso('O ficheiro não pode ter mais de 5 MB.', 'danger');
    var tipo = el(prefixo + '_docs_tipo').value;
    if (!b.id && b.titular !== 'eu') {
      b.pendentes.push({ tipo: tipo, ficheiro: ficheiro });
      return desenharPendentes(prefixo);
    }
    enviar(b.titular, b.id, tipo, ficheiro).then(function () {
      aviso('Documento carregado.', 'success');
      return montar(prefixo);
    }).catch(function (e) { aviso(e.message, 'danger'); });
  }

  function retirar(prefixo, i) { blocos[prefixo].pendentes.splice(i, 1); desenharPendentes(prefixo); }

  // Depois de criar o registo: envia o que ficou escolhido; devolve as falhas em texto (vazio = tudo bem)
  function enviarPendentes(prefixo, id) {
    var b = blocos[prefixo];
    if (!b || !b.pendentes.length || !id) return Promise.resolve('');
    var falhas = [];
    return b.pendentes.reduce(function (antes, p) {
      return antes.then(function () {
        return enviar(b.titular, id, p.tipo, p.ficheiro).catch(function (e) { falhas.push(p.ficheiro.name + ': ' + e.message); });
      });
    }, Promise.resolve()).then(function () { b.pendentes = []; return falhas.join('\n'); });
  }

  function descarregar(docId, nome) { return downloadFicheiroBinario(API + '/' + docId + '/', nome); }

  function apagar(prefixo, docId) {
    if (!confirm('Apagar este documento? Não pode ser recuperado.')) return;
    apiFetch(API + '/' + docId + '/', { method: 'DELETE' }).then(function () { return montar(prefixo); })
      .catch(function (e) { aviso(e.message || 'Não foi possível apagar.', 'danger'); });
  }

  function exportar(prefixo) {
    var b = blocos[prefixo];
    return downloadFicheiroBinario(API + '/exportar?titular=' + b.titular + (b.id ? '&id=' + encodeURIComponent(b.id) : ''), 'identificacao.zip');
  }

  function exportarPessoal() { return downloadFicheiroBinario(API + '/exportar?titular=pessoal', 'Identificacao_Pessoal.zip'); }

  // Janela só com os documentos de uma pessoa (botão nas listas)
  function abrir(titular, id, nome) {
    abrirModal('Identificação: ' + esc(nome || ''), bloco('docsJanela', titular, id));
    montar('docsJanela');
  }

  // ---------------------------------------------------------------- fotografia meio corpo
  function validarFoto(dataUrl) {
    return apiFetch(API + '/validar-foto/', { method: 'POST', body: JSON.stringify({ foto_base64: dataUrl }) }).then(function (r) {
      if (!r || !r.success) throw new Error((r && r.message) || 'Fotografia recusada.');
    });
  }

  function reduzir(ficheiro) {
    return new Promise(function (resolve, reject) {
      var leitor = new FileReader();
      leitor.onerror = function () { reject(new Error('Não foi possível ler a imagem.')); };
      leitor.onload = function () {
        var img = new Image();
        img.onerror = function () { reject(new Error('Imagem inválida.')); };
        img.onload = function () {
          var escala = Math.min(1, 480 / Math.max(img.width, img.height));
          var c = document.createElement('canvas');
          c.width = Math.round(img.width * escala); c.height = Math.round(img.height * escala);
          var g = c.getContext('2d');
          g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
          g.drawImage(img, 0, 0, c.width, c.height);
          resolve(c.toDataURL('image/jpeg', 0.85));
        };
        img.src = leitor.result;
      };
      leitor.readAsDataURL(ficheiro);
    });
  }

  function fotoHtml(prefixo) {
    fotos[prefixo] = undefined;   // undefined = inalterada; '' = removida; data URL = nova
    return '<div class="border rounded p-2"><span class="fw-bold small">Fotografia meio corpo <span class="text-muted fw-normal">(opcional)</span></span>' +
      '<div class="d-flex align-items-center gap-2 mt-1">' +
      '<img id="' + prefixo + '_foto_img" alt="" style="width:56px;height:56px;object-fit:cover;border-radius:6px;border:1px solid #ccc;display:none;">' +
      '<input type="file" id="' + prefixo + '_foto_input" class="form-control form-control-sm" accept="image/jpeg,image/png,image/webp" onchange="SigeId.escolherFoto(\'' + prefixo + '\', this)">' +
      '<button type="button" id="' + prefixo + '_foto_apagar" class="btn btn-outline-danger btn-sm" style="display:none;" onclick="SigeId.removerFoto(\'' + prefixo + '\')" title="Remover fotografia"><i class="bi bi-trash"></i></button>' +
      '</div></div>';
  }

  function previa(prefixo, src) {
    var img = el(prefixo + '_foto_img'), apagarBtn = el(prefixo + '_foto_apagar');
    if (!img) return;
    img.style.display = src ? 'block' : 'none';
    if (src) img.src = src; else img.removeAttribute('src');
    if (apagarBtn) apagarBtn.style.display = src ? '' : 'none';
  }

  // Recusada pelo servidor → sai logo do formulário (não fica na memória nem é enviada)
  function escolherFoto(prefixo, input) {
    var f = input.files && input.files[0];
    if (!f) return;
    reduzir(f).then(function (url) {
      return validarFoto(url).then(function () {
        fotos[prefixo] = url;
        previa(prefixo, url);
        if (prefixo === 'minha') guardarMinhaFoto(url);
      });
    }).catch(function (e) {
      input.value = '';
      aviso(e.message, 'danger');
    });
  }

  function removerFoto(prefixo) {
    fotos[prefixo] = '';
    var i = el(prefixo + '_foto_input'); if (i) i.value = '';
    previa(prefixo, '');
    if (prefixo === 'minha') guardarMinhaFoto('');
  }

  function fotoValor(prefixo) { return fotos[prefixo]; }

  function carregarFoto(prefixo, url) {
    apiFetch(url, { noCache: true }).then(function (r) {
      var foto = r && r.data && r.data.foto_base64;
      if (foto && fotos[prefixo] === undefined) previa(prefixo, foto);
    }).catch(function () { /* a fotografia é opcional */ });
  }

  // ---------------------------------------------------------------- os meus (professor / funcionário)
  function guardarMinhaFoto(url) {
    apiFetch(API + '/minha-foto/', { method: 'PUT', body: JSON.stringify({ foto_base64: url }) }).then(function (r) {
      aviso((r && r.message) || 'Fotografia guardada.', 'success');
    }).catch(function (e) { aviso(e.message || 'Não foi possível guardar a fotografia.', 'danger'); });
  }

  function meusHtml() { return fotoHtml('minha') + '<div class="mt-2">' + bloco('meus', 'eu', null) + '</div>'; }
  function montarMeus() { montar('meus'); carregarFoto('minha', API + '/minha-foto/'); }

  function meus() {
    abrirModal('Os meus documentos de identificação', meusHtml());
    montarMeus();
  }

  window.SigeId = {
    bloco: bloco, montar: montar, escolher: escolher, retirar: retirar, enviarPendentes: enviarPendentes,
    descarregar: descarregar, apagar: apagar, exportar: exportar, exportarPessoal: exportarPessoal, abrir: abrir,
    validarFoto: validarFoto, fotoHtml: fotoHtml, escolherFoto: escolherFoto, removerFoto: removerFoto,
    fotoValor: fotoValor, carregarFoto: carregarFoto, meus: meus, meusHtml: meusHtml, montarMeus: montarMeus
  };

  // ---------------------------------------------------------------- repetente e disciplinas (matrícula)
  var disc = {};  // prefixo -> { aluno, inscritas: [ids], marcadas: {id: bool} }

  function repetenteHtml(p, a) {
    a = a || {};
    disc[p] = { aluno: a.id || '', inscritas: (a.disciplinas_inscritas || []).map(function (d) { return d.id; }), marcadas: {}, dados: [] };
    return '<div class="col-md-3"><label class="form-label small fw-bold text-primary">Repetente?</label>' +
      '<select id="' + p + 'Repetente" class="form-select border-primary fw-semibold" onchange="SigeRepetente.carregar(\'' + p + '\')">' +
      '<option value="nao"' + (a.repetente ? '' : ' selected') + '>Não</option>' +
      '<option value="sim"' + (a.repetente ? ' selected' : '') + '>Sim</option></select></div>' +
      '<div class="col-md-9"><label class="form-label small fw-semibold">Disciplinas a frequentar <span id="' + p + 'DiscNota" class="badge bg-light text-dark border"></span></label>' +
      '<div id="' + p + 'Disciplinas" class="border rounded p-2 row g-1 m-0"><span class="text-muted small">Seleccione primeiro a classe.</span></div></div>';
  }

  function desenharDisciplinas(p) {
    var s = disc[p], caixa = el(p + 'Disciplinas'), nota = el(p + 'DiscNota');
    if (!s || !caixa) return;
    var rep = el(p + 'Repetente').value === 'sim';
    var reprovadas = s.dados.filter(function (d) { return d.reprovou; });
    nota.textContent = !rep ? 'Todas as da classe/secção'
      : s.historico ? reprovadas.length + ' reprovada(s) detectada(s)' : 'Sem registo anterior: seleccione';
    nota.style.display = s.dados.length ? '' : 'none';
    caixa.innerHTML = s.dados.length ? s.dados.map(function (d) {
      var marcada = true;
      if (rep) {
        if (s.marcadas[d.id] !== undefined) marcada = s.marcadas[d.id];
        else if (s.inscritas.length) marcada = s.inscritas.indexOf(d.id) >= 0;
        else marcada = d.reprovou;
      }
      var info = rep && d.media != null ? ' <span class="' + (d.reprovou ? 'text-danger' : 'text-muted') + '">(' + d.media + ' em ' + esc(d.ano) + ')</span>' : '';
      return '<div class="col-sm-6 col-lg-4"><div class="form-check mb-0">' +
        '<input class="form-check-input" type="checkbox" id="' + p + 'D_' + d.id + '" data-disc="' + d.id + '"' +
        (marcada ? ' checked' : '') + (rep ? '' : ' disabled') + ' onchange="SigeRepetente.marcar(\'' + p + '\', this)">' +
        '<label class="form-check-label small" for="' + p + 'D_' + d.id + '">' + esc(d.nome) + info + '</label></div></div>';
    }).join('') : '<span class="text-muted small">Ainda não há disciplinas cadastradas para esta classe.</span>';
  }

  function carregarDisciplinas(p) {
    var s = disc[p], caixa = el(p + 'Disciplinas');
    if (!s || !caixa) return;
    var classe = (el(p + 'Classe') || {}).value || '';
    if (!classe) { caixa.innerHTML = '<span class="text-muted small">Seleccione primeiro a classe.</span>'; return; }
    var q = '?classe=' + encodeURIComponent(classe) + '&area=' + encodeURIComponent((el(p + 'Area') || {}).value || '');
    var numero = ((el(p + 'NumDoc') || {}).value || '').trim();
    if (s.aluno) q += '&aluno_id=' + encodeURIComponent(s.aluno);
    else if (numero) q += '&numero_documento=' + encodeURIComponent(numero);
    var pedido = s.pedido = q;
    apiFetch('/api/v1/alunos/disciplinas-inscricao' + q, { noCache: true }).then(function (r) {
      if (s.pedido !== pedido) return;
      s.dados = (r && r.data) || [];
      s.historico = !!(r && r.historico);
      desenharDisciplinas(p);
    }).catch(function () { caixa.innerHTML = '<span class="text-danger small">Não foi possível carregar as disciplinas.</span>'; });
  }

  // Campos a juntar ao pedido de matrícula/edição; `erro` quando o repetente não escolheu nada
  function lerRepetente(p) {
    var s = disc[p];
    if (!el(p + 'Repetente') || !s) return { campos: {} };
    var rep = el(p + 'Repetente').value === 'sim';
    var ids = rep ? Array.prototype.map.call(document.querySelectorAll('#' + p + 'Disciplinas input:checked'),
      function (c) { return c.getAttribute('data-disc'); }) : [];
    if (rep && s.dados.length && !ids.length) return { erro: 'Aluno repetente: seleccione as disciplinas que vai frequentar.' };
    return { campos: { repetente: rep, disciplinas_inscritas: ids } };
  }

  window.SigeRepetente = {
    html: repetenteHtml, carregar: carregarDisciplinas, ler: lerRepetente,
    marcar: function (p, c) { disc[p].marcadas[c.getAttribute('data-disc')] = c.checked; }
  };
})();
