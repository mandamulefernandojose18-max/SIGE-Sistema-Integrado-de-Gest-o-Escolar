#!/usr/bin/env bash
# Testa scripts/certificado-sige.sh numa pasta temporária: acme.sh, docker e Nginx são simulados.
# Não usa a rede, não toca em /var/www nem no certificado real.   Uso: bash testar-certificado-sige.sh <script>
set -euo pipefail
SCRIPT="$(readlink -f "${1:-$(dirname "$0")/certificado-sige.sh}")"
T="$(mktemp -d)"
PORTA=$((20000 + RANDOM % 20000))
DOMINIO=sigesaas.duckdns.org
trap 'kill "$(cat "$T/servidor.pid" 2>/dev/null)" 2>/dev/null || true; rm -rf "$T"' EXIT

P="$T/sige"; A="$T/acme"; B="$T/bin"
mkdir -p "$P/certs" "$P/frontend/dist" "$A" "$B" "$T/ca"
cd "$T/ca"

ca() { # ca <nome> <ficheiro>
    openssl req -x509 -newkey rsa:2048 -nodes -days 5 -subj "/CN=$1" -keyout "$2.key" -out "$2.crt" \
        -addext basicConstraints=critical,CA:TRUE >/dev/null 2>&1
}
folha() { # folha <ca> <ficheiro> <nomes>
    openssl req -newkey rsa:2048 -nodes -subj "/CN=$DOMINIO" -keyout "$2.key" -out "$2.csr" >/dev/null 2>&1
    openssl x509 -req -in "$2.csr" -CA "$1.crt" -CAkey "$1.key" -CAcreateserial -days 3 -out "$2.leaf" \
        -extfile <(printf 'subjectAltName=%s' "$3") >/dev/null 2>&1
    cat "$2.leaf" "$1.crt" > "$2.crt"
}
ca "GlobalSign Root CA" compativel
ca "Outra Raiz" outra
cat compativel.crt outra.crt > autoridades.pem
folha outra actual "DNS:$DOMINIO"
folha compativel novo "DNS:$DOMINIO"
folha outra sem_raiz "DNS:$DOMINIO"
folha compativel outro_nome "DNS:exemplo.test"

cat > "$B/docker" <<'EOF'
#!/usr/bin/env bash
# "nginx -s reload": volta a servir o que estiver na pasta de certificados
kill "$(cat "$T/servidor.pid" 2>/dev/null)" 2>/dev/null || true
sleep 0.3
cert="$P/certs/fullchain.pem"; key="$P/certs/privkey.pem"
[ "${SERVIDOR_PRESO:-}" = 1 ] && { cert="$T/ca/actual.crt"; key="$T/ca/actual.key"; }
nohup openssl s_server -accept "$PORTA" -cert "$cert" -key "$key" -quiet >/dev/null 2>&1 < /dev/null &
echo $! > "$T/servidor.pid"
sleep 0.5
EOF
cat > "$B/curl" <<'EOF'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  */health/) printf '200' ;;
  */acme-challenge/*) [ "${SEM_VALIDACAO:-}" = 1 ] && { printf 'nao'; exit 0; }
     case "$url" in *sigesass.*) exit 0 ;; esac
     cat "$P/frontend/dist/.well-known/acme-challenge/${url##*/}" ;;
esac
EOF
cat > "$A/acme.sh" <<'EOF'
#!/usr/bin/env bash
echo "$*" | sed 's/--eab-hmac-key [^ ]*/--eab-hmac-key OCULTO/' >> "$T/chamadas"
acao="$1"; shift
d=""; ecc=""; chave=""; cadeia=""; reload=""
while [ $# -gt 0 ]; do
  case "$1" in
    -d) [ -n "$d" ] || d="$2"; shift ;;
    --ecc) ecc=_ecc ;;
    --key-file) chave="$2"; shift ;;
    --fullchain-file) cadeia="$2"; shift ;;
    --reloadcmd) reload="$2"; shift ;;
  esac
  shift
done
dir="$A/$d$ecc"
case "$acao" in
  --issue) mkdir -p "$dir"; cp "$T/ca/$EMITIR.crt" "$dir/fullchain.cer"; cp "$T/ca/$EMITIR.key" "$dir/$d.key"; : > "$dir/$d.conf" ;;
  --install-cert) src="$dir/$d.key"; cp "$src" "$chave"; cp "$dir/fullchain.cer" "$cadeia"
     echo "Le_RealFullChainPath='$cadeia'" >> "$dir/$d.conf"; echo "Le_Webroot='$P/frontend/dist'" >> "$dir/$d.conf"; $reload ;;
  --remove) mv "$dir/$d.conf" "$dir/$d.conf.removed" ;;
