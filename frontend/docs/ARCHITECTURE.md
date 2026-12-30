# Arquitetura do Frontend — SIGEIMA (SPA Vanilla + PWA)

## 1. Visão Geral da Arquitetura
O frontend do **SIGEIMA (Sistema Informático de Gestão Escolar Integrada e Monitoria Académica)** foi concebido como uma **Single-Page Application (SPA)** autónoma, leve e de alta performance, sem dependência de frameworks pesados no bundle final (React, Angular ou Vue).

Utiliza:
- **Linguagem Base:** JavaScript Moderno (Vanilla ES6+);
- **Layout & Estilos:** HTML5 semântico, Bootstrap 5 e CSS3 personalizado;
- **Progressive Web App (PWA):** `manifest.json`, `js/pwa.js` e `service-worker.js` permitem instalar a aplicação; funciona exclusivamente online;
- **Comunicação RESTful:** Chamadas assíncronas via `fetch` nativo encapsuladas no módulo central `apiFetch`.

```mermaid
flowchart TD
    Browser[Navegador / Dispositivo PWA] --> SW[Service Worker: só de rede, sem cache]
    SW --> DOM[index.html: Container SPA]
    DOM --> AppJS[js/app.js: Router & Controller Central]
    
    subgraph Modulos ["Módulos Funcionais da UI"]
        Auth[Autenticação & Sessão]
        Views[Gerenciador de Views / Telas]
        Tables[Tabelas & Paginação Dinâmica]
        Print[Central de Impressão & Exportação]
        Ligacao[Aviso de falta de ligação]
    end
    
    AppJS --> Modulos
    Modulos --> Config[js/config.js: API_BASE_URL]
    Config --> APIClient[apiFetch: Wrapper HTTP com Bearer JWT]
    APIClient -->|JSON REST API| Backend[Backend Django REST Framework]
```

---

## 2. Roteamento e Ciclo de Vida da Aplicação (Client-Side Router)

O sistema de navegação baseia-se na troca dinâmica de visibilidade de secções (`<section id="view-...">`) no DOM, gerenciado pela função de roteamento em `js/app.js`:

1. **Troca de Rota (`navigateTo(viewId)`):**
   - Esconde a tela anterior com classe `d-none`.
   - Remove o active link do menu lateral / barra de navegação.
   - Remove a classe `d-none` da seção de destino.
   - Dispara a função controladora associada (ex: `carregarTurmas()`, `carregarAlunos()`, etc.).
   - Atualiza a barra de navegação ativa e o título do documento.

   - **Documentos separados:** `login.html` (+ `js/login.js`) contém apenas o início de sessão; `painel.html` (+ `js/app.js`) contém apenas o painel (cabeçalho, menu lateral, rodapé); `index.html` é só um ponto de entrada que segue para `/login`. `js/rotas.js` (partilhado) mapeia perfil → URL.
   - **Rotas limpas por perfil (sem `#`):** `/login` e `/<perfil>/<página>`, ex.: `https://sigeima.duckdns.org/saas/dashboard`, `/admin/dashboard`, `/direcao/…`, `/pedagogico/…`, `/secretaria/dashboard`, `/professor/dashboard`, `/aluno/dashboard`, `/encarregado/…`, `/financeiro/dashboard`. O Nginx (e `server.js` em desenvolvimento) devolve `painel.html` para estes caminhos. `navegarPara()` actualiza o caminho com a History API (`sincronizarRota`) e o listener `popstate` trata Voltar/Avançar.
   - **`/<perfil>/dashboard`:** é a página inicial do painel. Se o painel não tem um `dashboard` próprio (professor, aluno, DAP, SaaS), abre a sua página inicial (`VIEW_INICIAL_POR_ROLE` em `rotas.js`).
   - **Sessão:** o login entrega a sessão ao painel por uma passagem única em `sessionStorage` (`sige_handoff`, lida e apagada de imediato, validade 60 s). Continua sem sessão persistente: F5, acesso directo a `/<perfil>/<página>` ou logout voltam a `/login`. Um perfil que abra o caminho de outro perfil é redireccionado para o seu.
   - **Links de menu:** `<a href="/perfil/vista" onclick="navegarPara('vista'); return false;">`; `sigeAjustarHrefsMenu()` actualiza os `href` para o caminho real do perfil.
   - **Segurança do hash:** contém apenas o identificador da vista, validado por `^#/[a-z0-9-]{1,50}$` e pela lista de menus conhecidos (`viewDaRota`). Nunca leva dados, IDs de registos, filtros nem tokens. O RBAC continua em `navegarPara()` (vista fora do painel do perfil é redireccionada) e no backend (JWT, tenant, permissões). No logout o hash é apagado (`limparRota`).

2. **Gestão de Sessão e Tokens:**
   - O **Access Token JWT** e os dados do usuário autenticado são armazenados no `localStorage`.
   - Toda requisição via `apiFetch` anexa automaticamente o cabeçalho:
     ```http
     Authorization: Bearer <access_token>
     ```
   - Em caso de resposta `HTTP 401 Unauthorized`, o sistema tenta renovar o token via `/api/v1/auth/refresh` ou redireciona para a tela de login.

---

## 3. Tratamento de Inadimplência e Bloqueio (HTTP 402)

Quando uma escola possui assinatura expirada, qualquer requisição de escrita ou leitura a endpoints acadêmicos protegidos retorna o código `HTTP 402 Payment Required`.

O frontend possui um interceptor global em `apiFetch` que:
1. Detecta o status `402`;
2. Bloqueia ações de formulário;
3. Exibe um modal/alerta visual amigável informando:
   > *"A subscrição da sua escola expirou. Por favor, contacte a administração ou regularize o plano de licença para continuar a emitir pautas e lançar notas."*

---

## 4. Aplicação Instalável (PWA) — Exclusivamente Online

- **Manifest (`manifest.json`):** instalação no ecrã principal do Android e do iPhone/iPad e como aplicação no computador; arranca em `/login`. Ícones em `icons/` (gerados por `scripts/gerar_icones_pwa.py`).
- **Módulo `js/pwa.js`:** registo único do service worker, botões de instalação (`data-pwa-instalar`) e aviso de falta de ligação.
- **Service Worker (`service-worker.js`):**
  - Não guarda nada em cache e apaga as caches de versões anteriores.
  - Não intercepta a API, os ficheiros nem os pedidos de escrita.
  - Se uma página não puder ser aberta por falta de ligação, mostra um aviso (não há modo offline).
- **Estilos (`css/pwa.css`):** áreas seguras, ecrãs tácteis e modo de aplicação instalada.
