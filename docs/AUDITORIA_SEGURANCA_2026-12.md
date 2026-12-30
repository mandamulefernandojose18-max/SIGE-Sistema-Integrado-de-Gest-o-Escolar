# Auditoria de segurança do SIGEIMA — 17/12/2026

**Âmbito:** backend Django/DRF, frontend SPA, Nginx, Docker/compose, scripts de deploy e backup, CI, dependências Python e a configuração de rede/SSH da VM de produção (verificação **só de leitura**).
**Método:** revisão de código e de configuração, `pip-audit` sobre as dependências instaladas, verificação de leitura da VM. Não se fez teste de intrusão dinâmico contra o site em produção, nem se alterou nenhum dado.
**Cobertura honesta:** o isolamento multi-tenant foi verificado por amostragem (dos 39 usos de `Model.objects.all()` em vistas, inspeccionei 3 — pagamentos, auditoria e gateway — e todos filtram por escola ou são exclusivos do SUPERADMIN); **não** foi revisto exaustivamente cada endpoint (recomenda-se correr o auditor `auditor-tenant` sobre os restantes), nem cada um dos ~1 150 `innerHTML` do frontend, nem a app `android/`.

## Resumo

A base é **boa**: segredos por variável de ambiente (arranque falha sem `SECRET_KEY`), HTTPS com HSTS, cookies seguros, limites de pedidos no Nginx e no DRF, bloqueio de início de sessão, TOTP, JWT com rotação e *blacklist*, Swagger desligado em produção, SQL parametrizado, Supabase «blindado», webhook SaaS com token guardado como *hash*. A VM está bem endurecida (SSH só por chave, UFW com 22/80/443, fail2ban activo; Postgres, pgAdmin e API só em *loopback*).

Os riscos reais estão em **dependências desactualizadas**, **palavras-passe iniciais previsíveis**, **uma falha de SSRF**, **credenciais por omissão no repositório** e, até hoje, **backups que viviam todos na própria VM** (resolvido por `docs/BACKUP_GOOGLE_DRIVE.md`).

| # | Gravidade | Achado | Estado |
|---|---|---|---|
| 1 | **Alta** | Dependências com 99 vulnerabilidades conhecidas (Django 5.1 já sem suporte) | **Corrigido** (Django 5.2 LTS, DRF 3.18, SimpleJWT 5.5.1, Pillow 13; `pip-audit` no CI) |
| 2 | **Alta** | Palavra-passe inicial previsível (data de nascimento / telefone) + código de utilizador sequencial | **Corrigido para a Direcção** (senha inicial aleatória `XXXX-XXXX` cifrada, consultada no Cofre pelo Super Admin e pela Direcção). **Risco aceite pelo dono do sistema:** os restantes perfis (alunos, encarregados, professores, funcionários) mantêm a data de nascimento, o telefone ou o código como senha inicial, podendo trocá-la quando quiserem; o Super Admin vê a senha inicial de todos e, desde a v2.9.219, guarda-se uma cópia cifrada da senha escolhida por cada pessoa (só o Super Admin a lê, consulta auditada): quem obtiver a base de dados e a `SECRET_KEY` lê essas senhas. |
| 3 | **Alta** | Backups só na própria VM (perda da VM = perda de tudo, incl. `media`) | **Corrigido** (backup horário cifrado no Drive; falta a autorização do dono) |
| 4 | Média-Alta | SSRF cego no gateway SMS (`android_url` / `android_gateway_url`) | **Corrigido** (só `https` público, sem redirecções; também nas imagens por URL dos PDF) |
| 5 | Média | Segredo de webhook por omissão no código, devolvido em claro | **Corrigido** (aleatório por escola; migração `ferramentas.0010`) |
| 6 | Média | Palavras-passe por omissão no `docker-compose.yml`/CI; pgAdmin `:latest` em produção | **Corrigido** (sem senhas por omissão; pgAdmin só com `--profile ferramentas`) |
| 7 | Média | Token JWT aceite em `?token=` e em cookie (3 implementações de autenticação) | **Corrigido** (só `Authorization: Bearer`) |
| 8 | Média | CSP com `unsafe-inline`/`unsafe-eval` + muitos `innerHTML` + token em `sessionStorage` | Não aplicado (refactor grande; ver abaixo) |
| 9 | Média | Contentor como *root*, `migrate`+`seed` em cada arranque, código montado do anfitrião | **Parcial** (`seed` já não corre em cada arranque; falta utilizador não-*root*) |
| 10 | Média | VM com reinício pendente (actualizações de kernel por aplicar) | Pendente (reiniciar fora da janela dos backups) |
| 11 | Média | Bloqueio de conta usável para negar o acesso a qualquer utilizador (DoS dirigido) | Não aplicado (precisa de redesenho do bloqueio) |
| 12 | Baixa-Média | `StrictHostKeyChecking=no` no deploy; deploy como *root*; acção de terceiros não fixada | **Corrigido** (`accept-new` e acção fixada por SHA) |
| 13 | Baixa | JWT assinado com a `SECRET_KEY` por omissão; sessão de 120 min; validador de senha só por tamanho; 2FA opcional | **Parcial** (sessão 30 min e validadores de senha comum/numérica; 2FA continua opcional) |
| 14 | Baixa | Espaço em disco da VM (67 %) e 8 cópias locais; `.env.example` com referência real do Supabase; ficheiros soltos na raiz | **Parcial** (`.env.example` limpo, 4 cópias locais; ficheiros da raiz por arrumar) |

