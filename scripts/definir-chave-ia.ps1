<#
.SYNOPSIS
  Activa a IA do SIGEIMA no servidor com uma chave GRATUITA (Google Gemini por omissão), sem mostrar nem guardar a chave neste computador.

.DESCRIPTION
  Pede a chave num campo escondido, envia-a ao servidor pelo SSH (entrada padrão, nunca na linha de comandos), grava-a no .env do
  servidor (permissões 600), reinicia o backend e confirma qual IA ficou activa.
  Chave gratuita do Google Gemini (sem cartão): https://aistudio.google.com/apikey  ("Create API key")
  Uso:     powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\definir-chave-ia.ps1
  Outros:  -Provedor groq | openrouter | anthropic (pago)      -Remover (desliga a IA)
  Assistente Virtual:  -Assistente  grava as chaves Claude Haiku (pago) e Gemini (gratuito) SÓ para o Assistente, sem tocar na IA das provas.
                       -Assistente -Remover  desliga só a IA do Assistente.
#>
param(
    [ValidateSet("gemini", "groq", "openrouter", "anthropic")][string]$Provedor = "gemini",
    [string]$VmIp = "sigeima.duckdns.org",
    [string]$VmUser = "root",
    [string]$KeyPath = "$env:USERPROFILE\.ssh\sige_vm_key",
    [string]$Pasta = "/var/www/sige",
    [switch]$Remover,
    [switch]$Assistente
)
$ErrorActionPreference = "Stop"

$variavel = @{ gemini = "GEMINI_API_KEY"; groq = "GROQ_API_KEY"; openrouter = "OPENROUTER_API_KEY"; anthropic = "ANTHROPIC_API_KEY" }[$Provedor]
$formato = @{ gemini = '^(AIza|AQ\.)[0-9A-Za-z_\-]{20,}$'; groq = '^gsk_[0-9A-Za-z]{20,}$'; openrouter = '^sk-or-[0-9A-Za-z_\-]{20,}$'; anthropic = '^sk-ant-[0-9A-Za-z_\-]{20,}$' }[$Provedor]
$gratis = @{ gemini = "GRATUITA (Google Gemini)"; groq = "GRATUITA (Groq)"; openrouter = "gratuita (OpenRouter, modelos :free)"; anthropic = "PAGA (Anthropic)" }[$Provedor]

function Invocar-Remoto([string]$comando, [string]$entrada = $null) {
    $args_ssh = @("-i", $KeyPath, "-o", "StrictHostKeyChecking=accept-new", "${VmUser}@${VmIp}", $comando)
    if ($null -ne $entrada) { $entrada | & ssh @args_ssh } else { & ssh @args_ssh }
    if ($LASTEXITCODE -ne 0) { throw "O servidor devolveu um erro (código $LASTEXITCODE)." }
}

