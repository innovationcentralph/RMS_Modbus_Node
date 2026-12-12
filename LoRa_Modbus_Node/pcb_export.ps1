# KiCad 9 PCB DRC + Top/Bottom SVGs + component position CSV, on the user's PC.
#   powershell -ExecutionPolicy Bypass -File pcb_export.ps1 -Project "C:\path\to\MyBoard"
# Outputs go to <Project>\out\ for Claude to read: drc.json, drc.rpt, <Name>-top.svg, <Name>-bottom.svg, pos.csv
param(
  [Parameter(Mandatory=$true)][string]$Project,
  [string]$Name = (Split-Path $Project -Leaf)
)
$cli = @("$env:ProgramFiles\KiCad\9.0\bin\kicad-cli.exe", "${env:ProgramFiles(x86)}\KiCad\9.0\bin\kicad-cli.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $cli) { $c = Get-Command kicad-cli -ErrorAction SilentlyContinue; if ($c) { $cli = $c.Source } }
if (-not $cli) { Write-Error "kicad-cli.exe not found (KiCad 9 bin folder)"; exit 1 }
$pcb = Join-Path $Project "$Name.kicad_pcb"
if (-not (Test-Path $pcb)) { Write-Error "$pcb not found"; exit 1 }
$out = Join-Path $Project "out"
New-Item -ItemType Directory -Force -Path $out | Out-Null
& $cli pcb drc --severity-all --format json --units mm -o (Join-Path $out "drc.json") $pcb
& $cli pcb drc --severity-all --units mm -o (Join-Path $out "drc.rpt") $pcb
& $cli pcb export svg --mode-single --layers "F.Cu,F.SilkS,F.CrtYd,F.Fab,Edge.Cuts" --page-size-mode 2 -o (Join-Path $out "$Name-top.svg") $pcb
& $cli pcb export svg --mode-single --layers "B.Cu,B.SilkS,B.CrtYd,B.Fab,Edge.Cuts" --page-size-mode 2 -o (Join-Path $out "$Name-bottom.svg") $pcb
& $cli pcb export pos --format csv --units mm --side both -o (Join-Path $out "pos.csv") $pcb
Write-Host "Done -> $out  (tell Claude it's done)"
