#!/usr/bin/env bash
# SIGEIMA — certificado HTTPS do servidor: estado, correcção da renovação e troca para o Google Trust Services.
#
#   bash scripts/certificado-sige.sh estado               só lê: emissor, validade e se a renovação consegue validar
#   bash scripts/certificado-sige.sh corrigir-renovacao   mantém a entidade actual e repara a renovação automática
#   bash scripts/certificado-sige.sh trocar               troca para um certificado aceite desde o Android 5.0
#
# Correr no servidor, como root. A troca pede o «keyId» e o «b64MacKey» da conta Google Cloud (escritos no
# terminal, nunca guardados no repositório). Se o certificado novo falhar uma verificação, fica o anterior.
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/var/www/sige}"
ACME="${ACME:-/root/.acme.sh/acme.sh}"
ACME_HOME="${ACME_HOME:-$(dirname "$ACME")}"
# DOMINIO dá o nome à pasta do certificado no acme.sh; DOMINIO_NOVO é o endereço oficial (vai no mesmo certificado).
DOMINIO="sigesaas.duckdns.org"
DOMINIO_NOVO="sigeima.duckdns.org"
DOMINIO_ANTIGO="sigesass.duckdns.org"
CERTS="${PROJECT_DIR}/certs"
# Pasta que o Nginx serve: é aqui que a validação do certificado tem de ficar visível
WEBROOT="${PROJECT_DIR}/frontend/dist"
CONTENTOR="${CONTENTOR:-sige_frontend}"
PORTA_HTTP="${PORTA_HTTP:-80}"
PORTA_TLS="${PORTA_TLS:-443}"
# Raiz antiga que o Android 5.0 conhece (a assinatura cruzada da Google termina em 28-01-2028)
RAIZ_COMPATIVEL="GlobalSign Root CA"
AUTORIDADES="${AUTORIDADES:-/etc/ssl/certs/ca-certificates.crt}"
RECARREGAR="docker exec ${CONTENTOR} nginx -s reload"

dizer() { printf '%s\n' "$*"; }
falhar() { printf 'ERRO: %s\n' "$*" >&2; exit 1; }

impressao() { openssl x509 -in "$1" -noout -fingerprint -sha256; }

impressao_servida() {
    echo | openssl s_client -connect "localhost:${PORTA_TLS}" -servername "$DOMINIO" 2>/dev/null \
        | openssl x509 -noout -fingerprint -sha256 2>/dev/null || true
}

# Cria um ficheiro de teste na pasta de validação e confirma que o Nginx o entrega
validacao_visivel() {
    local nome="sige-teste-$$" pasta="${WEBROOT}/.well-known/acme-challenge" resposta
    mkdir -p "$pasta"
    printf 'ok-%s' "$nome" > "${pasta}/${nome}"
    resposta="$(curl -s --max-time 20 --connect-to "$1:${PORTA_HTTP}:localhost:${PORTA_HTTP}" \
        "http://$1:${PORTA_HTTP}/.well-known/acme-challenge/${nome}" || true)"
    rm -f "${pasta}/${nome}"
    [ "$resposta" = "ok-${nome}" ]
}

