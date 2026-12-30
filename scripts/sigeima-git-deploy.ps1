<#
.SYNOPSIS
    SIGEIMA - Pipeline Completa: Git Commit, Git Push, Deploy Separado (API + Web) e Link 'sigeima'
#>
param(
    [Parameter(Position=0, Mandatory=$false)]
    [string]$Message = "chore: atualizacao e deploy automatico na vm",

    [Parameter(Mandatory=$false)]
    [string]$Branch = "chore/migracao-django-rest",

    [Parameter(Mandatory=$false)]
    [string]$VmIp = "sigeima.duckdns.org",

    [Parameter(Mandatory=$false)]
    [string]$VmUser = "root",

    [Parameter(Mandatory=$false)]
    [string]$KeyPath = "$env:USERPROFILE\.ssh\sige_vm_key",

    [Parameter(Mandatory=$false)]
    [switch]$OpenBrowser,

    # Ficheiros/pastas a comitar (recomendado quando outra sessao ou pessoa tambem esta a mexer na pasta).
    [Parameter(Mandatory=$false)]
    [string[]]$Paths,

    # Comita TUDO o que estiver alterado (o comportamento antigo de "git add ."), depois de o listar.
    [Parameter(Mandatory=$false)]
    [switch]$Todos
)

# "Continue": no PowerShell 5.1 o texto que git/ssh escrevem no stderr (avisos, progresso) seria tratado como erro fatal.
# O sucesso dos comandos nativos e verificado por $LASTEXITCODE.
$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "   SIGEIMA - PIPELINE: COMMIT, PUSH E DEPLOY SEPARADO NA VM        " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "  Ambiente: Producao | Branch: $Branch" -ForegroundColor Gray
Write-Host "  Mensagem: $Message" -ForegroundColor Gray
Write-Host ""

# 0. CODIFICACAO: bloqueia texto corrompido (mojibake: acentos UTF-8 lidos como ANSI) antes de comitar
Write-Host "[0/5] Verificando codificacao UTF-8 dos ficheiros..." -ForegroundColor Blue
python "$PSScriptRoot\corrigir_mojibake.py"
if ($LASTEXITCODE -ne 0) {
    Write-Host "  ERRO: ha texto com acentos corrompidos. Corrigir com: python scripts\corrigir_mojibake.py --corrigir" -ForegroundColor Red
    exit 1
}

# SINTESE DOS PORTAIS: nao se publica se um menu e a sintese divergirem (skill dashboard-portais).
$pySige = Join-Path $PSScriptRoot "..\backend\venv\Scripts\python.exe"
if (Test-Path $pySige) {
    Write-Host "  Verificando a Sintese dos portais..." -ForegroundColor Blue
    Push-Location (Join-Path $PSScriptRoot "..\backend")
    & $pySige -m pytest tests/test_sintese_portais.py tests/test_documentacao_actualizada.py -q
    $resultadoSintese = $LASTEXITCODE
    Pop-Location
    if ($resultadoSintese -ne 0) {
        Write-Host "  ERRO: Sintese dos portais ou documentacao desactualizada. Ver as skills dashboard-portais e material-portais" -ForegroundColor Red
        exit 1
    }
}

# 1. GIT COMMIT
Write-Host "[1/5] Verificando e comitando alteracoes locais..." -ForegroundColor Blue
# A pasta pode ser partilhada por varias sessoes: o que vai ser comitado e sempre mostrado, e so segue com
# -Paths (ficheiros escolhidos), com -Todos ou com confirmacao de quem esta ao teclado. Nunca por omissao.
$pendentes = @(git status --porcelain)
if ($Paths -and $Paths.Count -gt 0) {
    $dosPaths = @(git status --porcelain -- $Paths)
    Write-Host "  Vao ser comitados ($($dosPaths.Count)):" -ForegroundColor Gray
    $dosPaths | ForEach-Object { Write-Host "    $_" -ForegroundColor Gray }
    $fora = @($pendentes | Where-Object { $_ -notin $dosPaths })
    if ($fora.Count -gt 0) {
        Write-Host "  Ficam de fora (nao comitados): $($fora.Count)" -ForegroundColor Yellow
        $fora | ForEach-Object { Write-Host "    $_" -ForegroundColor Yellow }
    }
    if ($dosPaths.Count -gt 0) {
        git add -- $Paths
        git commit -m "$Message" -- $Paths
        if ($LASTEXITCODE -ne 0) { Write-Host "  ERRO: git commit falhou!" -ForegroundColor Red; exit $LASTEXITCODE }
        Write-Host "  OK: Alteracoes comitadas com sucesso!" -ForegroundColor Green
    } else {
        Write-Host "  AVISO: Nenhuma alteracao pendente nos ficheiros indicados." -ForegroundColor Yellow
    }
} elseif ($pendentes.Count -gt 0) {
    Write-Host "  Alteracoes pendentes na pasta ($($pendentes.Count)):" -ForegroundColor Yellow
    $pendentes | ForEach-Object { Write-Host "    $_" -ForegroundColor Yellow }
    $aoTeclado = [Environment]::UserInteractive -and -not [Console]::IsInputRedirected
    if (-not $Todos) {
        if (-not $aoTeclado) {
            Write-Host "  PARADO: nao comito ficheiros que talvez nao sejam seus (outra sessao pode estar a trabalhar na pasta)." -ForegroundColor Red
            Write-Host "          Indique os seus ficheiros:  -Paths 'caminho1','caminho2'   ou comite tudo de proposito:  -Todos" -ForegroundColor Red
            exit 2
        }
        $resp = Read-Host "  Comitar TODOS estes ficheiros? (s/N)"
        if ($resp -notmatch '^(s|sim|y|yes)$') { Write-Host "  Cancelado. Use -Paths para escolher ficheiros." -ForegroundColor Yellow; exit 2 }
    }
    git add .
    git commit -m "$Message"
    if ($LASTEXITCODE -ne 0) { Write-Host "  ERRO: git commit falhou!" -ForegroundColor Red; exit $LASTEXITCODE }
    Write-Host "  OK: Alteracoes comitadas com sucesso!" -ForegroundColor Green
} else {
    Write-Host "  AVISO: Nenhuma alteracao pendente para commit." -ForegroundColor Yellow
}

