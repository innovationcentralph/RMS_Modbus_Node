@echo off
rem Apply an approved <slug>-placement.json to <Name>.kicad_pcb using KiCad 9's native pcbnew,
rem then export DRC, Top/Bottom SVGs, and pos.csv to out\ for verification.
rem
rem Run from the KiCad 9 Command Prompt inside the project folder (after F8 Update PCB from Schematic):
rem     cd /d C:\path\to\MyBoard
rem     apply_placement.cmd myboard-placement.json
setlocal
if "%~1"=="" (
  echo Usage: apply_placement.cmd ^<slug^>-placement.json [--keep-outline] [--force]
  exit /b 1
)
set PLAN=%~1
shift
set EXTRA=
:argloop
if "%~1"=="" goto doneargs
set EXTRA=%EXTRA% %1
shift
goto argloop
:doneargs

for %%I in ("%CD%") do set NAME=%%~nxI
set PCB=%NAME%.kicad_pcb
set SCRIPT_DIR=%~dp0
where kicad-cli >nul 2>&1 || ( echo kicad-cli not on PATH - open the KiCad 9 Command Prompt & exit /b 1 )

rem Locate apply_pcbnew.py next to this script or in scripts\
set APPLIER=%SCRIPT_DIR%apply_pcbnew.py
if not exist "%APPLIER%" set APPLIER=%SCRIPT_DIR%..\apply_pcbnew.py
if not exist "%APPLIER%" ( echo apply_pcbnew.py not found next to apply_placement.cmd & exit /b 1 )

python "%APPLIER%" "%PLAN%" "%PCB%" %EXTRA% || exit /b 1

if not exist out mkdir out
kicad-cli pcb drc --severity-all --format json --units mm -o out\drc.json "%PCB%"
kicad-cli pcb drc --severity-all --units mm -o out\drc.rpt "%PCB%"
kicad-cli pcb export svg --mode-single --layers "F.Cu,F.SilkS,F.CrtYd,F.Fab,Dwgs.User,Eco1.User,Edge.Cuts" --page-size-mode 2 -o "out\%NAME%-top.svg" "%PCB%"
kicad-cli pcb export svg --mode-single --layers "B.Cu,B.SilkS,B.CrtYd,B.Fab,Edge.Cuts" --page-size-mode 2 -o "out\%NAME%-bottom.svg" "%PCB%"
kicad-cli pcb export pos --format csv --units mm --side both -o out\pos.csv "%PCB%"
echo Done -^> %CD%\%PCB% and %CD%\out   (reopen PCB in KiCad 9 to inspect)
