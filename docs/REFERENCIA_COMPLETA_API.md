| `POST /provas-fisicas/<id>/correcoes/<aluno_id>/confirmar-omr/` | Confirma a folha lida (JSON `{respostas, versao, imagem, lancar}`): grava a correcção, desenha a folha corrigida a vermelho (vistos, círculos, acertos, nota, nome do professor, «Nula») e lança na caderneta. Devolve `data`, `imagem`, `aviso_imagem`, `lancamento{ok,message}`. Só o professor alocado/SUPERADMIN. |
| `GET /provas-fisicas/<id>/lista-notas/?formato=pdf\|xlsx` | Lista de resultados da avaliação (Nº, código, nome, turma, acertos, nota, resultado, estado + disciplina, tipo, trimestre, ano, professor). Nome «Lista de notas - Disciplina - Tipo - Ano». Exige `?carimbo=sim\|nao`. |
| `GET/POST /provas-fisicas/gabaritos-guardados/`, `DELETE /provas-fisicas/gabaritos-guardados/<id>/` | Gabaritos guardados do professor ({nome, n_perguntas, n_alternativas, versoes, gabaritos}); POST com o mesmo nome substitui; só o próprio professor, na sua escola. |
| `GET /provas-fisicas/<id>/folhas-pendentes/`, `GET .../<fid>/imagem/`, `DELETE .../<fid>/` | Folhas lidas e corrigidas ainda sem aluno atribuído (guardadas até o professor as atribuir ou eliminar). `leitura-omr` devolve `pendente_id` nessas folhas; `confirmar-omr` aceita `pendente_id` em vez de `imagem`. `DELETE /provas-fisicas/<id>/` elimina a prova mesmo com notas lançadas (mantém a caderneta). |
| `POST /provas-fisicas/<id>/leitura-omr/upload/`, `DELETE .../upload/<uid>/` | Envia o ficheiro das folhas UMA vez (multipart `ficheiro`, até 60 MB) e devolve `{upload_id, total_paginas}`; `leitura-omr` aceita `upload_id` (+ `nome`, `pagina_ini`) em vez do ficheiro, e `guardar=1` para corrigir e guardar logo as folhas com aluno (resposta leve: `guardada`, `nota`, `acertos`); sem aluno ficam como pendentes (`pendente_id`). 4 páginas por pedido, lidas em paralelo. |
| `GET /provas-fisicas/gabaritos-guardados/<id>/pdf/` | PDF do gabarito / guião de correcção guardado (por versão: pares Pergunta/Resposta e chave em sequência). Só o dono; exige `?carimbo=sim\|nao`. |
| `GET /provas-fisicas/<id>/folhas-corrigidas/[?aluno_id=]` | PDF com as folhas corrigidas (aluno ou turma), «Avaliacao corrigida - Disciplina - Tipo - Ano.pdf»; exige `?carimbo=sim\|nao`. 404 se não houver folhas. |
| `DELETE /provas-fisicas/<id>/correcoes/<aluno_id>/` | Elimina só a prova corrigida (PDF/folha) do aluno; a correcção e a nota na caderneta não mudam. |
# 🔌 Catálogo de Endpoints da API RESTful — SIGEIMA (v2.5.0)

> **Especificação RESTful da API Backend**  
> **URL Base em Produção:** `https://sigeima.duckdns.org/api/v1/`  
> **Swagger UI Interativo:** `https://sigeima.duckdns.org/api/docs/`  
> **ReDoc:** `https://sigeima.duckdns.org/api/redoc/`  
> **Autenticação:** HTTP Bearer Token JWT (`Authorization: Bearer <access_token>`)

---

## 1. Padrões de Comunicação e Envelopes JSON

### 1.1. Resposta de Sucesso Padrão
```json
{
  "success": true,
  "data": { ... },
  "message": "Operação realizada com sucesso."
}
```

### 1.2. Resposta de Erro Padronizada
```json
{
  "success": false,
  "error": "Descrição legível da falha",
  "detail": {
    "campo_invalido": ["Mensagem detalhada de validação"]
  }
}
```

### 1.3. Códigos de Status HTTP Utilizados
- `200 OK`: Consulta ou atualização bem-sucedida.
- `201 Created`: Criação de novo recurso (aluno, turma, pagamento, etc.).
- `204 No Content`: Exclusão bem-sucedida sem corpo de resposta.
- `400 Bad Request`: Parâmetros ou corpo da requisição inválidos.
- `401 Unauthorized`: Token JWT ausente, expirado ou inválido.
- `402 Payment Required`: Assinatura da escola expirada ou suspensa.
- `403 Forbidden`: Utilizador sem permissão RBAC para a operação.
- `404 Not Found`: Recurso não localizado para o tenant atual.
- `422 Unprocessable Entity`: Violação de regras pedagógicas do MEC ou integridade de dados.

### 1.4. Regras Estritas de Validação de Dados de Entrada
- **NUIT (Identificação Tributária):** O campo NUIT em todos os endpoints (`/api/v1/alunos/`, `/api/v1/professores/`, `/api/v1/escola-admin/info/`, `/api/v1/saas/coordenadas/`) é restrito a **no máximo 9 dígitos puramente numéricos** (`^\d{1,9}$`), rejeitando categoricamente quaisquer letras ou cadeias com mais de 9 dígitos com erro `400 Bad Request`.
- **Telefone / Celular:** Campos telefónicos (`telefone`, `celular`, `contato_responsavel`) rejeitam expressamente caracteres alfabéticos (`validar_telefone_sem_letras`), admitindo unicamente algarismos e pontuação de discagem internacional.
- **Campos Numéricos e Quantitativos Globais:** Quantidades, capacidades de turma, anos letivos, cargas horárias, cotas de alunos/professores, montantes em Meticais, coordenadas bancárias e NIBs rejeitam qualquer caractere alfabético tanto no backend (DRF) como na camada de captura global do frontend.

---

## 2. Catálogo Completo dos Mais de 75 Endpoints

---

### 2.1. Saúde do Sistema e Portal Público

| Método | Endpoint | Permissão | Descrição e Parâmetros |
| :---: | :--- | :---: | :--- |
| `GET` | `/health/` | Pública | Retorna o status de saúde da API (`status: ok`, versão `2.5.0`). |
| `GET` | `/geografia/` | Pública | Retorna as 11 províncias e 161 distritos de Moçambique. |
| `GET` | `/api/v1/public/escolas/` | Pública | Escolas com inscrições online e a situação do período. |
| `GET` | `/api/v1/public/escolas/<id>/oferta/` | Pública | Classes, taxa, multas e formas de pagamento. |
| `POST`| `/api/v1/public/inscrever-aluno/`| Pública | Regista um pedido de inscrição e devolve a referência (não cria matrícula). |
| `POST`| `/api/v1/public/inscricao-estado/`| Pública | `referencia` e `data_nascimento`: estado do pedido. |
| `POST`| `/api/v1/public/inscricao-pagamento/`| Pública | Comunica `pagamento_metodo` e `pagamento_referencia`. |
| `GET` | `/api/v1/alunos/inscricoes-online/` | Secretaria, Finanças, Direcção | `?estado=&classe=&pagina=`. |
| `GET`/`PUT` | `/api/v1/alunos/inscricoes-online/periodo/` | PUT só Direcção | `abertas, inicio, fim, taxa, multas`. |
| `GET` | `/api/v1/alunos/inscricoes-online/<id>/turmas/` | Secretaria, Finanças, Direcção | Turmas compatíveis e vagas. |
| `POST`| `/api/v1/alunos/inscricoes-online/<id>/pagamento/` | Finanças, Direcção | `metodo, referencia, data` ou `anular`. |
| `POST`| `/api/v1/alunos/inscricoes-online/<id>/aprovar/` | Secretaria, Direcção | `turma_id` opcional. |
| `POST`| `/api/v1/alunos/inscricoes-online/<id>/rejeitar/` | Secretaria, Direcção | `motivo`. |
| `GET` | `/api/v1/certificados/verificar/<codigo>/` | Pública | Valida a autenticidade de um documento pelo código `CERT-...` lido pelo QR Code. |

