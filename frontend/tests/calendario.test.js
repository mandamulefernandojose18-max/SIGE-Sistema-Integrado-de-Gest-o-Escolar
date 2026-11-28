// SIGE — descargas do calendário escolar: passam pelo descarregamento central, com a sessão actual.
// Uso: node --test tests/calendario.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const RAIZ = path.join(__dirname, '..');
const ler = (nome) => fs.readFileSync(path.join(RAIZ, nome), 'utf8');

function preparar({ resultado = true, role = 'ADMIN_ESCOLA', escolaEscolhida = null } = {}) {
  const descargas = [];
  const avisos = [];
  const contexto = {
    state: { user: { role }, tenant: { id: 'escola-1' }, token: 'sessao' },
    localStorage: { getItem: (k) => (k === 'sige_selected_tenant' ? escolaEscolhida : null) },
    downloadFicheiroBinario: async (url, nome) => { descargas.push([url, nome]); return resultado; },
    mostrarToast: (texto, tipo) => avisos.push(tipo),
    fetch: () => { throw new Error('as descargas passam por downloadFicheiroBinario'); },
    encodeURIComponent,
    window: {},
    document: { getElementById: () => null, addEventListener() {} },
    console
  };
  vm.runInNewContext(ler('js/modules/painel-escola/calendario.js'), contexto);
  const esperar = () => new Promise((r) => setImmediate(r));
  return { contexto, descargas, avisos, esperar };
}

test('documento oficial, anexo e modelo CSV usam os endereços certos', async () => {
  const { contexto, descargas, avisos, esperar } = preparar();
  contexto.descarregarDocumentoOficialCalendario('circular.pdf');
  contexto.descarregarAnexoEventoCalendario('ev1', 'anexo.docx');
  contexto.descarregarModeloCalendarioCSV();
  await esperar();
  assert.deepEqual(descargas, [
    ['/api/v1/documentos/calendario/download_documento_oficial/?escola_id=escola-1', 'circular.pdf'],
    ['/api/v1/documentos/calendario/ev1/download_anexo/', 'anexo.docx'],
    ['/api/v1/documentos/calendario/modelo_csv/', 'modelo_calendario_escolar_sige.csv']
  ]);
  assert.equal(avisos.filter((t) => t === 'success').length, 3);
});

test('o Super Admin descarrega o documento da escola que escolheu', async () => {
  const { contexto, descargas, esperar } = preparar({ role: 'SUPERADMIN', escolaEscolhida: 'escola-9' });
  contexto.descarregarDocumentoOficialCalendario('x.pdf');
  await esperar();
  assert.match(descargas[0][0], /escola_id=escola-9$/);
});

test('uma descarga falhada não anuncia sucesso', async () => {
  const { contexto, avisos, esperar } = preparar({ resultado: false });
  contexto.descarregarModeloCalendarioCSV();
  await esperar();
  assert.deepEqual(avisos, ['info']);
});

test('nenhum módulo procura o token em chaves que não são gravadas', () => {
  const pasta = path.join(RAIZ, 'js', 'modules');
  for (const painel of fs.readdirSync(pasta)) {
    for (const ficheiro of fs.readdirSync(path.join(pasta, painel))) {
      assert.doesNotMatch(ler(`js/modules/${painel}/${ficheiro}`),
        /getItem\(\s*['"](token|access_token|accessToken|sige_access_token)['"]\s*\)/, `${painel}/${ficheiro}`);
    }
  }
});
