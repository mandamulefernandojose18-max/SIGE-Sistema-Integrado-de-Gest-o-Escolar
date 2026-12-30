# 🛡️ Arquitetura e Segurança do Sistema — SIGEIMA (v2.5.0)

> **Documento Oficial de Engenharia de Software, Segurança e Governança de Dados**  
> **Conformidade:** Ministério da Educação e Cultura da República de Moçambique (MEC)  
> **Padrão:** ISO/IEC 27001, OWASP ASVS e Princípio de Defesa em Profundidade (*Defense-in-Depth*)

---

## 1. Visão Geral da Arquitetura

O **SIGEIMA (Sistema Informático de Gestão Escolar Integrada e Monitoria Académica)** foi arquitetado como uma aplicação **SaaS Multi-Tenant** de alto desempenho e confiabilidade jurídica, estruturada no modelo desacoplado em duas camadas principais:

1. **Camada de Backend (API RESTful):** Desenvolvida em **Python 3.12** com **Django 5.1** e **Django REST Framework (DRF)**. É o núcleo central responsável pela execução de regras de negócio, garantia de integridade transacional, processamento matemático de notas e emissão de documentos oficiais.
2. **Camada de Frontend (SPA / PWA):** Desenvolvida em **Vanilla JavaScript moderno (ES6+)**, **HTML5**, **CSS3**, **Bootstrap 5.3** e **Chart.js**. Funciona como uma Single-Page Application responsiva, instalável como Progressive Web App (PWA) no Android, iPhone e computador, exclusivamente online (o service worker não guarda páginas nem dados no dispositivo).

```mermaid
flowchart TD
    subgraph Cliente ["Camada de Apresentação (Frontend SPA / PWA)"]
        UI_Login["Portal de Entrada (Login Inteligente & Auto-Inscrição)"]
        UI_Painel["SPA SIGEIMA (18 Módulos de Interface Reativa)"]
        UI_QR["Página Pública de Validação QR (verificar-certificado.html)"]
        SW["Service Worker PWA (só de rede, sem dados em cache)"]
    end

    subgraph Perimetro ["Perímetro de Rede & Proxy Reverso"]
        Nginx["Nginx Alpine (SSL/TLS Let's Encrypt :443)"]
        WAF["Filtro de Segurança & Headers HTTP Rigorosos"]
    end

    subgraph MiddlewareChain ["Pipeline de Middlewares do Backend (Django 5.1)"]
        MW_Cors["CorsMiddleware & SecurityMiddleware"]
        MW_Auth["AuthenticationMiddleware (SimpleJWT)"]
        MW_Tenant["TenantIsolationMiddleware (Resolução de escola_id)"]
        MW_Exp["TenantExpirationMiddleware (Bloqueio HTTP 402 se Expirado)"]
    end

    subgraph Dominio ["Camada de Domínio & Lógica de Negócio (DRF)"]
        RBAC["Controlador de Permissões RBAC (8 Papéis + DT/DC)"]
        AppsDomain["13 Aplicações Especializadas (apps/*)"]
        IntegrityEng["Motor de Validação de Integridade (common/integrity)"]
        DocEng["Motor Documental: ReportLab (PDF), python-docx, openpyxl"]
    end

    subgraph Persistencia ["Camada de Persistência Relacional"]
        DB[("PostgreSQL 17 (Produção com RLS) / SQLite3 (Dev)")]
    end

    UI_Login --> Nginx
    UI_Painel --> Nginx
    UI_QR --> Nginx
    SW -.-> UI_Painel

    Nginx --> WAF --> MW_Cors --> MW_Auth --> MW_Tenant --> MW_Exp
    MW_Exp --> RBAC --> AppsDomain
    AppsDomain --> IntegrityEng --> DB
    AppsDomain --> DocEng
```

---

## 2. Arquitetura Multi-Tenant e Isolamento de Dados

O SIGEIMA atende centenas de escolas independentes numa mesma infraestrutura compartilhada, exigindo garantias criptográficas e lógicas de não-vazamento de dados entre instituições (*No Cross-Tenant Leaks*).

