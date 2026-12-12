# Apply an approved <slug>-placement.json to <Name>.kicad_pcb using KiCad 9's native pcbnew,
# then export DRC, Top/Bottom SVGs, and pos.csv into <Project>\out\.
#
#   powershell -ExecutionPolicy Bypass -File apply_placement.ps1 -Project "C:\path\to\MyBoard" -Plan "myboard-placement.json"
param(
  [Parameter(Mandatory=$true)][string]$Project,
  [Parameter(Mandatory=$true)][string]$Plan,
  [string]$Name = (Split-Path $Project -Leaf),
  [switch]$KeepOutline,
  [switch]$Force
)
$kicadBin = @("$env:ProgramFiles\KiCad\9.0\bin", "${env:ProgramFiles(x86)}\KiCad\9.0\bin") |
  Where-Object { Test-Path (Join-Path $_ "kicad-cli.exe") } | Select-Object -First 1
if (-not $kicadBin) { Write-Error "KiCad 9 bin folder not found"; exit 1 }
$kpy = Join-Path $kicadBin "python.exe"
$cli = Join-Path $kicadBin "kicad-cli.exe"
$pcb = Join-Path $Project "$Name.kicad_pcb"
$planPath = if (Test-Path $Plan) { $Plan } else { Join-Path $Project $Plan }

$applier = @(
  (Join-Path $PSScriptRoot "apply_pcbnew.py"),
  (Join-Path $PSScriptRoot "..\apply_pcbnew.py")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $applier) { Write-Error "apply_pcbnew.py not found"; exit 1 }

$argsList = @($applier, $planPath, $pcb)
if ($KeepOutline) { $argsList += "--keep-outline" }
if ($Force) { $argsList += "--force" }
& $kpy @argsList
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$out = Join-Path $Project "out"
New-Item -ItemType Directory -Force -Path $out | Out-Null
& $cli pcb drc --severity-all --format json --units mm -o (Join-Path $out "drc.json") $pcb
& $cli pcb drc --severity-all --units mm -o (Join-Path $out "drc.rpt") $pcb
& $cli pcb export svg --mode-single --layers "F.Cu,F.SilkS,F.CrtYd,F.Fab,Dwgs.User,Eco1.User,Edge.Cuts" --page-size-mode 2 -o (Join-Path $out "$Name-top.svg") $pcb
& $cli pcb export svg --mode-single --layers "B.Cu,B.SilkS,B.CrtYd,B.Fab,Edge.Cuts" --page-size-mode 2 -o (Join-Path $out "$Name-bottom.svg") $pcb
& $cli pcb export pos --format csv --units mm --side both -o (Join-Path $out "pos.csv") $pcb
Write-Host "Done -> $pcb and $out  (reopen PCB in KiCad 9 to inspect)"
