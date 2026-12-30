#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Backup HORÁRIO (de 60 em 60 minutos) de TODOS os dados para o Google Drive.
#
#   bash scripts/backup-gdrive.sh            # faz o backup (é o que o cron chama, ao minuto 15 de cada hora)
#   bash scripts/backup-gdrive.sh --testar   # confirma a ligação ao Drive e a cifra (não envia dados reais)
#   bash scripts/backup-gdrive.sh --estado   # mostra o último backup; sai com 1 se falhou ou está atrasado
#
# O QUE É COPIADO (tudo CIFRADO antes de sair da VM — rclone «crypt», nomes e conteúdo):
#   base-de-dados/horario/   pg_dump completo da base principal, de hora a hora (últimas 48 h)
#   base-de-dados/diario/    uma cópia por dia (últimos 30 dias)
#   base-de-dados/semanal/   uma cópia por semana (últimos 90 dias)
#   media/atual/             espelho de backend/media (provas físicas, anexos, comprovativos)
#   media/versoes/<hora>/    o que foi alterado/apagado em media (guardado 30 dias: protege de apagões e ransomware)
#   configuracao/            .env, token do DuckDNS e crontab (uma vez por dia, 30 dias)
#
# SEGURANÇA
#   - O token do Google Drive só tem o âmbito «drive.file»: a VM só vê os ficheiros que ela própria criou.
#   - Sem a chave de cifra (guardada pelo dono FORA da VM) o conteúdo do Drive é ilegível.
#   - Nunca imprime o conteúdo do .env nem senhas.
#
# Configuração única: scripts/configurar-backup-gdrive.sh   Restauro: scripts/restaurar-backup-gdrive.sh
# Estado: /var/backups/sige/ULTIMO_BACKUP_GDRIVE   Registo: /var/backups/sige/gdrive.log
# ==============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=sigeima-bd-comum.sh
source "${SCRIPT_DIR}/sigeima-bd-comum.sh"

export RCLONE_CONFIG="${RCLONE_CONFIG:-/root/.config/rclone/rclone.conf}"
MODO="${1:-}"
DRIVE_REMOTE="${GDRIVE_REMOTE:-gdrive}"
CRYPT_REMOTE="${GDRIVE_CRYPT_REMOTE:-sigecrypt}"
RET_HORARIO="${GDRIVE_RET_HORARIO:-48h}"
RET_DIARIO="${GDRIVE_RET_DIARIO:-30d}"
RET_SEMANAL="${GDRIVE_RET_SEMANAL:-90d}"
RET_MEDIA="${GDRIVE_RET_MEDIA:-30d}"
ATRASO_MAX_MIN="${GDRIVE_ATRASO_MAX_MIN:-130}"   # 60 min + folga para uma execução falhada
MIN_LIVRE_MB="${GDRIVE_MIN_LIVRE_MB:-400}"

mkdir -p "${BACKUP_DIR}"; chmod 700 "${BACKUP_DIR}"
ESTADO="${BACKUP_DIR}/ULTIMO_BACKUP_GDRIVE"
ESTADO_OK="${BACKUP_DIR}/ULTIMO_BACKUP_GDRIVE_OK"
LOG="${BACKUP_DIR}/gdrive.log"

remotos_ok() {
    command -v rclone >/dev/null 2>&1 || return 1
    local lista
    lista="$(rclone listremotes 2>/dev/null)" || return 1
    grep -qx "${DRIVE_REMOTE}:" <<<"${lista}" && grep -qx "${CRYPT_REMOTE}:" <<<"${lista}"
}

# ------------------------------------------------------------------------------
# --estado
# ------------------------------------------------------------------------------
if [ "${MODO}" = "--estado" ]; then
    [ -f "${ESTADO}" ] || { echo "Sem registo de backups para o Google Drive (ainda não configurado, ou nunca correu)."; exit 1; }
    echo "Última tentativa : $(cat "${ESTADO}")"
    if [ -f "${ESTADO_OK}" ]; then
        IDADE_MIN=$(( ( $(date +%s) - $(stat -c %Y "${ESTADO_OK}") ) / 60 ))
        echo "Último com êxito : $(cat "${ESTADO_OK}")  (há ${IDADE_MIN} min)"
        if [ "${IDADE_MIN}" -gt "${ATRASO_MAX_MIN}" ]; then
            echo "ATRASADO: o último backup com êxito tem mais de ${ATRASO_MAX_MIN} minutos."; exit 1
        fi
    else
        echo "Nunca houve um backup com êxito."; exit 1
    fi
    grep -q ' OK ' "${ESTADO}" || exit 1
    exit 0
