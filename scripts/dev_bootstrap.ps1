Param(
  [string]$PythonExe = "python"
)

$ErrorActionPreference = "Stop"
$venv = ".venv"

if (-Not (Test-Path $venv)) {
  Write-Host "[bootstrap] Creating venv"
  & $PythonExe -m venv $venv
}

# Activate
$activate = Join-Path $venv "Scripts/Activate.ps1"
. $activate

Write-Host "[bootstrap] Python: $(Get-Command python).Source"

Write-Host "[bootstrap] Editable install"
python -m pip install -e .

Write-Host "[bootstrap] Install playwright browsers (chromium)"
python -m playwright install chromium

Write-Host "[bootstrap] Done. Later activate with: . $activate"
