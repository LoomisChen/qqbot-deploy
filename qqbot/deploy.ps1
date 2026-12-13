<#
.SYNOPSIS
    Deploy the qqbot stack from this repo to the ECS instance.

.DESCRIPTION
    - builds an upload script with qqbot/remote/gen_upload.py (gzip + base64)
    - runs it through rc.py (Alibaba Cloud Assistant, no SSH needed)
    - optionally recreates the container and prints its logs

    NOTE: keep this file ASCII-only. Windows PowerShell 5.1 reads BOM-less
    scripts as ANSI, so non-ASCII text here would break parsing.

.EXAMPLE
    powershell -File qqbot\deploy.ps1
    powershell -File qqbot\deploy.ps1 -NoRestart
    powershell -File qqbot\deploy.ps1 -IncludeEnvGroup
#>
param(
    [switch]$NoRestart,
    [switch]$IncludeEnvGroup
)

$ErrorActionPreference = "Stop"

$qqbot = $PSScriptRoot
$root = Split-Path -Parent $qqbot
$python = Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
$rc = Join-Path $root "rc.py"
$gen = Join-Path $qqbot "remote\gen_upload.py"

foreach ($p in @($python, $rc, $gen)) {
    if (-not (Test-Path $p)) { throw "missing dependency: $p" }
}

$configDir = Join-Path $qqbot "config"
$personasPath = Join-Path $configDir "personas.json"
if (-not (Test-Path $personasPath)) {
    $legacy = Join-Path $qqbot "bot\personas.json"
    if (Test-Path $legacy) {
        $personasPath = $legacy
        Write-Host "WARN: using legacy qqbot\bot\personas.json - move it to qqbot\config\personas.json" -ForegroundColor Yellow
    } else {
        throw "no personas.json found - copy qqbot\config.example to qqbot\config first"
    }
}

$manifest = @(
    @{ local = Join-Path $qqbot "bot\onebot_bot.py";            remote = "/opt/qqbot-bot/onebot_bot.py";            mode = "644" },
    @{ local = $personasPath;                                   remote = "/opt/qqbot-bot/personas.json";            mode = "644" },
    @{ local = Join-Path $qqbot "bot\docker-compose.group.yml"; remote = "/opt/qqbot-bot/docker-compose.group.yml"; mode = "644" },
    @{ local = Join-Path $qqbot "waylay\docker-compose.yml";    remote = "/opt/qqbot-bot/docker-compose.waylay.yml"; mode = "644" }
)

# persona cards: qqbot\config\personas\*.md -> /opt/qqbot-bot/data/personas/
$cards = @()
$cardsDir = Join-Path $configDir "personas"
if (Test-Path $cardsDir) {
    $cards = @(Get-ChildItem $cardsDir -Filter *.md -File)
    foreach ($card in $cards) {
        $manifest += @{ local = $card.FullName; remote = "/opt/qqbot-bot/data/personas/$($card.Name)"; mode = "644" }
    }
}
Write-Host ("==> personas: " + (Split-Path $personasPath -Leaf) + "; cards: " + $cards.Count) -ForegroundColor Cyan
if ($IncludeEnvGroup) {
    $envGroup = Join-Path $qqbot "bot\.env.group"
    if (-not (Test-Path $envGroup)) { throw "no $envGroup - copy .env.group.example and fill it first" }
    $manifest += @{ local = $envGroup; remote = "/opt/qqbot-bot/.env.group"; mode = "600" }
}

$missing = @($manifest | Where-Object { -not (Test-Path $_.local) })
if ($missing.Count -gt 0) {
    throw ("missing local files: " + (($missing | ForEach-Object { $_.local }) -join ", "))
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("qqbot-deploy-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null

$manifestPath = Join-Path $tmp "manifest.json"
$uploadPath = Join-Path $tmp "upload.sh"
[System.IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 4),
    (New-Object System.Text.UTF8Encoding($false)))

Write-Host "==> build upload script" -ForegroundColor Cyan
& $python $gen $manifestPath $uploadPath
if ($LASTEXITCODE -ne 0) { throw "gen_upload.py failed" }

Write-Host "==> upload to ECS" -ForegroundColor Cyan
& $python $rc --script-file $uploadPath
if ($LASTEXITCODE -ne 0) { throw "upload failed" }

if (-not $NoRestart) {
    Write-Host "==> recreate container" -ForegroundColor Cyan
    & $python $rc --script-file (Join-Path $qqbot "remote\restart-group.sh")
    if ($LASTEXITCODE -ne 0) { throw "restart failed" }
}

Remove-Item -Recurse -Force $tmp
Write-Host "==> done" -ForegroundColor Green