fi

# ------------------------------------------------------------------------------
# --testar
# ------------------------------------------------------------------------------
if [ "${MODO}" = "--testar" ]; then
    remotos_ok || bd_erro "O Google Drive ainda não está configurado (faltam os remotos '${DRIVE_REMOTE}' e '${CRYPT_REMOTE}'). Corra scripts/configurar-backup-gdrive.sh."
    T="$(mktemp)"; trap 'rm -f "${T}"' EXIT
    echo "sige-teste-$(date +%s)-$RANDOM" > "${T}"
    bd_log "A enviar um ficheiro de teste cifrado..."
    rclone copyto "${T}" "${CRYPT_REMOTE}:_teste/ping.txt" --retries 3
    bd_log "A ler e comparar..."
    rclone cat "${CRYPT_REMOTE}:_teste/ping.txt" | cmp -s - "${T}" || bd_erro "O ficheiro lido do Drive não coincide com o enviado."
    # O nome real no Drive tem de estar cifrado (a pasta «_teste» não pode aparecer em claro; o «_» nunca surge num nome cifrado).
    CLARO="$(rclone lsf "${DRIVE_REMOTE}:SIGE-Backups" --max-depth 1 2>/dev/null | grep -c '_teste' || true)"
    rclone delete "${CRYPT_REMOTE}:_teste" --drive-use-trash=false >/dev/null 2>&1 || true
    [ "${CLARO:-0}" -eq 0 ] || bd_erro "Os nomes no Drive NÃO estão cifrados. Verifique a configuração do remoto '${CRYPT_REMOTE}'."
    bd_log "Ligação ao Drive e cifra: OK."
    rclone about "${DRIVE_REMOTE}:" 2>/dev/null || true
    exit 0
fi

# ------------------------------------------------------------------------------
# Backup
# ------------------------------------------------------------------------------
if ! remotos_ok; then
    echo "$(date '+%F %T') NAO-CONFIGURADO: falta ligar o Google Drive (scripts/configurar-backup-gdrive.sh)" > "${ESTADO}"
    bd_log "Google Drive não configurado; backup horário não executado."
    exit 0
fi

# Um backup de cada vez (um novo pedido enquanto o anterior corre é simplesmente ignorado).
exec 8>"${BACKUP_DIR}/.lock-gdrive"
flock -n 8 || { bd_log "Já existe um backup para o Drive em curso; este pedido foi ignorado."; exit 0; }

# Sem terminal (cron): o registo vai para um ficheiro com tamanho limitado.
if [ ! -t 1 ]; then
    if [ -f "${LOG}" ] && [ "$(stat -c %s "${LOG}")" -gt 5242880 ]; then
        tail -n 2000 "${LOG}" > "${LOG}.tmp" && mv "${LOG}.tmp" "${LOG}"
    fi
    exec >>"${LOG}" 2>&1
fi

# Nenhum comando (docker exec, rclone) deve ler do terminal/stdin de quem lançou o script.
exec </dev/null

umask 077
TMP="$(mktemp -d "${BACKUP_DIR}/gdrive_tmp.XXXXXX")"
FASE="início"
CONCLUIDO=false
ao_sair() {
    local rc=$?
    rm -rf "${TMP}"
    if [ "${CONCLUIDO}" != true ] && [ "${rc}" -ne 0 ]; then
        echo "$(date '+%F %T') FALHOU na fase «${FASE}» (código ${rc})" > "${ESTADO}"
        bd_log "FALHOU na fase «${FASE}» (código ${rc})."
    fi
}
trap ao_sair EXIT