---

### 2.2. Autenticação e Gestão de Contas (`apps.accounts`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `POST` | `/api/v1/auth/login/` | Pública | Autenticação inteligente (E-mail, Username, `GD`, `DP`, `SECR`, `PR`, `DT`, `DC` ou Aluno). 3 falhas → `429` com `bloqueado: true` durante 2 horas (`bloqueado_ate`, `segundos_restantes`, `Retry-After`); cada falha anterior devolve `401` com `tentativas_restantes`. |
| `POST` | `/api/v1/auth/refresh/` | Pública | Renova o Access Token JWT a partir do Refresh Token. |
| `GET` | `/api/v1/auth/me/` | Autenticado | Retorna os dados do utilizador logado e da sua escola (`tenant`). |
| `GET` | `/api/v1/auth/stats/` | Admin Escola | Retorna contagens de utilizadores por perfil na instituição. |
| `POST` | `/api/v1/auth/minha-senha/` | Autenticado | Permite ao utilizador corrente alterar a sua própria palavra-passe. |
| `POST` | `/api/v1/auth/usuarios/<uuid:user_id>/redefinir-senha/` | Super Admin / Administrador / Director | Redefine a palavra-passe de um utilizador ou repõe o código inicial. |

---

### 2.3. Painel Master SaaS (`apps.tenants` — SuperAdmin)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/saas-admin/metrics/` | `SUPERADMIN` | KPIs globais: MRR, ARR, Churn Rate, escolas ativas, alunos e professores. |
| `GET` | `/api/v1/saas-admin/escolas/` | `SUPERADMIN` | Lista todas as escolas cadastradas na plataforma. |
| `POST`| `/api/v1/saas-admin/escolas/` | `SUPERADMIN` | Cadastra nova escola e gera automaticamente as contas diretivas (`GD`, `DP`, `SECR`). |
| `GET` | `/api/v1/saas-admin/escolas/<uuid:pk>/` | `SUPERADMIN` | Detalhes cadastrais e contratuais de uma escola. |
| `PUT` | `/api/v1/saas-admin/escolas/<uuid:pk>/` | `SUPERADMIN` | Atualiza dados e plano de uma instituição. |
| `DELETE`| `/api/v1/saas-admin/escolas/<uuid:pk>/` | `SUPERADMIN` | Eliminação **reversível**: com `confirmar_nome` correcto a escola vai para a lixeira (estado `ELIMINADA`, oculta e bloqueada; os dados são mantidos). |
| `GET` | `/api/v1/saas-admin/escolas/?lixeira=1` | `SUPERADMIN` | Lista as escolas na lixeira (`eliminada_em`, `eliminada_por`). Sem o parâmetro, a lixeira não aparece. |
| `POST`| `/api/v1/saas-admin/escolas/<uuid:pk>/restaurar/` | `SUPERADMIN` | Restaura uma escola da lixeira para o estado que tinha antes de ser eliminada. |
| `POST`| `/api/v1/saas-admin/escolas/<uuid:pk>/eliminar-definitivo/` | `SUPERADMIN` | Apaga de vez uma escola que esteja na lixeira há pelo menos 30 dias (exige `confirmar_nome`). Irreversível; auditado como `ELIMINAR_DEFINITIVO`. |
| `POST`| `/api/v1/saas-admin/escolas/<uuid:pk>/toggle-status/` | `SUPERADMIN` | Alterna o status da escola entre `ATIVA` e `SUSPENSA`. |
| `GET` | `/api/v1/saas-admin/escolas/<uuid:pk>/comprovativo-contrato/` | `SUPERADMIN` | Emite o comprovativo formal de assinatura em PDF com termos do plano. |
| `GET`/`POST` | `/api/v1/saas-admin/escolas/<uuid:pk>/relatorio-cadastro/` | `SUPERADMIN` | PDF confidencial (A4 horizontal) com os dados da escola e o código e a senha de cada conta da direcção. `GET`: senhas iniciais das contas no 1.º acesso. `POST` (corpo opcional `adminSenha`, `dapSenha`, `secretariaSenha`): imprime também as senhas do cadastro que conferirem com o hash gravado; nada é guardado. `Cache-Control: no-store`; auditado como `RELATORIO_CADASTRO`. |
| `GET` | `/api/v1/saas-admin/planos/` | `SUPERADMIN` | Catálogo de planos de subscrição (`MENSAL`, `TRIMESTRAL`, `SEMESTRAL`, `ANUAL`). |
| `POST/PATCH`| `/api/v1/saas-admin/planos/<uuid:pk>/preco/` | `SUPERADMIN` | Atualiza o valor em Meticais (`MZN`) de um plano. Valida valor numérico entre 0 e 99 999 999,99 (400 caso contrário) e regista a alteração na auditoria. |
| `GET` | `/api/v1/saas-admin/logs-acesso/` | `SUPERADMIN` | Logs de acesso de todas as escolas, paginados (`pagina`, `tamanho` ≤ 100) com filtros `escola`, `tipo`, `q`. Resposta: `data` + `meta{total,pagina,paginas,tamanho}`. |
| `GET` | `/api/v1/saas-admin/escolas-opcoes/` | `SUPERADMIN` | Lista leve (`id`, `nome`, `codigo`) para os filtros de escola do painel. |
| `GET` | `/api/v1/escola-admin/usuarios-credenciais/` | `ADMIN_ESCOLA`, `SUPERADMIN` | Para o SuperAdmin (sem escola em inspecção): paginado com filtros `escola`, `role`, `q`, `pagina`, `tamanho` ≤ 100 e `meta`. |
| `POST`| `/api/v1/saas-admin/verificar-expiracoes/` | `SUPERADMIN` | Executa a varredura manual de assinaturas expiradas (rotina diária). |

---

