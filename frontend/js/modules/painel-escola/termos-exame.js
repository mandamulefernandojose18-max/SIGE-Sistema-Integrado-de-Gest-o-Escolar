// =====================================================================
// SIGEIMA - TERMOS DE EXAME
// Página da Secretaria e emissão a partir da página dos Exames.
// Filtros em cascata: Classe → Turma → Candidato. API: /api/v1/notas/termos-exame
// =====================================================================
(function () {
  'use strict';
  var API = '/api/v1/notas/termos-exame/';
  var ctx = { ano: '', turmas: [], pedido: 0 };

  function $(id) { return document.getElementById(id); }
  function esc(t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML.replace(/"/g, '&quot;'); }
  function toast(m, t) { if (typeof window.mostrarToast === 'function') window.mostrarToast(m, t || 'info'); }
  function opcao(valor, texto) { return '<option value="' + esc(valor) + '">' + esc(texto) + '</option>'; }

  function estado(msg) {
    var el = $('termoEstado');
    el.textContent = msg || '';
    el.classList.toggle('d-none', !msg);
  }

  function semCandidatos(texto) {
    $('termoCandidato').innerHTML = opcao('', texto);
    $('termoEmitir').disabled = true;
    $('termoResumo').textContent = '';
  }

  function descarregar(turmaId, ano, alunoId, nomeTurma) {
    var url = API + 'pdf/?turma=' + encodeURIComponent(turmaId) + '&anoLetivo=' + encodeURIComponent(ano)
      + (alunoId ? '&aluno=' + encodeURIComponent(alunoId) : '');
    return downloadFicheiroBinario(url, 'Termos_Exame_' + (nomeTurma || 'turma') + '_' + ano + '.pdf');
  }

  window.carregarTermosExame = async function (ano) {
    ctx.ano = ano || ctx.ano;
    if (!$('termoClasse')) return;
    estado('');
    try {
      var r = await apiFetch(API + '?ano=' + encodeURIComponent(ctx.ano), { noCache: true });
      ctx.turmas = (r && r.data && r.data.turmas) || [];
    } catch (e) {
      ctx.turmas = [];
      estado(e.message || 'Não foi possível carregar as turmas de exame.');
    }
    var classes = Array.from(new Set(ctx.turmas.map(function (t) { return t.classe; })));
    $('termoClasse').innerHTML = classes.length
      ? classes.map(function (c) { return opcao(c, c); }).join('')
      : opcao('', 'Sem turmas de exame neste ano lectivo');
    if (!classes.length && $('termoEstado').classList.contains('d-none')) {
      estado('Ainda não há turmas de classes com exame neste ano lectivo.');
    }
    window.termoMudouClasse();
  };

  window.termoMudouClasse = function () {
    var classe = $('termoClasse').value;
    var turmas = ctx.turmas.filter(function (t) { return t.classe === classe; });
    $('termoTurma').innerHTML = turmas.length
      ? turmas.map(function (t) { return opcao(t.id, t.nome); }).join('')
      : opcao('', classe ? 'Sem turmas' : 'Seleccione primeiro a Classe');
    window.termoMudouTurma();
  };

  window.termoMudouTurma = async function () {
    var turma = $('termoTurma').value;
    var pedido = ++ctx.pedido;          // uma resposta atrasada de outra turma é ignorada
    if (!turma) { if (ctx.turmas.length) estado(''); semCandidatos('Seleccione primeiro a Turma'); return; }
    semCandidatos('A carregar candidatos...');
    try {
      var r = await apiFetch(API + '?ano=' + encodeURIComponent(ctx.ano) + '&turma=' + encodeURIComponent(turma), { noCache: true });
      if (pedido !== ctx.pedido) return;
      var lista = r.data.candidatos;
      if (!lista.length) {
        semCandidatos('Sem candidatos admitidos');
        estado('Esta turma ainda não tem candidatos admitidos a exame.');
        return;
      }
      estado('');
      $('termoCandidato').innerHTML = opcao('', 'Todos os candidatos (' + lista.length + ')') + lista.map(function (c) {
        return opcao(c.id, c.nome + (c.numero ? ' · Termo n.º ' + c.numero : ''));
      }).join('');
      $('termoEmitir').disabled = false;
      var pendentes = lista.filter(function (c) { return c.pendente; }).length;
      $('termoResumo').textContent = lista.length + ' candidato(s) · ' + pendentes + ' a aguardar notas de exame · '
        + r.data.sem_direito + ' sem direito a exame';
    } catch (e) {
      if (pedido !== ctx.pedido) return;
      semCandidatos('Sem candidatos');
      estado(e.message || 'Não foi possível carregar os candidatos.');
    }
  };

  window.termoEmitirPdf = async function () {
    var turma = $('termoTurma').value;
    if (!turma) return;
    var t = ctx.turmas.filter(function (x) { return x.id === turma; })[0] || {};
    var candidato = $('termoCandidato').value;
    var btn = $('termoEmitir');
    btn.disabled = true;
    var emitido = false;
    try {
      emitido = await descarregar(turma, ctx.ano, candidato, t.nome);
      if (emitido) {
        await window.termoMudouTurma();       // mostra os números atribuídos
        $('termoCandidato').value = candidato;
      }
    } finally {
      if (!emitido) btn.disabled = false;
    }
  };

  // ---- Emissão a partir da página dos Exames (turma já escolhida na pauta) ----
  window.abrirTermosExame = function () {
    var d = window._sigePautaExamesData;
    var turma = ($('exameTurmaSelect') || {}).value;
    if (!d || !turma || !d.turma || d.turma.id !== turma) {
      toast('Seleccione primeiro a Turma de Exame.', 'warning');
      return;
    }
    $('termoExamesAluno').innerHTML = opcao('', 'Todos os candidatos admitidos da turma') + (d.alunos || []).map(function (a) {
      return opcao(a.aluno_id, a.nome);
    }).join('');
    bootstrap.Modal.getOrCreateInstance($('modalTermosExame')).show();
  };

  window.emitirTermosDaPauta = async function () {
    var d = window._sigePautaExamesData;
    if (!d || !d.turma) return;
    var btn = $('termoExamesEmitir');
    btn.disabled = true;
    try {
      if (await descarregar(d.turma.id, d.turma.ano_letivo, $('termoExamesAluno').value, d.turma.nome)) {
        bootstrap.Modal.getOrCreateInstance($('modalTermosExame')).hide();
      }
    } finally {
      btn.disabled = false;
    }
  };
})();