cd "${PROJECT_DIR}"
CARIMBO="$(date '+%Y%m%d_%H%M%S')"
DIA="$(date '+%Y%m%d')"
SEMANA="$(date '+%G-W%V')"
INICIO=$(date +%s)
R="${CRYPT_REMOTE}:base-de-dados"
# A VM tem ~1 GB de RAM: blocos pequenos e poucas transferências em paralelo (o rclone gasta ~ blocos × transferências).
FLAGS=(--retries 5 --low-level-retries 10 --retries-sleep 20s --drive-chunk-size 8M --buffer-size 4M --stats 0 --log-level NOTICE)
APAGAR=(--drive-use-trash=false)   # apaga mesmo (o lixo do Drive continuaria a gastar a quota)

# 1. Base de dados -------------------------------------------------------------
FASE="verificar a base de dados"
if [ "$(url_host "$(env_ler DATABASE_URL)")" != "postgres" ]; then
    bd_erro "A base principal não é a do contentor postgres: não há nada local para copiar. Backup recusado."
fi
aguardar_postgres_local
DB="$(pg_local_db)"
N_MIGRACOES="$(psql_local "${DB}" -tAc "select case when to_regclass('public.django_migrations') is null then 0 else (select count(*) from django_migrations) end")"
[ "${N_MIGRACOES:-0}" -gt 0 ] || bd_erro "A base local ${DB} parece vazia (sem django_migrations). Backup recusado."

FASE="espaço em disco"
LIVRE_MB="$(df -Pm "${BACKUP_DIR}" | awk 'NR==2 {print $4}')"
[ "${LIVRE_MB:-0}" -ge "${MIN_LIVRE_MB}" ] || bd_erro "Só há ${LIVRE_MB} MB livres na VM (mínimo ${MIN_LIVRE_MB} MB para o dump temporário)."

FASE="pg_dump"
DUMP="${TMP}/sige_${CARIMBO}.dump"
bd_log "pg_dump da base ${DB}..."
docker compose exec -T postgres pg_dump -U "$(pg_local_user)" -d "${DB}" -n public -Fc --no-owner --no-privileges > "${DUMP}"
[ -s "${DUMP}" ] || bd_erro "O dump ficou vazio."

FASE="validar o dump"
N_TABELAS="$(docker compose exec -T postgres pg_restore -l < "${DUMP}" | grep -c 'TABLE DATA' || true)"
[ "${N_TABELAS:-0}" -gt 0 ] || bd_erro "O dump não contém tabelas com dados (ficheiro inválido). Backup recusado."
TAM_DUMP="$(stat -c %s "${DUMP}")"
bd_log "Dump válido: ${N_TABELAS} tabelas, $(du -h "${DUMP}" | cut -f1)."

FASE="enviar a base de dados"
rclone copyto "${DUMP}" "${R}/horario/sige_${CARIMBO}.dump" "${FLAGS[@]}"
TAM_REMOTO="$(rclone lsf "${R}/horario" --files-only --format s --include "sige_${CARIMBO}.dump" | head -n 1)"
[ "${TAM_REMOTO}" = "${TAM_DUMP}" ] || bd_erro "O tamanho no Drive (${TAM_REMOTO:-nenhum}) difere do local (${TAM_DUMP}). Envio não confirmado."
bd_log "Base de dados no Drive confirmada (${TAM_REMOTO} bytes)."

# Promoção para diário / semanal (cópia no próprio Drive, sem voltar a enviar).
NOVO_DIA=false
FASE="promover cópias diária e semanal"
if ! rclone lsf "${R}/diario" --files-only --include "sige_dia_${DIA}.dump" 2>/dev/null | grep -q .; then
    rclone copyto "${R}/horario/sige_${CARIMBO}.dump" "${R}/diario/sige_dia_${DIA}.dump" "${FLAGS[@]}"
    NOVO_DIA=true
fi
if ! rclone lsf "${R}/semanal" --files-only --include "sige_semana_${SEMANA}.dump" 2>/dev/null | grep -q .; then
    rclone copyto "${R}/horario/sige_${CARIMBO}.dump" "${R}/semanal/sige_semana_${SEMANA}.dump" "${FLAGS[@]}"
