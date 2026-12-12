"""LoRa Modbus Base (Board A) - single-page KiCad 9 schematic (rev C-AKDR103-2board).

Board A of the AK-DR-103 2-board DIN-rail stack (46.0 x 83.0 mm, 2-layer, top-only SMT):
  - AC INPUT & PROTECTION (230 VAC hazardous): J1, F1 (PTF-77), RV1, PS1 (IRM-05-5), C3/C4
  - RS-485 MODBUS RTU (SELV non-isolated): U6 (SN65HVD72DR), C21, R12/R13, R18, JP3, D7, J4
  - MEZZANINE STACK INTERCONNECT & MECHANICAL: J_B2B_A (2x4 2.54mm 28mm SELV), H1-H4 (M3), FID1-FID3

Refdes, footprints, and nets match LoRa_Modbus_Base.kicad_pcb 1-for-1.
Build:  python build_schematic.py
"""
import os
import pathlib
import sys

_SCRIPTS = r"C:\rms\hw-product-dev\skills\hw-schematic\scripts"
sys.path.insert(0, os.environ.get("HW_SCHEMATIC", _SCRIPTS))
from kisch import Sheet, print_report  # noqa: E402

BOARD_DIR = pathlib.Path(__file__).resolve().parent
SHARED_LIB = BOARD_DIR.parent.parent / "lib" / "LoRa_Modbus_Node.kicad_sym"

NAME = "LoRa_Modbus_Base"
s = Sheet(NAME, paper="A3", title="LoRa Modbus Base (Board A) - AK-DR-103 2-Board Stack")
s.use_lib("LoRa_Modbus_Node", str(SHARED_LIB))
s.rail("+5V", "+3V3_SW")
P = "LoRa_Modbus_Node:"

# Verified LCSC passives (matching LoRa_Modbus_Node rev B-test4 + live JLCPCB stock)
C100N = dict(lcsc="C14663", mpn="CC0603KRX7R9BB104", mfr="YAGEO")
C10U  = dict(lcsc="C96446", mpn="CL10A106MA8NRNC",   mfr="Samsung")
R680  = dict(lcsc="C23228", mpn="0603WAF6800T5E",    mfr="UNI-ROYAL")
R120  = dict(lcsc="C22787", mpn="0603WAF1200T5E",    mfr="UNI-ROYAL")

# =====================================================================  1. AC INPUT & PROTECTION
s.section("AC INPUT & PROTECTION  (230 VAC - HAZARDOUS)", (12.7, 12.7), (172.72, 114.3))
j1 = s.part(P + "1715747", "J1", (27.94, 53.34), mirror="y", value="AC IN L/N/PE",
            lcsc="C5443561", mpn="1715747", mfr="Phoenix Contact")
s.nets(j1, {"1": "AC_L_IN", "2": "AC_N", "4": "PE"})
s.nc(j1, "3")
f1 = s.part(P + "Fuse", "F1", (55.88, 49.53), rot=90, value="PTF-77 (T1A 250VAC)",
            footprint="LoRa_Modbus_Node:FUSE-TH_PTF-77_5x20mm",
            lcsc="C717030", mpn="PTF-77", mfr="XFCN",
            fields={"Note": "Kit 5x20mm T1A 250VAC slow-blow fuse + BS232 cover"})
s.nets(f1, {"1": "AC_L_IN", "2": "AC_L"})
rv1 = s.part(P + "MOV-14D471KTR", "RV1", (78.74, 62.23), rot=90, value="MOV-14D471KTR",
             lcsc="C2655516", mpn="MOV-14D471KTR", mfr="Bourns")
s.nets(rv1, {"2": "AC_L", "1": "AC_N"})
ps1 = s.part(P + "IRM-05-5", "PS1", (111.76, 50.8), mirror="x", value="IRM-05-5",
             lcsc="C48603696", mpn="IRM-05-5", mfr="Mean Well")
