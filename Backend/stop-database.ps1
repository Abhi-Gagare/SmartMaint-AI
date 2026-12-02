$pgCtl = 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe'
$dataDir = Join-Path $PSScriptRoot 'local-postgres'
& $pgCtl -D $dataDir stop -m fast