fi
rm -f "${DUMP}"

# 2. Configuração (uma vez por dia) -------------------------------------------------
if [ "${NOVO_DIA}" = true ]; then
    FASE="configuração"
    crontab -l > "${TMP}/crontab.txt" 2>/dev/null || true
    ITENS=()
    [ -f "${PROJECT_DIR}/.env" ] && ITENS+=(-C "${PROJECT_DIR}" .env)
    [ -d "${PROJECT_DIR}/duckdns" ] && ITENS+=(-C "${PROJECT_DIR}" duckdns)
    ITENS+=(-C "${TMP}" crontab.txt)
    tar -czf "${TMP}/sige_config_${DIA}.tar.gz" "${ITENS[@]}"
    rclone copyto "${TMP}/sige_config_${DIA}.tar.gz" "${CRYPT_REMOTE}:configuracao/sige_config_${DIA}.tar.gz" "${FLAGS[@]}"
    rclone delete "${CRYPT_REMOTE}:configuracao" --min-age "${RET_DIARIO}" "${APAGAR[@]}" || bd_log "AVISO: não foi possível limpar configurações antigas."
    bd_log "Configuração do dia guardada (cifrada)."
fi

# 3. Ficheiros gravados (backend/media) ---------------------------------------------
FASE="enviar ficheiros (media)"
MEDIA_DIR="${PROJECT_DIR}/backend/media"
N_MEDIA=0
if [ -d "${MEDIA_DIR}" ] && [ -n "$(find "${MEDIA_DIR}" -type f -not -path '*/tmp_omr/*' -print -quit)" ]; then
    N_MEDIA="$(find "${MEDIA_DIR}" -type f -not -path '*/tmp_omr/*' | wc -l)"
    # sync = espelho; o que for alterado ou apagado vai para media/versoes/<hora> em vez de se perder.
    rclone sync "${MEDIA_DIR}" "${CRYPT_REMOTE}:media/atual" \
        --exclude 'tmp_omr/**' --backup-dir "${CRYPT_REMOTE}:media/versoes/${CARIMBO}" \
        --transfers 2 --checkers 4 "${FLAGS[@]}"
    bd_log "Ficheiros de media sincronizados (${N_MEDIA})."
else
    bd_log "Sem ficheiros em backend/media: nada a sincronizar."
fi

# 4. Retenção ------------------------------------------------------------------------
FASE="retenção"
rclone delete "${R}/horario" --min-age "${RET_HORARIO}" "${APAGAR[@]}" || bd_log "AVISO: limpeza horária falhou."
rclone delete "${R}/diario"  --min-age "${RET_DIARIO}"  "${APAGAR[@]}" || bd_log "AVISO: limpeza diária falhou."
rclone delete "${R}/semanal" --min-age "${RET_SEMANAL}" "${APAGAR[@]}" || bd_log "AVISO: limpeza semanal falhou."
rclone delete "${CRYPT_REMOTE}:media/versoes" --min-age "${RET_MEDIA}" "${APAGAR[@]}" 2>/dev/null || true
rclone rmdirs "${CRYPT_REMOTE}:media/versoes" --leave-root 2>/dev/null || true

# 5. Espaço no Drive -------------------------------------------------------------------
FASE="quota do Drive"
LIVRE_DRIVE="$(rclone about "${DRIVE_REMOTE}:" 2>/dev/null | awk -F': *' '/^Free/ {print $2}' | head -n 1 || true)"

DURACAO=$(( $(date +%s) - INICIO ))
echo "$(date '+%F %T') OK db=$(numfmt --to=iec "${TAM_DUMP}" 2>/dev/null || echo "${TAM_DUMP}") tabelas=${N_TABELAS} media=${N_MEDIA} ficheiros drive_livre=${LIVRE_DRIVE:-?} (${DURACAO}s)" > "${ESTADO}"
cp "${ESTADO}" "${ESTADO_OK}"
CONCLUIDO=true
bd_log "Backup para o Google Drive concluído em ${DURACAO}s (livre no Drive: ${LIVRE_DRIVE:-?})."
