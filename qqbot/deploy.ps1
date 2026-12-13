<#
.SYNOPSIS
    把本仓库里的 qqbot 代码部署到 ECS，并可选重启容器。

.DESCRIPTION
    - 用 qqbot/remote/gen_upload.py 生成 gzip+base64 的上传脚本
    - 用 rc.py 走阿里云云助手通道执行（不需要 SSH / 不需要保活连接）
    - -IncludeEnvGroup 才会覆盖线上 .env.group（默认不动，避免误覆盖密钥）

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
    if (-not (Test-Path $p)) { throw "找不到依赖：$p" }
}

$manifest = @(
    @{ local = Join-Path $qqbot "bot\onebot_bot.py";              remote = "/opt/qqbot-bot/onebot_bot.py";              mode = "644" },
    @{ local = Join-Path $qqbot "bot\personas.json";              remote = "/opt/qqbot-bot/personas.json";              mode = "644" },
    @{ local = Join-Path $qqbot "bot\docker-compose.group.yml";   remote = "/opt/qqbot-bot/docker-compose.group.yml";   mode = "644" },
    @{ local = Join-Path $qqbot "waylay\docker-compose.yml";      remote = "/opt/qqbot-bot/docker-compose.waylay.yml";  mode = "644" }
)
if ($IncludeEnvGroup) {
    $envGroup = Join-Path $qqbot "bot\.env.group"
    if (-not (Test-Path $envGroup)) { throw "没有 $envGroup，先复制 .env.group.example 并填值" }
    $manifest += @{ local = $envGroup; remote = "/opt/qqbot-bot/.env.group"; mode = "600" }
}

$missing = $manifest | Where-Object { -not (Test-Path $_.local) }
if ($missing) { throw ("缺少文件：" + (($missing | ForEach-Object { $_.local }) -join ", ")) }

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("qqbot-deploy-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
$manifestPath = Join-Path $tmp "manifest.json"
$uploadPath = Join-Path $tmp "upload.sh"

# JSON 用无 BOM UTF-8 写，避免 gen_upload.py 解析失败
$json = $manifest | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText($manifestPath, $json, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "==> 生成上传脚本" -ForegroundColor Cyan
& $python $gen $manifestPath $uploadPath
if ($LASTEXITCODE -ne 0) { throw "gen_upload.py 失败" }

Write-Host "==> 上传到 ECS" -ForegroundColor Cyan
& $python $rc --script-file $uploadPath
if ($LASTEXITCODE -ne 0) { throw "上传失败" }

if (-not $NoRestart) {
    Write-Host "==> 重建容器" -ForegroundColor Cyan
    & $python $rc --script-file (Join-Path $qqbot "remote\restart-group.sh")
    if ($LASTEXITCODE -ne 0) { throw "重启失败" }
}

Remove-Item -Recurse -Force $tmp
Write-Host "==> 完成" -ForegroundColor Green