### 2.1. Particionamento Lógico Obrigatório
Todas as tabelas de dados operacionais (alunos, professores, turmas, notas, pautas, pagamentos, certificados, materiais e logs) contêm obrigatoriamente a chave estrangeira:

```python
escola = models.ForeignKey(
    'tenants.Escola',
    on_delete=models.CASCADE,
    related_name='%(class)s_set',
    db_index=True
)
```

### 2.2. Resolução Dinâmica de Tenant (`TenantIsolationMiddleware`)
Implementado em `backend/common/middleware/tenant.py`:
1. **Decodificação do Token JWT:** A cada requisição autenticada, o middleware extrai a claim `escola_id` presente no payload do token assinado.
2. **Injeção de Contexto:** São atribuídos diretamente ao objeto da requisição `request.escola_id` e `request.escola`.
3. **Imutabilidade para Utilizadores Comuns:** Qualquer tentativa de um utilizador comum adulterar parâmetros na URL (`?escola_id=...`) ou cabeçalhos HTTP é sumariamente ignorada, mantendo a consulta estritamente delimitada à escola vinculada ao seu token.
4. **Inspeção Master SaaS (`SUPERADMIN`):** O perfil `SUPERADMIN` possui permissão para inspecionar qualquer escola sem necessidade de conhecer palavras-passe locais, bastando fornecer o cabeçalho `X-Tenant-ID: <uuid>` ou o parâmetro `?escola_id=<uuid>`.

### 2.3. Validação Cruzada entre Entidades (`Cross-Tenant Linkage Protection`)
Implementado em `backend/common/integrity/tenant_checks.py`, antes de qualquer operação de gravação, o sistema verifica se todos os objetos relacionados pertencem à mesma escola:

$$\text{nota.escola\_id} = \text{aluno.escola\_id} = \text{disciplina.escola\_id} = \text{turma.escola\_id}$$

Se qualquer objeto pertencer a outra escola, uma exceção `CrossTenantViolation` é imediatamente lançada, abortando a transação.

### 2.4. Row-Level Security (RLS) no PostgreSQL
Em produção com PostgreSQL 17 (`backend/supabase_schema_rls.sql`), a segurança é reforçada ao nível do próprio motor SQL:
- Habilita-se `ROW LEVEL SECURITY` em todas as tabelas `sige_*`.
- Políticas SQL garantem que qualquer comando `SELECT`, `INSERT`, `UPDATE` ou `DELETE` filtre automaticamente por `escola_id = auth.user_escola_id()`, a menos que `auth.is_superadmin()` seja verdadeiro.

### 2.5. Desacoplamento Financeiro B2B SaaS vs. B2C Escola
A plataforma aplica uma regra inquebrável de segregação de responsabilidades financeiras:
1. **Governança SaaS B2B (`tenants.Plano` / `SaasPlano`):**
   - Os planos comerciais do SaaS destinam-se exclusivamente à gestão de contratos e quotas entre o **Super Admin** e as **Instituições de Ensino**.
   - Os endpoints de planos SaaS (`/api/v1/planos/`) são estritamente restritos a `SUPERADMIN` (`IsSuperAdmin`). Utilizadores de escolas comuns recebem imediatamente `HTTP 403 Forbidden`.
   - As visualizações de assinatura de escola (`MinhaAssinaturaView` e `RegistarPagamentoInstituicaoView`) rejeitam terminantemente utilizadores dos perfis `ALUNO` e `PROFESSOR`.
2. **Finanças Académicas B2C (`pagamentos.PlanoPagamentoEscola`):**
   - Cada escola tem autonomia plena para criar os seus próprios planos de pagamento, tabelas de propinas e taxas escolares (`sige_planos_pagamento_escola`), associando-os aos seus estudantes.
   - O isolamento multi-tenant impede qualquer contaminação: o que a Escola A configura ou fatura jamais é visto, editado ou refletido na Escola B.
   - Qualquer tentativa de criar uma cobrança (`Pagamento`) associando um plano de pagamento de outra escola é barrada no `clean()` e na API com erro de integridade multi-tenant.

