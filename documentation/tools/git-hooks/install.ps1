# AGENCYOS pre-lifecycle commit gate installer (Windows / PowerShell)
# REQ-3430-007
# Sentinel: # AGENCYOS-LIFECYCLE-HOOK v1
$ErrorActionPreference = 'Stop'

$repoRoot = (& git rev-parse --show-toplevel).Trim()
if (-not $repoRoot) {
    Write-Error "install.ps1: not inside a git repository"
    exit 1
}

$hookDir = Join-Path $repoRoot '.git/hooks'
$hookPath = Join-Path $hookDir 'commit-msg'
$sentinel = '# AGENCYOS-LIFECYCLE-HOOK v1'

if (-not (Test-Path $hookDir)) {
    New-Item -ItemType Directory -Path $hookDir -Force | Out-Null
}

if (Test-Path $hookPath) {
    $existing = Get-Content $hookPath -Raw -ErrorAction SilentlyContinue
    if ($existing -and $existing.Contains($sentinel)) {
        Write-Host "AGENCYOS lifecycle hook already installed at .git/hooks/commit-msg"
        exit 0
    }
    $stamp = Get-Date -Format 'yyyyMMddHHmmss'
    $backup = "$hookPath.bak.$stamp"
    Copy-Item $hookPath $backup -Force
    Write-Warning "Existing commit-msg backed up to $backup"
}

$shim = @"
#!/bin/sh
$sentinel
# Shim: delegates to tools/git-hooks/pre_commit_lifecycle.py
REPO_ROOT="`$(git rev-parse --show-toplevel)"
exec python "`$REPO_ROOT/tools/git-hooks/pre_commit_lifecycle.py" "`$@"
"@

Set-Content -Path $hookPath -Value $shim -Encoding ASCII -NoNewline
Write-Host "AGENCYOS lifecycle hook installed at .git/hooks/commit-msg"