# Certificados do acme.sh que copiam para a pasta do SIGEIMA: "<nome> <ecc|rsa> <ficheiro .conf>"
instalados_em_certs() {
    local conf pasta nome tipo
    for conf in "$ACME_HOME"/*/*.conf; do
        [ -f "$conf" ] || continue
        grep -qF "Le_RealFullChainPath='${CERTS}/fullchain.pem'" "$conf" || continue
        pasta="$(basename "$(dirname "$conf")")"
        nome="${pasta%_ecc}"
        tipo=rsa; [ "$pasta" = "$nome" ] || tipo=ecc
        printf '%s %s %s\n' "$nome" "$tipo" "$conf"
    done
}

# Vários certificados a copiar para o mesmo sítio substituem-se uns aos outros: fica só o indicado
retirar_outros() {
    local manter="$1" nome tipo conf
    while read -r nome tipo conf; do
        [ -n "$nome" ] || continue
        [ "${nome} ${tipo}" = "$manter" ] && continue
        if [ "$tipo" = ecc ]; then "$ACME" --remove -d "$nome" --ecc >/dev/null; else "$ACME" --remove -d "$nome" >/dev/null; fi
        dizer "Retirado da renovação um certificado antigo que escrevia na mesma pasta (${tipo})."
    done <<< "$(instalados_em_certs)"
}

definir() { # definir <ficheiro .conf> <chave> <valor>
    if grep -q "^$2=" "$1"; then sed -i "s|^$2=.*|$2='$3'|" "$1"; else printf "%s='%s'\n" "$2" "$3" >> "$1"; fi
}

estado() {
    [ -f "${CERTS}/fullchain.pem" ] || falhar "Não há certificado em ${CERTS}."
    openssl x509 -in "${CERTS}/fullchain.pem" -noout -issuer -enddate
    if validacao_visivel "$DOMINIO"; then dizer "Pasta de validação: visível."; else dizer "Pasta de validação: NÃO visível."; fi
    local total=0 errados=0 nome tipo conf
    while read -r nome tipo conf; do
        [ -n "$nome" ] || continue
        total=$((total + 1))
        grep -qF "Le_Webroot='${WEBROOT}'" "$conf" || errados=$((errados + 1))
    done <<< "$(instalados_em_certs)"
    dizer "Certificados que escrevem na pasta do SIGEIMA: ${total} (com a pasta de validação errada: ${errados})."
    if [ "$total" = 1 ] && [ "$errados" = 0 ]; then
        dizer "Renovação automática: configurada."
    else
        dizer "Renovação automática: PRECISA DE CORRECÇÃO."
    fi
}

nomes_do_certificado() { # o domínio antigo só entra se a sua validação chegar a este servidor
    local nomes="-d ${DOMINIO} -d ${DOMINIO_NOVO}"
    if validacao_publica "$DOMINIO_ANTIGO"; then nomes="${nomes} -d ${DOMINIO_ANTIGO}"; fi
    printf '%s' "$nomes"
}

validacao_publica() {
    local nome="sige-publico-$$" pasta="${WEBROOT}/.well-known/acme-challenge" resposta
    mkdir -p "$pasta"
    printf 'ok-%s' "$nome" > "${pasta}/${nome}"
    resposta="$(curl -s --max-time 20 "http://$1:${PORTA_HTTP}/.well-known/acme-challenge/${nome}" || true)"
    rm -f "${pasta}/${nome}"
    [ "$resposta" = "ok-${nome}" ]
}

corrigir_renovacao() {
    local pasta="${ACME_HOME}/${DOMINIO}_ecc" conf
    conf="${pasta}/${DOMINIO}.conf"
    [ -f "$conf" ] || falhar "Não encontrei o certificado actual do acme.sh (depois de uma troca não é preciso)."
    validacao_visivel "$DOMINIO" || falhar "O Nginx não entrega a pasta de validação. Nada foi alterado."
    # Só se continua se o certificado guardado for o que está em uso (a instalação copia-o para a pasta)
    [ "$(impressao "${pasta}/fullchain.cer")" = "$(impressao "${CERTS}/fullchain.pem")" ] \
        || falhar "O certificado guardado não é o que está em uso. Nada foi alterado."
    cp -p "$conf" "${conf}.copia-$(date +%Y%m%d%H%M%S)"
    local antigo=""
    if validacao_publica "$DOMINIO_ANTIGO"; then antigo="$DOMINIO_ANTIGO"; fi
    definir "$conf" Le_Webroot "$WEBROOT"
    # Na próxima renovação o certificado leva apenas os domínios oficiais
    definir "$conf" Le_Alt "${DOMINIO_NOVO}${antigo:+,${antigo}}"
    "$ACME" --install-cert -d "$DOMINIO" --ecc --key-file "${CERTS}/privkey.pem" \
        --fullchain-file "${CERTS}/fullchain.pem" --reloadcmd "$RECARREGAR"
    retirar_outros "${DOMINIO} ecc"
    estado
}

verificar_novo() { # verificar_novo <cadeia> <chave>
    local cadeia="$1" chave="$2" nomes topo
    [ -s "$cadeia" ] && [ -s "$chave" ] || falhar "O certificado novo não foi criado."
    nomes="$(openssl x509 -in "$cadeia" -noout -ext subjectAltName)"
    grep -qE "DNS:${DOMINIO}(,|[[:space:]]|$)" <<< "$nomes" || falhar "O certificado novo não inclui ${DOMINIO}."
    [ "$(openssl x509 -in "$cadeia" -noout -pubkey)" = "$(openssl pkey -in "$chave" -pubout)" ] \
        || falhar "A chave não corresponde ao certificado novo."
    topo="$(openssl crl2pkcs7 -nocrl -certfile "$cadeia" | openssl pkcs7 -print_certs -noout | grep '^issuer' | tail -n 1)"
    grep -qF "$RAIZ_COMPATIVEL" <<< "$topo" \
        || falhar "A cadeia não termina em «${RAIZ_COMPATIVEL}»: não serviria o Android 5.0."
    openssl verify -CAfile "$AUTORIDADES" -untrusted "$cadeia" "$cadeia" >/dev/null \
        || falhar "A cadeia do certificado novo não é válida."
}

trocar() {
    validacao_visivel "$DOMINIO" || falhar "O Nginx não entrega a pasta de validação. Nada foi alterado."
    if ! grep -rqs 'ACCOUNT_URL\|Le_OrderFinalize\|ACCOUNT_THUMBPRINT' "${ACME_HOME}/ca/dv.acme-v02.api.pki.goog" 2>/dev/null; then
        local kid hmac
        dizer "Conta Google Trust Services (gcloud publicca external-account-keys create):"
        read -r -p "keyId: " kid
        read -r -s -p "b64MacKey (não aparece no ecrã): " hmac; echo
        [ -n "$kid" ] && [ -n "$hmac" ] || falhar "Faltam os dois valores. Nada foi alterado."
        "$ACME" --register-account --server google --eab-kid "$kid" --eab-hmac-key "$hmac"
    fi

    local nomes
    nomes="$(nomes_do_certificado)"
    # RSA 2048: o mais compatível com telemóveis antigos
    # shellcheck disable=SC2086
    "$ACME" --issue --server google $nomes -w "$WEBROOT" --keylength 2048 --force

    local pasta="${ACME_HOME}/${DOMINIO}"
    verificar_novo "${pasta}/fullchain.cer" "${pasta}/${DOMINIO}.key"

    local copia
    copia="${CERTS}/copia-$(date +%Y%m%d%H%M%S)"
    mkdir -p "$copia"
    cp -p "${CERTS}/fullchain.pem" "${CERTS}/privkey.pem" "$copia/"

    local instalado=true
    "$ACME" --install-cert -d "$DOMINIO" --key-file "${CERTS}/privkey.pem" \
        --fullchain-file "${CERTS}/fullchain.pem" --reloadcmd "$RECARREGAR" || instalado=false

    local saude="000" tentativa
    if [ "$instalado" = true ]; then
        for tentativa in 1 2 3 4 5 6; do
            sleep 2
            [ "$(impressao_servida)" = "$(impressao "${pasta}/fullchain.cer")" ] || continue
            saude="$(curl -s --max-time 20 -o /dev/null -w '%{http_code}' --cacert "$AUTORIDADES" \
                --connect-to "${DOMINIO}:${PORTA_TLS}:localhost:${PORTA_TLS}" "https://${DOMINIO}:${PORTA_TLS}/health/" || true)"
            [ "$saude" = 200 ] && break
        done
    fi

    if [ "$saude" != 200 ]; then
        cp -p "${copia}/fullchain.pem" "${copia}/privkey.pem" "$CERTS/"
        "$ACME" --remove -d "$DOMINIO" >/dev/null || true
        $RECARREGAR || true
        falhar "O certificado novo não passou a verificação. Foi reposto o anterior (cópia em ${copia})."
    fi

    retirar_outros "${DOMINIO} rsa"
    dizer "Troca concluída. Cópia do certificado anterior: ${copia}"
    estado
}

case "${1:-}" in
    estado) estado ;;
    corrigir-renovacao) corrigir_renovacao ;;
    trocar) trocar ;;
    *) dizer "Uso: bash scripts/certificado-sige.sh estado | corrigir-renovacao | trocar"; exit 2 ;;
esac
