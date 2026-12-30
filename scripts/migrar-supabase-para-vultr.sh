#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Migração única: base principal passa do Supabase para o PostgreSQL da
# VM Vultr (contentor "postgres"); o Supabase fica como backup.
#
#   bash scripts/migrar-supabase-para-vultr.sh --ensaio   # só ensaia (base temporária, nada muda)
#   bash scripts/migrar-supabase-para-vultr.sh --executar # migração real (backend parado 1-2 min)
#
# Passos da migração real:
#   1. cópia do .env (.env.antes-vultr-<data>) e nova senha aleatória do PostgreSQL local;
#   2. pára o backend (ninguém escreve no Supabase durante a cópia);
#   3. pg_dump do esquema public do Supabase -> pg_restore em sige_db (local, vazio);
#   4. compara a contagem exacta de linhas de TODAS as tabelas nas duas bases;
#   5. DATABASE_URL passa a apontar para o contentor local; o URL do Supabase vai
#      para SUPABASE_BACKUP_URL;
#   6. arranca o backend e verifica /health/. Se algo falhar, repõe o .env e volta ao Supabase.
# ==============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=sigeima-bd-comum.sh
source "${SCRIPT_DIR}/sigeima-bd-comum.sh"

MODO="${1:-}"
[ "${MODO}" = "--ensaio" ] || [ "${MODO}" = "--executar" ] || bd_erro "Uso: $0 --ensaio | --executar"

cd "${PROJECT_DIR}"
[ -f "${ENV_FILE}" ] || bd_erro ".env não encontrado em ${ENV_FILE}"

DB_ACTUAL_HOST="$(url_host "$(env_ler DATABASE_URL)")"
if [ "${MODO}" = "--executar" ] && [ "${DB_ACTUAL_HOST}" = "postgres" ]; then
    bd_erro "A base principal já é a local (DATABASE_URL aponta para o contentor postgres). Nada a migrar."
fi

SUPA_URL="$(supabase_url_backup)"
[ -n "${SUPA_URL}" ] || bd_erro "Não encontrei o URL do Supabase (SUPABASE_BACKUP_URL ou DATABASE_URL)."
SUPA_SESSAO="$(supabase_url_sessao "${SUPA_URL}")"

mkdir -p "${BACKUP_DIR}"; chmod 700 "${BACKUP_DIR}"
CARIMBO="$(date '+%Y%m%d_%H%M%S')"
DUMP="${BACKUP_DIR}/supabase_para_vultr_${CARIMBO}.dump"
PG_USER="$(pg_local_user)"

docker compose up -d postgres >/dev/null
aguardar_postgres_local
VERSAO="$(psql_local postgres -tAc 'SHOW server_version_num')"
[ "${VERSAO:0:2}" -ge 17 ] || bd_erro "O contentor postgres tem de ser PostgreSQL 17 (o Supabase é 17). Faça primeiro o deploy do docker-compose actualizado."

if [ "${MODO}" = "--ensaio" ]; then
    DB_DESTINO="sige_ensaio_${CARIMBO}"
    psql_local postgres -c "CREATE DATABASE ${DB_DESTINO}"
else
    DB_DESTINO="$(pg_local_db)"
    N_TABELAS="$(psql_local "${DB_DESTINO}" -tAc "select count(*) from pg_tables where schemaname='public'")"
    [ "${N_TABELAS}" = "0" ] || bd_erro "A base local ${DB_DESTINO} não está vazia (${N_TABELAS} tabelas). Abortado para não misturar dados."
fi

BACKEND_PARADO=false
ENV_COPIA=""
SUCESSO=false
REVERTIDO=false
reverter() {
    [ "${REVERTIDO}" = false ] || return 0
    REVERTIDO=true
    if [ -n "${ENV_COPIA}" ] && [ -f "${ENV_COPIA}" ]; then
        cat "${ENV_COPIA}" > "${ENV_FILE}"; chmod 600 "${ENV_FILE}"
        bd_log "REVERTIDO: .env reposto (base principal continua no Supabase)."
    fi
    # A cópia local incompleta é descartada para se poder repetir a migração.
    psql_local "${DB_DESTINO}" -c "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;" >/dev/null 2>&1 || true
    if [ "${BACKEND_PARADO}" = true ]; then
        docker compose up -d --force-recreate backend >/dev/null || true
        bd_log "Backend arrancado de novo (ligado ao Supabase)."
    fi
}
ao_sair() {
    if [ "${MODO}" = "--ensaio" ]; then
        psql_local postgres -c "DROP DATABASE IF EXISTS ${DB_DESTINO}" >/dev/null 2>&1 || true
        rm -f "${DUMP}"
    elif [ "${SUCESSO}" != true ]; then
        reverter
        bd_log "Migração abortada."
    fi
}
trap ao_sair EXIT

