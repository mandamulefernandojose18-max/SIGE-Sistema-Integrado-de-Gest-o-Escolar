/**
 * SIGE - Ficha pessoal partilhada (funcionários da Secretaria e professores: mesma lógica de dados).
 * Campos: género, data de nascimento, naturalidade, filiação (pai e mãe), categoria, área de formação,
 * NUIT, deficiência e fotografia (opcional; reduzida no navegador antes de enviar).
 *
 * Uso:  SigeFicha.html(prefixo, dados, { categoriaChave: 'categoria', sugestoesCategoria: [...] })
 *       SigeFicha.ler(prefixo, opcoes) -> { campos, erro }
 *       SigeFicha.carregarFoto(prefixo, urlDaFoto)  (edição: mostra a fotografia já guardada)
 */
(function () {
  'use strict';
  var DEFICIENCIAS = [['', 'Nenhuma'], ['DV', 'Deficiência visual'], ['DAU', 'Deficiência auditiva'],
    ['DFM', 'Deficiência física/motora'], ['DI', 'Deficiência intelectual'], ['OUTRA', 'Outra deficiência']];
  var estado = {};  // prefixo -> { foto: undefined (inalterada) | '' (removida) | data URL (nova) }

  function esc(t) {
    var d = document.createElement('div');
    d.textContent = t == null ? '' : String(t);
    return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function el(prefixo, campo) { return document.getElementById(prefixo + '_' + campo); }

  function html(prefixo, d, opcoes) {
    d = d || {};
    opcoes = opcoes || {};
    var catChave = opcoes.categoriaChave || 'categoria';
    var sugestoes = (opcoes.sugestoesCategoria || []).map(function (s) { return '<option value="' + esc(s) + '">'; }).join('');
    estado[prefixo] = { foto: undefined };
    var defs = DEFICIENCIAS.map(function (x) {
      return '<option value="' + x[0] + '"' + ((d.deficiencia || '') === x[0] ? ' selected' : '') + '>' + x[1] + '</option>';
    }).join('');
    return '' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Género *</label>' +
      '    <select id="' + prefixo + '_genero" class="form-select">' +
      '      <option value="">Escolha...</option>' +
      '      <option value="M"' + (d.genero === 'M' ? ' selected' : '') + '>Masculino</option>' +
      '      <option value="F"' + (d.genero === 'F' ? ' selected' : '') + '>Feminino</option></select></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Data de nascimento *</label>' +
      '    <input type="date" id="' + prefixo + '_data_nascimento" class="form-control" value="' + esc(d.data_nascimento || '') + '"></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Naturalidade *</label>' +
      '    <input type="text" id="' + prefixo + '_naturalidade" class="form-control" maxlength="120" placeholder="Província / distrito" value="' + esc(d.naturalidade || '') + '"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-6"><label class="form-label fw-bold small">Filiação: nome do pai *</label>' +
      '    <input type="text" id="' + prefixo + '_nome_pai" class="form-control" maxlength="255" value="' + esc(d.nome_pai || '') + '"></div>' +
      '  <div class="col-md-6"><label class="form-label fw-bold small">Filiação: nome da mãe *</label>' +
      '    <input type="text" id="' + prefixo + '_nome_mae" class="form-control" maxlength="255" value="' + esc(d.nome_mae || '') + '"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2">' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Categoria *</label>' +
      '    <input type="text" id="' + prefixo + '_categoria" class="form-control" maxlength="100" list="' + prefixo + '_categoria_lista" value="' + esc(d[catChave] || '') + '">' +
      '    <datalist id="' + prefixo + '_categoria_lista">' + sugestoes + '</datalist></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">Área de formação *</label>' +
      '    <input type="text" id="' + prefixo + '_area_formacao" class="form-control" maxlength="150" value="' + esc(d.area_formacao || '') + '"></div>' +
      '  <div class="col-md-4"><label class="form-label fw-bold small">NUIT * <span class="text-muted fw-normal">(9 dígitos)</span></label>' +
      '    <input type="text" id="' + prefixo + '_nuit" class="form-control" inputmode="numeric" maxlength="9" value="' + esc(d.nuit || '') + '"></div>' +
      '</div>' +
      '<div class="row g-2 mb-2 align-items-end">' +
      '  <div class="col-md-5"><label class="form-label fw-bold small">Deficiência</label>' +
      '    <select id="' + prefixo + '_deficiencia" class="form-select">' + defs + '</select></div>' +
      '  <div class="col-md-7"><label class="form-label fw-bold small">Fotografia <span class="text-muted fw-normal">(opcional)</span></label>' +
      '    <div class="d-flex align-items-center gap-2">' +
      '      <img id="' + prefixo + '_foto_prev" alt="" style="width:56px;height:56px;object-fit:cover;border-radius:6px;border:1px solid #ccc;display:none;">' +
      '      <input type="file" id="' + prefixo + '_foto_ficheiro" class="form-control form-control-sm" accept="image/jpeg,image/png,image/webp" onchange="SigeFicha.escolherFoto(\'' + prefixo + '\', this)">' +
      '      <button type="button" class="btn btn-outline-danger btn-sm" id="' + prefixo + '_foto_remover" style="display:none;" onclick="SigeFicha.removerFoto(\'' + prefixo + '\')" title="Remover fotografia"><i class="bi bi-trash"></i></button>' +
      '    </div></div>' +
      '</div>';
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
    reduzir(f).then(function (url) {
      estado[prefixo] = { foto: url };
      mostrarPrevia(prefixo, url);
    }).catch(function (e) {
      input.value = '';
      if (typeof mostrarToast === 'function') mostrarToast(e.message, 'danger');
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

  // Lê os campos do formulário. Devolve { campos, erro }; «erro» é uma frase pronta para mostrar.
  function ler(prefixo, opcoes) {
    opcoes = opcoes || {};
    var catChave = opcoes.categoriaChave || 'categoria';
    function v(c) { return (el(prefixo, c).value || '').trim(); }
    var campos = {
      genero: v('genero'), data_nascimento: v('data_nascimento'), naturalidade: v('naturalidade'),
      nome_pai: v('nome_pai'), nome_mae: v('nome_mae'), area_formacao: v('area_formacao'),
      nuit: v('nuit'), deficiencia: v('deficiencia')
    };
    campos[catChave] = v('categoria');
    var rotulos = [['genero', 'o género'], ['data_nascimento', 'a data de nascimento'], ['naturalidade', 'a naturalidade'],
      ['nome_pai', 'o nome do pai'], ['nome_mae', 'o nome da mãe'], [catChave, 'a categoria'],
      ['area_formacao', 'a área de formação'], ['nuit', 'o NUIT']];
    for (var i = 0; i < rotulos.length; i++) {
      if (!campos[rotulos[i][0]]) return { erro: 'Indique ' + rotulos[i][1] + '.' };
    }
    if (!/^\d{9}$/.test(campos.nuit)) return { erro: 'O NUIT deve ter exactamente 9 dígitos.' };
    var foto = (estado[prefixo] || {}).foto;
    if (foto !== undefined) campos.foto_base64 = foto;   // inalterada = não enviar
    return { campos: campos };
  }

  window.SigeFicha = { html: html, ler: ler, escolherFoto: escolherFoto, removerFoto: removerFoto, carregarFoto: carregarFoto, esc: esc };
})();
