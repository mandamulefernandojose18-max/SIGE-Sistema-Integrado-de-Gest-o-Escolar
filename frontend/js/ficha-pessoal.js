/**
 * SIGEIMA - Ficha pessoal partilhada (funcionários da Secretaria e professores: mesma lógica de dados).
 *
 * Obrigatórios: género, data de nascimento, naturalidade (província → distrito), filiação (pai e mãe), documento de
 * identificação (tipo e número), categoria, área de formação e NUIT.
 * Opcionais: deficiência, fotografia, validade e local de emissão do documento, estado civil, habilitações,
 * data de admissão, nº INSS, morada e contacto de emergência.
 * Categorias e deficiências vêm dos catálogos da escola (GET /escola-admin/opcoes-ficha), geridos pela Direcção.
 *
 * Uso (assíncrono, porque as opções vêm do servidor):
 *   const op = await SigeFicha.opcoes();
 *   SigeFicha.html(prefixo, dados, { categoriaChave: 'categoria'|'carreira', categorias: op.categorias_secretaria, opcoes: op })
 *   SigeFicha.ler(prefixo, { categoriaChave }) -> { campos, erro }
 *   SigeFicha.carregarFoto(prefixo, urlDaFoto)
 */
(function () {
  'use strict';
  var estado = {};  // prefixo -> { foto: undefined (inalterada) | '' (removida) | data URL (nova) }
  var cacheOpcoes = null;

  function esc(t) {
    var d = document.createElement('div');
    d.textContent = t == null ? '' : String(t);
    return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function el(prefixo, campo) { return document.getElementById(prefixo + '_' + campo); }

  function opcoes(forcar) {
    if (cacheOpcoes && !forcar) return Promise.resolve(cacheOpcoes);
    return apiFetch('/api/v1/escola-admin/opcoes-ficha', { noCache: true }).then(function (r) {
      cacheOpcoes = (r && r.data) || {};
      return cacheOpcoes;
    });
  }

  function geo() {
    // `state` é uma constante global do app.js (não é propriedade de window)
    return (typeof state !== 'undefined' && state && state.geografia) || {};
  }

  // <option>s com a lista, garantindo que o valor já guardado aparece mesmo que tenha sido desactivado no catálogo
  function opts(lista, actual, vazio) {
    lista = (lista || []).slice();
    if (actual && lista.indexOf(actual) < 0) lista.push(actual);
    return (vazio ? '<option value="">' + esc(vazio) + '</option>' : '') + lista.map(function (v) {
      return '<option value="' + esc(v) + '"' + (v === actual ? ' selected' : '') + '>' + esc(v) + '</option>';
    }).join('');
  }

  function distritosDe(provincia) {
    return (geo().distritos || {})[provincia] || [];
  }

  // Província escolhida → carrega os distritos dessa província (e selecciona o indicado, se houver)
  function aoMudarProvincia(prefixo, distrito) {
    var prov = el(prefixo, 'naturalidade_provincia').value;
    var sel = el(prefixo, 'naturalidade');
    sel.innerHTML = prov ? opts(distritosDe(prov), distrito || '', 'Escolha o distrito...') : '<option value="">Escolha primeiro a província</option>';
    sel.disabled = !prov;
    if (distrito && prov) sel.value = distrito;
  }

  function html(prefixo, d, o) {
    d = d || {};
    o = o || {};
    var ops = o.opcoes || {};
    var catChave = o.categoriaChave || 'categoria';
    estado[prefixo] = { foto: undefined };
    var provs = geo().provincias || [];
    var optDist = d.naturalidade_provincia ? opts(distritosDe(d.naturalidade_provincia), d.naturalidade, 'Escolha o distrito...') : '<option value="">Escolha primeiro a província</option>';
    // Nenhuma é a opção vazia
    var optDef = opts(ops.deficiencias, d.deficiencia || '', 'Nenhuma');
    var tipos = ops.tipos_documento || ['Bilhete de Identidade', 'Passaporte', 'Certidão de Nascimento', 'Cédula Pessoal'];
    var legenda = '<span class="text-muted fw-normal">(opcional)</span>';
    setTimeout(function () { if (el(prefixo, 'naturalidade_provincia')) aoMudarProvincia(prefixo, d.naturalidade); }, 0);
    return '' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Género *</label>' +
      '    <select id="' + prefixo + '_genero" class="form-select">' +
      '      <option value="">Escolha...</option>' +
      '      <option value="M"' + (d.genero === 'M' ? ' selected' : '') + '>Masculino</option>' +
      '      <option value="F"' + (d.genero === 'F' ? ' selected' : '') + '>Feminino</option></select></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Data de nascimento *</label>' +
      '    <input type="date" id="' + prefixo + '_data_nascimento" class="form-control" value="' + esc(d.data_nascimento || '') + '"></div>' +
      '  <div class="col-md-4"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-6"><label class="form-label fw-bold small">Naturalidade: província *</label>' +
      '    <select id="' + prefixo + '_naturalidade_provincia" class="form-select" onchange="SigeFicha.aoMudarProvincia(\'' + prefixo + '\')">' +
      opts(provs, d.naturalidade_provincia || '', 'Escolha a província...') + '</select></div>' +
      '  <div class="col-md-6"><label class="form-label fw-bold small">Naturalidade: distrito *</label>' +
      '    <select id="' + prefixo + '_naturalidade" class="form-select">' + optDist + '</select></div>' +
      '</div>' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-6"><label class="form-label fw-bold small">Filiação: nome do pai *</label>' +
      '    <input type="text" id="' + prefixo + '_nome_pai" class="form-control" maxlength="255" value="' + esc(d.nome_pai || '') + '"></div>' +
      '  <div class="col-md-6"><label class="form-label fw-bold small">Filiação: nome da mãe *</label>' +
      '    <input type="text" id="' + prefixo + '_nome_mae" class="form-control" maxlength="255" value="' + esc(d.nome_mae || '') + '"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-5"><label class="form-label fw-bold small">Documento de identificação *</label>' +
      '    <select id="' + prefixo + '_tipo_documento" class="form-select">' + opts(tipos, d.tipo_documento || '', 'Escolha o documento...') + '</select></div>' +
      '  <div class="col-md-7"><label class="form-label fw-bold small">Número do documento *</label>' +
      '    <input type="text" id="' + prefixo + '_numero_documento" class="form-control" maxlength="30" value="' + esc(d.numero_documento || '') + '"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Categoria *</label>' +
      '    <select id="' + prefixo + '_categoria" class="form-select">' + opts(o.categorias, d[catChave] || '', 'Escolha a categoria...') + '</select></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Área de formação *</label>' +
      '    <input type="text" id="' + prefixo + '_area_formacao" class="form-control" maxlength="150" value="' + esc(d.area_formacao || '') + '"></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">NUIT * <span class="text-muted fw-normal">(9 dígitos)</span></label>' +
      '    <input type="text" id="' + prefixo + '_nuit" class="form-control" inputmode="numeric" maxlength="9" value="' + esc(d.nuit || '') + '"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2 align-items-end">' +
      '  <div class="col-md-5"><label class="form-label fw-bold small">Deficiência ' + legenda + '</label>' +
      '    <select id="' + prefixo + '_deficiencia" class="form-select">' + optDef + '</select></div>' +
      '  <div class="col-md-7"><label class="form-label fw-bold small">Fotografia ' + legenda + '</label>' +
      '    <div class="d-flex align-items-center flex-wrap gap-2">' +
      '      <img id="' + prefixo + '_foto_prev" alt="" style="width:56px;height:56px;object-fit:cover;border-radius:6px;border:1px solid #ccc;display:none;">' +
      '      <input type="file" id="' + prefixo + '_foto_ficheiro" class="d-none" accept="image/jpeg,image/png,image/webp" onchange="SigeFicha.escolherFoto(\'' + prefixo + '\', this)">' +
      '      <button type="button" class="btn btn-outline-primary btn-sm text-nowrap" onclick="document.getElementById(\'' + prefixo + '_foto_ficheiro\').click()"><i class="bi bi-upload me-1"></i>Importar foto</button>' +
      '      <span class="small text-muted">ou</span>' +
 '      <button type="button" class="btn btn-outline-primary btn-sm text-nowrap" onclick="SigeFicha.tirarFoto(\'' + prefixo + '\')"><i class="bi bi-camera me-1"></i>Tirar foto</button>' +
      '      <button type="button" class="btn btn-outline-danger btn-sm" id="' + prefixo + '_foto_remover" style="display:none;" onclick="SigeFicha.removerFoto(\'' + prefixo + '\')" title="Remover fotografia"><i class="bi bi-trash"></i></button>' +
      '    </div></div>' +
      '</div>' +
      '<details class="mb-2 border rounded p-2"' + (temExtras(d) ? ' open' : '') + '>' +
      '  <summary class="fw-bold small">Dados adicionais ' + legenda + '</summary>' +
      '  <div class="row g-2 mt-1">' +
      '    <div class="col-md-4"><label class="form-label small">Validade do documento</label>' +
      '      <input type="date" id="' + prefixo + '_documento_validade" class="form-control" value="' + esc(d.documento_validade || '') + '"></div>' +
      '    <div class="col-md-4"><label class="form-label small">Local de emissão do documento</label>' +
      '      <input type="text" id="' + prefixo + '_documento_local_emissao" class="form-control" maxlength="120" value="' + esc(d.documento_local_emissao || '') + '"></div>' +
      '    <div class="col-md-4"><label class="form-label small">Estado civil</label>' +
      '      <select id="' + prefixo + '_estado_civil" class="form-select">' + opts(ops.estados_civis, d.estado_civil || '', '—') + '</select></div>' +
      '    <div class="col-md-4"><label class="form-label small">Habilitações literárias</label>' +
      '      <select id="' + prefixo + '_habilitacoes" class="form-select">' + opts(ops.habilitacoes, d.habilitacoes || '', '—') + '</select></div>' +
      '    <div class="col-md-4"><label class="form-label small">Data de admissão</label>' +
      '      <input type="date" id="' + prefixo + '_data_admissao" class="form-control" value="' + esc(d.data_admissao || '') + '"></div>' +
      '    <div class="col-md-4"><label class="form-label small">Nº de segurança social (INSS)</label>' +
      '      <input type="text" id="' + prefixo + '_numero_inss" class="form-control" maxlength="30" value="' + esc(d.numero_inss || '') + '"></div>' +
      '    <div class="col-md-6"><label class="form-label small">Morada</label>' +
      '      <input type="text" id="' + prefixo + '_morada" class="form-control" maxlength="255" value="' + esc(d.morada || '') + '"></div>' +
      '    <div class="col-md-6"><label class="form-label small">Contacto de emergência (nome e telefone)</label>' +
      '      <input type="text" id="' + prefixo + '_contacto_emergencia" class="form-control" maxlength="255" value="' + esc(d.contacto_emergencia || '') + '"></div>' +
      '  </div>' +
      '</details>';
  }

  function temExtras(d) {
    return ['documento_validade', 'documento_local_emissao', 'estado_civil', 'habilitacoes', 'data_admissao', 'numero_inss', 'morada', 'contacto_emergencia']
      .some(function (k) { return !!d[k]; });
  }

  function mostrarPrevia(prefixo, src) {
    var img = el(prefixo, 'foto_prev'), rem = el(prefixo, 'foto_remover');
    if (!img) return;
    img.style.display = src ? 'block' : 'none';
    if (src) img.src = src;
    if (rem) rem.style.display = src ? '' : 'none';
  }

  // Reduz a imagem (máx. 360 px, JPEG) para caber no limite do servidor
  function reduzir(ficheiro) {
    return new Promise(function (resolve, reject) {
      var leitor = new FileReader();
      leitor.onerror = function () { reject(new Error('Não foi possível ler a imagem.')); };
      leitor.onload = function () {
        var img = new Image();
        img.onerror = function () { reject(new Error('Imagem inválida.')); };
        img.onload = function () {
          var escala = Math.min(1, 360 / Math.max(img.width, img.height));
          var c = document.createElement('canvas');
          c.width = Math.round(img.width * escala); c.height = Math.round(img.height * escala);
          var g = c.getContext('2d');
          g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
          g.drawImage(img, 0, 0, c.width, c.height);
          resolve(c.toDataURL('image/jpeg', 0.82));
        };
        img.src = leitor.result;
      };
      leitor.readAsDataURL(ficheiro);
    });
  }

  function escolherFoto(prefixo, input) {
    var f = input.files && input.files[0];
    if (!f) return;
    // O servidor verifica o enquadramento logo na escolha: foto de corpo inteiro é recusada e retirada
    reduzir(f).then(function (url) {
      return SigeId.validarFoto(url).then(function () { return url; });
    }).then(function (url) {
      estado[prefixo] = { foto: url };
      mostrarPrevia(prefixo, url);
      input.value = '';
    }).catch(function (e) {
      input.value = '';
      if (typeof mostrarToast === 'function') mostrarToast(e.message, 'danger');
    });
  }

  function tirarFoto(prefixo) {
    SigeId.camara(function (url) {
      return SigeId.validarFoto(url).then(function () {
        estado[prefixo] = { foto: url };
        mostrarPrevia(prefixo, url);
      });
    });
  }

  function removerFoto(prefixo) {
    estado[prefixo] = { foto: '' };
    var inp = el(prefixo, 'foto_ficheiro'); if (inp) inp.value = '';
    mostrarPrevia(prefixo, '');
  }

  // Edição: vai buscar a fotografia guardada (a lista só traz "tem_foto")
  function carregarFoto(prefixo, url) {
    apiFetch(url, { noCache: true }).then(function (r) {
      var foto = r && r.data && r.data.foto_base64;
      if (foto && estado[prefixo] && estado[prefixo].foto === undefined) mostrarPrevia(prefixo, foto);
    }).catch(function () { /* a fotografia é opcional */ });
  }

  var OPCIONAIS = ['deficiencia', 'documento_validade', 'documento_local_emissao', 'estado_civil', 'habilitacoes',
    'data_admissao', 'numero_inss', 'morada', 'contacto_emergencia'];

  // Lê os campos do formulário. Devolve { campos, erro }; «erro» é uma frase pronta para mostrar.
  function ler(prefixo, o) {
    o = o || {};
    var catChave = o.categoriaChave || 'categoria';
    function v(c) { return (el(prefixo, c).value || '').trim(); }
    var campos = {
      genero: v('genero'), data_nascimento: v('data_nascimento'), naturalidade_provincia: v('naturalidade_provincia'),
      naturalidade: v('naturalidade'), nome_pai: v('nome_pai'), nome_mae: v('nome_mae'), tipo_documento: v('tipo_documento'),
      numero_documento: v('numero_documento'), area_formacao: v('area_formacao'), nuit: v('nuit')
    };
    campos[catChave] = v('categoria');
    OPCIONAIS.forEach(function (k) { campos[k] = v(k); });
    var rotulos = [['genero', 'o género'], ['data_nascimento', 'a data de nascimento'], ['naturalidade_provincia', 'a província da naturalidade'],
      ['naturalidade', 'o distrito da naturalidade'], ['nome_pai', 'o nome do pai'], ['nome_mae', 'o nome da mãe'],
      ['tipo_documento', 'o tipo de documento de identificação'], ['numero_documento', 'o número do documento'],
      [catChave, 'a categoria'], ['area_formacao', 'a área de formação'], ['nuit', 'o NUIT']];
    for (var i = 0; i < rotulos.length; i++) {
      if (!campos[rotulos[i][0]]) return { erro: 'Indique ' + rotulos[i][1] + '.' };
    }
    if (!/^\d{9}$/.test(campos.nuit)) return { erro: 'O NUIT deve ter exactamente 9 dígitos.' };
    var foto = (estado[prefixo] || {}).foto;
    if (foto !== undefined) campos.foto_base64 = foto;   // inalterada = não enviar
    return { campos: campos };
  }

  window.SigeFicha = { opcoes: opcoes, html: html, ler: ler, aoMudarProvincia: aoMudarProvincia, escolherFoto: escolherFoto, tirarFoto: tirarFoto,
    removerFoto: removerFoto, carregarFoto: carregarFoto, esc: esc };
})();
