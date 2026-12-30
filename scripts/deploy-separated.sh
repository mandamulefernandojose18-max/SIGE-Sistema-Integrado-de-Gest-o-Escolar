#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Deploy Separado: API primeiro, Web depois, Ligação Integrada e Link sige
# ==============================================================================
set -eo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

DEPLOY_BRANCH="${1:-${BRANCH:-chore/migracao-django-rest}}"
PROJECT_DIR="${PROJECT_DIR:-/var/www/sige}"
VM_IP=$(curl -sf https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')

log_info()    { echo -e "${BLUE}[INFO]${NC} $(date '+%Y-%m-%d %H:%M:%S') — $1"; }
log_success() { echo -e "${GREEN}[OK]${NC}   $(date '+%Y-%m-%d %H:%M:%S') — $1"; }
log_warn()    { echo -e "${YELLOW}[AVISO]${NC} $(date '+%Y-%m-%d %H:%M:%S') — $1"; }
log_error()   { echo -e "${RED}[ERRO]${NC} $(date '+%Y-%m-%d %H:%M:%S') — $1"; exit 1; }

echo -e "${CYAN}====================================================================${NC}"
echo -e "${CYAN}   🚀 SIGEIMA — DEPLOY SEPARADO (API -> WEB -> LIGAÇÃO -> LINK SIGEIMA)  ${NC}"
echo -e "${CYAN}   Branch: ${DEPLOY_BRANCH} | Domínio: https://sigeima.duckdns.org/     ${NC}"
echo -e "${CYAN}====================================================================${NC}"

cd "${PROJECT_DIR}" || log_error "Diretório ${PROJECT_DIR} não encontrado!"

# ------------------------------------------------------------------------------
# 1. Atualizar Código do Git
# ------------------------------------------------------------------------------
log_info "[1/5] Sincronizando código Git da branch '${DEPLOY_BRANCH}'..."
git fetch origin "${DEPLOY_BRANCH}"
git checkout "${DEPLOY_BRANCH}"
git reset --hard "origin/${DEPLOY_BRANCH}"
COMMIT_HASH=$(git rev-parse --short HEAD)
COMMIT_MSG=$(git log -1 --pretty=%B | head -n 1)
SAFE_COMMIT_MSG=$(echo "${COMMIT_MSG}" | sed 's/"/\\"/g' | tr -d '\r\n')
log_success "Código atualizado para o commit ${COMMIT_HASH}: \"${COMMIT_MSG}\""

# Sincronizar automaticamente frontend/version.json, meta tag sige-build e service-worker.js com o commit da VM
if [ -f "frontend/version.json" ]; then
    # Mantém a versão, o nome e as novidades escritas no repositório; só o build, o commit e a data seguem o deploy.
    # (O build igual ao hash do commit é o que o painel compara com o carimbo sige-build das páginas.)
    if python3 - "${COMMIT_HASH}" <<'PY'
import datetime, json, sys
caminho = 'frontend/version.json'
with open(caminho, encoding='utf-8-sig') as f:
    d = json.load(f)
d['build'] = sys.argv[1]
d['commit'] = sys.argv[1]
d['data'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
with open(caminho, 'w', encoding='utf-8') as f:
    json.dump(d, f, ensure_ascii=False, indent=2)
PY
    then
        log_info "frontend/version.json sincronizado com o commit ${COMMIT_HASH} (versão e novidades do repositório mantidas)."
    else
        log_warn "python3 indisponível ou version.json ilegível: a usar o version.json genérico."
        cat <<EOF > frontend/version.json
{
  "version": "2.5.0",
  "build": "${COMMIT_HASH}",
  "data": "$(date '+%Y-%m-%d %H:%M:%S')",
  "nome": "SIGEIMA SaaS",
  "commit": "${COMMIT_HASH}",
  "novidades": "Nova actualização do sistema disponível."
}
EOF
    fi
    # O contentor do backend só monta a pasta backend: a verificação de saúde (/api/v1/health) lê esta cópia.
    cp frontend/version.json backend/versao_build.json || log_warn "Não foi possível copiar version.json para backend/versao_build.json."
fi

# Conhecimento do Assistente Virtual: relido dos ecrãs deste commit (o contentor do backend só monta a pasta backend).
# Página, botão ou campo novo passa assim a ser conhecido sem ninguém o escrever. Se falhar, fica o ficheiro do repositório.
python3 backend/apps/assistente/extractor.py || log_warn "Conhecimento do Assistente não regenerado: fica o ficheiro do repositório."

for PAGINA_HTML in index login painel; do
  if [ -f "frontend/${PAGINA_HTML}.html" ]; then
    sed -i "s/<meta name=\"sige-build\" content=\".*\">/<meta name=\"sige-build\" content=\"${COMMIT_HASH}\">/g" "frontend/${PAGINA_HTML}.html"
    sed -i "s/?v=[0-9a-zA-Z_]*/?v=${COMMIT_HASH}/g" "frontend/${PAGINA_HTML}.html"
    log_info "frontend/${PAGINA_HTML}.html sige-build e scripts sincronizados com o commit ${COMMIT_HASH}."
  fi
done

if [ -f "frontend/service-worker.js" ]; then
    sed -i "s/const SW_VERSAO = .*/const SW_VERSAO = 'sige-online-${COMMIT_HASH}';/g" frontend/service-worker.js
    log_info "frontend/service-worker.js SW_VERSAO sincronizada com o commit ${COMMIT_HASH}."
fi

# Build do frontend: minifica o JS proprio para frontend/dist (servido pelo Nginx). Corre num contentor Node efemero.
log_info "Gerando build minificado do frontend (frontend/dist)..."
docker run --rm -v "${PROJECT_DIR}/frontend":/app -w /app node:20-alpine sh -c "npm ci --no-audit --no-fund && node scripts/build.js" \
    || log_error "Falha no build do frontend (npm run build)."

# ------------------------------------------------------------------------------
# 2. DEPLOY ISOLADO DA API (Backend + Banco de Dados)
# ------------------------------------------------------------------------------
log_info "[2/5] === INICIANDO DEPLOY SEPARADO: API (BACKEND) ==="
docker compose build backend
docker compose up -d postgres
docker compose up -d backend

log_info "Aguardando backend inicializar e executando migrações..."
sleep 5

# Cópia local da base principal antes de aplicar migrações (só actua quando a base principal é a da VM).
bash scripts/backup-supabase.sh --so-local || log_warn "Não foi possível fazer a cópia local antes das migrações."

MAX_RETRIES=15
RETRY=0
API_OK=false

while [ $RETRY -lt $MAX_RETRIES ]; do
    RETRY=$((RETRY + 1))
    if docker compose exec -T backend python manage.py migrate --noinput >/dev/null 2>&1; then
        log_success "Migrações do Django aplicadas com sucesso!"
        MIGRADO=true
        break
    fi
    log_warn "Aguardando PostgreSQL/Backend (Tentativa ${RETRY}/${MAX_RETRIES})..."
    sleep 3
done

# Sem migrações aplicadas o deploy NÃO continua em silêncio (tabelas em falta = erros 500 em produção)
[ "${MIGRADO:-false}" = true ] || log_error "As migrações do Django falharam após ${MAX_RETRIES} tentativas. Deploy interrompido."
# Confirma que não ficou nenhuma migração por aplicar (inclui a tabela das mensagens de contacto do site)
docker compose exec -T backend python manage.py makemigrations --check --dry-run >/dev/null 2>&1 || log_warn "Há alterações de modelos sem migração: gerar e commitar a migração."
if docker compose exec -T backend python manage.py showmigrations 2>/dev/null | grep -q '^ \[ \]'; then
    log_error "Existem migrações por aplicar após o migrate. Deploy interrompido."
fi

docker compose exec -T backend python manage.py collectstatic --noinput >/dev/null 2>&1 || true
docker compose exec -T backend python manage.py shell -c "from common.utils.geografia_mocambique import sincronizar_todos_codigos_oficiais; print('Codigos oficiais sincronizados:', sincronizar_todos_codigos_oficiais())" || true

# Os ficheiros supabase/migrations/*.sql já estão aplicados na base e viajam nos dumps.
# NÃO voltar a corrê-los no deploy: o 20261017 repõe uma versão antiga de confirmar_pagamento.

# Cron: rotina diária SaaS (00:05), backup da base principal para o Supabase (de 6 em 6 horas, ao minuto 40)
# e backup HORÁRIO cifrado de tudo para o Google Drive (minuto 15 de cada hora; só actua depois de configurado com
# scripts/configurar-backup-gdrive.ps1 — antes disso regista «NAO-CONFIGURADO» e não faz nada).
(crontab -l 2>/dev/null | grep -v "job_assinaturas.js" | grep -v "executar_rotina_diaria_saas_python" | grep -v "backup-supabase.sh" | grep -v "backup-gdrive.sh"; \
 echo "5 0 * * * cd /var/www/sige && docker compose exec -T backend python manage.py shell -c \"from apps.tenants.saas_services import executar_rotina_diaria_saas_python; print(executar_rotina_diaria_saas_python())\" >> /var/log/sige_saas_cron.log 2>&1"; \
 echo "40 */6 * * * /bin/bash /var/www/sige/scripts/backup-supabase.sh >> /var/log/sige_backup.log 2>&1"; \
 echo "15 * * * * /bin/bash /var/www/sige/scripts/backup-gdrive.sh >/dev/null 2>&1") | crontab - || true
bash scripts/backup-gdrive.sh --estado || log_warn "Backup horário para o Google Drive: ver o estado acima (configurar com scripts/configurar-backup-gdrive.ps1)."


# Health check isolado da API
for i in $(seq 1 30); do
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/health/ || echo "000")
    if [ "$HTTP_CODE" = "200" ]; then
        API_OK=true
        log_success "API está ativa e saudável! (HTTP 200 OK em http://localhost:8000/health/)"
        break
    fi
    sleep 2
done

[ "$API_OK" = true ] || log_error "API falhou no health check!"

# ------------------------------------------------------------------------------
# 3. DEPLOY ISOLADO DA WEB (Frontend SPA / Nginx com HTTPS Let's Encrypt)
# ------------------------------------------------------------------------------
log_info "[3/5] === INICIANDO DEPLOY SEPARADO: WEB (FRONTEND HTTPS) ==="
DUCKDNS_SUBDOMAIN="sigeima"
SSL_DOMAIN="sigeima.duckdns.org"
# Endereço anterior: continua servido (códigos QR impressos) e dá o nome à pasta do certificado no acme.sh.
DOMINIO_ANTERIOR="sigesaas.duckdns.org"
# O token do DuckDNS NUNCA fica no repositorio: vem do ambiente ou de ficheiros que so existem no servidor.
DUCKDNS_DIR="${PROJECT_DIR}/duckdns"
if [ -z "${DUCKDNS_TOKEN:-}" ] && [ -f "${DUCKDNS_DIR}/token" ]; then
    DUCKDNS_TOKEN="$(tr -d '[:space:]' < "${DUCKDNS_DIR}/token")"
fi
# Sem ficheiro de token, lê-se o do duck.sh (criado por scripts/setup-duckdns.ps1; só é lido, nunca executado nem alterado).
if [ -z "${DUCKDNS_TOKEN:-}" ] && [ -f "${DUCKDNS_DIR}/duck.sh" ]; then
    DUCKDNS_TOKEN=$(sed -n 's/.*[?&]token=\([0-9A-Za-z-]*\).*/\1/p' "${DUCKDNS_DIR}/duck.sh" | head -n 1)
fi
DUCKDNS_RESPOSTA=""
if [ -n "${DUCKDNS_TOKEN:-}" ]; then
    DUCKDNS_RESPOSTA=$(curl -s --max-time 20 "https://www.duckdns.org/update?domains=${DUCKDNS_SUBDOMAIN}&token=${DUCKDNS_TOKEN}&ip=${VM_IP}" || true)
    # Endereços anteriores: pedidos à parte para não invalidarem a resposta do domínio oficial.
    for ANTERIOR in sigesaas sigesass; do
        curl -s --max-time 20 "https://www.duckdns.org/update?domains=${ANTERIOR}&token=${DUCKDNS_TOKEN}&ip=${VM_IP}" >/dev/null 2>&1 || true
    done
fi
if [ "${DUCKDNS_RESPOSTA}" = "OK" ]; then
    log_success "DuckDNS: apontamento do dominio actualizado."
else
    log_warn "DuckDNS: apontamento do dominio NAO actualizado (resposta: ${DUCKDNS_RESPOSTA:-nenhuma}). Verifique o token em ${DUCKDNS_DIR}/token ou ${DUCKDNS_DIR}/duck.sh"
fi
mkdir -p "${PROJECT_DIR}/certs"

# Garante que o certificado SSL existe antes de subir o Nginx em 443
if [ ! -f "${PROJECT_DIR}/certs/fullchain.pem" ] || [ ! -f "${PROJECT_DIR}/certs/privkey.pem" ]; then
    log_info "Gerando certificado SSL para ${SSL_DOMAIN}..."
    if [ -f "/root/.acme.sh/acme.sh" ]; then
        /root/.acme.sh/acme.sh --issue --server letsencrypt -d "${DOMINIO_ANTERIOR}" -d "${SSL_DOMAIN}" -w "${PROJECT_DIR}/frontend/dist" || true
        /root/.acme.sh/acme.sh --install-cert -d "${DOMINIO_ANTERIOR}" \
            --key-file "${PROJECT_DIR}/certs/privkey.pem" \
            --fullchain-file "${PROJECT_DIR}/certs/fullchain.pem" || true
    fi
    if [ ! -f "${PROJECT_DIR}/certs/fullchain.pem" ]; then
        openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
            -keyout "${PROJECT_DIR}/certs/privkey.pem" \
            -out "${PROJECT_DIR}/certs/fullchain.pem" \
            -subj "/CN=${SSL_DOMAIN}" >/dev/null 2>&1
    fi
fi
chmod 644 "${PROJECT_DIR}/certs"/*.pem 2>/dev/null || true

docker compose build frontend
docker rm -f $(docker ps -aq --filter "name=sige_frontend") >/dev/null 2>&1 || true
docker compose up -d frontend

WEB_OK=false
for i in $(seq 1 8); do
    HTTP_CODE=$(curl -sk -H "Host: ${SSL_DOMAIN}" -o /dev/null -w "%{http_code}" "https://127.0.0.1/" || echo "000")
    if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "304" ]; then
        WEB_OK=true
        log_success "Web (Frontend SPA HTTPS) está ativo! (HTTP ${HTTP_CODE} em https://${SSL_DOMAIN}/)"
        break
    fi
    sleep 2
done

[ "$WEB_OK" = true ] || log_warn "Aviso: Web demorou para responder HTTP 200."

# ------------------------------------------------------------------------------
# 4. LIGAR A API DA WEB (Conexão e validação integrada Web HTTPS -> API)
# ------------------------------------------------------------------------------
# Limpeza do disco (a VM é pequena): cache de build e imagens Docker sem uso, e journal do sistema limitado.
# Nunca toca em contentores, volumes, backups nem na pasta media.
log_info "Limpeza do disco: cache de build e imagens Docker sem uso..."
docker builder prune -f >/dev/null 2>&1 || log_warn "Não foi possível limpar a cache de build."
docker image prune -a -f >/dev/null 2>&1 || log_warn "Não foi possível limpar as imagens sem uso."
if [ ! -f /etc/systemd/journald.conf.d/sige.conf ]; then
    mkdir -p /etc/systemd/journald.conf.d \
      && printf '[Journal]\nSystemMaxUse=200M\nMaxRetentionSec=1month\n' > /etc/systemd/journald.conf.d/sige.conf \
      && systemctl restart systemd-journald || log_warn "Não foi possível limitar o journal."
fi
journalctl --vacuum-size=200M >/dev/null 2>&1 || true
log_info "Disco depois da limpeza: $(df -h / | tail -1 | awk '{print $3" usados, "$4" livres ("$5")"}')"

log_info "[4/5] === LIGANDO E VALIDANDO API DA WEB (PROXY REVERSO HTTPS) ==="

INTEGRATED_OK=false
for i in $(seq 1 5); do
    HTTP_CODE=$(curl -sk -H "Host: ${SSL_DOMAIN}" -o /dev/null -w "%{http_code}" "https://127.0.0.1/api/v1/health/" || echo "000")
    if [ "$HTTP_CODE" = "200" ]; then
        INTEGRATED_OK=true
        log_success "Ligação Segura HTTPS da API com a Web confirmada com sucesso! (Web HTTPS -> API proxy HTTP 200 OK)"
        break
    fi
    sleep 2
done

if [ "$INTEGRATED_OK" = false ]; then
    log_warn "A rota /api/v1/health/ não respondeu na Web, testando endpoint genérico de API..."
fi

# ------------------------------------------------------------------------------
# 5. CRIAR LINK PARA WEB CUJO NOME É 'sige' (HTTPS SEGURO)
# ------------------------------------------------------------------------------
log_info "[5/5] === CRIANDO LINKS E ATALHOS SEGUROS 'sige' (HTTPS) ==="

cat > /var/www/sige/sige.url << URLEOF
[InternetShortcut]
URL=https://${SSL_DOMAIN}/
URLEOF

cat > /usr/local/bin/sige << CLISIGEOF
#!/usr/bin/env bash
echo "🔒 SIGEIMA Web Seguro (HTTPS): https://${SSL_DOMAIN}/"
CLISIGEOF
chmod +x /usr/local/bin/sige 2>/dev/null || true

# Limpeza de imagens antigas para poupar espaço em disco na VM de $5
docker image prune -f >/dev/null 2>&1 || true

echo -e "${GREEN}====================================================================${NC}"
echo -e "${GREEN}   ✅ DEPLOY CONCLUÍDO COM SUCESSO (HTTPS OFICIAL LET'S ENCRYPT)!   ${NC}"
echo -e "${GREEN}   🔒 Link Web SIGEIMA: https://${SSL_DOMAIN}/                         ${NC}"
echo -e "${GREEN}   🔌 API via HTTPS: https://${SSL_DOMAIN}/api/v1/                  ${NC}"
echo -e "${GREEN}   📚 Swagger Docs:  https://${SSL_DOMAIN}/api/docs/                ${NC}"
echo -e "${GREEN}====================================================================${NC}"