---


## 3. Os 6 Pilares de Integridade (Defesa em Profundidade)

O SIGEIMA implementa 6 camadas concêntricas de proteção para garantir a idoneidade acadêmica e jurídica dos dados:

| Pilar | Dimensão | Mecanismos de Aplicação | Severidade de Violação |
| :---: | :--- | :--- | :---: |
| **I** | **Isolamento Multi-Tenant** | Chave estrangeira `escola_id`, middleware de isolamento, validação cruzada no `clean()`, políticas RLS nativas no PostgreSQL. | **CRÍTICA** (Vazamento de dados) |
| **II** | **Domínio Pedagógico MEC** | Escala numérica de 0.0 a 20.0, fórmulas oficiais de arredondamento, catálogo fechado de siglas (`E`, `MB`, `B`, `S`, `NS`), anotações regulamentares e bloqueio de faltas negativas. | **ALTA** (Inconformidade legal) |
| **III** | **Entidade e Unicidade** | Restrições compostas de unicidade no banco (`UniqueConstraint`): Nota única por aluno/disciplina/período, Pauta única por turma/ano/período, Alocação única de docente. | **ALTA** (Inconsistência de registros) |
| **IV** | **Estado e Imutabilidade** | Pautas homologadas e fechadas bloqueiam terminantemente a alteração de notas; alterações excepcionais exigem autorização nominal com prazo em `PermissaoEdicaoNotas`. | **CRÍTICA** (Fraude de notas) |
| **V** | **Financeiro e Contratos SaaS** | Valores de cobrança estritamente positivos (`valor > 0`), coerência de datas contratuais (`data_fim >= data_inicio`), validação contínua de limites do plano (`max_alunos`, `max_professores`). | **ALTA** (Prejuízo contábil) |
| **VI** | **Auditoria e Não-Repúdio** | Registro de logs de acesso (`LogAcesso`), logs de emissão de documentos (`LogImpressao`), cofre persistente de arquivos gerados (`DocumentoSalvo`) e QR Code criptográfico para verificação pública. | **ALTA** (Perda de rastreabilidade) |

---

## 4. Autenticação Inteligente e Modelo RBAC

O sistema oferece uma camada de autenticação avançada e flexível via `djangorestframework-simplejwt`.

### 4.1. Mecanismo de Login Inteligente
O endpoint `POST /api/v1/auth/login` aceita uma chave de identificação única que resolve automaticamente o utilizador através de múltiplos identificadores:

```mermaid
flowchart TD
    LoginInput["Entrada de Identificação no Login"]
    IsEmail{"É formato de E-mail?"}
    IsGD{"Começa por GD?"}
    IsDP{"Começa por DP?"}
    IsSECR{"Começa por SECR?"}
    IsPR{"Começa por PR?"}
    IsDT{"Começa por DT?"}
    IsDC{"Começa por DC?"}
    IsAluno{"Formato do Aluno<br>(cod.classe.turma.ano.area)?"}
    FallbackUsername["Username Padrão"]

    LoginInput --> IsEmail
    IsEmail -- Sim --> UserEmail["Busca por Usuario.email"]
    IsEmail -- Não --> IsGD
    IsGD -- Sim --> DirectorEscola["Busca Director da Escola"]
    IsGD -- Não --> IsDP
    IsDP -- Sim --> DAP["Busca Director Adjunto Pedagógico"]
    IsDP -- Não --> IsSECR
    IsSECR -- Sim --> Secr["Busca Chefe da Secretaria"]
    IsSECR -- Não --> IsPR
    IsPR -- Sim --> Docente["Busca Docente por codigo_acesso"]
    IsPR -- Não --> IsDT
    IsDT -- Sim --> DT["Verifica Turma & Homologação de DT"]
    IsDT -- Não --> IsDC
    IsDC -- Sim --> DC["Verifica Turma & Homologação de DC"]
    IsDC -- Não --> IsAluno
    IsAluno -- Sim --> AlunoUser["Busca Estudante por codigo_acesso"]
    IsAluno -- Não --> FallbackUsername
```