if ($Assistente) {
    if ($Remover) {
        Invocar-Remoto "cd $Pasta && sed -i -e '/^SIGE_ASSISTENTE_IA/d' .env && docker compose up -d backend"
        Write-Host "A IA do Assistente ficou desligada. A IA das provas nao foi alterada." -ForegroundColor Yellow
        return
    }
    function Pedir-Chave([string]$nome, [string]$onde, [string]$formato) {
        Write-Host ""
        Write-Host "$nome  -  chave em $onde" -ForegroundColor Cyan
        $segura = Read-Host "Cola a chave $nome (nao aparece no ecra; Enter para saltar)" -AsSecureString
        $ponteiro = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($segura)
        try { $valor = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ponteiro).Trim() }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ponteiro) }
        if (-not $valor) { return "0" }
        if ($valor -notmatch $formato) { throw "Isso nao parece uma chave $nome valida (formato errado ou incompleta). Nada foi alterado." }
        return $valor
    }
    Write-Host "IA do Assistente Virtual. Limite: 30 perguntas por dia em todo o sistema."
    $claude = Pedir-Chave "Claude Haiku (PAGA, menos de 1 USD por mes)" "https://platform.claude.com (API Keys; define la um limite de gasto mensal)" '^sk-ant-[0-9A-Za-z_\-]{20,}$'
    $gemini = Pedir-Chave "Gemini (GRATUITA; a Google pode usar o texto)" "https://aistudio.google.com/apikey (Create API key, sem cartao)" '^(AIza|AQ\.)[0-9A-Za-z_\-]{20,}$'
    if ($claude -eq "0" -and $gemini -eq "0") { Write-Host "Nenhuma chave colada. Nada foi alterado." -ForegroundColor Yellow; return }
    # As chaves seguem pela entrada padrao do SSH; o tr tira o BOM e o CR que o PowerShell 5.1 acrescenta.
    # Saltada = "0": a linha que ja existir no .env do servidor fica como esta.
    $gravar = "read -r C; read -r G; C=`$(printf %s `$C | tr -cd 'A-Za-z0-9_.-'); G=`$(printf %s `$G | tr -cd 'A-Za-z0-9_.-'); cd $Pasta && touch .env"
    foreach ($par in @(@('C', 'CLAUDE'), @('G', 'GEMINI'))) {
        $v = '$' + $par[0]; $nomeVar = "SIGE_ASSISTENTE_IA_CHAVE_" + $par[1]
        $gravar += " && if [ `${#$($par[0])} -gt 10 ]; then sed -i -e '/^$nomeVar=/d' .env && printf '\n$nomeVar=%s\n' $v >> .env; fi"
    }
    $gravar += " && chmod 600 .env && docker compose up -d backend"
    Invocar-Remoto $gravar "$claude`n$gemini"
    $claude = $null; $gemini = $null
    Start-Sleep -Seconds 20
    Write-Host "A confirmar no servidor (uma pergunta de teste a cada IA)..." -ForegroundColor Cyan
    Invocar-Remoto "cd $Pasta && docker compose exec -T backend python manage.py testar_ia_assistente < /dev/null"
    Write-Host "Escolha qual usar e quais ficam disponiveis: https://sigeima.duckdns.org/ > Relatorio do Assistente." -ForegroundColor Green
    return
}
if ($Remover) {
    Invocar-Remoto "cd $Pasta && sed -i -e '/^GEMINI_API_KEY=/d' -e '/^GROQ_API_KEY=/d' -e '/^OPENROUTER_API_KEY=/d' -e '/^ANTHROPIC_API_KEY=/d' -e '/^SIGE_IA_PROVEDOR=/d' .env && docker compose up -d backend"
    Write-Host "Chaves removidas. A IA do SIGEIMA ficou desactivada." -ForegroundColor Yellow
    return
}

Write-Host "IA $gratis. Chave: " -NoNewline
if ($Provedor -eq "gemini") { Write-Host "https://aistudio.google.com/apikey (Create API key, sem cartão)" -ForegroundColor Cyan } else { Write-Host "a do teu painel $Provedor" }
$segura = Read-Host "Cola a chave (nao aparece no ecra)" -AsSecureString
$ponteiro = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($segura)
try { $chave = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ponteiro).Trim() }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ponteiro) }

if ($chave -notmatch $formato) {
    throw "Isso nao parece uma chave $Provedor valida (formato errado ou incompleta). Nada foi alterado."
}

# a chave segue pela entrada padrao do SSH: nao fica no historico nem na lista de processos
$remoto = "read -r K; K=`$(printf %s `"`$K`" | tr -cd 'A-Za-z0-9_.-'); cd $Pasta && touch .env && sed -i -e '/^${variavel}=/d' -e '/^SIGE_IA_PROVEDOR=/d' .env && printf '${variavel}=%s\nSIGE_IA_PROVEDOR=${Provedor}\n' ""`$K"" >> .env && chmod 600 .env && docker compose up -d backend"
Invocar-Remoto $remoto $chave
$chave = $null

Start-Sleep -Seconds 15
Write-Host "A confirmar no servidor..." -ForegroundColor Cyan
# o codigo segue pela entrada padrao: o PowerShell 5.1 perde as aspas de um argumento; o tr tira o BOM
$verificar = "from apps.escudo.services import ia_sigeima as i; print('IA do SIGEIMA:', i.provedor(), '| modelo:', i.modelo(), '| gratuito:', i.gratuito())"
Invocar-Remoto "tr -d '\357\273\277' | docker exec -i sige_backend python manage.py shell" $verificar
Write-Host "Pronto. O Guiao ja pode ser gerado em Selos e copias > Gerar > Com Guiao." -ForegroundColor Green
