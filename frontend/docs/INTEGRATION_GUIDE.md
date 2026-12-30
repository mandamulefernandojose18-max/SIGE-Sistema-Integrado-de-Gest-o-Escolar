# Guia de Integração Frontend ↔ Backend — SIGEIMA

## 1. Configuração da URL Base da API (`js/config.js`)

`js/config.js` define `window.SIGE_CONFIG.API_BASE_URL`. Em produção e em desenvolvimento por HTTP o valor é o caminho relativo `/api/v1` (proxy do Nginx ou de `server.js`); `window.ENV_API_URL` permite apontar para outro endereço.

---

## 2. Padrão de Chamada à API (`apiFetch`)

Os pedidos autenticados passam pela função central `apiFetch(endpoint, options)` de `js/app.js`:

- junta o token da sessão (`state.token`, guardado em `sessionStorage` como `sige_token`) e o cabeçalho `X-Tenant-ID`;
- envia JSON por omissão e respeita `FormData` (envio de ficheiros);
- em `401` renova o token uma vez; trata `402` e as respostas de assinatura suspensa ou restrita;
- devolve o JSON já lido e lança `Error` com a mensagem do servidor quando a resposta não é de sucesso;
- `options.timeout` altera o prazo (60 s por omissão).

```javascript
const res = await apiFetch('/saas/registar-pagamento/', { method: 'POST', body: formData, timeout: 180000 });
```

Para ficheiros binários usar `downloadFicheiroBinario(url, nome)`. Quando for mesmo necessário um `fetch` directo, usar `formatarUrlApi(caminho)`, o cabeçalho `Authorization: Bearer ${state.token}` e, em `401`, `renovarTokenAcesso()`. **Nunca** ler o token de outras chaves de armazenamento.

---

## 3. Download de Documentos Oficiais (PDF, XLSX, DOCX)

Para endpoints que devolvem arquivos binários para impressão ou download:
```javascript
async function descarregarDocumento(endpoint, nomeArquivo) {
    const res = await apiFetch(endpoint);
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = nomeArquivo;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
}
```

---

## 4. Relação de Endpoints Consumidos por Módulo

| Módulo na UI | Rota do Backend | Método | Propósito |
| :--- | :--- | :---: | :--- |
| **Login** | `/api/v1/auth/login/` | POST | Autenticação e obtenção do JWT |
| **Perfil** | `/api/v1/auth/me/` | GET | Recuperação dos dados do utilizador e papel |
| **Turmas** | `/api/v1/turmas/` | GET, POST | Listagem e registo de turmas da escola |
| **Alunos** | `/api/v1/alunos/` | GET, POST | Matrículas e gestão de dados biográficos |
| **Professores** | `/api/v1/professores/` | GET, POST | Registo docente e alocações de turmas |
| **Caderneta** | `/api/v1/professores/caderneta/:id/completa/` | GET | Lançamento e consulta de notas contínuas |
| **Pautas** | `/api/v1/pautas/turma/:id/completa/` | GET | Visualização das médias e aprovações MEC |
| **Pauta em PDF** | `/api/v1/pautas/turma/:id/pdf/` | GET | Download da pauta oficial em PDF com QR Code |
| **Pauta em Excel** | `/api/v1/pautas/turma/:id/export-xlsx/` | GET | Download da pauta em folha de cálculo XLSX |
| **Acta em Word** | `/api/v1/pautas/turma/:id/docx/` | GET | Download da acta de conselho em DOCX |
| **Materiais** | `/api/v1/material-escolar/` | GET, POST | Repositório digital de manuais escolares |
| **Pagamentos** | `/api/v1/pagamentos/` | GET, POST | Gestão de propinas, emolumentos e recibos |
| **Certificados** | `/api/v1/certificados/` | GET, POST | Emissão e consulta de certificados |
