@echo off
rem KiCad 9 PCB DRC + Top/Bottom SVGs + component position CSV.
rem Run from the KiCad 9 Command Prompt, inside the project folder:
rem     cd /d C:\path\to\MyBoard
rem     pcb_export.cmd
rem Outputs go to out\ for Claude to read: drc.json, drc.rpt, <Name>-top.svg, <Name>-bottom.svg, pos.csv
setlocal
for %%I in ("%CD%") do set NAME=%%~nxI
set PCB=%NAME%.kicad_pcb
if not exist "%PCB%" ( echo %PCB% not found - cd into the project folder first & exit /b 1 )
where kicad-cli >nul 2>&1 || ( echo kicad-cli not on PATH - open the KiCad 9 Command Prompt & exit /b 1 )
if not exist out mkdir out
kicad-cli pcb drc --severity-all --format json --units mm -o out\drc.json "%PCB%"
kicad-cli pcb drc --severity-all --units mm -o out\drc.rpt "%PCB%"
kicad-cli pcb export svg --mode-single --layers "F.Cu,F.SilkS,F.CrtYd,F.Fab,Edge.Cuts" --page-size-mode 2 -o "out\%NAME%-top.svg" "%PCB%"
kicad-cli pcb export svg --mode-single --layers "B.Cu,B.SilkS,B.CrtYd,B.Fab,Edge.Cuts" --page-size-mode 2 -o "out\%NAME%-bottom.svg" "%PCB%"
kicad-cli pcb export pos --format csv --units mm --side both -o out\pos.csv "%PCB%"
echo Done -^> %CD%\out   (tell Claude it's done)