### 4.2. Os 8 Perfis Nativos e 2 Cargos Homologáveis

| Perfil / Papel | Designação Oficial | Permissões no Sistema |
| :--- | :--- | :--- |
| `SUPERADMIN` | Super Administrador / Engenheiro do Sistema | **Acesso Integral e Universal a Tudo:** Governança global do SaaS, todas as escolas, planos de assinatura, métricas financeiras MRR/ARR, inspeção multi-tenant irrestrita, gestão pedagógica, homologações, pautas, cadernetas e módulos executivos/financeiros sem bloqueios inter-painéis. |
| `ADMIN_ESCOLA` | Administrador da Instituição | Parametrização geral da escola, gestão de utilizadores e turmas, supervisão de todos os módulos escolares locais. |
| `DIRECTOR_ESCOLA` | Director da Escola | Homologação de cargos de DT e DC, encerramento oficial de pautas anuais, assinatura executiva de certificados e pautas. |
| `DAP` | Director Adjunto Pedagógico | Gestão pedagógica integral: turmas, alocações docentes, matriz curricular, cadernetas, pautas, prazos de notas e desbloqueios. |
| `CHEFE_SECRETARIA` | Chefe da Secretaria Escolar | Matrículas de novos alunos, transferências internas e externas, emissão de certidões, declarações, boletins e recibos. |
| `FINANCEIRO` | Gestor Financeiro / Tesouraria | Faturamento de propinas individuais e em lote por turma, liquidação multicanal (M-Pesa, e-Mola, POS, Banco), recibos. |
| `PROFESSOR` | Docente | Lançamento de notas (`ACS`, `MAP`, `MAS`, `AT`) e faltas nas suas disciplinas alocadas, exportação da caderneta e upload de materiais. |
| `DT` *(Cargo Homologado)* | Director de Turma | Atribuído a um professor e homologado pelo Diretor: parametrização da sessão do conselho, emissão da Acta com números por extenso e Pauta Geral. |
| `DC` *(Cargo Homologado)* | Director de Classe | Atribuído a um professor e homologado pelo Diretor: coordenação pedagógica transversal de todas as turmas de uma classe. |
| `ALUNO` | Estudante / Encarregado | Acesso exclusivo ao Portal do Aluno: perfil biográfico, consulta de notas (quando liberadas), material escolar e estado de propinas. |

### 4.3. Ciclo de Vida dos Tokens JWT
- **Access Token:** Validade de **120 minutos**. Contém no payload: `user_id`, `role`, `escola_id`, `nome` e `username`.
- **Refresh Token:** Validade de **7 dias**. Permite a renovação transparente da sessão no endpoint `POST /api/v1/auth/refresh`.

---

## 5. Gestão de Assinaturas e Bloqueio Automático (HTTP 402)

O SIGEIMA inclui controlo contratual automatizado em tempo real através do `TenantExpirationMiddleware`:

```mermaid
sequenceDiagram
    autonumber
    actor Cliente as Navegador / SPA
    participant Nginx as Proxy Nginx
    participant MW as TenantExpirationMiddleware
    participant DB as PostgreSQL / AssinaturaEscola
    participant API as Views da API REST

    Cliente->>Nginx: Requisição com Bearer JWT
    Nginx->>MW: Encaminha Requisição
    alt Rota Pública Isenta (/health/, /auth/*, /public/*, /saas-admin/*)
        MW->>API: Permite Acesso Imediato
    else Rota Privada Escolar
        MW->>DB: Consulta validade da Assinatura da Escola
        alt Assinatura Válida e Escola ATIVA
            MW->>API: Permite Acesso aos Dados da Escola
            API-->>Cliente: Resposta HTTP 200 OK
        else Assinatura Vencida (data_fim < hoje) ou SUSPENSA
            MW->>DB: Grava LogAcesso(ACESSO_BLOQUEADO_EXPIRADO)
            MW-->>Cliente: HTTP 402 Payment Required {"error": "Subscrição expirada"}
        end
    end
```

---

