@echo off
rem Finish pass: refill GND zones, then KiCad 9 DRC + copper SVGs into out\
rem Run from the KiCad 9 Command Prompt with the project CLOSED in KiCad:
rem     cd /d C:\rms\LoRa_Modbus_Node\boards\LoRa_Modbus_Mezzanine_SkillTest
rem     finish_drc.cmd
setlocal
set PCB=LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb
set NAME=LoRa_Modbus_Mezzanine_SkillTest
where kicad-cli >nul 2>&1 || ( echo kicad-cli not on PATH - open the KiCad 9 Command Prompt & exit /b 1 )
if not exist out mkdir out
python finish_refill.py %PCB% || exit /b 1
kicad-cli pcb drc --severity-all --format json --units mm -o out\drc.json %PCB%
kicad-cli pcb drc --severity-all --units mm -o out\drc.rpt %PCB%
kicad-cli pcb export svg -l F.Cu,F.SilkS,Edge.Cuts --page-size-mode 2 -o "out\%NAME%-routed-top.svg" %PCB%
kicad-cli pcb export svg -l B.Cu,B.SilkS,Edge.Cuts --mirror --page-size-mode 2 -o "out\%NAME%-routed-bot.svg" %PCB%
kicad-cli pcb export svg -l In2.Cu,Edge.Cuts --page-size-mode 2 -o "out\%NAME%-routed-in2.svg" %PCB%
echo Done -^> out\drc.json