### 2.4. Faturamento e Contratos SaaS (`apps.tenants.saas_views`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/saas/resumo/` | `SUPERADMIN` | Resumo financeiro do faturamento SaaS e contas a receber. |
| `GET` | `/api/v1/saas/assinaturas/` | `SUPERADMIN` | Lista global de contratos de assinatura de todas as escolas. |
| `GET` | `/api/v1/saas/assinaturas/<uuid:pk>/` | `SUPERADMIN` | Consulta detalhe do contrato da instituição. |
| `POST`| `/api/v1/saas/assinaturas/<uuid:pk>/configurar/` | `SUPERADMIN` | Configura cotas personalizadas de alunos e professores. |
| `GET` | `/api/v1/saas/pagamentos/pendentes/` | `SUPERADMIN` | Lista depósitos e transferências bancárias pendentes de aprovação. |
| `POST`| `/api/v1/saas/pagamentos/<uuid:pk>/confirmar/` | `SUPERADMIN` | Confirma o pagamento da escola e renova a vigência da assinatura. Só aceita pagamentos no estado `enviado` (bloqueio de linha); um pagamento já confirmado ou rejeitado devolve `409`. |
| `POST`| `/api/v1/saas/pagamentos/registar-directo/` | `SUPERADMIN` | Regista e confirma de imediato um pagamento recebido por outro meio (numerário, depósito, extracto), sem comprovativo da escola. Campos: `instituicao_id`, `fatura_id`, `metodo`, `valor`, `observacao` (obrigatória, ≥ 5 caracteres), `referencia` (opcional; gerada `DIRECTO-…`). Só aceita faturas `aberta`/`em_atraso`/`paga_parcial`; auditado como `PAGAMENTO_REGISTADO_DIRECTO`. |
| `POST`| `/api/v1/saas/pagamentos/reconciliar-sms/` | `SUPERADMIN` | Recebe `message` (texto de uma SMS M-Pesa/e-Mola), lê valor e referência e confirma automaticamente o comprovativo `enviado` correspondente **só se a referência e o valor coincidirem exactamente**. Nunca cria pagamentos. `status`: `CONFIRMADO`, `DUPLICADO`, `SEM_CORRESPONDENCIA`, `VALOR_DIVERGENTE`, `AMBIGUO`, `NAO_RECONHECIDA`. Auditado como `PAGAMENTO_CONFIRMADO_SMS`. |
| `GET` | `/api/v1/saas/pagamentos/<uuid:pk>/comprovativo/` | `SUPERADMIN`, pessoal da escola dona | Entrega o anexo do comprovativo (PDF/PNG/JPEG) só a quem tem direito; `404` para os restantes (não revela pagamentos alheios). Cabeçalhos `nosniff` e `no-store`; o Nginx já não expõe `/media/comprovativos/`. |
| `POST`| `/api/v1/saas/webhook/sms/` | Token de webhook (`X-Webhook-Token` ou `Bearer`) | Recebe SMS reencaminhadas pelo telemóvel (`message`/`text`) e reconcilia como `reconciliar-sms`. Sem sessão; limite de 60 pedidos/min; `401` com token inválido ou revogado. |
| `GET/POST` | `/api/v1/saas/webhook/tokens/` | `SUPERADMIN` | Lista/cria tokens de webhook (máx. 10 activos). O valor em claro só aparece na criação; guarda-se apenas o hash SHA-256. |
| `POST` | `/api/v1/saas/webhook/tokens/<uuid:pk>/revogar/` | `SUPERADMIN` | Revoga o token; deixa de aceitar SMS de imediato. |
| `POST`| `/api/v1/saas/pagamentos/<uuid:pk>/rejeitar/` | `SUPERADMIN` | Rejeita comprovativo inválido (motivo obrigatório). Também só aceita o estado `enviado` (`409` caso contrário). |
| `POST`| `/api/v1/saas/faturas/<uuid:pk>/prorrogar/` | `SUPERADMIN` | Concede dias de tolerância antes do bloqueio da instituição. |
| `POST`| `/api/v1/saas/instituicoes/<uuid:pk>/suspender-reactivar/` | `SUPERADMIN` | Gestão de Acesso: Suspensão/Reactivação Manuais (com justificativa) e Automáticas ('auto_suspender', 'auto_reactivar', 'auto_avaliar'). |
| `POST`| `/api/v1/saas/rotina-diaria/` | `SUPERADMIN` | Executa o ciclo diário de faturação, aplicação de multas e suspensão/reactivação automática. |
| `GET` | `/api/v1/saas/minha-assinatura/` | Admin Escola | Permite à escola consultar o status e dias restantes da sua assinatura. |
| `POST`| `/api/v1/saas/registar-pagamento/` | `ADMIN_ESCOLA`, `DIRECTOR_ESCOLA`, `DAP`, `CHEFE_SECRETARIA`, `SECRETARIA`, `FINANCEIRO` (e SuperAdmin em nome da escola; `ALUNO`, `PROFESSOR` e `ENCARREGADO` recebem 403) | Envia comprovativo de pagamento para homologação. Valida: método (`M-Pesa`, `e-Mola`, `transferencia_bancaria`, `numerario`), valor (0,01 a 99 999 999,99), referência (≤ 100 caracteres e única entre pagamentos `enviado`/`confirmado` da escola), ficheiro PDF/JPG/PNG ≤ 5 MB com conteúdo coerente com a extensão, e `comprovativo_base64` apenas como data URL de imagem/PDF. |
| `GET` | `/api/v1/saas/coordenadas/` | Autenticado | Consulta as contas bancárias e carteiras móveis oficiais (iniciam em branco, sem dados fictícios). |
| `POST`| `/api/v1/saas/coordenadas/` | `SUPERADMIN` | Configura e atualiza contas bancárias (BIM, BCI), carteiras móveis (M-Pesa, e-Mola) e NUIT oficiais (com validação estrita de no máximo 9 dígitos numéricos, sem letras). |

---

### 2.5. Administração da Escola (`apps.tenants.views`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/escola-admin/info/` | Autenticado | Consulta os dados cadastrais da instituição, ano letivo ativo e trimestre ativo. |
| `PUT` | `/api/v1/escola-admin/info/` | Admin Escola | Atualiza dados, logótipo Base64, emblema nacional, diretores e prazos de inscrição. |
| `POST`| `/api/v1/escola-admin/toggle-notas/` | `DAP` / Diretor | Ativa ou bloqueia a consulta de notas no Portal do Aluno. |
| `GET` | `/api/v1/escola-admin/usuarios-credenciais/` | Admin / Direção | Cofre de credenciais: sincroniza e lista códigos oficiais e senhas padrão da escola. |
| `GET` | `/api/v1/escola-admin/classes-exames/` | Autenticado | Devolve o regime da instituição (`CLASSES` ou `NIVEIS`), lista de itens cadastrados e critério de exame de cada um. |
| `POST` / `PUT` | `/api/v1/escola-admin/classes-exames/` | Admin Escola | Define o modelo estrutural da escola (`CLASSES` ou `NIVEIS`) e os critérios de exame. Validação estrita: em `CLASSES` só permite 1ª à 12ª Classe; em `NIVEIS` só permite Nível 1, Nível 2... Critério: "A Classe tem Exame: Sim ou Não". |
| `GET` | `/api/v1/anos-letivos/` | Autenticado | Lista os anos letivos cadastrados para a escola. |

---