## 6. Verificação Pública de Certificados por QR Code

Para mitigar falsificações de certificados e declarações escolares:
1. Ao emitir qualquer certificado (`apps.certificados.views`), o sistema gera um código criptográfico único (`CERT-XXXXXXXXXX`).
2. É gerado em tempo real um QR Code vetorial de alta definição incorporado no documento impresso.
3. O QR Code aponta para o validador público oficial:  
   `https://sigeima.duckdns.org/verificar-certificado.html?codigo=CERT-XXXXXXXXXX`
4. A rota da API `/api/v1/public/verificar-certificado/<codigo>` é pública e imune a bloqueios de assinatura, permitindo que ministérios, embaixadas, universidades e empresas comprovem a veracidade das notas emitidas a qualquer momento.
5. **Selos de carimbo (`SEL-...`):** os documentos emitidos com carimbo de nível B ou C seguem o mesmo fluxo na mesma página; o QR abre `.../verificar-certificado.html?codigo=SEL-XXXXXXXXXXXX`. No nível C a resposta inclui o estado da assinatura digital Ed25519 da escola e devolve **HTTP 409** se o registo tiver sido adulterado. Ver secção 3.5 da `DOCUMENTACAO_COMPLETA_DO_SISTEMA.md`.

---

## 7. Governança e Fidelidade Absoluta de Dados (Zero Dados Fictícios)

Em estrita conformidade com os princípios de confiabilidade jurídica e auditoria institucional do SIGEIMA:
1. **Eliminação Integral de Placeholders e Dados Fictícios:** É expressamente vedada a inserção de nomes simulados, dados de teste ou valores fictícios em modelos de dados, seeds, formulários ou relatórios oficiais (`pdf_service.py`, boletins e certificados).
2. **Campos Directivos Nativos Limpos:** Modelos como `Escola` iniciam com valores padrão vazios para `director_nome`, `director_carreira`, `dap_nome` e `chefe_secretaria_nome`, exigindo que a instituição ou a autoridade escolar cadastre exclusivamente informações reais e fidedignas.
3. **Imunidade de Dados Oficiais em Documentos:** Em casos de documentos emitidos com dados de filiação ou certidão incompletos na base escolar, o sistema utiliza marcadores neutros (`---`) em vez de nomes simulados, preservando o valor probatório e a integridade legal da documentação emitida perante o MEC.


## Endurecimento da configuração Django

- `SECRET_KEY` é obrigatória fora de desenvolvimento/testes; sem ela o arranque falha com `ImproperlyConfigured`. `JWT_SECRET_KEY` deve ser definida separadamente.
- `DEBUG` assume `False` por omissão.
- `ALLOWED_HOSTS` já não aceita `*`: contém `sigeima.duckdns.org`, `localhost`, `127.0.0.1` e o que for definido em `ALLOWED_HOSTS`/`SYSTEM_HOSTNAME`.
- CORS usa apenas a lista `CORS_ALLOWED_ORIGINS` (por omissão o domínio oficial e origens locais); `CORS_ALLOW_ALL_ORIGINS` foi removido.
- Nenhum endereço IP ou domínio derivado de IP consta em código, nginx ou docker-compose; o script `setup-duckdns.ps1` lê o IP da VM da variável `SIGE_VM_IP`.

## Limites de pedidos, cookies e CI

