# Hybrid KiCad 9 + FreeRouting autorouter + route_check + KiCad 9 DRC & SVG export.
#   powershell -ExecutionPolicy Bypass -File autoroute.ps1 -Project "C:\path\to\MyBoard" [-Jar "C:\tools\freerouting\freerouting.jar"]
param(
  [Parameter(Mandatory=$true)][string]$Project,
  [string]$Name = (Split-Path $Project -Leaf),
  [string]$Jar = "",
  [int]$MaxPasses = 20,
  [switch]$AllowUnroutedCritical,
  [switch]$PolishOnly,
  [switch]$ExportOnly
)
$kicadBin = @("$env:ProgramFiles\KiCad\9.0\bin", "${env:ProgramFiles(x86)}\KiCad\9.0\bin") |
  Where-Object { Test-Path (Join-Path $_ "kicad-cli.exe") } | Select-Object -First 1
if (-not $kicadBin) { Write-Error "KiCad 9 bin folder not found"; exit 1 }
$kpy = Join-Path $kicadBin "python.exe"
$cli = Join-Path $kicadBin "kicad-cli.exe"
$pcb = Join-Path $Project "$Name.kicad_pcb"

$router = @(
  (Join-Path $PSScriptRoot "autoroute_freerouting.py"),
  (Join-Path $PSScriptRoot "..\autoroute_freerouting.py")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
$checker = @(
  (Join-Path $PSScriptRoot "route_check.py"),
  (Join-Path $PSScriptRoot "..\route_check.py")
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$placementJson = Get-ChildItem -Path $Project -Filter "*-placement.json" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName

$rArgs = @($router, $pcb, "--max-passes", $MaxPasses)
if ($Jar) { $rArgs += @("--jar", $Jar) }
if ($placementJson) { $rArgs += @("--placement", $placementJson) }
if ($AllowUnroutedCritical) { $rArgs += "--allow-unrouted-critical" }
if ($PolishOnly) { $rArgs += "--polish-only" }
if ($ExportOnly) { $rArgs += "--export-only" }

& $kpy @rArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$out = Join-Path $Project "out"
New-Item -ItemType Directory -Force -Path $out | Out-Null
if ($checker -and -not $ExportOnly) {
  & $kpy $checker $pcb --json (Join-Path $out "route_check.json")
}
if (-not $ExportOnly) {
  & $cli pcb drc --severity-all --format json --units mm -o (Join-Path $out "drc.json") $pcb
  & $cli pcb drc --severity-all --units mm -o (Join-Path $out "drc.rpt") $pcb
  & $cli pcb export svg --mode-single --layers "F.Cu,F.SilkS,F.CrtYd,F.Fab,Edge.Cuts" --page-size-mode 2 -o (Join-Path $out "$Name-top.svg") $pcb
  & $cli pcb export svg --mode-single --layers "B.Cu,B.SilkS,B.CrtYd,B.Fab,Edge.Cuts" --page-size-mode 2 -o (Join-Path $out "$Name-bottom.svg") $pcb
}
Write-Host "Done -> $pcb and $out"