### 2.6. Gestão de Turmas (`apps.turmas`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/turmas/` | Autenticado | Lista turmas da escola com métricas de ocupação em tempo real. |
| `POST`| `/api/v1/turmas/` | Admin / `DAP` | Cria uma nova turma com capacidade máxima, turno e sala. |
| `GET` | `/api/v1/turmas/<uuid:pk>/` | Autenticado | Consulta detalhes de uma turma específica. |
| `PUT` | `/api/v1/turmas/<uuid:pk>/` | Admin / `DAP` | Atualiza turma, sala, capacidade e directores. |
| `DELETE`| `/api/v1/turmas/<uuid:pk>/` | Admin / `DAP` | Envia a turma para a Lixeira (30 dias). Com a protecção das notas ligada, recusa (409) uma turma com notas lançadas. |
| `GET` | `/api/v1/turmas/proteccao-notas/` | Autenticado | Estado da protecção das notas: `activa` e `pode_alterar` (v2.10.3). |
| `POST`| `/api/v1/turmas/proteccao-notas/` | Direcção | `{"activa": true|false}`: protege ou desprotege as notas; fica registado na auditoria. |
| `POST`| `/api/v1/turmas/criar-lote/` | Admin / `DAP` | Criação automática de múltiplas turmas por classe e turno. |
| `POST`| `/api/v1/turmas/distribuir-automaticamente/` | Admin / `DAP` | Distribui alunos sem turma por enchimento sequencial: cada turma enche até à capacidade máxima antes de a seguinte receber alunos. |
| `GET` | `/api/v1/turmas/previa-formacao-automatica/` | Admin / `DAP` | Pré-visualização da distribuição de alunos antes de confirmar. |
| `POST`| `/api/v1/turmas/gerar-e-enturmar-automatico/` | Admin / `DAP` | Cria turmas necessárias e enturma todos os alunos elegíveis de uma só vez. |
| `POST`| `/api/v1/turmas/renumerar-turmas/` | Admin / `DAP` | Padroniza a numeração sequencial das turmas da classe (`Turma 1, 2, 3...`). |
| `POST`| `/api/v1/turmas/<uuid:pk>/nomear-directores/` | `DAP` / Admin | Nomeia um docente para o cargo de Director de Turma ou Director de Classe. |
| `POST`| `/api/v1/turmas/<uuid:pk>/homologar-directores/`| `DIRECTOR_ESCOLA` | Homologa oficialmente os cargos de DT e DC, ativando os códigos `DT...` e `DC...`. |

---

### 2.7. Alunos e Matrículas (`apps.alunos`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/alunos/` | Autenticado | Lista alunos matriculados com filtros por turma, classe, área e status. |
| `POST`| `/api/v1/alunos/` | Secretaria / Admin | Matricula um novo aluno, gera o número sequencial e cria o utilizador `ALUNO`. |
| `GET` | `/api/v1/alunos/stats/` | Autenticado | Estatísticas demográficas: retenção, evasão e proporção de género (H vs M). |
| `GET` | `/api/v1/alunos/<uuid:pk>/` | Autenticado | Ficha biográfica e dados escolares completos do aluno. |
| `PUT` | `/api/v1/alunos/<uuid:pk>/` | Secretaria / Admin | Atualiza dados biográficos, filiação e contactos. |
| `DELETE`| `/api/v1/alunos/<uuid:pk>/` | Secretaria / Admin | Exclusão de registo de aluno. |
| `POST`| `/api/v1/alunos/<uuid:pk>/transferir/` | Secretaria / `DAP` | Transfere o aluno para outra turma e migra automaticamente todas as suas notas. |
| `GET` | `/api/v1/alunos/perfil/me/` | `ALUNO` | Perfil do aluno autenticado no Portal do Aluno. |
| `GET` | `/api/v1/alunos/me/notas/` | `ALUNO` | Boletim de notas do aluno logado (respeita bloqueio temporário do DAP). |
| `GET` | `/api/v1/alunos/me/pagamentos/`| `ALUNO` | Consulta de mensalidades pagas e pendentes do aluno logado. |
| `GET` | `/api/v1/alunos/me/anos/` | `ALUNO` | Anos lectivos reais do aluno, cada um com a classe/turma frequentada (alimenta os seletores de ano do portal). |
| `GET` | `/api/v1/material-escolar/disciplinas-aluno/?ano=` | `ALUNO` | Disciplinas da classe e área/secção em que o aluno estudou naquele ano. O material (`/material-escolar/?disciplina_id=&ano=`) só é devolvido ao aluno para uma destas disciplinas. |
| `GET` | `/api/v1/alunos/me/faltas/pdf/?ano= | `ALUNO` | PDF das faltas de todas as disciplinas do ano lectivo (gerado automaticamente). |
| `GET` | `/api/v1/documentos/calendario/documento_oficial/?ano=` e `download_documento_oficial/?ano=` | Autenticado | Calendário académico oficial do ano (o aluno apenas vê/descarrega). |
| `GET` | `/api/v1/documentos/calendario/`, `<uuid>/`, `<uuid>/download_anexo/`, `modelo_csv/` | Autenticado | Eventos do calendário da escola. |
| `POST` | `/api/v1/documentos/calendario/` e `importar_ficheiro/` | Super Admin, Administrador, Director, `DAP`, Chefe da Secretaria | Propõe ou importa eventos (ficam «Proposto»). |
| `POST` `PUT` `PATCH` `DELETE` | `<uuid>/aprovar/` e `<uuid>/` | Super Admin, Administrador, Director | Aprova, edita ou remove um evento. A escola e a aprovação não se alteram por edição. |
| `POST` | `carregar_documento_oficial/` e `remover_documento_oficial/` | Super Admin, Administrador, Director, `DAP` | Publica ou remove o documento oficial. |

---

### 2.8. Professores e Alocações Docentes (`apps.professores`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/professores/` | Autenticado | Lista docentes com soma automática de Horas Normais vs. Horas Extras. |
| `POST`| `/api/v1/professores/` | Admin / `DAP` | Cadastra novo docente com carreira oficial do MEC (`DN4` a `Doutor`). |
| `GET` | `/api/v1/professores/stats/` | Autenticado | Indicadores do corpo docente: total de professores e distribuição por carreira. |
| `GET` | `/api/v1/professores/meu-perfil/`| `PROFESSOR` | Perfil e dados funcionais do professor logado. |
| `GET` | `/api/v1/professores/minhas-turmas/` | `PROFESSOR` | Lista as turmas e disciplinas sob responsabilidade do docente logado. |
| `POST`| `/api/v1/professores/alocar/` | `DAP` / Admin | Aloca `Professor + Disciplina + Turma`, inicializando pautas dos 3 trimestres. |
| `DELETE`| `/api/v1/professores/alocar/<uuid:alocacao_id>/` | `DAP` / Admin | Remove uma alocação docente existente. |
| `GET` | `/api/v1/professores/caderneta/<uuid:alocacao_id>/completa/` | Pedagógico | Dados da caderneta com os 3 trimestres, MFD e estatísticas por coluna. |
| `GET` | `/api/v1/professores/caderneta/<uuid:alocacao_id>/pdf/` | Pedagógico | Download do Mapa Oficial da Caderneta em formato PDF (Landscape). |
| `GET` | `/api/v1/professores/caderneta/<uuid:alocacao_id>/xlsx/`| Pedagógico | Download da Caderneta Oficial em planilha eletrónica Excel (`.xlsx`). |
| `GET` | `/api/v1/professores/caderneta/<uuid:alocacao_id>/docx/`| Pedagógico | Download da Caderneta em documento Word editável (`.docx`). |

---

