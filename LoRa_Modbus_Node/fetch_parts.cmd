@echo off
rem Pull parts by LCSC number into the project's own library with easyeda2kicad.
rem Run from the KiCad 9 Command Prompt (Start menu > KiCad 9.0 > KiCad 9.0 Command Prompt),
rem so KiCad's bundled Python and its easyeda2kicad are used:
rem
rem     cd /d C:\path\to\MyBoard
rem     fetch_parts.cmd
rem
rem Reads parts.txt (lines starting with C<digits>), writes lib\<folder name>.kicad_sym / .pretty / .3dshapes
rem and logs to out\fetch_parts.log for Claude to read.
setlocal enabledelayedexpansion
set "PROJ=%~dp0"
set "PROJ=%PROJ:~0,-1%"
for %%A in ("%PROJ%") do set "NAME=%%~nxA"
if not exist "%PROJ%\lib" mkdir "%PROJ%\lib"
if not exist "%PROJ%\out" mkdir "%PROJ%\out"
set "LOG=%PROJ%\out\fetch_parts.log"
echo fetch_parts %DATE% %TIME% project=%PROJ% name=%NAME% > "%LOG%"
where easyeda2kicad >nul 2>&1
if errorlevel 1 (
  echo easyeda2kicad not found in this prompt - installing into KiCad's Python...
  python -m pip install easyeda2kicad >> "%LOG%" 2>&1
)
set OK=0
set BAD=
for /f "tokens=1" %%i in ('findstr /r /b "C[0-9]" "%PROJ%\parts.txt"') do (
  easyeda2kicad --full --lcsc_id %%i --output "%PROJ%\lib\%NAME%" --project-relative --overwrite > "%PROJ%\out\_one.log" 2>&1
  findstr /c:"[ERROR]" /c:"Traceback" "%PROJ%\out\_one.log" >nul
  if errorlevel 1 (
    set /a OK+=1
    echo OK     %%i>> "%LOG%"
  ) else (
    set "BAD=!BAD! %%i"
    echo FAILED %%i>> "%LOG%"
    type "%PROJ%\out\_one.log" >> "%LOG%"
  )
)
del "%PROJ%\out\_one.log" 2>nul
echo -- %OK% fetched, failed:%BAD%>> "%LOG%"
echo -- %OK% fetched, failed:%BAD%
echo Library: %PROJ%\lib\%NAME%.kicad_sym  (tell Claude it's done)
endlocal
