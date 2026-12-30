#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Funções comuns da base de dados (Vultr principal + Supabase backup)
# Usado por scripts/migrar-supabase-para-vultr.sh e scripts/backup-supabase.sh.
# Nunca imprime o conteúdo do .env nem senhas.
# ==============================================================================

PROJECT_DIR="${PROJECT_DIR:-/var/www/sige}"
ENV_FILE="${ENV_FILE:-${PROJECT_DIR}/.env}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/sige}"

bd_log()  { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }
bd_erro() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] ERRO: $*" >&2; exit 1; }

# Lê uma variável do .env sem a imprimir (última ocorrência; sem aspas envolventes).
env_ler() {
    [ -f "${ENV_FILE}" ] || return 0
    grep -E "^$1=" "${ENV_FILE}" | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

# Define (ou substitui) uma variável no .env, sem a imprimir.
env_definir() {
    local nome="$1" valor="$2" tmp
    tmp="$(mktemp)"
    grep -vE "^${nome}=" "${ENV_FILE}" > "${tmp}" || true
    printf '%s=%s\n' "${nome}" "${valor}" >> "${tmp}"
    cat "${tmp}" > "${ENV_FILE}"
    rm -f "${tmp}"
    chmod 600 "${ENV_FILE}"
}

# Anfitrião de um URL postgresql://user:pass@host:port/db
url_host() { echo "$1" | sed -E 's#^[a-z]+://[^@]*@([^:/?]+).*#\1#'; }

# Converte o URL directo do Supabase (db.<ref>.supabase.co, só IPv6) no URL do
# "session pooler" (IPv4, porta 5432), adequado a pg_dump/pg_restore.
supabase_url_sessao() {
    local url="$1" host ref user pass resto
    host="$(url_host "${url}")"
    if [[ "${host}" == db.*.supabase.co ]]; then
        ref="$(echo "${host}" | cut -d. -f2)"
        user="$(echo "${url}" | sed -E 's#^[a-z]+://([^:@]*).*#\1#')"
        pass="$(echo "${url}" | sed -E 's#^[a-z]+://[^:@]*:([^@]*)@.*#\1#')"
        resto="$(echo "${url}" | sed -E 's#^[a-z]+://[^@]*@[^/]*(/.*)?$#\1#')"
        [[ "${user}" == *.* ]] || user="${user}.${ref}"
        url="postgresql://${user}:${pass}@${SUPABASE_POOLER_HOST:-aws-0-us-west-2.pooler.supabase.com}:5432${resto:-/postgres}"
    fi
    if [[ "${url}" != *sslmode=* ]]; then
        if [[ "${url}" == *\?* ]]; then url="${url}&sslmode=require"; else url="${url}?sslmode=require"; fi
    fi
    echo "${url}"
}

# URL do Supabase para backup: SUPABASE_BACKUP_URL ou, antes da migração, o DATABASE_URL.
supabase_url_backup() {
    local u
    u="$(env_ler SUPABASE_BACKUP_URL)"
    if [ -z "${u}" ]; then
        u="$(env_ler DATABASE_URL)"
        [[ "$(url_host "${u}")" == *supabase* ]] || u=""
    fi
    echo "${u}"
}

pg_local_user() { local v; v="$(env_ler POSTGRES_USER)"; echo "${v:-sige_user}"; }
pg_local_db()   { local v; v="$(env_ler POSTGRES_DB)";   echo "${v:-sige_db}"; }

# psql dentro do contentor PostgreSQL local (socket local, sem senha).
psql_local() {
    local db="$1"; shift
    docker compose -f "${PROJECT_DIR}/docker-compose.yml" exec -T postgres \
        psql -v ON_ERROR_STOP=1 -X -q -U "$(pg_local_user)" -d "${db}" "$@"
}

# Executa um binário do cliente PostgreSQL 17 (pg_dump/pg_restore/psql) contra um URL remoto,
# usando o contentor local (que já tem a versão certa do cliente).
pg_remoto() {
    docker compose -f "${PROJECT_DIR}/docker-compose.yml" exec -T postgres "$@"
}

aguardar_postgres_local() {
    local i
    for i in $(seq 1 40); do
        if docker compose -f "${PROJECT_DIR}/docker-compose.yml" exec -T postgres pg_isready -U "$(pg_local_user)" >/dev/null 2>&1; then
            return 0
        fi
        sleep 3
    done
    bd_erro "O PostgreSQL local (contentor postgres) não respondeu."
}

# Objectos que as políticas RLS / funções vindas do Supabase esperam encontrar.
preparar_compatibilidade_supabase() {
    local db="$1"
    psql_local "${db}" <<'SQL'
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')          THEN CREATE ROLE anon NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role')  THEN CREATE ROLE service_role NOLOGIN; END IF;
END $$;
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;
SQL
}