### 2.9. Disciplinas e Matriz Curricular (`apps.disciplinas`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/disciplinas/` | Autenticado | Lista a matriz de disciplinas com filtros opcionais por `classe`, `area` e `search`. |
| `POST`| `/api/v1/disciplinas/` | `DAP` / Admin | Cadastra disciplina individual na matriz curricular com definição obrigatória de `tem_exame: True/False`. |
| `GET` | `/api/v1/disciplinas/<uuid:pk>/` | Autenticado | Consulta detalhes de uma disciplina curricular. |
| `PUT`/`PATCH` | `/api/v1/disciplinas/<uuid:pk>/` | `DAP` / Admin | Atualiza dados da disciplina curricular e seu critério `tem_exame`. |
| `POST`/`PATCH` | `/api/v1/disciplinas/<uuid:pk>/toggle-exame/` | `DAP` / Admin | Alterna instantaneamente o regime de exame da disciplina (`tem_exame: True/False`). |
| `DELETE` | `/api/v1/disciplinas/<uuid:pk>/` | `DAP` / Admin | Elimina uma disciplina curricular da matriz. |
| `GET` | `/api/v1/disciplinas/stats/` | Autenticado | Resumo quantitativo de disciplinas ativas e estatísticas curriculares. |
| `GET` | `/api/v1/disciplinas/ranking-reprovacao/` | Autenticado | Ranking percentual das disciplinas com maior índice de negativas. |

### 2.9.1. Plano Curricular (`apps.disciplinas`, prefixo `/api/v1/plano-curricular/`)

Fonte única da estrutura curricular: Classe/Nível (com exame Sim/Não, guardado em `Escola.config_classes_exames` via `/escola-admin/classes-exames/`) → Disciplinas → Área/Secção → disciplinas da área (com exame). Leitura para qualquer perfil da escola; escrita só para `SUPERADMIN`, `ADMIN_ESCOLA`, `DIRECTOR_ESCOLA`, `DAP` e `CHEFE_SECRETARIA` (os outros recebem 403). Sempre isolado por escola.

| Método | Endpoint | Descrição |
| :--- | :--- | :--- |
| `GET` | `/plano-curricular/catalogo/` | Catálogo **Todas Disciplinas de Ensino**: `[{id, nome, usos}]` (`usos` = nº de classes onde é usada). |
| `POST` | `/plano-curricular/catalogo/` | Cadastra `{nome}` ou várias `{nomes:[...]}`; devolve `repetidas`/`invalidas`. 409 se for só repetição. |
| `PATCH` / `DELETE` | `/plano-curricular/catalogo/<uuid>/` | Renomeia (actualiza as disciplinas das classes) / elimina (409 se estiver em alguma classe). |
| `GET` | `/plano-curricular/estrutura/` | Árvore para filtros em cascata: `regime` e `classes[]` com `nome`, `tem_exame`, `areas[]` e `total_disciplinas`. |
| `GET` | `/plano-curricular/classe/?classe=` | Plano completo de uma classe: `disciplinas[]` (com as áreas a que pertencem) e `areas[]` (com `disciplinas[{disciplina, tem_exame}]`). 404 se a classe não está no plano. |
| `POST` | `/plano-curricular/areas/` | Cria Área/Secção `{classe, nome}`. 400 se a classe não existe no plano ou o nome já existe na classe. |
| `PATCH` | `/plano-curricular/areas/<uuid>/` | Renomeia a área. |
| `DELETE` | `/plano-curricular/areas/<uuid>/` | Elimina a área; 409 se houver turmas a usá-la. |
| `PUT` | `/plano-curricular/areas/<uuid>/disciplinas/` | Define, de uma vez, as disciplinas da área: `{disciplinas:[{disciplina, tem_exame}]}`. 400 se a disciplina é de outra classe ou se `tem_exame=true` numa classe sem exame. Sincroniza `Disciplina.area` e `Disciplina.tem_exame`. |

Validações ligadas ao plano nas rotas existentes: `POST/PUT /disciplinas/` (classe tem de existir no plano; aceita `catalogo` (uuid) em vez de `nome` e liga sempre a disciplina ao catálogo, criando a entrada se o nome for novo), `POST/PUT /turmas/` (classe e área do plano), `POST/PUT /alunos/` sem turma (classe do plano) e `PUT /escola-admin/classes-exames/` (`remover_nome` devolve 409 se a classe tem disciplinas, áreas ou turmas; passar a classe para sem exame retira o exame das suas disciplinas).

---

### 2.10. Notas e Avaliações Pedagógicas (`apps.notas`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/notas/` | Pedagógico | Lista notas com filtros por turma, disciplina e período. |
| `POST`| `/api/v1/notas/` | `PROFESSOR` / `DAP` | Lança ou edita notas (`1ª ACS`, `2ª ACS`, `3ª ACS`, `MAP`, `MAS`, `AT`, faltas). |
| `GET` | `/api/v1/notas/prazos-trimestres/` | Autenticado | Consulta as datas de abertura e encerramento de lançamento por trimestre. |
| `POST`| `/api/v1/notas/prazos-trimestres/` | `DAP` / Diretor | Define o calendário de abertura e fecho de lançamento de notas. |
| `GET` | `/api/v1/notas/autorizacoes/` | `DAP` / Diretor | Lista autorizações temporárias ativas de desbloqueio de notas. |
| `POST`| `/api/v1/notas/autorizar-desbloqueio/` | `DAP` / Diretor | Concede autorização temporária de edição de notas fora do prazo ou com pauta fechada. |
| `DELETE`| `/api/v1/notas/autorizacoes/<uuid:perm_id>/` | `DAP` / Diretor | Revoga antecipadamente uma autorização de desbloqueio. |

---

### 2.11. Pautas e Actas do Conselho de Avaliação (`apps.pautas`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `POST`| `/api/v1/pautas/gerar/` | `DAP` / `DT` | Consolida as notas de todas as disciplinas e gera a pauta da turma. |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/completa/` | Pedagógico | Retorna a Pauta Geral consolidada com quadro estatístico do MEC. |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/pdf/` | Pedagógico | Download da Pauta Geral Oficial da Turma em PDF (A4 Paisagem). |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/xlsx/`| Pedagógico | Download da Pauta Geral em planilha eletrónica Excel (`.xlsx`). |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/docx/`| Pedagógico | Download da Pauta Geral em documento Word (`.docx`). |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/acta/`| Pedagógico | Retorna dados da Acta do Conselho de Avaliação da turma. |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/acta-pdf/` | Pedagógico | Download da Acta Oficial do Conselho em PDF (com números por extenso). |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/acta-docx/`| Pedagógico | Download da Acta Oficial em formato Word editável (`.docx`). |
| `GET` | `/api/v1/pautas/turma/<uuid:turma_id>/acta-xlsx/`| Pedagógico | Download da Acta Oficial em formato Excel (`.xlsx`). |
| `GET` | `/api/v1/pautas/estatisticas-gerais/` | Autenticado | Mapa estatístico comparativo de aproveitamento de todas as turmas. |
| `GET` | `/api/v1/pautas/estatisticas-gerais/pdf/` | Autenticado | Mapa estatístico geral em PDF A4 (`anoLetivo`, `periodo`, `orientacao`). |
| `GET` | `/api/v1/pautas/estatisticas-gerais/xlsx/` | Autenticado | Exportação do mapa estatístico geral em Excel (`.xlsx`). |

---

