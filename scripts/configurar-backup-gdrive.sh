#!/usr/bin/env bash
# ==============================================================================
# SIGEIMA — Configuração ÚNICA do backup horário para o Google Drive (corre na VM, como root, num terminal).
#
#   bash scripts/configurar-backup-gdrive.sh                # primeira configuração
#   bash scripts/configurar-backup-gdrive.sh --reautorizar  # só renova a autorização do Google (mantém a chave de cifra)
#
# Em geral não se corre à mão: use scripts\configurar-backup-gdrive.ps1 no Windows (abre o túnel SSH necessário
# para o Google confirmar o acesso no SEU navegador).
#
# O que faz:
#   1. instala o rclone (apt) se faltar;
#   2. pede a autorização do Google Drive com o âmbito mínimo «drive.file» (a VM só vê o que ela própria criar);
#   3. cria a cifra «sigecrypt» (nomes e conteúdo), com uma chave aleatória MOSTRADA UMA ÚNICA VEZ — guarde-a fora da VM;
#   4. testa a ligação, instala o cron (minuto 15 de cada hora) e corre o primeiro backup.
#
# O token e a chave nunca são escritos no registo; a chave só aparece no ecrã, uma vez, num terminal interactivo.
# ==============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
export RCLONE_CONFIG="${RCLONE_CONFIG:-/root/.config/rclone/rclone.conf}"
DRIVE_REMOTE="${GDRIVE_REMOTE:-gdrive}"
CRYPT_REMOTE="${GDRIVE_CRYPT_REMOTE:-sigecrypt}"
PASTA_DRIVE="SIGE-Backups"
PORTA_AUTH=53682
REAUTORIZAR=false
[ "${1:-}" = "--reautorizar" ] && REAUTORIZAR=true

say()  { printf '%s\n' "$*"; }
erro() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || erro "Execute como root."
{ [ -t 0 ] && [ -t 1 ]; } || erro "Este script é interactivo: execute-o num terminal (ssh -t) — a chave de cifra só pode ser mostrada a uma pessoa."

# 1. rclone ------------------------------------------------------------------------
if ! command -v rclone >/dev/null 2>&1; then
    say "[1/5] A instalar o rclone..."
    DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rclone openssl
fi
command -v rclone >/dev/null 2>&1 || erro "Não foi possível instalar o rclone."
say "[1/5] rclone: $(rclone version | head -n 1)"
mkdir -p "$(dirname "${RCLONE_CONFIG}")"; chmod 700 "$(dirname "${RCLONE_CONFIG}")"
touch "${RCLONE_CONFIG}"; chmod 600 "${RCLONE_CONFIG}"

tem_remoto() { grep -qx "\[$1\]" "${RCLONE_CONFIG}"; }
remover_remoto() {
    awk -v s="[$1]" '$0==s {skip=1; next} /^\[/ {skip=0} !skip' "${RCLONE_CONFIG}" > "${RCLONE_CONFIG}.novo" \
        && mv "${RCLONE_CONFIG}.novo" "${RCLONE_CONFIG}" && chmod 600 "${RCLONE_CONFIG}"
}

# 2. Autorização do Google Drive ---------------------------------------------------------
if tem_remoto "${DRIVE_REMOTE}" && [ "${REAUTORIZAR}" != true ]; then
    say "[2/5] O Google Drive já está autorizado (use --reautorizar para renovar)."