if [ "${MODO}" = "--executar" ]; then
    ENV_COPIA="${PROJECT_DIR}/.env.antes-vultr-${CARIMBO}"
    cp -p "${ENV_FILE}" "${ENV_COPIA}"; chmod 600 "${ENV_COPIA}"
    bd_log "Cópia do .env guardada em ${ENV_COPIA}"
    bd_log "A parar o backend (manutenção curta)..."
    docker compose stop backend >/dev/null
    BACKEND_PARADO=true
fi

bd_log "[1/4] Preparar compatibilidade (papéis e extensões do Supabase) em ${DB_DESTINO}..."
preparar_compatibilidade_supabase "${DB_DESTINO}"

bd_log "[2/4] pg_dump do esquema public do Supabase..."
pg_remoto pg_dump "${SUPA_SESSAO}" -n public -Fc --no-owner --no-privileges > "${DUMP}"
[ -s "${DUMP}" ] || bd_erro "O dump do Supabase ficou vazio."
bd_log "Dump: $(du -h "${DUMP}" | cut -f1)"

bd_log "[3/4] pg_restore para a base local ${DB_DESTINO}..."
restaurar_dump "${DUMP}" "${DB_DESTINO}" || bd_erro "pg_restore falhou (nada ficou gravado na base local)."

bd_log "[4/4] Comparar contagens de linhas tabela a tabela..."
CONT_SUPA="$(pg_remoto psql "${SUPA_SESSAO}" -X -q -c "${SQL_CONTAGENS}" 2>&1 | grep -o 'CONTAGEM .*' | sort)"
CONT_LOCAL="$(psql_local "${DB_DESTINO}" -c "${SQL_CONTAGENS}" 2>&1 | grep -o 'CONTAGEM .*' | sort)"
N_SUPA="$(echo "${CONT_SUPA}" | grep -c CONTAGEM || true)"
N_LOCAL="$(echo "${CONT_LOCAL}" | grep -c CONTAGEM || true)"
LINHAS_LOCAL="$(echo "${CONT_LOCAL}" | awk '{s+=$3} END {print s+0}')"
bd_log "Tabelas: Supabase=${N_SUPA} Local=${N_LOCAL} | Linhas na cópia local: ${LINHAS_LOCAL}"
DIFERENCAS="$(diff <(echo "${CONT_SUPA}") <(echo "${CONT_LOCAL}") || true)"
if [ -n "${DIFERENCAS}" ] || [ "${N_SUPA}" = "0" ]; then
    echo "${DIFERENCAS}" | head -n 20 >&2
    if [ "${MODO}" = "--ensaio" ]; then
        bd_log "ENSAIO: há diferenças (normal se houve escritas durante a cópia, pois o backend não foi parado)."
    else
        bd_erro "As contagens não coincidem. Migração abortada."
    fi
else
    bd_log "Contagens idênticas em todas as tabelas."
fi

if [ "${MODO}" = "--ensaio" ]; then
    bd_log "ENSAIO CONCLUÍDO: nada foi alterado (a base temporária ${DB_DESTINO} vai ser apagada)."
    exit 0
fi

bd_log "Trocar a ligação: DATABASE_URL -> PostgreSQL local; Supabase -> SUPABASE_BACKUP_URL..."
NOVA_SENHA="$(openssl rand -hex 24)"
psql_local postgres -c "ALTER USER \"${PG_USER}\" WITH PASSWORD '${NOVA_SENHA}'" >/dev/null
env_definir SUPABASE_BACKUP_URL "${SUPA_URL}"
env_definir POSTGRES_PASSWORD "${NOVA_SENHA}"
env_definir DATABASE_URL "postgresql://${PG_USER}:${NOVA_SENHA}@postgres:5432/${DB_DESTINO}"

docker compose up -d --force-recreate backend >/dev/null
API_OK=false
for i in $(seq 1 40); do
    if [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/health/ || echo 000)" = "200" ]; then API_OK=true; break; fi
    sleep 3
done
[ "${API_OK}" = true ] || bd_erro "O backend não ficou saudável com a base local. A reverter para o Supabase."

HOST_EFECTIVO="$(docker compose exec -T -w /app -e PYTHONPATH=/app backend python -c "import os,django;os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings.production');django.setup();from django.db import connection;print(connection.settings_dict['HOST'])" </dev/null 2>/dev/null | tail -n 1)"
[ "${HOST_EFECTIVO}" = "postgres" ] || bd_erro "O backend não está a usar a base local (host=${HOST_EFECTIVO}). A reverter."

SUCESSO=true
mv "${DUMP}" "${BACKUP_DIR}/supabase_antes_da_migracao_${CARIMBO}.dump"
bd_log "MIGRAÇÃO CONCLUÍDA: base principal no PostgreSQL da VM Vultr; Supabase passa a backup."
bd_log "Dump de segurança do Supabase: ${BACKUP_DIR}/supabase_antes_da_migracao_${CARIMBO}.dump"
bd_log "Para voltar atrás: cat ${ENV_COPIA} > ${ENV_FILE} && docker compose up -d --force-recreate backend"