## Detalhe e correcções propostas

### 1. Dependências vulneráveis — Alta
`pip-audit` (sobre `backend/venv`, equivalente ao que o `requirements.txt` instala em produção porque os intervalos fixam as mesmas versões):

| Pacote | Versão | Vulnerabilidades | Corrigido em |
|---|---|---|---|
| Django | 5.1.15 | 8 | 5.2.17 (LTS) / 6.0.8 |
| Pillow | 10.4.0 | 53 | 12.3.0+ (13.0.0 fecha as últimas) |
| djangorestframework | 3.15.2 | 5 | 3.17.2 / 3.18.2 |
| djangorestframework-simplejwt | 5.3.1 | 1 | 5.5.1 |
| python-dotenv | 1.0.1 | 1 | 1.2.2 |

O **Django 5.1 terminou o suporte** (dez/2025): só o 5.2 LTS e o 6.x recebem correcções. O `requirements.txt` limita (`<5.2`, `<10.5`, `<3.16`, `<5.4`, `<1.1`) precisamente as versões vulneráveis.
**Proposta:** subir para Django **5.2 LTS**, Pillow ≥ 12.3, DRF ≥ 3.17.2, SimpleJWT ≥ 5.5.1, python-dotenv ≥ 1.2.2; correr toda a suite (`pytest`) — Pillow 12 e DRF 3.17 têm alterações de API, e o projecto gera PDFs/imagens (logótipos, OMR, QR) que dependem do Pillow. Acrescentar um ficheiro de *lock* com *hashes* (`pip-compile --generate-hashes`) e um passo `pip-audit` no `ci.yml`. Também `anthropic>=1`, `cryptography>=42`, `pymupdf>=1.24`, `numpy` estão sem limite superior: um deploy pode trazer versões novas sem aviso.

### 2. Palavra-passe inicial previsível — Alta
`common/utils/senha_inicial.py`: a senha inicial do aluno é a **data de nascimento** (`dd.mm.aaaa`), a dos restantes perfis o **telefone**; o código de entrada é `escola.ordem` (sequencial, enumerável). Uma coorte de uma classe tem poucas centenas de datas possíveis. O bloqueio (3 falhas por origem, 10 globais por utilizador) trava o ataque contra **um** utilizador mas **não** a pulverização (*password spraying*: tentar as datas mais prováveis em todos os alunos).
**Propostas (da mais simples à mais forte):**
1. Confirmar que a API **recusa** tudo, menos a mudança de senha, enquanto `senha_redefinida=False` (hoje só foi vista a lógica de troca, não a imposição no servidor);
2. Expiração da senha inicial (ex.: 7 dias) e aviso à Direcção das contas que ainda a usam — já existe `manage.py auditar_senha_conhecida`; agendá-lo e mostrar o resultado no painel;
3. Gerar uma senha inicial **aleatória** (8 caracteres) impressa na ficha de acesso, em vez de dados pessoais;
4. Contar falhas por *palavra-passe tentada* em todos os utilizadores de uma origem (limite por IP além do por utilizador).

### 3. Backups só na VM — Alta → corrigido
Antes: `pg_dump` local (8 cópias) + 2 cópias de `media` na própria VM, e o Supabase só recebia a base de dados (e demorava ~17 min por execução). Perdida a VM, perdia-se `media`. **Agora:** backup horário cifrado para o Google Drive (`docs/BACKUP_GOOGLE_DRIVE.md`). Falta o dono executar a autorização única.

