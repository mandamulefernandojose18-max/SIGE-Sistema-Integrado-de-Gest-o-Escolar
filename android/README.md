# SIGEIMA — Aplicação móvel (Android e iPhone)

| Telemóvel | Como se usa | Custo |
| :--- | :--- | :--- |
| Android | Aplicação desta pasta, publicada na Google Play (*Trusted Web Activity*) | US$ 25, uma só vez |
| iPhone e iPad | Safari → Partilhar → «Adicionar ao ecrã principal» (aplicação instalável) | Nenhum |

Não há aplicação do SIGEIMA na App Store: a adesão ao programa da Apple (US$ 99 por ano) ultrapassa o limite de
US$ 6/mês do projecto, e a compilação para iOS exige um Mac.

As duas formas abrem `https://sigeima.duckdns.org/`, com o mesmo servidor, as mesmas contas e os mesmos dados.
Funcionam **apenas online**. As alterações ao SIGEIMA chegam pelo deploy normal; só é preciso enviar um novo pacote à
loja quando muda algo nesta pasta.

## Dados do pacote

- Identificador: `org.duckdns.sigeima.app` (**não pode mudar** depois da primeira publicação).
- Endereço inicial: `https://sigeima.duckdns.org/login?app=android`.
- `minSdk` 21 (Android 5.0), `targetSdk` 36 (Android 16). Sem permissões Android nem requisitos de equipamento.
- Requer um navegador no telemóvel (normalmente o Chrome).

## Compatibilidade

Nenhuma aplicação abrange todas as versões que já existiram. Os limites do SIGEIMA são:

| Telemóvel | Situação |
| :--- | :--- |
| Android 7.1.1 ou superior, com Chrome 80 ou superior | Suportado |
| Android 5.0 a 7.0 | Requer a troca do certificado do servidor (ver «Certificado do servidor»); com o actual (Let's Encrypt) o navegador pode recusar a ligação |
| Android 4.4 ou inferior | Não suportado (bibliotecas e Chrome sem actualizações) |
| iPhone e iPad com iOS/iPadOS 13.4 ou superior | Suportado; antes do iOS 14.5 podem aparecer diferenças de espaçamento |
| iOS anterior a 13.4 | Não suportado |

Os mínimos de navegador vêm da linguagem usada pelo painel; abaixo deles `js/pwa.js` mostra um aviso para
actualizar. A exportação de modelos Word feita no navegador pode falhar antes do Safari 16.4. Estes mínimos foram
deduzidos do código e das ferramentas, não testados em aparelhos antigos.

Dentro da aplicação Android o SIGEIMA esconde «Assinatura do Sistema» e o botão «Instalar aplicação»
(`frontend/js/pwa.js`, `frontend/css/pwa.css`, `navegarPara()` em `frontend/js/app.js`). A assinatura continua a
gerir-se no navegador.

## Certificado do servidor (Android 5.0 em diante)

O Google Trust Services é gratuito e a sua cadeia termina na «GlobalSign Root CA», que o Android 5.0 conhece. Essa
assinatura cruzada **termina em 28 de Janeiro de 2028**: antes dessa data é preciso rever a solução para Android 5 e 6.

1. Na [Google Cloud Shell](https://shell.cloud.google.com/) (no navegador), com a sua conta Google, criar um projecto
   e a chave de registo ([guia oficial](https://docs.cloud.google.com/certificate-manager/docs/public-ca-tutorial)):

   ```bash
   gcloud projects create ID_DO_PROJECTO
   gcloud config set project ID_DO_PROJECTO
   gcloud services enable publicca.googleapis.com
   gcloud publicca external-account-keys create
   ```

   Guardar o `keyId` e o `b64MacKey` (servem uma vez, durante 7 dias). Não os escrever em conversas nem no repositório.
2. No servidor, executar e colar os dois valores quando forem pedidos:

   ```bash
   cd /var/www/sige && bash scripts/certificado-sigeima.sh trocar
   ```

O script emite o certificado (RSA, só com os domínios oficiais), confirma a cadeia, guarda cópia do anterior, instala,
verifica o site e repõe o anterior se algo falhar. No fim fica um único certificado a renovar-se sozinho.

`bash scripts/certificado-sigeima.sh estado` mostra a situação sem alterar nada; `corrigir-renovacao` repara a renovação
automática mantendo a entidade actual. Testes: `bash scripts/testar-certificado-sigeima.sh` (tudo simulado).

## Construir

O pacote é construído no GitHub (**Actions → SIGEIMA — Aplicação Android**), sem instalar ferramentas Android no
computador. Corre em cada alteração desta pasta e pode ser iniciado à mão («Run workflow»). Resultados:

- `sigeima-android-teste`: ficheiro `.apk` para instalar num telemóvel de teste. Como é assinado com uma chave de
  teste, abre com a barra de endereço visível.
- `sigeima-android-loja-assinado` (ou `...-sem-assinatura`): ficheiro `.aab` para a Google Play.

## Publicar (passos do dono da conta)

1. Criar a chave de envio, uma única vez:

   ```powershell
   backend\venv\Scripts\python.exe android\criar_chave.py
   ```

2. No GitHub, criar os segredos `ANDROID_KEYSTORE_BASE64` e `ANDROID_KEYSTORE_PASSWORD`, e correr o fluxo
   «SIGEIMA — Aplicação Android». Guardar uma cópia de segurança da pasta `sigeima-android-chave` e da palavra-passe.
3. Criar a conta na [Play Console](https://play.google.com/console) e a aplicação «SIGEIMA»; activar a assinatura de
   aplicações do Google Play e enviar o `.aab` para um teste.
4. Em **Integridade da aplicação → Assinatura**, copiar a impressão digital SHA-256 e executar:

   ```powershell
   backend\venv\Scripts\python.exe android\gerar_assetlinks.py "IMPRESSAO_SHA256_DA_PLAY_CONSOLE"
   ```

   Publicar (commit e deploy). Sem este ficheiro a aplicação mostra a barra de endereço.
5. Conta pessoal: teste fechado com pelo menos 12 pessoas durante 14 dias seguidos antes da publicação.

## Ficha da loja

- Imagens: `loja/icone-512.png` e `loja/imagem-destaque-1024x500.png`. Faltam pelo menos duas capturas de ecrã de
  telemóvel, **sem nomes nem notas de pessoas reais**.
- Nome: SIGEIMA. Descrição curta: «Gestão escolar para Moçambique: notas, pautas, turmas e pagamentos.»
- Descrição completa:
  > O SIGEIMA é o Sistema Informático de Gestão Escolar Integrada e Monitoria Académica usado pelas escolas em Moçambique. Cada utilizador entra com a
  > conta atribuída pela sua escola e vê apenas o que o seu perfil permite: cadernetas e notas, pautas, turmas,
  > horários, calendário escolar, documentos e pagamentos. A aplicação precisa de ligação à internet.
- Política de privacidade: `https://sigeima.duckdns.org/privacidade.html`.
- Acesso para revisão: conta própria com poucas permissões e sem dados reais nem fictícios (apenas ecrãs vazios).
- Segurança dos dados, classificação de conteúdo e público-alvo: declarar as idades reais dos utilizadores
  (abaixo dos 13 anos aplicam-se as regras para famílias).

## Ficheiros

- `gerar_recursos.py`: ícones, imagem de arranque e imagens da loja, a partir de `frontend/img/logo-sigeima.png`.
- `criar_chave.py`: chave de envio, gravada fora do repositório.
- `gerar_assetlinks.py`: `frontend/.well-known/assetlinks.json`.
- Testes: `cd frontend && npm test` (`tests/android.test.js`).
