#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Backup da base principal (PostgreSQL da VM Vultr) para o Supabase.
#
#   bash scripts/backup-supabase.sh            # cópia local + envio para o Supabase
#   bash scripts/backup-supabase.sh --so-local # apenas a cópia local (usado antes das migrações do deploy)
#
# 1. pg_dump do esquema public da base local -> /var/backups/sige/sige_<data>.dump
#    (guarda as últimas BACKUP_MANTER cópias, por omissão 8);
# 2. pg_restore --clean no Supabase numa ÚNICA transacção: ou o Supabase fica com a
#    cópia nova inteira, ou mantém a anterior intacta.
# Corre pelo cron de 6 em 6 horas (instalado pelo deploy-separated.sh).
# Estado do último backup: /var/backups/sige/ULTIMO_BACKUP_SUPABASE
# ==============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=sigeima-bd-comum.sh
source "${SCRIPT_DIR}/sigeima-bd-comum.sh"

SO_LOCAL=false
[ "${1:-}" = "--so-local" ] && SO_LOCAL=true
MANTER="${BACKUP_MANTER:-4}"   # 4 cópias de ~44 MB; cada deploy também faz uma (o disco da VM é pequeno; o histórico está no Google Drive)

cd "${PROJECT_DIR}"
mkdir -p "${BACKUP_DIR}"; chmod 700 "${BACKUP_DIR}"
ESTADO="${BACKUP_DIR}/ULTIMO_BACKUP_SUPABASE"

# Um backup de cada vez.
exec 9>"${BACKUP_DIR}/.lock"
flock -n 9 || { bd_log "Já existe um backup em curso; este pedido foi ignorado."; exit 0; }

# Protecção 1: só faz sentido quando a base principal é a local.
if [ "$(url_host "$(env_ler DATABASE_URL)")" != "postgres" ]; then
    bd_log "A base principal ainda não é a local (DATABASE_URL não aponta para o contentor postgres). Backup ignorado."
    exit 0
fi

aguardar_postgres_local
DB="$(pg_local_db)"

# Protecção 2: nunca copiar uma base vazia ou sem as tabelas do Django por cima do backup.
N_MIGRACOES="$(psql_local "${DB}" -tAc "select case when to_regclass('public.django_migrations') is null then 0 else (select count(*) from django_migrations) end")"
[ "${N_MIGRACOES:-0}" -gt 0 ] || bd_erro "A base local ${DB} parece vazia (sem django_migrations). Backup recusado."

CARIMBO="$(date '+%Y%m%d_%H%M%S')"
DUMP="${BACKUP_DIR}/sige_${CARIMBO}.dump"
bd_log "pg_dump da base local ${DB}..."
docker compose exec -T postgres pg_dump -U "$(pg_local_user)" -d "${DB}" -n public -Fc --no-owner --no-privileges > "${DUMP}"
[ -s "${DUMP}" ] || { rm -f "${DUMP}"; bd_erro "O dump local ficou vazio."; }
chmod 600 "${DUMP}"
bd_log "Cópia local: ${DUMP} ($(du -h "${DUMP}" | cut -f1))"

# Retenção: mantém as últimas ${MANTER} cópias periódicas (os dumps da migração não são apagados).
ls -1t "${BACKUP_DIR}"/sige_*.dump 2>/dev/null | tail -n +"$((MANTER + 1))" | xargs -r rm -f

# Ficheiros gravados em backend/media (provas físicas e anexos): o pg_dump não os inclui. Uma cópia por dia, só as 2 últimas
# (o disco da VM é pequeno). Ignora tmp_omr (temporários da leitura óptica). Fica na VM: protege de apagões e engano, não da
# perda da própria VM.
MEDIA_DIR="${PROJECT_DIR}/backend/media"
if [ -d "${MEDIA_DIR}" ]; then
    ULTIMA_MEDIA="$(ls -1t "${BACKUP_DIR}"/media_*.tar.gz 2>/dev/null | head -n 1 || true)"
    if [ -z "${ULTIMA_MEDIA}" ] || [ -n "$(find "${ULTIMA_MEDIA}" -mmin +1200 2>/dev/null)" ]; then
        ALVO_MEDIA="${BACKUP_DIR}/media_${CARIMBO}.tar.gz"
        if tar -czf "${ALVO_MEDIA}.parcial" -C "${PROJECT_DIR}/backend" --exclude='media/tmp_omr' media 2>/dev/null; then
            mv "${ALVO_MEDIA}.parcial" "${ALVO_MEDIA}"; chmod 600 "${ALVO_MEDIA}"
            bd_log "Cópia da pasta media: ${ALVO_MEDIA} ($(du -h "${ALVO_MEDIA}" | cut -f1))"
            ls -1t "${BACKUP_DIR}"/media_*.tar.gz 2>/dev/null | tail -n +3 | xargs -r rm -f
        else
            rm -f "${ALVO_MEDIA}.parcial"
            bd_log "AVISO: não foi possível copiar a pasta media."
        fi
    fi
fi

if [ "${SO_LOCAL}" = true ]; then
    exit 0
fi

SUPA_URL="$(env_ler SUPABASE_BACKUP_URL)"
if [ -z "${SUPA_URL}" ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') FALHOU sem SUPABASE_BACKUP_URL no .env" > "${ESTADO}"
    bd_erro "SUPABASE_BACKUP_URL não está definido no .env; só foi feita a cópia local."
fi

bd_log "A enviar a cópia para o Supabase (transacção única)..."
INICIO=$(date +%s)
if restaurar_dump "${DUMP}" "$(supabase_url_sessao "${SUPA_URL}")" --clean --if-exists; then
    # Logo a seguir ao restauro: fecha o acesso público (RLS ligada, políticas abertas apagadas, privilégios retirados).
    if blindar_supabase "$(supabase_url_sessao "${SUPA_URL}")"; then
        BLINDAGEM="blindado"
    else
        BLINDAGEM="BLINDAGEM FALHOU"
        bd_log "AVISO: não foi possível fechar o acesso público do Supabase; repetir na próxima execução."
    fi
    echo "$(date '+%Y-%m-%d %H:%M:%S') OK ${DUMP} ($(( $(date +%s) - INICIO ))s) ${BLINDAGEM}" > "${ESTADO}"
    bd_log "Backup no Supabase concluído em $(( $(date +%s) - INICIO ))s (${BLINDAGEM})."
else
    echo "$(date '+%Y-%m-%d %H:%M:%S') FALHOU envio para o Supabase (a cópia anterior no Supabase mantém-se)" > "${ESTADO}"
    bd_erro "O envio para o Supabase falhou; o Supabase mantém o backup anterior. Cópia local: ${DUMP}"
fi