else
    say "[2/5] Autorização do Google Drive (âmbito mínimo: só os ficheiros criados por este backup)."
    D="$(mktemp -d)"; chmod 700 "${D}"; SAIDA="${D}/auth.log"
    trap 'rm -rf "${D}"' EXIT
    SEM_BROWSER=""
    rclone authorize --help 2>&1 | grep -q -- '--auth-no-open-browser' && SEM_BROWSER="--auth-no-open-browser"
    # shellcheck disable=SC2086
    RCLONE_DRIVE_SCOPE=drive.file rclone authorize drive ${SEM_BROWSER} > "${SAIDA}" 2>&1 &
    PID=$!
    URL=""
    for _ in $(seq 1 60); do
        URL="$(grep -o "http://[^ ]*:${PORTA_AUTH}/auth?state=[A-Za-z0-9_.~-]*" "${SAIDA}" | head -n 1 || true)"
        [ -n "${URL}" ] && break
        kill -0 "${PID}" 2>/dev/null || break
        sleep 1
    done
    [ -n "${URL}" ] || { cat "${SAIDA}" | grep -v access_token >&2 || true; erro "O rclone não indicou o endereço de autorização."; }
    URL="$(printf '%s' "${URL}" | sed -E 's#^http://[^:/]+:#http://localhost:#')"
    say ""
    say "  Abra este endereço no navegador do SEU COMPUTADOR (o túnel SSH liga-o a esta VM):"
    say ""
    say "      ${URL}"
    say ""
    say "  Inicie sessão na conta Google onde quer os backups. No ecrã de consentimento deve aparecer APENAS"
    say "  o acesso a «ficheiros que utiliza com esta aplicação» (drive.file). Se pedir acesso a TODO o Drive, cancele."
    say "  À espera da autorização..."
    wait "${PID}" || erro "A autorização não foi concluída."
    TOKEN="$(sed -n '/--->/,/<---End paste/p' "${SAIDA}" | sed '1d;$d' | tr -d '\r\n')"
    case "${TOKEN}" in \{*access_token*\}) ;; *) erro "Não foi possível obter o token do Google.";; esac
    remover_remoto "${DRIVE_REMOTE}"
    {
        printf '\n[%s]\ntype = drive\nscope = drive.file\ntoken = %s\n' "${DRIVE_REMOTE}" "${TOKEN}"
    } >> "${RCLONE_CONFIG}"
    chmod 600 "${RCLONE_CONFIG}"
    unset TOKEN
    rm -rf "${D}"; trap - EXIT
    say "[2/5] Google Drive autorizado."
fi

# 3. Cifra ---------------------------------------------------------------------------------
if tem_remoto "${CRYPT_REMOTE}"; then
    say "[3/5] A cifra '${CRYPT_REMOTE}' já existe: mantém-se a MESMA chave (trocá-la deixaria os backups antigos ilegíveis)."
else
    say "[3/5] A criar a cifra dos backups (AES-256, nomes e conteúdo)."
    P1="$(openssl rand -base64 36 | tr -d '\n')"
    P2="$(openssl rand -base64 36 | tr -d '\n')"
    say ""
    say "  ============================================================================"
    say "   CHAVE DE RECUPERAÇÃO — aparece UMA ÚNICA VEZ. Sem ela os backups NÃO abrem."
    say "   Guarde-a num gestor de palavras-passe e/ou impressa, FORA desta VM."
    say "  ----------------------------------------------------------------------------"
    say "   palavra-passe 1: ${P1}"
    say "   palavra-passe 2: ${P2}"
    say "  ============================================================================"
    say ""
    read -r -p "  Escreva GUARDEI depois de a guardar num sítio seguro: " RESP
    [ "${RESP}" = "GUARDEI" ] || erro "Cancelado: a cifra NÃO foi criada (nada ficou gravado)."
    OB1="$(printf '%s' "${P1}" | rclone obscure -)"
    OB2="$(printf '%s' "${P2}" | rclone obscure -)"
    unset P1 P2
    {
        printf '\n[%s]\ntype = crypt\nremote = %s:%s\nfilename_encryption = standard\ndirectory_name_encryption = true\npassword = %s\npassword2 = %s\n' \
            "${CRYPT_REMOTE}" "${DRIVE_REMOTE}" "${PASTA_DRIVE}" "${OB1}" "${OB2}"
    } >> "${RCLONE_CONFIG}"
    chmod 600 "${RCLONE_CONFIG}"
    unset OB1 OB2
    clear 2>/dev/null || true
    say "[3/5] Cifra criada e chave apagada do ecrã."
fi

# 4. Teste ---------------------------------------------------------------------------------
say "[4/5] A testar a ligação ao Drive e a cifra..."
bash "${SCRIPT_DIR}/backup-gdrive.sh" --testar

# 5. Cron + primeiro backup --------------------------------------------------------------------
say "[5/5] A agendar o backup de hora em hora (minuto 15) e a fazer o primeiro..."
( crontab -l 2>/dev/null | grep -v "backup-gdrive.sh" || true
  echo "15 * * * * /bin/bash ${PROJECT_DIR}/scripts/backup-gdrive.sh >/dev/null 2>&1" ) | crontab -
bash "${SCRIPT_DIR}/backup-gdrive.sh"
say ""
bash "${SCRIPT_DIR}/backup-gdrive.sh" --estado || true
say ""
say "Concluído. O backup corre sozinho de hora em hora. Para ver o estado a qualquer momento:"
say "  bash ${PROJECT_DIR}/scripts/backup-gdrive.sh --estado"
