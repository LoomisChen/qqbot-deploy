<#
.SYNOPSIS
    Commit wrapper: run the privacy check first, then commit.

.DESCRIPTION
    Git hooks cannot run inside the DSH sandbox here (hooks go through MinGit's
    sh.exe, which is blocked from creating pipes: Win32 error 5). Use this wrapper
    instead on this machine:

        powershell -File tools\commit.ps1 -Message "feat: xxx"

    On a normal machine (no sandbox), enable the real hook instead:

        git config core.hooksPath .githooks

    NOTE: keep this file ASCII-only. Windows PowerShell 5.1 reads BOM-less
    scripts as ANSI, so non-ASCII text here breaks parsing.

.EXAMPLE
    powershell -File tools\commit.ps1 -Message "feat: add activity command"
    powershell -File tools\commit.ps1 -Message "chore: cleanup" -All
#>
param(
    [Parameter(Mandatory = $true)][string]$Message,
    [switch]$All,
    [string]$Python = "",
    [string]$GitExe = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$check = Join-Path $root "tools\privacy_check.py"

# locate git: local portable MinGit first, then PATH
$git = "git"
$localGit = Join-Path $root ".tools\mingit\cmd\git.exe"
if ($GitExe -and (Test-Path $GitExe)) { $git = $GitExe }
elseif ($env:GIT_EXE -and (Test-Path $env:GIT_EXE)) { $git = $env:GIT_EXE }
elseif (Test-Path $localGit) { $git = $localGit }

if (-not $Python) {
    $probe = Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
    if (Test-Path $probe) { $Python = $probe } else { $Python = "python" }
}

if ($All) { & $git -C $root add -A }

$env:GIT_EXE = $git
& $Python $check
if ($LASTEXITCODE -ne 0) {
    Write-Host "commit aborted: privacy check failed" -ForegroundColor Red
    exit 1
}

& $git -C $root commit -m $Message
exit $LASTEXITCODE