### 4. SSRF cego no gateway SMS — Média-Alta
`apps/ferramentas/views.py:332-380`: o servidor faz `POST` ao URL em `android_url` (vindo do corpo do pedido) ou `android_gateway_url` (gravado pela escola, linha 1065) sem validar esquema nem destino. Um utilizador autorizado pode fazer o servidor contactar `http://backend:8000`, `http://pgadmin`, serviços de metadados ou a rede interna (resposta não devolvida, mas o efeito do `POST` e o tempo de resposta sim).
**Proposta:** ignorar `android_url` do pedido; aceitar só `https://` e resolver o nome, **recusando** endereços privados, de *loopback*, *link-local* e os da rede Docker; sem redirecções; o mesmo para `whatsapp_api_url`. Rever também `documentos/services/pdf_service.py:358-365` (`extrair_bytes_de_imagem` faz `urlopen` e `open()` em qualquer referência recebida): garantir que `img_ref` nunca vem de um campo editável por utilizadores, ou aplicar a mesma validação.

### 5. Segredo de webhook por omissão — Média
`apps/ferramentas/models.py:169` (e migração `0002:32`): `webhook_secret_sms` tem o valor por omissão `sige-secret-webhook-sms-2026`, público no repositório, e `GET /ferramentas/configuracao…` devolve-o em claro (linha 1094), tal como `android_gateway_token` (1088). Hoje o webhook autentica por JWT e este segredo não é verificado — mas é uma credencial conhecida à espera de ser usada por quem o implementar a seguir.
**Proposta:** remover o *default*, gerar um valor aleatório por escola (`secrets.token_urlsafe(32)`), guardá-lo como *hash* (como já se faz em `SaasWebhookToken`) e mostrá-lo uma só vez; para tokens de terceiros usar `hmac.compare_digest`.

### 6. Credenciais por omissão e pgAdmin — Média
`docker-compose.yml:22,71` (`sige_secure_pass_2026`), `:90` (`sige_admin_pass`, `admin@sige.com`), e o mesmo no `ci.yml`. Se faltar `POSTGRES_PASSWORD` no `.env`, o Postgres arranca com uma senha pública. `pgadmin4:latest` corre em produção há 7 dias (só em *loopback*, mas é uma consola de base de dados exposta a quem tiver o túnel SSH, com imagem não fixada).
**Proposta:** `${POSTGRES_PASSWORD:?defina…}` (como já se faz com `SECRET_KEY`); mover o pgAdmin para um *profile* `ferramentas` que não sobe por omissão; fixar versões das imagens (`postgres:17.x-alpine`, etc.); confirmar com `docker inspect` que a senha em uso no Postgres não é a do repositório.

### 7. Token na URL e em cookie — Média
`common/middleware/tenant.py:20`, `common/permissions/portal.py:65`, `ferramentas/views.py:141-165` aceitam `?token=` e o cookie `sige_token`. O token na URL fica nos registos do Nginx, no histórico e no *Referer*. Combinado com as mais de 60 vistas `@csrf_exempt` de `ferramentas` e `escudo`, um cookie `sige_token` (que o frontend de hoje não define) tornaria possível CSRF. Há três implementações separadas de autenticação (middleware, barreira, `_autenticar_pedido`) que têm de se manter iguais.
**Proposta:** aceitar **só** `Authorization: Bearer`; para descarregamentos usar URLs assinadas e de curta duração (`django.core.signing`, 60 s); unificar a autenticação numa única função usada pelas três.

### 8. XSS: CSP fraca e superfície grande — Média
`frontend/nginx.conf:140` autoriza `script-src 'unsafe-inline' 'unsafe-eval'`, o que anula a protecção da CSP; há ≈1 150 atribuições a `innerHTML` em 82 ficheiros (298 só em `app.js`); o token está em `sessionStorage` (e há leituras de recurso de `localStorage`). O `SanitizarEntradaMiddleware` só neutraliza `<letra`/`javascript:` nas entradas JSON — não cobre contexto de atributo (`" onmouseover=…`) nem dados que não passam pela API JSON. Um único `innerHTML` com dados de utilizador → roubo de sessão.
**Proposta:** (a) função única `esc()` e regra de revisão: todo o texto de utilizador em `innerHTML` passa por `esc()` ou usa `textContent`; (b) migrar scripts *inline* para ficheiros e usar CSP com *nonce* (retirar `unsafe-inline`/`unsafe-eval`); (c) retirar o *fallback* de `localStorage`; (d) acesso de 15 min + refresh em cookie `HttpOnly; Secure; SameSite=Strict` (opcional, maior mudança). Prioridade: auditar primeiro os `innerHTML` que recebem nomes, observações, comunicados e mensagens.