# Restaura um dump (-Fc) num destino, numa única transacção (tudo ou nada).
# A entrada do próprio esquema "public" é retirada: ele já existe no destino e
# nunca deve ser apagado (com --clean apagaria o esquema do Supabase inteiro).
#   restaurar_dump <ficheiro.dump> <destino: URL ou nome da base local> [opções extra do pg_restore]
restaurar_dump() {
    local dump="$1" destino="$2"; shift 2
    local compose=(docker compose -f "${PROJECT_DIR}/docker-compose.yml")
    local alvo=(-d "${destino}")
    [[ "${destino}" == *://* ]] || alvo=(-U "$(pg_local_user)" -d "${destino}")
    "${compose[@]}" cp "${dump}" postgres:/tmp/sige_restore.dump >/dev/null
    "${compose[@]}" exec -T postgres sh -c \
        "pg_restore -l /tmp/sige_restore.dump | grep -vE '^[0-9]+; [0-9]+ [0-9]+ (SCHEMA|COMMENT) - (public|SCHEMA public) ' > /tmp/sige_restore.list"
    local rc=0
    "${compose[@]}" exec -T postgres pg_restore "${alvo[@]}" --no-owner --no-privileges \
        --single-transaction --exit-on-error -L /tmp/sige_restore.list "$@" /tmp/sige_restore.dump || rc=$?
    "${compose[@]}" exec -T postgres rm -f /tmp/sige_restore.dump /tmp/sige_restore.list >/dev/null 2>&1 || true
    return ${rc}
}

# O Supabase é só réplica de segurança: ninguém a lê pela API pública (chaves anon/authenticated).
# O pg_restore --clean volta a criar as tabelas e o Supabase concede-lhes acesso por omissão, por isso,
# depois de CADA restauro: liga a RLS em todas as tabelas, apaga as políticas abertas a anon/public/authenticated
# (ex.: public_read_certificados) e retira os privilégios a anon e authenticated. O Django liga-se como dono
# (ou service_role) e não é afectado; a base principal (VM) não é tocada.
#   blindar_supabase <URL da sessão>
blindar_supabase() {
    local url="$1"
    pg_remoto psql "${url}" -v ON_ERROR_STOP=1 -X -q <<'SQL'
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.tablename);
  END LOOP;
  FOR r IN SELECT schemaname, tablename, policyname FROM pg_policies
           WHERE schemaname = 'public' AND roles && ARRAY['anon','authenticated','public']::name[] LOOP
    EXECUTE format('DROP POLICY IF EXISTS %I ON %I.%I', r.policyname, r.schemaname, r.tablename);
  END LOOP;
END $$;
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;
SQL
}

# Lista "tabela contagem" (contagem exacta) das tabelas do esquema public.
SQL_CONTAGENS="DO \$\$ DECLARE t text; n bigint; BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename LOOP
    EXECUTE format('SELECT count(*) FROM public.%I', t) INTO n;
    RAISE NOTICE 'CONTAGEM % %', t, n;
  END LOOP; END \$\$;"
