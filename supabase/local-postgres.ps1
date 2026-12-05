param(
    [ValidateSet('start', 'stop', 'status')]
    [string]$Action = 'status'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pgCtl = Join-Path $repoRoot 'runtime\postgresql\pgsql\bin\pg_ctl.exe'
$dataDir = Join-Path $repoRoot 'runtime\postgres-data'
$logFile = Join-Path $repoRoot 'runtime\postgres.log'

if (!(Test-Path -LiteralPath $pgCtl) -or !(Test-Path -LiteralPath (Join-Path $dataDir 'PG_VERSION'))) {
    throw 'Portable PostgreSQL is not initialized. See supabase/README.md.'
}

switch ($Action) {
    'start' {
        & $pgCtl -D $dataDir status
        if ($LASTEXITCODE -eq 0) { exit 0 }
        & $pgCtl -D $dataDir -l $logFile -w start
    }
    'stop' { & $pgCtl -D $dataDir -m fast -w stop }
    'status' { & $pgCtl -D $dataDir status }
}
exit $LASTEXITCODE
