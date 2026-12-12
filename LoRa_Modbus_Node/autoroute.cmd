@echo off
rem Hybrid KiCad 9 + FreeRouting autorouter + route_check + KiCad 9 DRC & SVG export.
rem Run from the KiCad 9 Command Prompt inside the project folder (close KiCad PCB Editor first):
rem     cd /d C:\path\to\MyBoard
rem     autoroute.cmd [--jar C:\tools\freerouting\freerouting.jar] [--max-passes 20]
setlocal
for %%I in ("%CD%") do set NAME=%%~nxI
set PCB=%NAME%.kicad_pcb
set SCRIPT_DIR=%~dp0
if not exist "%PCB%" ( echo %PCB% not found - cd into the project folder first & exit /b 1 )
where kicad-cli >nul 2>&1 || ( echo kicad-cli not on PATH - open the KiCad 9 Command Prompt & exit /b 1 )

set ROUTER=%SCRIPT_DIR%autoroute_freerouting.py
if not exist "%ROUTER%" set ROUTER=%SCRIPT_DIR%..\autoroute_freerouting.py
set CHECKER=%SCRIPT_DIR%route_check.py
if not exist "%CHECKER%" set CHECKER=%SCRIPT_DIR%..\route_check.py

python "%ROUTER%" "%PCB%" %* || exit /b 1

if exist "%CHECKER%" python "%CHECKER%" "%PCB%" --json out\route_check.json

if not exist out mkdir out
kicad-cli pcb drc --severity-all --format json --units mm -o out\drc.json "%PCB%"
kicad-cli pcb drc --severity-all --units mm -o out\drc.rpt "%PCB%"
kicad-cli pcb export svg --mode-single --layers "F.Cu,F.SilkS,F.CrtYd,F.Fab,Edge.Cuts" --page-size-mode 2 -o "out\%NAME%-top.svg" "%PCB%"
kicad-cli pcb export svg --mode-single --layers "B.Cu,B.SilkS,B.CrtYd,B.Fab,Edge.Cuts" --page-size-mode 2 -o "out\%NAME%-bottom.svg" "%PCB%"
echo Done -^> %CD%\%PCB% and %CD%\out   (reopen in KiCad 9 to inspect)
