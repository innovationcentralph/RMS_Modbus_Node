# Pull parts by LCSC number into the project's own library with easyeda2kicad.
# Runs on the user's Windows PC (EasyEDA is not reachable from Claude's workspace).
#
#   powershell -ExecutionPolicy Bypass -File fetch_parts.ps1 -Project "C:\path\to\MyBoard"
#
# Reads <Project>\parts.txt  (one LCSC number per line, '#' comments allowed:  C8304  # STM32F103CBT6)
# Writes <Project>\lib\<Name>.kicad_sym, <Name>.pretty\, <Name>.3dshapes\
# and logs results to <Project>\out\fetch_parts.log (Claude reads this).
param(
  [Parameter(Mandatory=$true)][string]$Project,
  [string]$Name = (Split-Path $Project -Leaf),
  [string]$PartsFile = (Join-Path $Project "parts.txt")
)
$ErrorActionPreference = "Continue"
$lib = Join-Path $Project "lib"
$out = Join-Path $Project "out"
New-Item -ItemType Directory -Force -Path $lib, $out | Out-Null
$log = Join-Path $out "fetch_parts.log"
"fetch_parts $(Get-Date -Format s)  project=$Project name=$Name" | Set-Content $log

if (-not (Get-Command easyeda2kicad -ErrorAction SilentlyContinue)) {
  Write-Host "easyeda2kicad not found - installing with pip..."
  python -m pip install --upgrade easyeda2kicad
  if (-not (Get-Command easyeda2kicad -ErrorAction SilentlyContinue)) {
    "ERROR easyeda2kicad missing; run: python -m pip install easyeda2kicad" | Add-Content $log
    Write-Error "easyeda2kicad is not on PATH. Install Python, then: python -m pip install easyeda2kicad"; exit 1
  }
}

# Corporate networks often inspect HTTPS with their own root certificate, which
# Windows trusts but Python's bundled list does not (CERTIFICATE_VERIFY_FAILED).
# pip-system-certs makes Python use the Windows certificate store; verification stays on.
$probe = & python -c "import requests; requests.get('https://easyeda.com', timeout=15); print('ok')" 2>&1 | Out-String
if ($probe -match "CERTIFICATE_VERIFY_FAILED") {
  Write-Host "HTTPS inspection detected - installing pip-system-certs so Python trusts the Windows certificate store..."
  "INFO   CERTIFICATE_VERIFY_FAILED on easyeda.com; installing pip-system-certs" | Add-Content $log
  python -m pip install --quiet --upgrade pip-system-certs
  $probe = & python -c "import requests; requests.get('https://easyeda.com', timeout=15); print('ok')" 2>&1 | Out-String
  if ($probe -notmatch "ok") {
    ("ERROR  still cannot reach easyeda.com: " + ($probe -replace "\s+", " ").Trim()) | Add-Content $log
    Write-Error "Python still can't verify easyeda.com. Ask IT for the proxy root certificate, or run from a non-corporate network."; exit 1
  }
}

$ids = Get-Content $PartsFile | ForEach-Object { ($_ -split '#')[0].Trim() } | Where-Object { $_ -match '^C\d+$' } | Select-Object -Unique
$base = Join-Path $lib $Name
$ok = 0; $bad = @()
foreach ($id in $ids) {
  $res = & easyeda2kicad --full --lcsc_id $id --output $base --project-relative --overwrite 2>&1 | Out-String
  if ($LASTEXITCODE -eq 0 -and $res -notmatch "\[ERROR\]") { $ok++; "OK     $id" | Add-Content $log }
  else { $bad += $id; ("FAILED $id  " + ($res -replace "\s+", " ").Trim()) | Add-Content $log }
}
"-- $ok fetched, $($bad.Count) failed: $($bad -join ', ')" | Add-Content $log
Get-Content $log | Select-Object -Last 3
Write-Host "Library: $base.kicad_sym  (tell Claude it's done)"
