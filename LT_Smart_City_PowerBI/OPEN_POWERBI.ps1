$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Start-Process (Join-Path $PWD "LT_Smart_City.pbip")
Write-Host "In Power BI Desktop: Refresh, select Delhi and 2019-11-03, then File > Save As > Power BI Desktop file (.pbix)."
