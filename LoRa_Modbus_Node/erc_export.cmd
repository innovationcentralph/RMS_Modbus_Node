@echo off
rem KiCad 9 ERC + PDF + netlist + BOM. Run from the KiCad 9 Command Prompt, in the project folder:
rem     cd /d C:\path\to\MyBoard
rem     erc_export.cmd
rem Outputs go to out\ for Claude to read: erc.json, erc.rpt, <Name>.pdf, <Name>.net, bom.csv
setlocal
for %%I in ("%CD%") do set NAME=%%~nxI
set SCH=%NAME%.kicad_sch
if not exist "%SCH%" ( echo %SCH% not found - cd into the project folder first & exit /b 1 )
where kicad-cli >nul 2>&1 || ( echo kicad-cli not on PATH - open the KiCad 9 Command Prompt & exit /b 1 )
if not exist out mkdir out
kicad-cli sch erc --severity-all --format json --units mm -o out\erc.json "%SCH%"
kicad-cli sch erc --severity-all --units mm -o out\erc.rpt "%SCH%"
kicad-cli sch export pdf -o "out\%NAME%.pdf" "%SCH%"
kicad-cli sch export netlist -o "out\%NAME%.net" "%SCH%"
kicad-cli sch export bom -o out\bom.csv --fields "Reference,Value,Footprint,LCSC,MPN,Manufacturer,${QUANTITY},${DNP}" --labels "Designator,Value,Footprint,LCSC,MPN,Manufacturer,Qty,DNP" --group-by "Value,Footprint,LCSC" --ref-range-delimiter "" "%SCH%"
echo Done -^> %CD%\out   (tell Claude it's done)