# 2. GIT PUSH
Write-Host "[2/5] Enviando alteracoes para o GitHub (git push)..." -ForegroundColor Blue
git push origin "$Branch"
if ($LASTEXITCODE -ne 0) { Write-Host "  ERRO: git push falhou!" -ForegroundColor Red; exit $LASTEXITCODE }
Write-Host "  OK: Push concluido com sucesso!" -ForegroundColor Green

# 3. DEPLOY SEPARADO NA VM
Write-Host "[3/5] Disparando deploy desacoplado na VM de producao..." -ForegroundColor Blue
$remoteCmd = "cd /var/www/sige && git fetch origin $Branch && git checkout $Branch && git reset --hard origin/$Branch && chmod +x scripts/*.sh && bash scripts/deploy-separated.sh $Branch"

ssh -i "$KeyPath" -o StrictHostKeyChecking=accept-new "${VmUser}@${VmIp}" "$remoteCmd"
if ($LASTEXITCODE -ne 0) {
    Write-Host "  ERRO: Falha durante o deploy na VM!" -ForegroundColor Red
    exit $LASTEXITCODE
}
Write-Host "  OK: Deploy separado concluido com sucesso na VM!" -ForegroundColor Green

# 4. CRIAR LINK PARA WEB CUJO NOME É 'sigeima' (HTTPS SEGURO DUCKDNS - IP OCULTO)
Write-Host "[4/5] Criando atalho/link seguro HTTPS para a Web cujo nome e 'sigeima' (sigeima.duckdns.org)..." -ForegroundColor Blue
$sslDomain = "sigeima.duckdns.org"
$webUrl = "https://${sslDomain}/"

$shortcutLines = @(
    "[InternetShortcut]",
    "URL=$webUrl",
    "IconIndex=0"
)

# A. Raiz do projeto
$localShortcut = "d:\SIGEIMA\sigeima.url"
Set-Content -Path $localShortcut -Value $shortcutLines -Encoding ASCII
Write-Host "  OK: Link web HTTPS criado no projeto: $localShortcut" -ForegroundColor Green

# B. Desktop
$desktopShortcut = "$env:USERPROFILE\Desktop\sigeima.url"
try {
    Set-Content -Path $desktopShortcut -Value $shortcutLines -Encoding ASCII
    Write-Host "  OK: Link web HTTPS criado no Desktop: $desktopShortcut" -ForegroundColor Green
} catch {
    Write-Host "  AVISO: Nao foi possivel gravar no Desktop." -ForegroundColor Yellow
}

# C. Script utilitário 'sigeima.cmd'
$cmdContent = "@start $webUrl"
Set-Content -Path "d:\SIGEIMA\sigeima.cmd" -Value $cmdContent -Encoding ASCII
Write-Host "  OK: Atalho CLI 'sigeima' criado (digite .\sigeima para abrir)" -ForegroundColor Green

# 5. RESUMO FINAL
Write-Host ""
Write-Host "================================================================" -ForegroundColor Green
Write-Host "   PIPELINE SIGEIMA CONCLUIDA COM SUCESSO (HTTPS SEGURO)!          " -ForegroundColor Green
Write-Host "================================================================" -ForegroundColor Green
Write-Host "  Link Web (sige): $webUrl" -ForegroundColor Cyan
Write-Host "  Link API HTTPS:  ${webUrl}api/v1/" -ForegroundColor Cyan
Write-Host "  Swagger Docs:    ${webUrl}api/docs/" -ForegroundColor Cyan
Write-Host ""

if ($OpenBrowser) {
    Start-Process $webUrl
}