- **Isolamento por escola em acessos por id (corrigido):** o apagar de alocações docentes, as cadernetas e as ferramentas de pagamentos/SMS/reconciliação (`ferramentas`) passaram a restringir a consulta à escola do utilizador (`_filtrar_alocacoes_da_escola`, `_da_escola`). Só o SUPERADMIN sem escola activa mantém acesso global. As listagens de `ferramentas` (estatísticas, histórico de SMS/WhatsApp, transacções móveis e reconciliações) e as turmas do professor falham fechadas: um utilizador não SUPERADMIN sem escola não recebe registos. Rotas públicas (`AllowAny`) revistas: verificação de folha de resposta (token assinado), de transferência (código) e geografia (estática) são intencionais. Testes em `tests/test_isolamento_alocacoes_ferramentas.py`.
- **Auditoria de notas:** o lançamento e a correcção de notas (`NOTA`), as notas de exame (`NOTA_EXAME`) e os desbloqueios de edição (`DESBLOQUEIO`/`REVOGACAO`) ficam registados em `LogAuditoria` com `detalhes_antes`/`detalhes_depois`, utilizador e IP; gravações sem mudança não geram registo. PUT/PATCH/DELETE genéricos em `/notas/<id>/` devolvem 405 (o lançamento é só por POST, com validação de professor e prazos). `GET /auth/auditoria/` aceita `data_inicio`, `data_fim`, `limit` e `offset` e devolve `total`. Testes em `tests/test_auditoria_notas.py`. O ecrã **Auditoria & Trilha de Segurança** (`painel-escola/auditoria`) filtra por módulo, operação e intervalo de datas, pagina de 50 em 50 e mostra o resumo antes → depois de cada alteração de nota.
- **Autenticação de dois factores (2FA/TOTP):** disponível para `SUPERADMIN`, `ADMIN_ESCOLA`, `DIRECTOR_ESCOLA` e `DAP`, em *Meu Perfil → Autenticação de dois factores*. Implementação RFC 6238 em Python puro (`apps/accounts/totp.py`, sem dependências novas; SHA-1, 6 dígitos, 30 s, tolerância de ±1 passo), compatível com Google/Microsoft Authenticator e Authy. O QR é gerado no servidor (`qrcode`), por isso o segredo nunca passa por serviços externos. Campos em `Usuario` (migração `0007_usuario_totp`): `totp_secret`, `totp_ativo`, `totp_ultimo_passo` (impede reutilizar o mesmo código) e `totp_codigos_recuperacao` (8 códigos, guardados só como hash SHA-256). Nenhum deles é serializado na API.
  - **Login em dois passos:** com 2FA activo, `POST /auth/login/` com a palavra-passe correcta mas sem `codigo_2fa` devolve `401` com `requer_2fa: true` e **não emite tokens**; o frontend mostra então o campo do código, mantendo utilizador e senha. O campo `codigo_2fa` aceita o código da aplicação ou um código de recuperação (consumido ao ser usado). Códigos errados contam para o mesmo bloqueio por tentativas do login (3 falhas → entrada trancada 2 horas) e ficam em `LogAcesso` (`LOGIN_2FA_FALHA`).
  - **Bloqueio por tentativas falhadas:** 3 falhas do mesmo identificador a partir da mesma origem (ou 10 de qualquer origem) trancam a entrada durante 2 horas, que abre sozinha no fim; estado partilhado por todos os processos na tabela `sige_bloqueios_login` (só hashes). Pormenores em `DOCUMENTACAO_COMPLETA_DO_SISTEMA.md` (secção de segurança, ponto 17).
  - **Endpoints:** `GET /auth/2fa/estado/`, `POST /auth/2fa/configurar/` (gera segredo e QR), `POST /auth/2fa/activar/` (palavra-passe + primeiro código; devolve os códigos de recuperação uma só vez), `POST /auth/2fa/desactivar/` (palavra-passe + código) e `POST /auth/usuarios/<id>/2fa/repor/` (telemóvel perdido: `SUPERADMIN` repõe qualquer conta; `ADMIN_ESCOLA`/`DIRECTOR_ESCOLA` repõem contas da sua escola, nunca de `SUPERADMIN`). Activar, desactivar, repor e usar código de recuperação ficam em `LogAuditoria` (entidade `SEGURANCA`).
  - **Opcional por utilizador:** o 2FA não é obrigatório; só passa a ser exigido a quem o activar. Testes em `tests/test_2fa.py` (inclui o vector oficial da RFC 6238).
