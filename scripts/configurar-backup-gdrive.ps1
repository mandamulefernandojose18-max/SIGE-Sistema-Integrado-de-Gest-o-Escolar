<#
.SYNOPSIS
    SIGEIMA - Configuracao unica do backup horario para o Google Drive (corre a partir do Windows).

.DESCRIPTION
    Abre uma sessao SSH interactiva na VM com um tunel (porta 53682) para que o Google confirme o acesso
    no SEU navegador. Depois corre scripts/configurar-backup-gdrive.sh na VM, que:
      - pede a autorizacao do Google Drive (so a pasta criada pelo backup: ambito drive.file);
      - cria a chave de cifra e MOSTRA-A UMA UNICA VEZ no seu terminal (guarde-a fora da VM);
      - testa, agenda o cron de hora em hora e faz o primeiro backup.

    Pre-requisito: o codigo com os scripts de backup ja estar na VM (git push + deploy).
    Corra este script num terminal SEU (nao por uma ferramenta automatica): a chave aparece no ecra.

.EXAMPLE
    .\scripts\configurar-backup-gdrive.ps1
    .\scripts\configurar-backup-gdrive.ps1 -Reautorizar
#>
param(
    [Parameter(Mandatory=$false)] [string]$VmIp = "sigeima.duckdns.org",
    [Parameter(Mandatory=$false)] [string]$VmUser = "root",
    [Parameter(Mandatory=$false)] [string]$KeyPath = "$env:USERPROFILE\.ssh\sige_vm_key",
    [Parameter(Mandatory=$false)] [switch]$Reautorizar
)

$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "   SIGEIMA - BACKUP HORARIO PARA O GOOGLE DRIVE (configuracao)      " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "  1) Vai aparecer um endereco http://localhost:53682/... - abra-o no navegador deste computador." -ForegroundColor Gray
Write-Host "  2) Entre na conta Google que vai guardar os backups e aceite SO o acesso aos ficheiros da aplicacao." -ForegroundColor Gray
Write-Host "  3) Guarde a CHAVE DE RECUPERACAO que aparece uma unica vez (gestor de palavras-passe / papel)." -ForegroundColor Gray
Write-Host ""

if (-not (Test-Path $KeyPath)) {
    Write-Host "  ERRO: chave SSH nao encontrada em $KeyPath" -ForegroundColor Red
    exit 1
}

$opcao = ""
if ($Reautorizar) { $opcao = " --reautorizar" }

ssh -t -i "$KeyPath" -o ServerAliveInterval=15 -L 53682:localhost:53682 "${VmUser}@${VmIp}" "cd /var/www/sige && bash scripts/configurar-backup-gdrive.sh$opcao"
if ($LASTEXITCODE -ne 0) {
    Write-Host "  ERRO: a configuracao nao foi concluida (codigo $LASTEXITCODE)." -ForegroundColor Red
    exit $LASTEXITCODE
}
Write-Host "  OK: backup horario configurado." -ForegroundColor Green