### 2.11.1. Pauta Oficial de Exames Nacionais e Finais (`apps.pautas`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/pautas/exames/turma/<uuid:turma_id>/` | Pedagógico | Retorna a Pauta Oficial de Exames consolidada com MFD real das frequências, notas de 1ª e 2ª época, NF, resultado, MF geral, disciplinas em atraso e quadro estatístico MEC. Suporta turmas de 10ª, 11ª e 12ª Classes configuradas com regime de exame, serialização DRF sem vazamento de instâncias ORM, e auditoria SuperAdmin com sincronização automática do tenant. |
| `POST`| `/api/v1/pautas/exames/turma/<uuid:turma_id>/salvar/` | Pedagógico | Grava e consolida as notas de exame (1ª e 2ª época) no modelo `NotaExame`, recalculando notas finais e resultados. |
| `GET` | `/api/v1/pautas/exames/turma/<uuid:turma_id>/xlsx/`| Pedagógico | Download da folha de cálculo Excel (`.xlsx`) no modelo oficial de 3 níveis de cabeçalho do MEC. |
| `GET` | `/api/v1/pautas/exames/turma/<uuid:turma_id>/pdf/` | Pedagógico | Download do mapa oficial da pauta de exames em formato PDF (A4 Paisagem). |
| `GET` | `/api/v1/pautas/exames/turma/<uuid:turma_id>/docx/` | Pedagógico | Download da pauta oficial de exames em formato Word (.docx editável) em Times New Roman 12, espaçamento 1,5. |
| `GET` | `/api/v1/pautas/exames/parametros/` | Pedagógico | Consulta os parâmetros ativos da instituição: % frequência (`peso_frequencia`), % exame (`peso_exame`) e nota mínima de exame (`nota_minima_exame`). |
| `POST`| `/api/v1/pautas/exames/parametros/` | Direção / `DAP` | Configura as percentagens (% Freq + % Exame = 100%) e nota mínima (0 a 20) para o cálculo da Média Final e elegibilidade da 2ª época. |

---

### 2.12. Biblioteca Digital de Material Escolar (`apps.material_escolar`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/material-escolar/` | Autenticado | Lista materiais escolares (1ª à 12ª classe) com filtros por tipo e classe. |
| `POST`| `/api/v1/material-escolar/` | `PROFESSOR` / Admin | Publica novo material didático (manual, ficha, guia) até 15 MB. |
| `GET` | `/api/v1/material-escolar/<uuid:pk>/` | Autenticado | Detalhes e download binário direto do material escolar. |
| `DELETE`| `/api/v1/material-escolar/<uuid:pk>/`| `PROFESSOR` / Admin | Remove publicação de material didático. |
| `GET` | `/api/v1/material-escolar/classes/` | Autenticado | Lista classes que possuem materiais pedagógicos disponíveis. |

---

### 2.13. Gestão Financeira, Propinas e Planos Escolares (`apps.pagamentos`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/pagamentos/planos-escola/` | Financeiro / Admin / Secr | Lista planos de pagamento e propinas criados pela instituição logada. |
| `POST`| `/api/v1/pagamentos/planos-escola/` | Financeiro / Admin / Secr | Cria novo plano de pagamento/propina da escola com valor em MZN, periodicidade e vencimento. |
| `GET` | `/api/v1/pagamentos/planos-escola/<uuid:pk>/` | Financeiro / Admin / Secr | Detalhes de um plano de pagamento da escola. |
| `PATCH`| `/api/v1/pagamentos/planos-escola/<uuid:pk>/` | Financeiro / Admin / Secr | Atualiza dados ou ativa/desativa plano de propina da instituição. |
| `DELETE`| `/api/v1/pagamentos/planos-escola/<uuid:pk>/` | Financeiro / Admin / Secr | Desativação lógica segura do plano escolar (preserva histórico financeiro). |
| `GET` | `/api/v1/pagamentos/` | Financeiro / Aluno | Lista mensalidades e faturas com filtros por aluno, turma e status. |
| `POST`| `/api/v1/pagamentos/` | Financeiro | Cria cobrança individual para um aluno (opcionalmente vinculada a um plano escolar). |
| `GET` | `/api/v1/pagamentos/stats/` | Financeiro / Admin | KPIs de receita: Total Recebido, Pendente, Atrasado e taxa de adimplência. |
| `POST`| `/api/v1/pagamentos/<uuid:pk>/liquidar/` | Direcção / Finanças / Secretaria | Confirma o pagamento (M-Pesa, e-Mola, POS, banco ou numerário) e emite o recibo `REC-...`. |
| `POST`| `/api/v1/alunos/me/pagamentos/` | Aluno / Encarregado | Comunica um pagamento já feito (`pagamento_id`, `metodo_pagamento`, `referencia` obrigatória, `telefone`). Fica por confirmar; não emite recibo. |
| `POST`| `/api/v1/pagamentos/gerar-turma/` | Financeiro | Gera cobranças de um mês para toda a turma, permitindo vincular plano escolar. Sem `turma_id`: todas as turmas do ano lectivo activo, filtradas por `classe` ou `classes` (lista). Referências usadas pelas Matrículas (as únicas aceites): `MATRIC-AAAA`, `AAAA-MM`, `EXAME-AAAA-1E/2E`; `valor` tem de ser > 0. Resposta: `tipo`, `referencia`, `totalAlunos`, `totalGerados`, `totalExistentes`, `semTurma`, `valorTotal`; 400 se nada foi gerado. Regista-se na Auditoria. |


---

### 2.14. Emissão de Certificados Digitais (`apps.certificados`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/certificados/` | Secretaria / Admin | Lista certificados emitidos pela escola com código `CERT-...`. |
| `POST`| `/api/v1/certificados/` | Secretaria / Diretor | Emite novo certificado oficial (`CONCLUSAO`, `TRANSFERENCIA`, `DECLARACAO`). |
| `GET` | `/api/v1/certificados/<uuid:pk>/` | Autenticado | Consulta detalhada do certificado e chave pública do QR Code. |
| `GET` | `/api/v1/certificados/carimbo/` | Director / Administrador | Configuração do carimbo da escola (`nivel`, `origem`, `tem_imagem`); com `?previa=1&nivel=IMAGEM\|SELO\|ASSINATURA` devolve `previa` (PNG em data URI, não grava nada). |
| `PUT` | `/api/v1/certificados/carimbo/` | Director / Administrador | Grava `nivel` (`IMAGEM`\|`SELO`\|`ASSINATURA`), `origem` (`GERADO`\|`CARREGADO`), `imagem_base64` (data URI PNG/JPEG ≤ 1,5 MB) ou `remover_imagem`. |
| `GET` | `/api/v1/certificados/verificar/<codigo>/` | Público | Verifica certificados `CERT-...` **e selos de carimbo `SEL-...`** (níveis B/C). Selo: devolve `selo: true`, `descricao`, `nivel`, `assinatura_digital {presente, valida, impressao_digital_chave}`; **409** se a assinatura não confere. |

> **Carimbo nos documentos:** **todos** os endpoints GET que devolvem PDF, Excel, Word ou ZIP exigem `?carimbo=sim` ou `?carimbo=nao`; sem o parâmetro respondem **409** `{"success": false, "requer_decisao_carimbo": true}` (middleware central). Aluno/encarregado, ficheiros carregados pela escola, Blindagem Anti-IA e Folha de Resposta ficam de fora. `POST /api/v1/certificados/carimbar/` (multipart `ficheiro` + `tipo`; director, secretaria e restante pessoal da escola) devolve um PDF/xlsx/docx gerado no navegador já carimbado.

---

### 2.15. Central de Impressão e Cofre de Arquivos (`apps.documentos`)

