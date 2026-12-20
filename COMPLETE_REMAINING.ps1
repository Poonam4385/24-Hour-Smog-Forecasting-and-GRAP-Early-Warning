param([switch]$Warehouse,[switch]$Tune,[switch]$DockerWarehouse)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Invoke-Checked { param([string]$Exe,[string[]]$Arguments)
  & $Exe @Arguments
  if ($LASTEXITCODE -ne 0) { throw "$Exe failed with exit code $LASTEXITCODE" }
}
if (!(Test-Path '.venv\Scripts\python.exe')) {
  if (Get-Command py -ErrorAction SilentlyContinue) { Invoke-Checked 'py' @('-3','-m','venv','.venv') }
  else { Invoke-Checked 'python' @('-m','venv','.venv') }
}
$py = Join-Path $PWD '.venv\Scripts\python.exe'
Invoke-Checked $py @('-m','pip','install','-r','requirements_quick.txt','optuna','psycopg[binary]')
$env:PYTHONPATH = Join-Path $PWD 'src'
New-Item -ItemType Directory -Force reports\evidence | Out-Null
& $py -m pytest -q 2>&1 | Tee-Object reports\evidence\pytest.txt
if ($LASTEXITCODE -ne 0) { throw 'Unit tests failed; see reports/evidence/pytest.txt.' }
# Reuse the previous successful pipeline data; only regenerate if required.
if (!(Test-Path 'data\processed\forecasts.parquet') -or !(Test-Path 'data\processed\features_0.parquet') -or !(Test-Path 'data\processed\clean_0.parquet')) {
  Invoke-Checked $py @('quick_run.py','--max-train-rows','80000')
  Invoke-Checked $py @('scripts/finalize.py')
}
$extra = @('scripts/extra_evidence.py'); if ($Tune) { $extra += '--tune' }
Invoke-Checked $py $extra
Invoke-Checked $py @('scripts/pr_auc_ci.py')
Invoke-Checked $py @('scripts/make_bi_data.py')
if ($DockerWarehouse) {
  # Opt-in local throwaway DB, bound to localhost only. Unique name and random password.
  if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker Desktop is required for -DockerWarehouse.' }
  $container = 'lt-smog-' + (Get-Date -Format 'yyyyMMddHHmmss')
  $password = [guid]::NewGuid().ToString('N')
  Invoke-Checked 'docker' @('run','-d','--name',$container,'-e',"POSTGRES_PASSWORD=$password",'-e','POSTGRES_DB=aq_warehouse','-p','127.0.0.1::5432','postgres:16')
  $port = (& docker port $container '5432/tcp').Split(':')[-1].Trim()
  if (!$port) { throw 'Docker PostgreSQL port not found.' }
  $ready = $false
  for ($i=0; $i -lt 60; $i++) {
    & docker exec $container pg_isready -U postgres -d aq_warehouse 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $ready=$true; break }
    Start-Sleep -Seconds 2
  }
  if (!$ready) { throw 'PostgreSQL container did not become ready.' }
  $env:AQ_DB_URL = "postgresql://postgres:${password}@127.0.0.1:${port}/aq_warehouse"
  Write-Host "Local PostgreSQL container: $container. Stop it after reviewing evidence with docker stop $container."
  $Warehouse=$true
}
if ($Warehouse) {
  if (!(Test-Path 'data\raw\station_hour.csv')) { throw 'Raw CSVs missing. Run RUN_WINDOWS.bat first.' }
  if (!$env:AQ_DB_URL) { throw 'Set AQ_DB_URL to the connection string of a NEW empty PostgreSQL database before using -Warehouse.' }
  Invoke-Checked $py @('scripts/warehouse.py','--initialize-empty-db')
}
Write-Host 'Completed local steps. Review reports/evidence, dashboard/POWER_BI_QUICK_STEPS.md and FINAL_REVIEW.md.'
Start-Process 'dashboard\ICCC_Monitor.html'
