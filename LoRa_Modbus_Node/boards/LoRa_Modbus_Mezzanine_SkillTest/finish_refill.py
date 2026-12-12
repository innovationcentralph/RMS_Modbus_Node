# Refill all copper zones and save (run with KiCad 9's python: KiCad 9 Command Prompt).
import sys, pcbnew
p = sys.argv[1] if len(sys.argv) > 1 else "LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb"
b = pcbnew.LoadBoard(p)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(p, b)
print("Refilled", len(list(b.Zones())), "zones ->", p)