> **Padrão de Download de Ficheiros:** Todos os endpoints documentais injetam cabeçalhos RFC 6266 `Content-Disposition: attachment; filename="<Nome>"; filename*=UTF-8''<Nome_Encoded>`, onde o nome do arquivo segue o formato obrigatório: `Nome do documento - Nome do aluno - Ano.<ext>` (ex.: `Boletim - Joao Manuel Silva - 2026.pdf`). Os cabeçalhos são expostos ao cliente via `CORS_EXPOSE_HEADERS`.

| Método | Endpoint | Permissão | Formatos Suportados |
| :---: | :--- | :---: | :---: |
| `GET` | `/api/v1/documentos/boletim/<uuid:aluno_id>/(pdf\|docx\|xlsx)` | Autenticado | Boletim Individual de Notas |
| `GET` | `/api/v1/documentos/declaracao/<uuid:aluno_id>/(pdf\|docx\|xlsx)` | Autenticado | Declaração Escolar com Notas |
| `GET` | `/api/v1/documentos/certificado/<uuid:aluno_id>/(pdf\|docx\|xlsx)` | Autenticado | Certificado com QR Code |
| GET | /api/v1/impressao/recibo/<uuid:pagamento_id>/ | Autenticado | Dados JSON do recibo com status síncrono PAGO ou NÃO PAGO, valores em algarismos e por extenso (alor_extenso, alor_com_extenso), dados da escola e do aluno |
| GET | /api/v1/impressao/recibo/<uuid:pagamento_id>/ | Autenticado | Dados JSON do recibo com status síncrono PAGO ou NÃO PAGO, valores em algarismos e por extenso (alor_extenso, alor_com_extenso), dados da escola e do aluno |
| `GET` | `/api/v1/documentos/ficha/<uuid:aluno_id>/(pdf\|docx)` | Secretaria | Ficha Biográfica do Estudante |
| `GET` | `/api/v1/documentos/lote/turma/<uuid:turma_id>/(pdf\|docx\|xlsx)` | Pedagógico | Emissão em lote para toda a turma |

---

### 2.16. Dashboard Executivo (`apps.dashboard`)

| Método | Endpoint | Permissão | Descrição |
| :---: | :--- | :---: | :--- |
| `GET` | `/api/v1/dashboard/overview/` | Autenticado | Indicadores resumidos do dashboard e dias restantes da assinatura da escola. |

---

### 2.17. Ferramentas & Integrações — Central de Gateway SMS, USSD e Pagamentos Móveis (`apps.ferramentas`)