- **Dissuasão no login (frontend):** `frontend/js/login-guard.js` bloqueia F12, Ctrl+Shift+I/J/C, Ctrl+U e o botão direito apenas enquanto o utilizador não está autenticado (permite colar e menu de contexto nos campos de texto). É só dissuasão: a protecção real é o rate limiting, o bloqueio por tentativas falhadas e os cabeçalhos (HSTS, CSP, X-Frame-Options) descritos abaixo.
- `LoginView` (`throttle_scope = 'login'`, por omissão 10/min) e `VerificarCertificadoView` (`'verificacao'`, 30/min) usam `ScopedRateThrottle`; ajuste com `THROTTLE_LOGIN` e `THROTTLE_VERIFICACAO`.
- Em produção, `SESSION_COOKIE_SECURE` e `CSRF_COOKIE_SECURE` assumem `True`, e `SECURE_HSTS_SECONDS` assume um ano.
- O CI corre `makemigrations --check` e exige cobertura mínima de 55% (`--cov-fail-under`).
- O hook `post-commit` já não faz push nem deploy automaticamente: só com `SIGE_AUTO_PUSH=1`. A publicação deliberada faz-se com `scripts/sigeima-git-deploy.ps1`.
- Testes novos: `test_config_seguranca.py` (hosts, CORS, throttling) e `test_isolamento_cadastros.py` (turmas, professores e alunos entre escolas).

## Correcções de autenticação e isolamento (auditoria multi-tenant)

- `apps/ferramentas`: `_autenticar_pedido` aceita apenas tokens SimpleJWT válidos. Foram removidos o header `X-User-Role`, o utilizador sintético e o segredo fixo no código. Quem não é SUPERADMIN tem de ter escola, e o fallback `Escola.objects.first()` deixou de existir.
- O webhook de SMS (`reconciliacao/sms-webhook/`) exige autenticação e filtra alunos, pagamentos e reconciliações pela escola do utilizador.
- Provas blindadas: listar, detalhe, PDF e simulação exigem login e só devolvem provas da escola do utilizador (outra escola dá 404). A verificação por código continua pública.
- Documentos (`/impressao/`), pautas, actas, cadernetas e material escolar passaram de `AllowAny` para `IsAuthenticated`. O frontend já envia o Bearer nos descarregamentos.
- `get_tenant_escola` e o equivalente do material escolar deixaram de aceitar `X-Tenant-ID`/`escola_id` de quem não é SUPERADMIN.
- Parâmetros e permissões de exames: apenas a direcção (`SUPERADMIN`, `ADMIN_ESCOLA`, `DIRECTOR_ESCOLA`, `DAP`) pode alterar, e o utilizador sem role já não conta como gestão.
- Frontend: o cartão de material escolar em `app.js` escapa os dados da API e usa `data-*` nos botões.


## Site público, `.htaccess` e páginas de erro (v2.9.84)
Ver secção 22 da `DOCUMENTACAO_COMPLETA_DO_SISTEMA.md`. Resumo: ficheiros sensíveis trancados no Nginx (produção) e em `.htaccess` (frontend, backend e raiz, para Apache); páginas 400/403/404/429/500/503 do SIGEIMA; a API responde em JSON mesmo com o backend em baixo; formulário de contacto limitado a 5 mensagens por hora por IP, com armadilha anti-robô e sem guardar IP; verificação de cookies com consentimento.

## Autorização por perfil na API (v2.9.126)

Duas camadas, ambas no servidor (esconder botões no painel não é segurança):
1. **Barreira do portal** (`BarreiraPerfisMiddleware`, depois do `TenantMiddleware`): alunos e encarregados só chegam às rotas declaradas, qualquer que seja a via de autenticação (Bearer, `?token=` ou cookie).
2. **Permissões por recurso** (`PorPerfil`): a escrita da equipa segue a matriz oficial; o que não está declarado é recusado.

A tabela completa está na secção 25 da documentação do sistema.

## Auditoria de segurança e backup horário (17/12/2026)

A auditoria completa (achados por gravidade, correcções propostas e o que já está bem) está em `docs/AUDITORIA_SEGURANCA_2026-12.md`. Os backups passaram a ter uma terceira camada: cópia **horária e cifrada** de todos os dados para o Google Drive (token com âmbito mínimo `drive.file`), descrita em `docs/BACKUP_GOOGLE_DRIVE.md`.
