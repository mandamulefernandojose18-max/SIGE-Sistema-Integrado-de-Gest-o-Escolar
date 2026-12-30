#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Consulta, descarga e ENSAIO de restauro dos backups do Google Drive.
#
#   bash scripts/restaurar-backup-gdrive.sh listar
#   bash scripts/restaurar-backup-gdrive.sh obter  <pasta/ficheiro>  [destino]   ex.: horario/sige_20261217_101500.dump
#   bash scripts/restaurar-backup-gdrive.sh ensaio [pasta/ficheiro]               (por omissão, o último da pasta horario)
#
# «ensaio» restaura o backup numa base TEMPORÁRIA do contentor postgres, compara as contagens de linhas com a base
# principal e apaga a base temporária: prova que o backup abre, sem tocar nos dados de produção.
# Este script NUNCA substitui a base principal. O restauro real em produção está descrito em docs/BACKUP_GOOGLE_DRIVE.md
# e deve ser feito de propósito, por uma pessoa.
#
# Recomenda-se correr o «ensaio» uma vez por mês.
# ==============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=sigeima-bd-comum.sh
source "${SCRIPT_DIR}/sigeima-bd-comum.sh"

export RCLONE_CONFIG="${RCLONE_CONFIG:-/root/.config/rclone/rclone.conf}"
CRYPT_REMOTE="${GDRIVE_CRYPT_REMOTE:-sigecrypt}"
R="${CRYPT_REMOTE}:base-de-dados"
ACAO="${1:-}"
command -v rclone >/dev/null 2>&1 || bd_erro "rclone não está instalado."
rclone listremotes 2>/dev/null | grep -qx "${CRYPT_REMOTE}:" || bd_erro "O remoto '${CRYPT_REMOTE}' não existe: configure o backup (scripts/configurar-backup-gdrive.sh)."

case "${ACAO}" in
listar)
    for pasta in horario diario semanal; do
        echo "== ${pasta} =="
        rclone lsf "${R}/${pasta}" --files-only --format "tsp" 2>/dev/null | sort -r | head -n 60 || true
    done
    echo "== configuracao =="
    rclone lsf "${CRYPT_REMOTE}:configuracao" --files-only --format "tsp" 2>/dev/null | sort -r | head -n 10 || true
    ;;

obter)
    ORIGEM="${2:-}"; [ -n "${ORIGEM}" ] || bd_erro "Indique o ficheiro (ex.: horario/sige_20261217_101500.dump). Use 'listar'."
    DESTINO="${3:-${BACKUP_DIR}/restauro}"
    mkdir -p "${DESTINO}"; chmod 700 "${DESTINO}"
    rclone copy "${R}/${ORIGEM}" "${DESTINO}" --retries 5
    echo "Descarregado e decifrado para: ${DESTINO}/$(basename "${ORIGEM}")"
    ;;

ensaio)
    ORIGEM="${2:-}"
    if [ -z "${ORIGEM}" ]; then
        NOME="$(rclone lsf "${R}/horario" --files-only 2>/dev/null | sort | tail -n 1)"
        [ -n "${NOME}" ] || bd_erro "Não há backups horários no Drive."
        ORIGEM="horario/${NOME}"
    fi
    cd "${PROJECT_DIR}"
    aguardar_postgres_local
    CARIMBO="$(date '+%Y%m%d_%H%M%S')"
    TMP="$(mktemp -d "${BACKUP_DIR}/ensaio.XXXXXX")"; chmod 700 "${TMP}"
    DB_ENSAIO="sige_ensaio_gdrive_${CARIMBO}"
    ao_sair() {
        psql_local postgres -c "DROP DATABASE IF EXISTS ${DB_ENSAIO}" >/dev/null 2>&1 || true
        rm -rf "${TMP}"
    }
    trap ao_sair EXIT

    bd_log "A descarregar e decifrar ${ORIGEM}..."
    rclone copy "${R}/${ORIGEM}" "${TMP}" --retries 5
    DUMP="${TMP}/$(basename "${ORIGEM}")"
    [ -s "${DUMP}" ] || bd_erro "O ficheiro descarregado está vazio."

    bd_log "A criar a base temporária ${DB_ENSAIO} e a restaurar..."
    psql_local postgres -c "CREATE DATABASE ${DB_ENSAIO}"
    preparar_compatibilidade_supabase "${DB_ENSAIO}"
    restaurar_dump "${DUMP}" "${DB_ENSAIO}" || bd_erro "O pg_restore falhou: este backup NÃO está utilizável."

    bd_log "A comparar as contagens com a base principal..."
    CONT_ENSAIO="$(psql_local "${DB_ENSAIO}" -c "${SQL_CONTAGENS}" 2>&1 | grep -o 'CONTAGEM .*' | sort)"
    CONT_PROD="$(psql_local "$(pg_local_db)" -c "${SQL_CONTAGENS}" 2>&1 | grep -o 'CONTAGEM .*' | sort)"
    N_TAB="$(echo "${CONT_ENSAIO}" | grep -c CONTAGEM || true)"
    echo "${CONT_ENSAIO}" > "${TMP}/ensaio.txt"; echo "${CONT_PROD}" > "${TMP}/producao.txt"
    echo "Tabelas restauradas: ${N_TAB}"
    echo "Diferenças (esperadas, pois a produção continua a receber dados desde a hora do backup):"
    diff "${TMP}/ensaio.txt" "${TMP}/producao.txt" | head -n 40 || true
    [ "${N_TAB:-0}" -gt 0 ] || bd_erro "Nenhuma tabela foi restaurada."
    bd_log "ENSAIO OK: o backup ${ORIGEM} abre e tem ${N_TAB} tabelas. A base temporária vai ser apagada."
    ;;

*)
    sed -n '2,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
