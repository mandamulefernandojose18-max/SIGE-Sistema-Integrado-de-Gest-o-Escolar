# Muda o nome da pasta do projecto de D:\SIGE para D:\SIGEIMA.
# Correr UMA vez, numa janela do PowerShell, depois de fechar o Claude, o VS Code e os terminais abertos na pasta:
#     powershell -ExecutionPolicy Bypass -File D:\SIGE\scripts\renomear-pasta.ps1
$ErrorActionPreference = 'Stop'
$antiga = 'D:\SIGE'
$nova = 'D:\SIGEIMA'

if (-not (Test-Path $antiga)) { Write-Host "Nao existe $antiga. Nada a fazer." -ForegroundColor Yellow; exit 0 }
if (Test-Path $nova) { Write-Host "Ja existe $nova. Nada foi alterado." -ForegroundColor Red; exit 1 }
Set-Location 'D:\'

try { Rename-Item -LiteralPath $antiga -NewName 'SIGEIMA' }
catch {
    Write-Host "Nao foi possivel mudar o nome: ha um programa a usar a pasta. Feche o Claude, o VS Code e os terminais e repita." -ForegroundColor Red
    exit 1
}
Write-Host "Pasta renomeada para $nova" -ForegroundColor Green

# Copias de trabalho do git (worktrees) guardam o caminho completo
Set-Location $nova
$copias = @(Get-ChildItem "$nova\.claude\worktrees" -Directory -ErrorAction SilentlyContinue | ForEach-Object FullName)
if (Test-Path 'D:\SIGE.worktrees') { $copias += @(Get-ChildItem 'D:\SIGE.worktrees' -Directory | ForEach-Object FullName) }
git worktree repair @copias

# O ambiente virtual do Python tambem guarda o caminho
foreach ($f in 'activate', 'activate.bat') {
    $p = "$nova\backend\venv\Scripts\$f"
    if (Test-Path $p) {
        $t = [IO.File]::ReadAllText($p)
        [IO.File]::WriteAllText($p, $t.Replace('D:\SIGE\', 'D:\SIGEIMA\').Replace('d:\SIGE\', 'd:\SIGEIMA\'))
    }
}
& "$nova\backend\venv\Scripts\python.exe" -m pip install --quiet --force-reinstall --no-deps pytest pip

# Memoria e historico do Claude Code (ficam guardados pelo caminho da pasta): copiados, o original mantem-se
$base = "$env:USERPROFILE\.claude\projects"
if ((Test-Path "$base\D--SIGE") -and -not (Test-Path "$base\D--SIGEIMA")) {
    Copy-Item -Recurse "$base\D--SIGE" "$base\D--SIGEIMA"
    Write-Host "Memoria do Claude copiada." -ForegroundColor Green
}

# Atalhos no Ambiente de Trabalho
$desktop = [Environment]::GetFolderPath('Desktop')
Set-Content "$desktop\sigeima.url" '[InternetShortcut]', 'URL=https://sigeima.duckdns.org/', 'IconIndex=0' -Encoding ASCII
if (Test-Path "$desktop\sige.url") { Remove-Item "$desktop\sige.url" }

Write-Host "Concluido. Abra o Claude e o VS Code em $nova." -ForegroundColor Green
