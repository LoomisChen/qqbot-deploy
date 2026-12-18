<#
.SYNOPSIS
    Deploy the qqbot stack from this repo to the ECS instance.

.DESCRIPTION
    - uploads each file with remote_put.py (gzip + base64, chunked, md5 verified)
      because a single Cloud Assistant command has a hard size cap
    - optionally recreates the container and prints its logs

    Config is read from the private (git-ignored) qqbot\config\ directory:
      config\personas.json      -> /opt/qqbot-bot/personas.json
      config\personas\*.md      -> /opt/qqbot-bot/data/personas/
    Secrets stay in qqbot\bot\.env.group and are only uploaded with -IncludeEnvGroup.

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
$put = Join-Path $root "remote_put.py"

foreach ($p in @($python, $rc, $put)) {
    if (-not (Test-Path $p)) { throw "missing dependency: $p" }
}

# ---- resolve config sources (private, git-ignored) ----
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

$cards = @()
$cardsDir = Join-Path $configDir "personas"
if (Test-Path $cardsDir) {
    $cards = @(Get-ChildItem $cardsDir -Filter *.md -File)
}

# ---- build the upload list ----
$uploads = @(
    @{ local = (Join-Path $qqbot "bot\onebot_bot.py");            remote = "/opt/qqbot-bot/onebot_bot.py";            mode = "644" },
    @{ local = $personasPath;                                     remote = "/opt/qqbot-bot/personas.json";            mode = "644" },
    @{ local = (Join-Path $qqbot "bot\docker-compose.group.yml"); remote = "/opt/qqbot-bot/docker-compose.group.yml"; mode = "644" },
    @{ local = (Join-Path $qqbot "waylay\docker-compose.yml");    remote = "/opt/qqbot-bot/docker-compose.waylay.yml"; mode = "644" }
)
$modulesDir = Join-Path $qqbot "bot\modules"
if (Test-Path $modulesDir) {
    foreach ($mod in @(Get-ChildItem $modulesDir -Filter *.py -File)) {
        $uploads += @{ local = $mod.FullName; remote = "/opt/qqbot-bot/modules/$($mod.Name)"; mode = "644" }
    }
}
foreach ($card in $cards) {
    $uploads += @{ local = $card.FullName; remote = "/opt/qqbot-bot/data/personas/$($card.Name)"; mode = "644" }
}
if ($IncludeEnvGroup) {
    $envGroup = Join-Path $qqbot "bot\.env.group"
    if (-not (Test-Path $envGroup)) { throw "no $envGroup - copy .env.group.example and fill it first" }
    $uploads += @{ local = $envGroup; remote = "/opt/qqbot-bot/.env.group"; mode = "600" }
}

$missing = @($uploads | Where-Object { -not (Test-Path $_.local) })
if ($missing.Count -gt 0) {
    throw ("missing local files: " + (($missing | ForEach-Object { $_.local }) -join ", "))
}

Write-Host ("==> files: " + $uploads.Count + " (personas: " + (Split-Path $personasPath -Leaf) + ", cards: " + $cards.Count + ")") -ForegroundColor Cyan

# ---- make sure remote dirs exist ----
& $python $rc --script-file (Join-Path $qqbot "remote\prepare-dirs.sh")
if ($LASTEXITCODE -ne 0) { throw "prepare-dirs failed" }

# ---- upload ----
foreach ($item in $uploads) {
    Write-Host ("--> " + $item.remote) -ForegroundColor Cyan
    & $python $put $item.local $item.remote --mode $item.mode
    if ($LASTEXITCODE -ne 0) { throw "upload failed: $($item.local)" }
}

# ---- restart ----
if (-not $NoRestart) {
    Write-Host "==> recreate container" -ForegroundColor Cyan
    & $python $rc --script-file (Join-Path $qqbot "remote\restart-group.sh")
    if ($LASTEXITCODE -ne 0) { throw "restart failed" }
}

Write-Host "==> done" -ForegroundColor Green
