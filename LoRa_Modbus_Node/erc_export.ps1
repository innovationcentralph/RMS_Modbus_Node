# KiCad 9 ERC + PDF + netlist + BOM for a generated schematic, on the user's PC.
#   powershell -ExecutionPolicy Bypass -File erc_export.ps1 -Project "C:\path\to\MyBoard"
# Outputs go to <Project>\out\ for Claude to read: erc.json, erc.rpt, <Name>.pdf, <Name>.net, bom.csv
param(
  [Parameter(Mandatory=$true)][string]$Project,
  [string]$Name = (Split-Path $Project -Leaf)
)
$cli = @("$env:ProgramFiles\KiCad\9.0\bin\kicad-cli.exe", "${env:ProgramFiles(x86)}\KiCad\9.0\bin\kicad-cli.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $cli) { $c = Get-Command kicad-cli -ErrorAction SilentlyContinue; if ($c) { $cli = $c.Source } }
if (-not $cli) { Write-Error "kicad-cli.exe not found (KiCad 9 bin folder)"; exit 1 }
$sch = Join-Path $Project "$Name.kicad_sch"
$out = Join-Path $Project "out"
New-Item -ItemType Directory -Force -Path $out | Out-Null
& $cli sch erc --severity-all --format json --units mm -o (Join-Path $out "erc.json") $sch
& $cli sch erc --severity-all --units mm -o (Join-Path $out "erc.rpt") $sch
& $cli sch export pdf -o (Join-Path $out "$Name.pdf") $sch
& $cli sch export netlist -o (Join-Path $out "$Name.net") $sch
& $cli sch export bom -o (Join-Path $out "bom.csv") --fields 'Reference,Value,Footprint,LCSC,MPN,Manufacturer,${QUANTITY},${DNP}' `
  --labels 'Designator,Value,Footprint,LCSC,MPN,Manufacturer,Qty,DNP' --group-by 'Value,Footprint,LCSC' --ref-range-delimiter '' $sch
Write-Host "Done -> $out  (tell Claude it's done)"
