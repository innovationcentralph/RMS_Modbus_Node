"""LoRa Modbus Mezzanine (Board B) - single-page KiCad 9 schematic (rev D-AKDR103-minTP).

Board B of the AK-DR-103 2-board DIN-rail stack (45.0 x 57.2 mm, 4-layer, z=+28 mm above Base):
  - BASE STACK INTERCONNECT & MECHANICAL: J_B2B_B (2x4 2.54mm 28mm SELV), H1-H3 (M3), FID1-FID3, TP8 (GND), TP2 (+5V)
  - 3.3 V BUCK (+3V3_AO): U3 (TLV62569DBVR), L1, C9/C10/C14/C15, R7/R5, TP12 (+3V3_AO)
  - 3.3 V LOAD SWITCH (+3V3_SW): U5 (TPS22918DBVR), C20/C22/C23, R10, JP2, TP24 (+3V3_SW), TP13 (WDT_RSTN)
  - INDICATORS (5x 3mm THT LED_D3.0mm) & BUTTONS: D1/D3-D6, R4/R14-R17, SW1/SW2, R19/C27
  - HANG TIMER (WDT): U1 (TPL5010DDCR), C1, R1/R3
  - DATA BUFFER FLASH: U2 (W25Q32JVSNIQ), C2, R2
  - MICROCONTROLLER STM32F103CBT6 & SERVICE HEADERS: U4, Y1/Y2, J2/J3/JP1/D2, C5-C8/C11-C13/C18-C19/C24, R6/R8/R9/R11
  - LORA SX1262 MODULE (BOTTOM HAND-SOLDER): U7, C16/C17/C25/C26

Minimal end-to-end test points (5 pads: TP8 GND, TP2 +5V, TP12 +3V3_AO, TP24 +3V3_SW, TP13 WDT_RSTN):
  Keeps existing Mezzanine TP refdes intact so Update PCB cleanly removes excess TPs without re-wiring.
  Programming/UART uses top J2/J3 headers directly; Flash, LoRa, RS-485 (tapped at Base J4 A/B), LEDs,
  and SW1 are tested end-to-end via STM32 test firmware.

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

NAME = "LoRa_Modbus_Mezzanine"
s = Sheet(NAME, paper="A2", title="LoRa Modbus Mezzanine (Board B) - AK-DR-103 2-Board Stack", test_mode="minimal")
s.use_lib("LoRa_Modbus_Node", str(SHARED_LIB))
s.rail("+5V", "+3V3_AO", "+3V3_SW")
P = "LoRa_Modbus_Node:"

# Verified LCSC passives (matching LoRa_Modbus_Node rev B-test4 + live JLCPCB stock)
C100N = dict(lcsc="C14663",   mpn="CC0603KRX7R9BB104", mfr="YAGEO")
C1N   = dict(lcsc="C1588",    mpn="CL10B102KB8NNNC",   mfr="Samsung")
C10U  = dict(lcsc="C96446",   mpn="CL10A106MA8NRNC",   mfr="Samsung")
C22U  = dict(lcsc="C86295",   mpn="CL10A226MP8NUNE",   mfr="Samsung")
C12P  = dict(lcsc="C38523",   mpn="CL10C120JB8NNNC",   mfr="Samsung")
C6P8  = dict(lcsc="C1679",    mpn="0603CG6R8C500NT",   mfr="FH")
R1K   = dict(lcsc="C21190",   mpn="0603WAF1001T5E",    mfr="UNI-ROYAL")
R10K  = dict(lcsc="C25804",   mpn="0603WAF1002T5E",    mfr="UNI-ROYAL")
R22K  = dict(lcsc="C31850",   mpn="0603WAF2202T5E",    mfr="UNI-ROYAL")
R100K = dict(lcsc="C25803",   mpn="0603WAF1003T5E",    mfr="UNI-ROYAL")
R453K = dict(lcsc="C3013202", mpn="FRC0603F4533TS",    mfr="FOJAN")
# 3 mm THT status LEDs (poking through AK-DR-103 flat cover on 10 mm nylon spacers)
LED_THT = dict(footprint="LED_THT:LED_D3.0mm", fields={"Note": "3mm THT LED on 10mm nylon spacer (AK-DR-103 cover)"})

# =====================================================================  1. BASE B2B INTERCONNECT & MECHANICAL
s.section("BASE STACK INTERCONNECT (28mm SELV) & MECHANICAL", (12.7, 12.7), (137.16, 101.6))
jb2b = s.header("J_B2B_B", 8, (40.64, 53.34), value="B2B_2x4_SELV",
                footprint="Connector_PinHeader_2.54mm:PinHeader_2x04_P2.54mm_Vertical",
                fields={"Note": "2x4 2.54mm female socket -> mates Base J_B2B_A (28mm stack)"})
s.nets(jb2b, {
    "1": "+5V",      "2": "+5V",
    "3": "GND",      "4": "GND",
    "5": "+3V3_SW",  "6": "RS485_TX",
    "7": "RS485_RX", "8": "RS485_DE",
})
# +5V and GND enter Mezzanine from Base via J_B2B_B: tell ERC they are driven
s.flag("+5V", (25.4, 93.98))
s.flag("GND", (40.64, 93.98))
s.tp("TP8", "GND", (55.88, 91.44))
s.tp("TP2", "+5V", (71.12, 91.44))

# 3x M3 mounting holes (M3x28mm Nylon standoffs to Base) + 3x fiducials
for i, (hid, xy) in enumerate([("H1", "4.0, 4.1"), ("H2", "4.0, 21.8"), ("H3", "41.4, 53.6")]):
    s.part(P + "MountingHole", hid, (91.44 + i * 20.32, 48.26), value="M3_Insert_Standoff",
           footprint="MountingHole:MountingHole_3.2mm_M3", dnp=False,
           fields={"Note": f"M3x28mm Nylon standoff ({xy})"})
for i, fid in enumerate(("FID1", "FID2", "FID3")):
    s.part(P + "Fiducial", fid, (91.44 + i * 20.32, 68.58), value="Fiducial",
           footprint="Fiducial:Fiducial_1mm_Mask2mm", dnp=False)
s.note("Mates Base J_B2B_A at z=+28mm (3.0mm air gap below bottom U7 over Base PS1).\n"
       "45.0x57.2mm 4L: 47 SMDs top hot-plate, U7+4 caps+5 TPs bottom.", (17.78, 104.14))

# =====================================================================  2. 3.3 V BUCK (+3V3_AO)
s.section("3.3 V BUCK  (+3V3_AO ALWAYS-ON)", (154.94, 12.7), (157.48, 101.6))
u3 = s.part(P + "TLV62569DBVR", "U3", (215.9, 45.72), mirror="y", value="TLV62569DBVR",
            lcsc="C141836", mpn="TLV62569DBVR", mfr="Texas Instruments")
s.nets(u3, {"EN": "+5V", "VIN": "+5V", "GND": "GND", "SW": "BUCK_SW", "FB": "BUCK_FB"})
s.decap(u3["VIN"], ("C9", "100nF", C100N), ("C10", "10uF 25V", C10U))
s.lead_out(u3["FB"], 12.7)
s.hang(u3["FB"], "r", "R7", "453k", "+3V3_AO", side=-1, **R453K)
s.inline(u3["FB"], "r", "R5", "100k", "GND", **R100K)
s.lead_out(u3["SW"], 17.78)
l1 = s.part(P + "SWPA4030S2R2NT", "L1", (251.46, 48.26), value="2.2uH 2.95A", text_side="below",
            lcsc="C279948", mpn="SWPA4030S2R2NT", mfr="Sunlord")
s.nets(l1, {"1": "BUCK_SW", "2": "+3V3_AO"})
s.decap(l1["2"], ("C14", "22uF 10V", C22U), ("C15", "22uF 10V", C22U))
s.tp("TP12", "+3V3_AO", (299.72, 66.04))
s.flag("+3V3_AO", (299.72, 86.36))
s.note("Vout = 0.6 V x (1 + R7/R5) = 3.32 V\nFeeds TPL5010 (U1) & TPS22918 (U5) VIN.", (160.02, 99.06))

# =====================================================================  3. 3.3 V LOAD SWITCH (+3V3_SW)
s.section("3.3 V LOAD SWITCH  (+3V3_SW)", (317.5, 12.7), (124.46, 101.6))
u5 = s.part(P + "TPS22918DBVR", "U5", (381.0, 45.72), value="TPS22918DBVR",
            lcsc="C131941", mpn="TPS22918DBVR", mfr="Texas Instruments")
s.nets(u5, {"VIN": "+3V3_AO", "GND": "GND", "ON": "WDT_ON",
            "VOUT": "+3V3_SW", "QOD": "+3V3_SW", "CT": "LSW_CT"})
s.decap(u5["VIN"], ("C20", "10uF 25V", C10U))
s.decap(u5["VOUT"], ("C22", "100nF", C100N))
s.hang(u5["CT"], "c", "C23", "1nF 50V", "GND", tee=10.16, **C1N, fields={"Note": "soft-start slew limit"})
s.pull(u5["ON"], "R10", "10k", "+3V3_AO", **R10K, fields={"Note": "default ON when JP2 open"})
jp2 = s.part(P + "Conn_01x02", "JP2", (327.66, 58.42), mirror="y", value="WDT",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
             lcsc="C492401", mpn="PZ254V-11-02P", mfr="XFCN")
s.nets(jp2, {"1": "WDT_ON", "2": "WDT_RSTN"})
s.tp_on(jp2["2"], "TP13", side=1)
s.tp("TP24", "+3V3_SW", (429.26, 71.12))
s.flag("+3V3_SW", (429.26, 30.48))
s.note("Fit JP2 ('WDT') in production only.\nRemove for SWD debug / ROM bootloader.\nQOD -> +3V3_SW discharges rail in 320 ms off-time.", (322.58, 104.14))

# =====================================================================  4. INDICATORS (3mm THT) & BUTTONS
s.section("INDICATORS (3mm THT) & BUTTONS", (447.04, 12.7), (134.62, 101.6))
led_rows = [
    ("R4",  "D1", "+5V",       "LED_5V_A", "RED +5V"),
    ("R14", "D3", "+3V3_SW",   "LED0_A",   "RED PWR"),
    ("R15", "D4", "LED_LORA",  "LED1_A",   "RED LORA TX"),
    ("R16", "D5", "LED_RS485", "LED2_A",   "RED RS-485"),
    ("R17", "D6", "LED_FAULT", "LED3_A",   "RED FAULT"),
]
for i, (rref, dref, net, anode, txt) in enumerate(led_rows):
    y = 27.94 + i * 12.7
    s.r(rref, "1k", (474.98, y), net, anode, rot=90, **R1K)
    s.led(dref, txt, (500.38, y), anode=anode, cathode="GND", rot=180, **LED_THT)
sw1 = s.part(P + "KSC221JLFS", "SW1", (543.56, 55.88), value="USER",
             lcsc="C221726", mpn="KSC221JLFS", mfr="C&K")
s.nets(sw1, {"3": "BTN_USER", "4": "BTN_USER", "1": "GND", "2": "GND"})
s.pull(sw1["3"], "R19", "10k", "+3V3_SW", **R10K)
s.inline(sw1["3"], "c", "C27", "100nF", "GND", **C100N)
sw2 = s.part(P + "KSC221JLFS", "SW2", (543.56, 88.90), value="RESET",
             lcsc="C221726", mpn="KSC221JLFS", mfr="C&K")
s.nets(sw2, {"3": "+3V3_AO", "4": "+3V3_AO", "1": "WDT_MRST", "2": "WDT_MRST"})
s.note("5x 3mm THT LEDs (4.55mm pitch) poke through AK-DR-103 cover.\nSW2 RESET -> TPL5010 M_RST (verified at TP13 WDT_RSTN).", (452.12, 104.14))

# =====================================================================  5. HANG TIMER (WATCHDOG)
s.section("HANG TIMER  (POWER-CYCLE WATCHDOG)", (12.7, 121.92), (137.16, 76.2))
u1 = s.part(P + "TPL5010DDCR", "U1", (72.39, 143.51), value="TPL5010DDCR",
            lcsc="C473912", mpn="TPL5010DDCR", mfr="Texas Instruments")
s.nets(u1, {"VDD": "+3V3_AO", "GND": "GND", "DELAY/M_RST": "WDT_MRST",
            "RSTn": "WDT_RSTN", "DONE": "WDT_DONE"})
s.nc(u1, "5")
s.decap(u1["VDD"], ("C1", "100nF", C100N))
s.pull(u1["DELAY/M_RST"], "R1", "22k 1%", "GND", **R22K, fields={"Note": "REXT 60 s window"})
s.pull(u1["DONE"], "R3", "100k", "GND", **R100K, fields={"Note": "keep DONE low while +3V3_SW off"})
s.note("Always-on (+3V3_AO): R1 22.0k 1% = 60 s window.\n"
       "MCU sends DONE rising edge once per window.\n"
       "Miss DONE or press SW2 RESET -> RSTn low 320 ms (probe TP13).", (17.78, 184.15))

# =====================================================================  6. DATA BUFFER FLASH
s.section("DATA BUFFER FLASH", (12.7, 203.2), (137.16, 144.78))
u2 = s.part(P + "W25Q32JVSNIQ", "U2", (82.55, 256.54), value="W25Q32JVSNIQ",
            lcsc="C5355146", mpn="W25Q32JVSNIQ", mfr="Winbond")
s.nets(u2, {"~{CS}": "FLASH_CS", "DO(IO1)": "FLASH_MISO", "WP#(IO2)": "+3V3_SW", "GND": "GND",
            "VCC": "+3V3_SW", "HOLD#orRESET#(IO3)": "+3V3_SW", "CLK": "FLASH_SCK", "DI(IO0)": "FLASH_MOSI"})
s.decap(u2["VCC"], ("C2", "100nF", C100N))
s.pull(u2["~{CS}"], "R2", "10k", "+3V3_SW", **R10K)
s.note("End-to-end test via STM32 firmware (read JEDEC ID + page R/W).", (17.78, 330.2))

# =====================================================================  7. MICROCONTROLLER STM32F103CBT6
s.section("MICROCONTROLLER  STM32F103CBT6", (154.94, 121.92), (233.68, 226.06))
u4 = s.part(P + "STM32F103CBT6", "U4", (276.86, 213.36), value="STM32F103CBT6",
            lcsc="C8304", mpn="STM32F103CBT6", mfr="STMicroelectronics")
s.nets(u4, {
    "1": "+3V3_SW", "24": "+3V3_SW", "36": "+3V3_SW", "48": "+3V3_SW", "9": "+3V3_SW",
    "23": "GND", "35": "GND", "47": "GND", "8": "GND",
    "7": "NRST", "10": "WDT_DONE",
    "11": "RS485_DE", "12": "RS485_TX", "13": "RS485_RX",
    "14": "LORA_NSS", "15": "LORA_SCK", "16": "LORA_MISO", "17": "LORA_MOSI",
    "18": "LORA_BUSY", "19": "LORA_DIO1", "20": "BOOT1", "21": "LORA_NRST", "22": "LORA_ANT_SW",
    "44": "BOOT0", "43": "LED_FAULT", "42": "LED_RS485", "41": "LED_LORA",
    "37": "SWCLK", "34": "SWDIO", "31": "UART1_RX", "30": "UART1_TX", "29": "BTN_USER",
    "28": "FLASH_MOSI", "27": "FLASH_MISO", "26": "FLASH_SCK", "25": "FLASH_CS"})
s.nets(u4, {"3": "LSE_IN", "4": "LSE_OUT", "5": "HSE_IN", "6": "HSE_OUT"}, label=True)
s.nc(u4, "2", "32", "33", "38", "39", "40", "45", "46")
# Decoupling caps (4x 100nF + 1x 10uF bulk)
s.decap(u4["48"], ("C11", "100nF", C100N))
s.decap(u4["36"], ("C13", "100nF", C100N))
s.decap(u4["24"], ("C19", "100nF", C100N))
s.decap(u4["9"],  ("C24", "100nF", C100N), ("C8", "10uF 25V", C10U))
# BOOT1 strap
s.pull(u4["20"], "R6", "10k", "GND", mode="out", **R10K)
# LSE 32.768 kHz
y1 = s.part(P + "FC-135R32.768kHz7.0pF20PPM", "Y1", (182.88, 132.08), value="32.768kHz 7pF",
            lcsc="C94674", mpn="X1A0001410001", mfr="Epson")
s.nets(y1, {"2": "LSE_IN", "1": "LSE_OUT"}, label=True)
s.lead_out(y1["1"], 7.62)
s.lead_out(y1["2"], 7.62)
s.hang(y1["1"], "c", "C6", "6.8pF", "GND", **C6P8)
s.hang(y1["2"], "c", "C7", "6.8pF", "GND", **C6P8)
# HSE 8 MHz
y2 = s.part(P + "7B008000I01", "Y2", (182.88, 160.02), rot=180, value="8MHz 10pF",
            lcsc="C648985", mpn="7B008000I01", mfr="HD")
s.nets(y2, {"IN": "HSE_IN", "OUT": "HSE_OUT", "GND": "GND"}, label=True)
s.hang(y2["IN"],  "c", "C12", "12pF", "GND", mode="out", **C12P)
s.hang(y2["OUT"], "c", "C5",  "12pF", "GND", **C12P)
# SWD service header (J3)
j3 = s.part(P + "FTSH-105-01-F-DV-K", "J3", (353.06, 264.16), mirror="y", value="SWD + UART + BOOT0",
            lcsc="C5155080", mpn="FTSH-105-01-L-DV-K", mfr="Samtec")
s.nets(j3, {"1": "+3V3_SW", "2": "SWDIO", "3": "GND", "4": "SWCLK", "5": "GND",
            "6": "UART1_RX", "7": "BOOT0", "8": "UART1_TX", "9": "GND", "10": "NRST"})
s.hang(j3["10"], "c", "C18", "100nF", "GND", **C100N, fields={"Note": "place close to U4.7 (NRST)"})
s.pull(j3["7"], "R11", "10k", "GND", mode="out", **R10K)
# FTDI programming header (J2): 1 GND | 2 5V in | 3 TX | 4 RX
j2 = s.header("J2", 4, (320.04, 287.02), value="FTDI UART",
              lcsc="C492403", mpn="PZ254V-11-04P", mfr="XFCN")
s.nets(j2, {"1": "GND", "2": "FTDI_5V", "3": "FTDI_TX", "4": "FTDI_RX"})
s.lead_out(j2["4"], 2.54)
s.d("D2", "B5819W", (292.1, 289.56), anode="FTDI_5V", cathode="+5V",
    lcsc="C8598", mpn="B5819W SL", mfr="JSCJ", fields={"Note": "adapter 5V -> board +5V; no back-feed"})
s.r("R8", "1k", (299.72, 297.18), "UART1_TX", "FTDI_TX", rot=90, **R1K)
s.r("R9", "1k", (299.72, 304.80), "UART1_RX", "FTDI_RX", rot=90, **R1K)
jp1 = s.part(P + "Conn_01x02", "JP1", (320.04, 312.42), value="BOOT0",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
             lcsc="C492401", mpn="PZ254V-11-02P", mfr="XFCN")
s.nets(jp1, {"1": "BOOT0"}, label=True, anchor=False)
s.nets(jp1, {"2": "+3V3_SW"})
s.note("J2 FTDI (3.3 V logic): 1 GND | 2 5V in (D2) | 3 TX | 4 RX.\n"
       "Flash & run end-to-end tests directly via top J2 (UART) or J3 (SWD).\n"
       "J3 (Cortex 10p): 1 +3V3_SW | 2 SWDIO | 4 SWCLK | 6 RX | 7 BOOT0 | 8 TX | 10 NRST.", (160.02, 330.2))

# =====================================================================  8. LORA SX1262 MODULE (BOTTOM HAND-SOLDER)
s.section("LORA SX1262 MODULE (INNOV - BOTTOM HAND-SOLDER)", (393.7, 121.92), (187.96, 226.06))
u7 = s.part(P + "LORA_SMD_PAD", "U7", (487.68, 228.6), value="SX1262 module (Innov)",
            footprint="LoRa_Modbus_Node:SX12XX", fields={"Note": "own module on Mezz B.Cu (hand-solder); no LCSC"})
s.nets(u7, {"VDD": "+3V3_SW", "ANT_SW": "LORA_ANT_SW", "DIO1": "LORA_DIO1", "BUSY": "LORA_BUSY",
            "NRST": "LORA_NRST", "MISO": "LORA_MISO", "MOSI": "LORA_MOSI", "NSS": "LORA_NSS",
            "SCK": "LORA_SCK", "GND": "GND"})
s.decap(u7["VDD"], ("C17", "100nF", C100N), ("C16", "10uF 25V", C10U), ("C26", "100nF", C100N), ("C25", "10uF 25V", C10U))
s.note("Mounted on Mezzanine BOTTOM (B.Cu, rot=180 -> u.FL at TOP exiting SMA bulkhead).\n"
       "End-to-end SPI + RF TX/RX test via STM32 firmware.\n"
       "C16/C17/C25/C26 sit on B.Cu right beside U7 VDD/GND pads.", (401.32, 330.2))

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