s.nets(ps1, {"AC/L": "AC_L", "AC/N": "AC_N", "V+": "+5V", "V-": "GND"})
# N dips cleanly under the MOV so L and N never cross
s.spine("AC_N", (36.83, 52.07), (46.99, 52.07), (46.99, 71.12), (91.44, 71.12), (91.44, 52.07), (97.79, 52.07))
s.decap(ps1["V+"], ("C3", "100nF", C100N), ("C4", "10uF 25V", C10U))
s.tp("TP7", "+5V", (157.48, 68.58))
s.tp("TP2", "PE",  (27.94, 83.82))
s.flag("+5V", (134.62, 91.44))
s.flag("GND", (149.86, 91.44))
s.flag("PE",  (50.8, 88.9))
s.note("Reinforced 230 VAC -> SELV barrier: >= 6.4 mm creepage + 2.0 mm milled\n"
       "Edge.Cuts slot at x=21.5 mm. J1.3 is NC creepage gap; AK-DR-103 Slot 5 empty.\n"
       "PE bonds only J1.4 <-> J4.4 (RS-485 shield). Board A: 46x83 mm, 2L, top SMT.", (17.78, 106.68))

# =====================================================================  2. RS-485 MODBUS RTU
s.section("RS-485 MODBUS RTU  (NON-ISOLATED, SELV)", (193.04, 12.7), (205.74, 114.3))
u6 = s.part(P + "SN65HVD72DR", "U6", (236.22, 60.96), mirror="x", value="SN65HVD72DR",
            lcsc="C48125", mpn="SN65HVD72DR", mfr="Texas Instruments")
s.nets(u6, {"RO": "RS485_RX", "~{RE}": "RS485_DE", "DE": "RS485_DE", "DI": "RS485_TX",
            "VCC": "+3V3_SW", "GND": "GND", "A": "RS485_A", "B": "RS485_B"})
s.decap(u6["VCC"], ("C21", "100nF", C100N))
s.r("R12", "680", (271.78, 50.8),  "+3V3_SW", "RS485_A", **R680, fields={"Note": "fail-safe bias"})
s.tp("TP32", "RS485_A", (281.94, 54.61))
s.r("R13", "680", (271.78, 91.44), "RS485_B", "GND", **R680, fields={"Note": "fail-safe bias"})
s.tp("TP33", "RS485_B", (287.02, 85.09), rot=180)
s.r("R18", "120", (294.64, 68.58), "RS485_A", "RS485_TERM", **R120)
jp3 = s.part(P + "Conn_01x02", "JP3", (302.26, 74.93), value="TERM 120R",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
             lcsc="C492401", mpn="PZ254V-11-02P", mfr="XFCN")
s.nets(jp3, {"1": "RS485_TERM", "2": "RS485_B"})
d7 = s.part(P + "PSM712-LF-T7", "D7", (322.58, 71.12), value="PSM712",
            lcsc="C32677", mpn="PSM712-LF-T7", mfr="ProTek")
s.nets(d7, {"1": "RS485_A", "2": "RS485_B", "3": "GND"})
j4 = s.part(P + "1715747", "J4", (363.22, 63.5), value="RS-485 A/B/COM/SHLD",
            lcsc="C5443561", mpn="1715747", mfr="Phoenix Contact")
s.nets(j4, {"1": "RS485_A", "2": "RS485_B", "3": "GND", "4": "PE"})
s.spine("RS485_A", (251.46, 59.69), (354.33, 59.69))
s.spine("RS485_B", (251.46, 62.23), (266.70, 62.23), (266.70, 82.55), (342.90, 82.55),
        (342.90, 62.23), (354.33, 62.23))
s.note("Fit JP3 ('120R') at bus end only. J4 sits in AK-DR-103 Slots 6-9.\n"
       "+3V3_SW and RS485 TX/RX/DE cross to Mezzanine via J_B2B_A.", (200.66, 111.76))