esac
EOF
chmod +x "$B"/* "$A/acme.sh"
export T P A PORTA PATH="$B:$PATH"

preparar() { # repõe o cenário actual: três certificados a escrever na mesma pasta, pasta de validação errada
    rm -rf "$A"/*/ "$P/certs"/*; : > "$T/chamadas"
    cp actual.crt "$P/certs/fullchain.pem"; cp actual.key "$P/certs/privkey.pem"
    for n in "$DOMINIO" antigo.test outro.test; do
        mkdir -p "$A/${n}_ecc"
        printf "Le_Domain='%s'\nLe_Alt='a.test,b.test'\nLe_Webroot='%s/frontend'\nLe_RealFullChainPath='%s/certs/fullchain.pem'\n" \
            "$n" "$P" "$P" > "$A/${n}_ecc/$n.conf"
    done
    cp actual.crt "$A/${DOMINIO}_ecc/fullchain.cer"; cp actual.key "$A/${DOMINIO}_ecc/$DOMINIO.key"
    "$B/docker"
}
correr() {
    PROJECT_DIR="$P" ACME="$A/acme.sh" PORTA_TLS="$PORTA" AUTORIDADES="$T/ca/autoridades.pem" bash "$SCRIPT" "$@"
}
falhas=0
confirmar() { local nome="$1"; shift; if "$@"; then echo "ok   - $nome"; else echo "FALHA - $nome"; falhas=$((falhas + 1)); fi; }
igual() { cmp -s "$1" "$2"; }
quantos() { grep -ls "Le_RealFullChainPath=" "$A"/*/*.conf | wc -l; }

preparar
correr estado > saida
confirmar "o estado denuncia a renovação avariada" grep -q 'PRECISA DE CORREC' saida

preparar
correr corrigir-renovacao > saida 2>&1
confirmar "a correcção fica com um só certificado" [ "$(quantos)" -eq 1 ]
confirmar "a correcção aponta a pasta servida" grep -qF "Le_Webroot='$P/frontend/dist'" "$A/${DOMINIO}_ecc/$DOMINIO.conf"
confirmar "a correcção retira os outros nomes" grep -qF "Le_Alt='sigeima.duckdns.org'" "$A/${DOMINIO}_ecc/$DOMINIO.conf"
confirmar "a correcção mantém o certificado" igual actual.crt "$P/certs/fullchain.pem"
confirmar "o estado passa a configurado" grep -q 'Renovação automática: configurada' saida

preparar
confirmar "sem pasta de validação nada muda" bash -c '! SEM_VALIDACAO=1 PROJECT_DIR="$P" ACME="$A/acme.sh" bash "$0" corrigir-renovacao >/dev/null 2>&1' "$SCRIPT"
confirmar "(configuração intacta)" [ "$(quantos)" -eq 3 ]

preparar
printf 'kid\nsegredo-de-teste\n' | EMITIR=novo correr trocar > saida 2>&1 || true
confirmar "a troca instala o certificado novo" igual novo.crt "$P/certs/fullchain.pem"
confirmar "a troca deixa um só certificado a renovar" [ "$(quantos)" -eq 1 ]
confirmar "a troca guarda cópia do anterior" igual actual.crt "$(ls -d "$P"/certs/copia-*)/fullchain.pem"
confirmar "o domínio antigo sem validação fica de fora" bash -c '! grep -q "issue.*sigesass" "$T/chamadas"'
confirmar "o segredo não é escrito no ecrã" bash -c '! grep -q segredo-de-teste "$0"' saida

for caso in sem_raiz outro_nome; do
    preparar
    confirmar "certificado recusado ($caso)" bash -c '! printf "kid\nx\n" | EMITIR='"$caso"' PROJECT_DIR="$P" ACME="$A/acme.sh" AUTORIDADES="$T/ca/autoridades.pem" bash "$0" trocar >/dev/null 2>&1' "$SCRIPT"
    confirmar "(continua o anterior: $caso)" igual actual.crt "$P/certs/fullchain.pem"
done

preparar
printf 'kid\nx\n' | SERVIDOR_PRESO=1 EMITIR=novo correr trocar > saida 2>&1 && resultado=0 || resultado=$?
confirmar "servidor que não passa a usar o novo: falha" [ "$resultado" -ne 0 ]
confirmar "(recuo para o certificado anterior)" igual actual.crt "$P/certs/fullchain.pem"
confirmar "(chave anterior reposta)" igual actual.key "$P/certs/privkey.pem"
confirmar "(os outros certificados não são retirados)" [ "$(quantos)" -eq 3 ]

echo "falhas=$falhas"
[ "$falhas" -eq 0 ]