### 9. Contentor — Média
`backend/Dockerfile`: sem `USER` (corre como *root*); o `CMD` corre `migrate` **e** `seed` a cada arranque (o `seed` repõe a senha dos dois SuperAdmin sempre que `SUPERADMIN_PASSWORD` está definida e mantém a conta `admin.master@sige.com`); o compose monta `./backend:/app` (o contentor lê e escreve o código do anfitrião).
**Proposta:** utilizador sem privilégios; `migrate` só no deploy e `seed` apenas manual; código copiado na imagem (montar apenas `media`); confirmar se a segunda conta SuperAdmin é necessária e, se não, desactivá-la.

### 10. Reinício pendente — Média
A VM indica «reboot necessário» (kernel). Agendar um reinício numa janela de manutenção (os contentores têm `restart: unless-stopped`) e confirmar `/health/` depois.

### 11. Bloqueio como arma — Média
Com 10 pedidos falhados contra um identificador, de qualquer origem, a conta fica bloqueada 2 h (`bloqueio_login.MAX_FALHAS_GLOBAL`). Como o código é `escola.ordem`, um atacante pode bloquear a Direcção. **Proposta:** atraso progressivo e CAPTCHA/prova de trabalho após N falhas em vez de bloqueio total; notificar o utilizador por SMS/e-mail; permitir ao SuperAdmin desbloquear.

### 12. Deploy — Baixa-Média
`scripts/sigeima-git-deploy.ps1:106` usa `StrictHostKeyChecking=no` (um intermediário poderia receber a chave e executar o deploy como *root*). O GitHub Actions faz deploy a cada *push* em `chore/**`. **Proposta:** guardar a impressão digital da VM em `known_hosts` e usar `StrictHostKeyChecking=yes`; utilizador `deploy` com `sudo` restrito; fixar `appleboy/ssh-action` por SHA; proteger a branch `main`.

### 13. Autenticação — Baixa
`SIMPLE_JWT.SIGNING_KEY` cai para `SECRET_KEY` se `JWT_SECRET_KEY` faltar (o compose já a exige — manter); `ACCESS_TOKEN_LIFETIME` de 120 min (reduzir para 15–30 min); `AUTH_PASSWORD_VALIDATORS` só tem comprimento mínimo (acrescentar `CommonPasswordValidator` e `UserAttributeSimilarityValidator`); o TOTP existe mas é opcional — **tornar obrigatório** para SUPERADMIN, ADMIN_ESCOLA e DIRECTOR_ESCOLA.

### 14. Higiene — Baixa
- Disco da VM a 67 % (7,3 GB livres) com 8 dumps locais de 44 MB, 2 de `media` de 239 MB e o dump da migração. Com o backup no Drive, reduzir `BACKUP_MANTER` de 8 para 3.
- `.env.example:23` contém a referência real do projecto Supabase; trocar por um *placeholder*.
- Pasta do projecto com `cloudflared.exe`, `tunnel.log`, `IMG-….jpg` e vários `.xlsx` de teste (todos ignorados pelo Git, nenhum está versionado): confirmar que nenhum túnel está a expor o computador de desenvolvimento e arrumar.
- Registos do SSH/Nginx: o Nginx regista o `?token=` (ver 7); rodar e limitar a retenção dos registos.

## O que já está bem (manter)
HSTS e cookies `Secure`/`HttpOnly`; `ALLOWED_HOSTS`/CSRF/CORS sem `*`; `SECRET_KEY` obrigatória; *throttling* real por IP (`NUM_PROXIES=1` e Nginx a sobrescrever `X-Forwarded-For`); Nginx a bloquear ficheiros sensíveis, métodos raros e `/media/comprovativos/`; Swagger só para SUPERADMIN; verificação pública (QR) com dados mínimos e *throttle*; SQL sempre parametrizado; sem `eval`/`pickle`/`shell=True`; barreira central para ALUNO/ENCARREGADO; isolamento por escola consistente nas vistas inspeccionadas; auditoria e registo de acessos; Supabase com RLS ligada e acesso público fechado; portas internas só em *loopback*; SSH só por chave, UFW e fail2ban activos.

## Ordem sugerida de trabalho
1. **Já:** autorizar o backup no Drive (secção 2 de `BACKUP_GOOGLE_DRIVE.md`) e fazer o primeiro ensaio de restauro.
2. **Esta semana:** itens 4, 5, 6 e 10 (correcções pequenas e de baixo risco) + confirmar a imposição do 1.º acesso (item 2.1).
3. **Este mês:** item 1 (actualização de dependências, com a suite de testes), 2.2–2.4, 7 e 9.
4. **Trimestre:** item 8 (CSP/XSS), TOTP obrigatório e restantes.