| Método | Endpoint | Permissão | Cabeçalhos & Resposta | Descrição |
| :---: | :--- | :---: | :---: | :--- |
| `GET` | `/api/v1/ferramentas/stats/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Indicadores de telecomunicações: saldo de créditos SMS, taxa de entrega nacional, total de pagamentos móveis, volume em Meticais e estado operacional de Vodacom, Movitel e Tmcel. |
| `GET` | `/api/v1/ferramentas/configuracao/obter/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Obtém as definições do gateway da escola (URL do Android Gateway, canal padrão, shortcode). |
| `POST` | `/api/v1/ferramentas/configuracao/salvar/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Grava definições operacionais e URL do telemóvel Android com SIM da escola. |
| `POST` | `/api/v1/ferramentas/sms/enviar/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Dispara notificação escolar. Suporta os canais: `ANDROID_GATEWAY` (SIM escola), `WHATSAPP` (link direto wa.me) e `SANDBOX` (teste). Parâmetros: `canal`, `modo` (`MANUAL`, `TURMA`, `PROPINAS_PENDENTES`, `TODOS`), `destinatarios`, `mensagem`, `tipo`. |
| `GET` | `/api/v1/ferramentas/sms/historico/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Lista das mensagens enviadas com canal utilizado, destinatário, texto, data e estado de entrega. |
| `POST` | `/api/v1/ferramentas/pagamentos-moveis/iniciar/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Inicia cobrança C2B via STK Push (PIN). Parâmetros: `metodo` (`MPESA` ou `EMOLA`), `telefone`, `valor`, `aluno_id`, `descricao`. |
| `POST` | `/api/v1/ferramentas/pagamentos/liquidar-manual/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Liquidação manual com comprovativo M-Pesa / borderô bancário. Parâmetros: `aluno_id`, `metodo`, `referencia`, `valor`, `observacoes`. Altera propina para `PAGO` e emite `REC-...`. |
| `POST` | `/api/v1/ferramentas/reconciliacao/sms-webhook/` | Aberto / Token / App Android | `application/json`<br>`Cache-Control: no-store` | Webhook de reconciliação automática que recebe SMS bancários do telemóvel Android da escola, extrai dados via regex e quita propinas com proteção anti-duplicação. |
| `GET` | `/api/v1/ferramentas/reconciliacao/lista/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Lista de reconciliações de SMS recebidos com valor, referência, aluno e estado. |
| `GET` | `/api/v1/ferramentas/pagamentos-moveis/transacoes/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Lista do histórico de transações de carteira móvel e manuais com referência bancária, recibo emitido e status. |
| `POST` | `/api/v1/ferramentas/ussd/simular/` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Simulador da máquina de estados do menu USSD. Parâmetros: `phoneNumber`, `text`, `sessionId`. Retorna `CON` (continuar) ou `END` (concluir sessão). |
| `GET` | `/ferramentas/prompt-gateway` | `SUPERADMIN` / Admin / Direção / Financeiro | `Cache-Control: no-store`<br>`X-Robots-Tag: noindex`<br>HTML | Retorna a página Web completa da Central no layout oficial do SIGEIMA com seleção instantânea dos 3 canais e 3 métodos. |
| `GET` | `/ferramentas/prompt-gateway/descarregar` | `SUPERADMIN` / Admin / Direção / Financeiro | `Content-Type: text/plain; charset=utf-8`<br>`Content-Disposition: attachment; filename="prompt-gateway-sms-ussd.txt"`<br>`Cache-Control: no-store` | Devolve o ficheiro de conteúdo limpo para download direto pelo utilizador ou assistente de código. |
| `GET` | `/api/v1/ferramentas/prompt-gateway/conteudo` | `SUPERADMIN` / Admin / Direção / Financeiro | `application/json`<br>`Cache-Control: no-store` | Retorna JSON `{ "success": true, "conteudo": "...", "titulo": "..." }` para consumo modular no SPA. |





### Folha de Resposta Personalizada — `/api/v1/documentos/folha-resposta/`
`GET contexto/?ano=`, `GET alunos/?turma_id=`, `POST gerar/` (PDF/XLSX; âmbitos aluno, turma, classe, branco). Erros: 400 (parâmetros inválidos), 403 (perfil/escola), 404 (sem alunos activos), 409 (escola sem logótipo oficial). Corpo e campos em `DOCUMENTACAO_COMPLETA_DO_SISTEMA.md`.

`GET /api/v1/documentos/folha-resposta/verificar/?d=&s=` — público (QR da folha); 200 com dados não pessoais da folha ou 404 se o código for inválido/adulterado.


## Estatística de Início do Ano (03/03)

GET /api/v1/alunos/estatistica-inicio-ano/turma/{id} (+ /pdf, /xlsx), classe?classe=&ano=, escola?ano=, minhas?ano=. Ver secção 21 da documentação completa para permissões e conteúdo.


### Correção Assistida de Provas Físicas — `/api/v1/notas/provas-fisicas/`

Isolado por escola. Escrita: professor alocado à turma e disciplina (ou SUPERADMIN). Leitura: também Direcção, Administração e DAP. Aluno e encarregado: 403.

| Método e rota | Descrição |
|---|---|
| `GET /provas-fisicas/?turma_id=&disciplina_id=&periodo=` | Lista provas (o professor vê só as suas). |
| `POST /provas-fisicas/` | Cria prova. Discursiva: `{tipo:"DISCURSIVA", turma_id, disciplina_id, periodo, instrumento, titulo, perguntas:[{cotacao}]}`. Escolha múltipla: `{tipo:"MULTIPLA_ESCOLHA", turma_id, disciplina_id, periodo, titulo, folha:{tipo_avaliacao, n_perguntas, n_alternativas, cotacao_pergunta\|seccoes, abertas, versoes, gabarito\|gabaritos}}` (mesma configuração da Folha de Resposta). |
| `GET /provas-fisicas/<id>/` | Detalhe: perguntas, alunos activos da turma e estado de cada correcção (o gabarito nunca é devolvido). |
| `DELETE /provas-fisicas/<id>/` | Elimina (409 se já houver notas lançadas). |
| `GET\|PUT /provas-fisicas/<id>/correcoes/<aluno_id>/` | Correcção do aluno. Discursiva: `{pontos:[...]}`. Escolha múltipla: `{respostas:"ABC-D", versao:"A", pontos:[...só abertas]}`. Devolve pontos, total, nota (0–20) e estado (`RASCUNHO`, `CORRIGIDA`, `LANCADA`). |
| `POST /provas-fisicas/<id>/correcoes/<aluno_id>/imagens/` | Página digitalizada (multipart, campo `ficheiro`: PNG, JPG ou PDF, 8 MB, até 6). |
| `GET\|DELETE /provas-fisicas/imagens/<img_id>/` | Ficheiro autenticado / remoção. |
| `POST /provas-fisicas/<id>/lancar/` | Lança na caderneta as correcções `CORRIGIDA` (opcional `aluno_ids`); respeita prazos, pauta fechada e auditoria. |
| `POST /provas-fisicas/gabarito/importar/` | Proposta de chave a partir de `ficheiro` (PDF com texto, DOCX, XLSX, CSV, TXT; 5 MB) ou `texto`. Devolve `{versoes:{"-"\|"A":[letras]}, n_perguntas, n_alternativas, lacunas, avisos}`; nada é gravado. Só professor/SUPERADMIN. |
| `POST /provas-fisicas/<id>/leitura-omr/` | Leitura óptica da Folha de Resposta (multipart: `ficheiro` JPG/PNG/PDF até 60 MB, `pagina_ini`). Até 2 páginas por pedido; devolve `total_paginas`, `proxima` e, por página, `ok`, `erro`, `aluno` (do QR assinado), `versao`, `respostas` (letras, `-` em branco, `N` nula, `*` dúvida), `duvidas[{n,motivo,candidatas}]`, `avisos`, `previa` e `imagem` (JPEG em data-URL). **Não grava**; só provas de escolha múltipla; mesmas permissões da correcção. |

---

## Percurso do Aluno — `/api/v1/percurso/` (v2.10.0)
Isolado por escola. Violações de regra do percurso respondem 409.

| Método e rota | Permissão | Descrição |
|---|---|---|
| `GET\|PUT config/` | Secretaria, Pedagógico / Direcção e DAP | Ciclos por classe e regras do certificado. |
| `GET historico/?codigo=` ou `?aluno=` | Direcção, Secretaria, Pedagógico | Percurso ano a ano. |
| `GET pendentes/?classe=&pagina=` | idem | Alunos sem resultado no ano activo. |
| `GET vagas/` | idem | Capacidade, definitivas, reservadas e disponíveis. |
| `GET\|POST alunos/<id>/registos/`, `POST registos/<id>/anular/` | Direcção, Secretaria | Aprovações anteriores com documento; anulação com motivo. |
| `POST alunos/<id>/renovar/` | Direcção, Secretaria | Renova (idempotente). |
| `POST alunos/<id>/resultado/` `{resultado}` | Direcção, Secretaria | Lança ou corrige o resultado. |
| `POST matriculas/<id>/turma/` `{turma_id}` | Direcção, Secretaria | Coloca a matrícula definitiva numa turma. |
| `GET /api/v1/certificados/aptidao/<aluno_id>/` | Autenticado autorizado | Aptidão: disciplinas, nota, ano, situação e ano de conclusão. |
| `POST /api/v1/certificados/<id>/anular/` `{motivo}` | Direcção, Secretaria | Anula; a verificação pública responde 410. |

## Docentes dos Planos de Aula — `/api/v1/planos-docente/` (v2.24.0)

| Método e rota | Quem | O que faz |
|---|---|---|
| `GET catalogo/?provincia=&distrito=` | Super Admin | Províncias, distritos e as escolas cadastradas no distrito (v2.26.0). |
| `GET/POST docentes/`, `PUT docentes/{id}/` | Super Admin | Lista, cadastra (devolve código e senha inicial), altera e activa/desactiva. |
| `POST docentes/{id}/nova-senha/` | Super Admin | Gera nova senha inicial. |
| `GET/POST pacotes/`, `PUT instrucoes/` | Super Admin | Pacotes (nome, n.º de planos, preço MZN) e instruções de pagamento. |
| `GET/POST pagamentos/`, `POST pagamentos/{id}/confirmar\|rejeitar/`, `GET pagamentos/{id}/comprovativo/` | Super Admin | Lista, regista directamente e decide pagamentos. |
| `GET opcoes/` | Docente | Dados do cadastro, listas de disciplinas, classes, tipos de aula e durações. |
| `GET/POST assinatura/` | Docente | Saldo, pacotes, histórico; envia um pagamento. |
| `GET/POST planos/`, `GET planos/{id}/` | Docente | Pede a geração (202; 15 por hora) e consulta o estado `A_GERAR`/`PRONTO`/`ERRO`. |
| `GET planos/{id}/docx\|pdf/` | Docente | Descarrega o plano pronto. |
| `DELETE planos/{id}/` | Docente | Retira o plano e apaga o conteúdo; continua a contar no saldo (400 enquanto está a ser gerado) (v2.27.0). |

## Planos de Aula — `/api/v1/planos-aula/` (v2.10.0)

| Método e rota | Descrição |
|---|---|
| `GET opcoes/` | Turmas e disciplinas do professor, durações (45, 90), máximo de momentos. |
| `GET\|POST` (raiz), `GET\|PUT <id>/` | Lista paginada, criação (com `chave_idempotencia`) e edição de rascunho. Campos não previstos: 400; outra escola ou professor: 403. |
| `DELETE <id>/` | Só o dono: apaga o plano e as versões emitidas (v2.27.0). |
| `POST <id>/rascunho-ia/` | Proposta por IA (10/hora). |
| `POST <id>/emitir/` | Nova versão imutável (30/hora). 422 com `detalhes` se faltar conteúdo; 422 `PERFIL_NOME_INCOMPLETO`. |
| `GET <id>/versoes/<n>/(docx\|pdf)/?carimbo=sim\|nao` | Ficheiro da versão. |
| `GET catalogo/`, `PUT catalogo/<id>/` | Catálogo de disciplinas (Direcção e DAP). |

**Super Administrador (v2.10.6):** pode criar, editar e emitir os seus planos (sem perfil de professor), indicando a escola no cabeçalho `X-Tenant-ID` ou em `?escola_id=`; `turma_id` é opcional.
