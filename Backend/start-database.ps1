$pgCtl = 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe'
$dataDir = Join-Path $PSScriptRoot 'local-postgres'
$logFile = Join-Path $PSScriptRoot 'postgres.log'
& $pgCtl -D $dataDir status 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Host 'SmartMaint PostgreSQL is already running on port 5433.'; exit 0 }
& $pgCtl -D $dataDir -l $logFile -o '-p 5433 -h 127.0.0.1' start
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