# =====================================================================  3. MEZZANINE B2B INTERCONNECT & MECHANICAL
s.section("MEZZANINE STACK INTERCONNECT (28mm SELV) & MECHANICAL", (12.7, 134.62), (386.08, 114.3))
jb2b = s.header("J_B2B_A", 8, (60.96, 172.72), value="B2B_2x4_SELV",
                footprint="Connector_PinHeader_2.54mm:PinHeader_2x04_P2.54mm_Vertical",
                fields={"Note": "2x4 2.54mm elevated 28mm stack header -> mates J_B2B_B (100% SELV)"})
s.nets(jb2b, {
    "1": "+5V",      "2": "+5V",
    "3": "GND",      "4": "GND",
    "5": "+3V3_SW",  "6": "RS485_TX",
    "7": "RS485_RX", "8": "RS485_DE",
})
# +3V3_SW enters Base from Mezzanine via J_B2B_A.5: tell ERC it is driven
s.flag("+3V3_SW", (121.92, 182.88))

# 4x M3 mounting holes (H1-H3: M3x28mm Nylon standoffs to Mezzanine; H4: Base anchor to 3D-printed base insert)
for i, (hid, note) in enumerate([
    ("H1", "M3x28mm Nylon standoff (4.5, 17.0)"),
    ("H2", "M3x28mm Nylon standoff (4.5, 34.7)"),
    ("H3", "M3x28mm Nylon standoff (41.9, 66.5)"),
    ("H4", "M3 base anchor to 3D-printed insert (41.5, 5.5)"),
]):
    s.part(P + "MountingHole", hid, (182.88 + i * 33.02, 165.10), value="M3_Insert_Standoff",
           footprint="MountingHole:MountingHole_3.2mm_M3", dnp=False,
           fields={"Note": note})

# 3x asymmetric optical fiducials
for i, fid in enumerate(("FID1", "FID2", "FID3")):
    s.part(P + "Fiducial", fid, (182.88 + i * 33.02, 198.12), value="Fiducial",
           footprint="Fiducial:Fiducial_1mm_Mask2mm", dnp=False)

s.note("J_B2B_A Pinout (2x4 2.54 mm, 28 mm stack height, 100% SELV):\n"
       "  1-2: +5V (from PS1 to Mezzanine Buck) | 3-4: GND | 5: +3V3_SW (from Mezzanine LSW to U6)\n"
       "  6: RS485_TX (DI) | 7: RS485_RX (RO) | 8: RS485_DE (DE/~RE)\n"
       "H1-H4 bolt Base into 4x M3 brass heat-set inserts in 3D-printed base; H1-H3 carry 28mm Nylon standoffs.",
       (17.78, 223.52))

out_sch = str(BOARD_DIR / f"{NAME}.kicad_sch")
rep = s.save(out_sch)

# Ensure sym-lib-table points to the shared LoRa_Modbus_Node symbol library + local _gen library
(BOARD_DIR / "sym-lib-table").write_text(
    '(sym_lib_table\n'
    '  (version 7)\n'
    '  (lib (name "LoRa_Modbus_Node")(type "KiCad")(uri "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.kicad_sym")(options "")(descr "Shared project symbols"))\n'
    f'  (lib (name "{NAME}_gen")(type "KiCad")(uri "${{KIPRJMOD}}/lib/{NAME}_gen.kicad_sym")(options "")(descr "Generated symbols"))\n'
    ')\n',
    encoding="utf-8",
)
# Ensure fp-lib-table stays pointed cleanly to shared ../../lib/LoRa_Modbus_Node.pretty
(BOARD_DIR / "fp-lib-table").write_text(
    '(fp_lib_table\n'
    '  (version 7)\n'
    '  (lib (name "LoRa_Modbus_Node")(type "KiCad")(uri "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.pretty")(options "")(descr "Shared project footprints"))\n'
    ')\n',
    encoding="utf-8",
)

print_report(rep)
