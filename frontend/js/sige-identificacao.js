/**
 * SIGEIMA - Documentos de identificação e fotografia meio corpo (alunos, professores e funcionários).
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
      '<div class="d-flex align-items-center flex-wrap gap-2 mt-1">' +
      '<img id="' + prefixo + '_foto_img" alt="" style="width:56px;height:56px;object-fit:cover;border-radius:6px;border:1px solid #ccc;display:none;">' +
      '<input type="file" id="' + prefixo + '_foto_input" class="d-none" accept="image/jpeg,image/png,image/webp" onchange="SigeId.escolherFoto(\'' + prefixo + '\', this)">' +
      '<button type="button" class="btn btn-outline-primary btn-sm text-nowrap" onclick="document.getElementById(\'' + prefixo + '_foto_input\').click()"><i class="bi bi-upload me-1"></i>Importar foto</button>' +
      '<span class="small text-muted">ou</span>' +
      '<button type="button" class="btn btn-outline-primary btn-sm text-nowrap" onclick="SigeId.tirarFoto(\'' + prefixo + '\')"><i class="bi bi-camera me-1"></i>Tirar foto</button>' +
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
        input.value = '';
        if (prefixo === 'minha') guardarMinhaFoto(url);
      });
    }).catch(function (e) {
      input.value = '';
      aviso(e.message, 'danger');
    });
  }

  function tirarFoto(prefixo) {
    camara(function (url) {
      return validarFoto(url).then(function () {
        fotos[prefixo] = url;
        previa(prefixo, url);
        if (prefixo === 'minha') guardarMinhaFoto(url);
      });
    });
  }

  // Câmara do aparelho: `aceitar(dataUrl)` valida; se recusar, a imagem é descartada e pode tirar outra
  function camara(aceitar) {
    var midia = navigator.mediaDevices;
    if (!midia || !midia.getUserMedia) return aviso('Este navegador não permite usar a câmara. Importe a fotografia.', 'danger');
    var fundo = document.createElement('div');
    fundo.setAttribute('data-sige-camara', '1');
    fundo.style.cssText = 'position:fixed;inset:0;z-index:20000;background:rgba(0,0,0,.85);display:flex;align-items:center;justify-content:center;padding:12px;';
    fundo.innerHTML = '<div class="bg-body rounded p-3 text-center" style="max-width:520px;width:100%;">' +
      '<video autoplay playsinline muted class="rounded w-100 bg-dark" style="max-height:60vh;"></video>' +
      '<div class="small text-danger my-1" data-erro></div>' +
      '<div class="d-flex justify-content-center gap-2 flex-wrap">' +
      '<button type="button" class="btn btn-primary btn-sm" data-capturar disabled><i class="bi bi-camera me-1"></i>Capturar</button>' +
      '<button type="button" class="btn btn-outline-secondary btn-sm" data-trocar><i class="bi bi-arrow-repeat me-1"></i>Trocar câmara</button>' +
      '<button type="button" class="btn btn-light btn-sm" data-cancelar>Cancelar</button></div></div>';
    document.body.appendChild(fundo);
    var video = fundo.querySelector('video'), erro = fundo.querySelector('[data-erro]');
    var capturar = fundo.querySelector('[data-capturar]');
    var lado = 'user', fluxo = null, fechado = false;

    function parar() { if (fluxo) fluxo.getTracks().forEach(function (t) { t.stop(); }); fluxo = null; }
    function fechar() {
      fechado = true; parar(); fundo.remove();
      document.removeEventListener('hidden.bs.modal', fechar);
    }
    function ligar() {
      parar(); capturar.disabled = true; erro.textContent = '';
      midia.getUserMedia({ video: { facingMode: { ideal: lado } }, audio: false }).then(function (s) {
        if (fechado) return s.getTracks().forEach(function (t) { t.stop(); });
        fluxo = s; video.srcObject = s; capturar.disabled = false;
      }).catch(function (e) {
        erro.textContent = e && e.name === 'NotAllowedError'
          ? 'Autorize o acesso à câmara nas definições do navegador e tente de novo.'
          : 'Não foi possível abrir a câmara deste aparelho. Importe a fotografia.';
      });
    }
    capturar.onclick = function () {
      if (!video.videoWidth) return;
      var escala = Math.min(1, 480 / Math.max(video.videoWidth, video.videoHeight));
      var c = document.createElement('canvas');
      c.width = Math.round(video.videoWidth * escala); c.height = Math.round(video.videoHeight * escala);
      c.getContext('2d').drawImage(video, 0, 0, c.width, c.height);
      capturar.disabled = true; erro.textContent = '';
      aceitar(c.toDataURL('image/jpeg', 0.85)).then(fechar).catch(function (e) {
        erro.textContent = (e && e.message) || 'Fotografia recusada.';
        capturar.disabled = false;
      });
    };
    fundo.querySelector('[data-trocar]').onclick = function () { lado = lado === 'user' ? 'environment' : 'user'; ligar(); };
    fundo.querySelector('[data-cancelar]').onclick = fechar;
    document.addEventListener('hidden.bs.modal', fechar);
    ligar();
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
    validarFoto: validarFoto, camara: camara, tirarFoto: tirarFoto, fotoHtml: fotoHtml, escolherFoto: escolherFoto, removerFoto: removerFoto,
    fotoValor: fotoValor, carregarFoto: carregarFoto, meus: meus, meusHtml: meusHtml, montarMeus: montarMeus
  };

  // ---------------------------------------------------------------- última escola e documentos do processo (matrícula)
  var DOCS_PROCESSO = [['BI', 'BI'], ['PASSAPORTE', 'Passaporte'], ['DIRE', 'DIRE'], ['CERTIDAO_NASCIMENTO', 'Certidão de Nascimento'],
    ['BOLETIM_NASCIMENTO', 'Boletim de Nascimento'], ['CEDULA', 'Cédula Pessoal'], ['CERTIFICADO_ANTERIOR', 'Certificado da classe anterior']];

  function processoHtml(p, a) {
    a = a || {};
    var marcados = a.documentos_processo || [];
    return '<div class="col-md-6"><label class="form-label small fw-semibold">Última escola frequentada</label>' +
      '<input type="text" id="' + p + 'UltimaEscola" class="form-control" maxlength="150" value="' + esc(a.ultima_escola || '') + '"></div>' +
      '<div class="col-md-2"><label class="form-label small fw-semibold">Ano</label>' +
      '<input type="text" id="' + p + 'UltimaEscolaAno" class="form-control" inputmode="numeric" maxlength="4" placeholder="Ex.: 2025" value="' + esc(a.ultima_escola_ano || '') + '"></div>' +
      '<div class="col-md-4"><label class="form-label small fw-semibold">Documentação do Processo Individual entregue?</label>' +
      '<select id="' + p + 'DocsEntregues" class="form-select" onchange="SigeProcesso.alternar(\'' + p + '\')">' +
      '<option value="nao"' + (marcados.length ? '' : ' selected') + '>Não</option>' +
      '<option value="sim"' + (marcados.length ? ' selected' : '') + '>Sim</option></select></div>' +
      '<div class="col-12" id="' + p + 'DocsLista"' + (marcados.length ? '' : ' style="display:none;"') + '><div class="border rounded p-2 row g-1 m-0">' +
      DOCS_PROCESSO.map(function (d) {
        return '<div class="col-sm-6 col-lg-3"><div class="form-check mb-0">' +
          '<input class="form-check-input" type="checkbox" id="' + p + 'Doc_' + d[0] + '" value="' + d[0] + '"' + (marcados.indexOf(d[0]) >= 0 ? ' checked' : '') + '>' +
          '<label class="form-check-label small" for="' + p + 'Doc_' + d[0] + '">' + esc(d[1]) + '</label></div></div>';
      }).join('') + '</div></div>';
  }

  function processoAlternar(p) {
    el(p + 'DocsLista').style.display = el(p + 'DocsEntregues').value === 'sim' ? '' : 'none';
  }

  function processoLer(p) {
    if (!el(p + 'DocsEntregues')) return { campos: {} };
    var ano = el(p + 'UltimaEscolaAno').value.trim();
    if (ano && !/^(19|20)\d{2}$/.test(ano)) return { erro: 'Última escola: indique o ano com 4 algarismos (ex.: 2025).' };
    var sim = el(p + 'DocsEntregues').value === 'sim';
    var docs = sim ? Array.prototype.map.call(document.querySelectorAll('#' + p + 'DocsLista input:checked'), function (c) { return c.value; }) : [];
    if (sim && !docs.length) return { erro: 'Documentação entregue «Sim»: assinale os documentos entregues.' };
    return { campos: { ultima_escola: el(p + 'UltimaEscola').value.trim(), ultima_escola_ano: ano, documentos_processo: docs } };
  }

  window.SigeProcesso = { html: processoHtml, alternar: processoAlternar, ler: processoLer };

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
    var areas = s.areas || [];   // 1.º Ciclo com exame: CCS, MCN, AP
    nota.textContent = !rep ? (areas.length ? 'Todas as áreas: ' + areas.map(function (a) { return a.sigla; }).join(', ') : 'Todas as da classe/secção')
      : s.historico ? reprovadas.length + ' reprovada(s) detectada(s)' : 'Sem registo anterior: seleccione';
    nota.style.display = s.dados.length ? '' : 'none';
    var estaMarcada = function (d) {
      if (!rep) return true;
      if (s.marcadas[d.id] !== undefined) return s.marcadas[d.id];
      if (s.inscritas.length) return s.inscritas.indexOf(d.id) >= 0;
      return d.reprovou;
    };
    var linha = function (d, largura) {
      var marcada = estaMarcada(d);
      var info = rep && d.media != null ? ' <span class="' + (d.reprovou ? 'text-danger' : 'text-muted') + '">(' + d.media + ' em ' + esc(d.ano) + ')</span>' : '';
      return '<div class="' + largura + '"><div class="form-check mb-0">' +
        '<input class="form-check-input" type="checkbox" id="' + p + 'D_' + d.id + '" data-disc="' + d.id + '"' +
        (marcada ? ' checked' : '') + (rep ? '' : ' disabled') + ' onchange="SigeRepetente.marcar(\'' + p + '\', this)">' +
        '<label class="form-check-label small" for="' + p + 'D_' + d.id + '">' + esc(d.nome) + info + '</label></div></div>';
    };
    var soltas = function (lista) { return lista.map(function (d) { return linha(d, 'col-sm-6 col-lg-4'); }).join(''); };
    // 10.ª–12.ª com categoria: botões separados em tronco comum e categoria (marcados todos, excepto no repetente)
    var porBotoes = function () {
      return [['tronco', 'Tronco comum'], ['categoria', 'Categoria ' + s.categoria]].map(function (g) {
        var itens = s.dados.filter(function (d) { return d.grupo === g[0]; });
        if (!itens.length) return '';
        return '<div class="col-12"><div class="small fw-semibold text-secondary mb-1">' + esc(g[1]) + '</div>' + itens.map(function (d) {
          var info = rep && d.media != null ? ' (' + d.media + ' em ' + esc(d.ano) + ')' : '';
          return '<input type="checkbox" class="btn-check" id="' + p + 'D_' + d.id + '" data-disc="' + d.id + '" autocomplete="off"' +
            (estaMarcada(d) ? ' checked' : '') + (rep ? '' : ' disabled') + ' onchange="SigeRepetente.marcar(\'' + p + '\', this)">' +
            '<label class="btn btn-outline-primary btn-sm me-1 mb-1' + (rep ? '' : ' opacity-100') + '" for="' + p + 'D_' + d.id + '">' +
            esc(d.nome) + info + '</label>';
        }).join('') + '</div>';
      }).join('');
    };
    // Uma coluna por área: a caixa da área marca ou desmarca de uma vez as disciplinas dela
    var porArea = function () {
      return areas.map(function (a) {
        var doArea = s.dados.filter(function (d) { return d.area_exame === a.sigla; });
        var quantas = doArea.filter(estaMarcada).length;
        return '<div class="col-lg-4"><div class="border rounded p-2 h-100"><div class="form-check border-bottom pb-1 mb-1">' +
          '<input class="form-check-input" type="checkbox" id="' + p + 'A_' + a.sigla + '" data-area="' + a.sigla + '"' +
          (quantas === doArea.length ? ' checked' : '') + (quantas && quantas < doArea.length ? ' data-parcial="1"' : '') +
          (rep ? '' : ' disabled') + ' onchange="SigeRepetente.marcarArea(\'' + p + '\', this)">' +
          '<label class="form-check-label small fw-bold text-primary" for="' + p + 'A_' + a.sigla + '">' + esc(a.sigla + ' — ' + a.titulo) +
          '</label></div>' + doArea.map(function (d) { return linha(d, 'w-100'); }).join('') + '</div></div>';
      }).join('') + soltas(s.dados.filter(function (d) { return !d.area_exame; }));
    };
    caixa.innerHTML = !s.dados.length ? '<span class="text-muted small">Ainda não há disciplinas cadastradas para esta classe.</span>'
      : areas.length ? porArea() : s.categoria ? porBotoes() : soltas(s.dados);
    Array.prototype.forEach.call(caixa.querySelectorAll('input[data-parcial]'), function (c) { c.indeterminate = true; });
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
      s.areas = (r && r.areas) || [];
      s.categoria = (r && r.categoria) || '';
      desenharDisciplinas(p);
    }).catch(function () { caixa.innerHTML = '<span class="text-danger small">Não foi possível carregar as disciplinas.</span>'; });
  }

  // Campos a juntar ao pedido de matrícula/edição; `erro` quando o repetente não escolheu nada
  function lerRepetente(p) {
    var s = disc[p];
    if (!el(p + 'Repetente') || !s) return { campos: {} };
    var rep = el(p + 'Repetente').value === 'sim';
    var ids = rep ? Array.prototype.map.call(document.querySelectorAll('#' + p + 'Disciplinas input[data-disc]:checked'),
      function (c) { return c.getAttribute('data-disc'); }) : [];
    if (rep && s.dados.length && !ids.length) return { erro: 'Aluno repetente: seleccione as disciplinas que vai frequentar.' };
    return { campos: { repetente: rep, disciplinas_inscritas: ids } };
  }

  window.SigeRepetente = {
    html: repetenteHtml, carregar: carregarDisciplinas, ler: lerRepetente,
    marcar: function (p, c) { disc[p].marcadas[c.getAttribute('data-disc')] = c.checked; desenharDisciplinas(p); },
    marcarArea: function (p, c) {
      disc[p].dados.forEach(function (d) { if (d.area_exame === c.getAttribute('data-area')) disc[p].marcadas[d.id] = c.checked; });
      desenharDisciplinas(p);
    }
  };
})();
