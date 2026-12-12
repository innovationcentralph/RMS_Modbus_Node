"""LoRa Modbus End Node (non-isolated) - single-sheet schematic (rev B-test3, layout rev 2).
Source: block diagram "LoRa Modbus End Node (non-isolated, C8T6) rev B-test3" (draw.io),
with the MCU kept as STM32F103CBT6 (C8304, 128 KB flash) at Charles's request.

Circuit is unchanged from rev B-test3 (same parts, references and nets; the PCB stays linked).
Layout rev 2 follows Charles's hand-edited HANG TIMER section:
  - IC pins get 5.08 mm wire leads; power symbols and labels line up in a column per side
  - decoupling caps are wired to the supply pin they serve ("Decouples" field = REF.pin)
  - pull-ups/downs hang straight off the lead, test pads tee off their drop
  - dense IC sides get a pad bank tied by labels

Build:  python build_schematic.py      (needs hw-schematic/scripts on the path)
"""
import os
import sys

_DEFAULT_SCRIPTS = (
    r"C:\rms\hw-product-dev\skills\hw-schematic\scripts"
    if os.path.isdir(r"C:\rms\hw-product-dev\skills\hw-schematic\scripts")
    else "/home/claude/hw-schematic/scripts"
)
sys.path.insert(0, os.environ.get("HW_SCHEMATIC", _DEFAULT_SCRIPTS))
from kisch import Sheet, print_report  # noqa: E402

NAME = "LoRa_Modbus_Node"
s = Sheet(NAME, paper="A2")
s.use_lib(NAME, "lib/%s.kicad_sym" % NAME)
s.rail("+5V", "+3V3_AO", "+3V3_SW")
P = NAME + ":"

# generic passives (verified LCSC numbers, JLCPCB basic where available)
C100N = dict(lcsc="C14663", mpn="CC0603KRX7R9BB104", mfr="YAGEO")
C1N = dict(lcsc="C1588", mpn="CL10B102KB8NNNC", mfr="Samsung")             # 1 nF 50 V X7R (basic)
C10U = dict(lcsc="C96446", mpn="CL10A106MA8NRNC", mfr="Samsung")          # 10 uF 25 V X5R
C22U = dict(lcsc="C86295", mpn="CL10A226MP8NUNE", mfr="Samsung")          # 22 uF 10 V X5R
C12P = dict(lcsc="C38523", mpn="CL10C120JB8NNNC", mfr="Samsung")          # 12 pF C0G
C6P8 = dict(lcsc="C1679", mpn="0603CG6R8C500NT", mfr="FH")                # 6.8 pF C0G
R1K = dict(lcsc="C21190", mpn="0603WAF1001T5E", mfr="UNI-ROYAL")
R10K = dict(lcsc="C25804", mpn="0603WAF1002T5E", mfr="UNI-ROYAL")
R22K = dict(lcsc="C31850", mpn="0603WAF2202T5E", mfr="UNI-ROYAL")         # 22.0 kOhm 1% 0603 (basic)
R100K = dict(lcsc="C25803", mpn="0603WAF1003T5E", mfr="UNI-ROYAL")
R453K = dict(lcsc="C667826", mpn="TD03G4533FT", mfr="FH")
R680 = dict(lcsc="C23228", mpn="0603WAF6800T5E", mfr="UNI-ROYAL")
R120 = dict(lcsc="C22787", mpn="0603WAF1200T5E", mfr="UNI-ROYAL")
LED = dict(lcsc="C125099", mpn="LTST-C191KRKT", mfr="Lite-On")

# =====================================================================  AC INPUT
s.section("AC INPUT & PROTECTION  (230 VAC - HAZARDOUS)", (12.7, 12.7), (137.16, 101.6))
# J1: 4-way 5.08 mm terminal (Charles, Dec 2026); pin 3 left empty as a creepage gap between N and PE
j1 = s.part(P + "1715747", "J1", (24.13, 49.53), mirror="y", value="AC IN L/N/PE")
s.nets(j1, {"1": "AC_L_IN", "2": "AC_N", "4": "PE"})
s.nc(j1, "3")
f100 = s.part(P + "Fuse", "F100", (50.8, 45.72), rot=90, value="T1A 250VAC",
              footprint="Fuse:Fuse_Littelfuse_372_D8.50mm", mpn="37211000001", mfr="Littelfuse")
s.nets(f100, {"1": "AC_L_IN", "2": "AC_L"})
rv100 = s.part(P + "MOV-14D471KTR", "RV100", (71.12, 58.42), rot=90, value="MOV-14D471KTR")
s.nets(rv100, {"2": "AC_L", "1": "AC_N"})
ps100 = s.part(P + "IRM-05-5", "PS100", (101.6, 46.99), mirror="x", value="IRM-05-5")
s.nets(ps100, {"AC/L": "AC_L", "AC/N": "AC_N", "V+": "+5V", "V-": "GND"})
# N dips under the MOV so L and N never cross
s.spine("AC_N", (33.02, 48.26), (43.18, 48.26), (43.18, 66.04), (83.82, 66.04), (83.82, 48.26), (87.63, 48.26))
s.decap(ps100["V+"], ("C101", "100nF", C100N), ("C100", "10uF 25V", C10U))
s.r("R100", "1k", (106.68, 81.28), "+5V", "LED_5V_A", rot=90, **R1K)
s.led("D100", "RED +5V", (132.08, 81.28), anode="LED_5V_A", cathode="GND", rot=180, **LED)
s.tp("TP100", "+5V", (66.04, 78.74))
s.tp("TP101", "GND", (76.2, 78.74))
s.tp("TP102", "PE", (25.4, 76.2))
s.flag("+5V", (91.44, 96.52))
s.flag("GND", (109.22, 96.52))
s.flag("PE", (50.8, 83.82))   # PE enters by connector: tell ERC it is driven
s.note("Keep >= 6 mm creepage from L/N\n(J1, F100, RV100, PS100 AC pins)\nto every SELV net. J1.3 is an empty\ngap pin; PE only bonds the RS-485\nshield (J400.4).", (17.78, 101.6))

# =====================================================================  3.3 V BUCK (+3V3_AO)
s.section("3.3 V BUCK  (+3V3_AO ALWAYS-ON)", (154.94, 12.7), (157.48, 101.6))
u200 = s.part(P + "TLV62569DBVR", "U200", (215.9, 45.72), mirror="y", value="TLV62569DBVR")
s.nets(u200, {"EN": "+5V", "VIN": "+5V", "GND": "GND", "SW": "BUCK_SW", "FB": "BUCK_FB"})
s.decap(u200["VIN"], ("C201", "100nF", C100N), ("C200", "10uF 25V", C10U))
s.lead_out(u200["FB"], 12.7)   # room for the BUCK_FB name before R201
s.hang(u200["FB"], "r", "R200", "453k", "+3V3_AO", side=-1, **R453K)
s.inline(u200["FB"], "r", "R201", "100k", "GND", **R100K)
s.lead_out(u200["SW"], 17.78)   # room for the BUCK_SW name before L200
l200 = s.part(P + "SWPA4030S2R2NT", "L200", (251.46, 48.26), value="2.2uH 2.95A", text_side="below")
s.nets(l200, {"1": "BUCK_SW", "2": "+3V3_AO"})
s.decap(l200["2"], ("C202", "22uF 10V", C22U), ("C203", "22uF 10V", C22U))
s.tp("TP200", "+3V3_AO", (299.72, 66.04))
s.flag("+3V3_AO", (299.72, 86.36))   # +3V3_AO leaves the buck through L200: tell ERC it is driven
s.note("Vout = 0.6 V x (1 + R200/R201) = 3.32 V\nFeeds TPL5010 & TPS22918 VIN.", (160.02, 99.06))

# =====================================================================  3.3 V LOAD SWITCH (+3V3_SW)
s.section("3.3 V LOAD SWITCH  (+3V3_SW)", (317.5, 12.7), (124.46, 101.6))
u250 = s.part(P + "TPS22918DBVR", "U250", (381.0, 45.72), value="TPS22918DBVR",
              mpn="TPS22918DBVR", mfr="Texas Instruments")
s.nets(u250, {"VIN": "+3V3_AO", "GND": "GND", "ON": "WDT_ON",
              "VOUT": "+3V3_SW", "QOD": "+3V3_SW", "CT": "LSW_CT"})
s.decap(u250["VIN"], ("C250", "100nF", C100N))
s.decap(u250["VOUT"], ("C251", "100nF", C100N))
s.hang(u250["CT"], "c", "C252", "1nF 50V", "GND", tee=10.16, **C1N, fields={"Note": "soft-start slew limit"})
s.tp_on(u250["ON"], "TP251", side=1)
s.pull(u250["ON"], "R250", "10k", "+3V3_AO", **R10K, fields={"Note": "default ON when JP250 open"})
jp250 = s.part(P + "Conn_01x02", "JP250", (327.66, 58.42), mirror="y", value="WDT",
               footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
               lcsc="C492401", mpn="PZ254V-11-02P", mfr="XFCN")
s.nets(jp250, {"1": "WDT_ON", "2": "WDT_RSTN"})
s.tp_on(jp250["2"], "TP252", side=1)
s.tp("TP250", "+3V3_SW", (429.26, 71.12))
s.flag("+3V3_SW", (429.26, 30.48))   # +3V3_SW leaves the load switch: tell ERC it is driven
s.note("Fit JP250 ('WDT') in production only.\nRemove for SWD debug / ROM bootloader.\nQOD -> +3V3_SW discharges rail in 320 ms off-time.", (322.58, 104.14))

# =====================================================================  INDICATORS & BUTTONS
s.section("INDICATORS & BUTTONS", (447.04, 12.7), (134.62, 101.6))
for i, (net, txt) in enumerate((("+3V3_SW", "PWR"), ("LED_LORA", "LORA TX"),
                               ("LED_RS485", "RS-485"), ("LED_FAULT", "FAULT"))):
    y = 33.02 + i * 12.7
    r = s.r("R70%d" % i, "1k", (474.98, y), net, "LED%d_A" % i, rot=90, **R1K)
    s.led("D70%d" % i, "RED %s" % txt, (500.38, y), anode="LED%d_A" % i, cathode="GND", rot=180, **LED)
    if i:
        s.lead_out(r["1"], 5.08)
        s.tp_on(r["1"], "TP70%d" % (i - 1), side=-1)
sw700 = s.part(P + "KSC221JLFS", "SW700", (543.56, 60.96), value="USER")
s.nets(sw700, {"3": "BTN_USER", "4": "BTN_USER", "1": "GND", "2": "GND"})
s.pull(sw700["3"], "R704", "10k", "+3V3_SW", tp="TP703", **R10K)
s.inline(sw700["3"], "c", "C700", "100nF", "GND", **C100N)
# RESET button: pulls TPL5010 DELAY/M_RST to +3V3_AO for full power cycle
sw701 = s.part(P + "KSC221JLFS", "SW701", (543.56, 93.98), value="RESET",
               mpn="KSC221JLFS", mfr="C&K")
s.nets(sw701, {"3": "+3V3_AO", "4": "+3V3_AO", "1": "WDT_MRST", "2": "WDT_MRST"})
s.tp_on(sw701["1"], "TP704", side=1)
s.note("RESET -> TPL5010 M_RST\n(full power cycle when JP250 fitted)", (452.12, 104.14))

# =====================================================================  HANG TIMER (WATCHDOG)
# layout as Charles rearranged it by hand (Dec 2026)
s.section("HANG TIMER  (POWER-CYCLE WATCHDOG)", (12.7, 121.92), (137.16, 76.2))
u800 = s.part(P + "TPL5010DDCR", "U800", (72.39, 143.51), value="TPL5010DDCR",
              mpn="TPL5010DDCR", mfr="Texas Instruments")
s.nets(u800, {"VDD": "+3V3_AO", "GND": "GND", "DELAY/M_RST": "WDT_MRST",
              "RSTn": "WDT_RSTN", "DONE": "WDT_DONE"})
s.nc(u800, "5")   # WAKE unused
s.decap(u800["VDD"], ("C800", "100nF", C100N))
s.pull(u800["DELAY/M_RST"], "R800", "22k 1%", "GND", tp="TP801", **R22K, fields={"Note": "REXT 60 s window"})
s.pull(u800["DONE"], "R801", "100k", "GND", tp="TP800", **R100K, fields={"Note": "keep DONE low while +3V3_SW off"})
s.tp("TP802", "+3V3_AO", (20.32, 139.7))
s.note("Always-on (+3V3_AO): REXT 22.0k 1% = 60 s window.\n"
       "MCU sends DONE rising edge once per window.\n"
       "Miss DONE or press RESET -> RSTn low 320 ms -> rail off.\n"
       "WAKE n.c.; nothing on +3V3_AO back-powers MCU.", (17.78, 184.15))

# =====================================================================  DATA BUFFER FLASH
s.section("DATA BUFFER FLASH", (12.7, 203.2), (137.16, 144.78))
u600 = s.part(P + "W25Q32JVSNIQ", "U600", (82.55, 256.54), value="W25Q32JVSNIQ")
s.nets(u600, {"~{CS}": "FLASH_CS", "DO(IO1)": "FLASH_MISO", "WP#(IO2)": "+3V3_SW", "GND": "GND",
              "VCC": "+3V3_SW", "HOLD#orRESET#(IO3)": "+3V3_SW", "CLK": "FLASH_SCK", "DI(IO0)": "FLASH_MOSI"})
s.decap(u600["VCC"], ("C600", "100nF", C100N))
s.pull(u600["~{CS}"], "R600", "10k", "+3V3_SW", tp="TP600", **R10K)
s.tp_on(u600["DI(IO0)"], "TP603", side=1)
s.tp_bank([("TP601", "FLASH_MISO"), ("TP602", "FLASH_SCK")], (40.64, 284.48), face="left")

# =====================================================================  MICROCONTROLLER
s.section("MICROCONTROLLER  STM32F103CBT6", (154.94, 121.92), (233.68, 226.06))
u300 = s.part(P + "STM32F103CBT6", "U300", (276.86, 213.36), value="STM32F103CBT6")
s.nets(u300, {
    "1": "+3V3_SW", "24": "+3V3_SW", "36": "+3V3_SW", "48": "+3V3_SW", "9": "+3V3_SW",
    "23": "GND", "35": "GND", "47": "GND", "8": "GND",
    "7": "NRST", "10": "WDT_DONE",
    "11": "RS485_DE", "12": "RS485_TX", "13": "RS485_RX",
    "14": "LORA_NSS", "15": "LORA_SCK", "16": "LORA_MISO", "17": "LORA_MOSI",
    "18": "LORA_BUSY", "19": "LORA_DIO1", "20": "BOOT1", "21": "LORA_NRST", "22": "LORA_ANT_SW",
    "44": "BOOT0", "43": "LED_FAULT", "42": "LED_RS485", "41": "LED_LORA",
    "37": "SWCLK", "34": "SWDIO", "31": "UART1_RX", "30": "UART1_TX", "29": "BTN_USER",
    "28": "FLASH_MOSI", "27": "FLASH_MISO", "26": "FLASH_SCK", "25": "FLASH_CS"})
s.nets(u300, {"3": "LSE_IN", "4": "LSE_OUT", "5": "HSE_IN", "6": "HSE_OUT"}, label=True)
s.nc(u300, "2", "32", "33", "38", "39", "40", "45", "46")
# decoupling: each cap wired to the pin it sits next to on the PCB
s.decap(u300["48"], ("C305", "100nF", C100N), ("C306", "10uF 25V", C10U))   # VDD_3
s.decap(u300["36"], ("C300", "100nF", C100N), ("C301", "100nF", C100N))     # VDD_2
s.decap(u300["24"], ("C302", "100nF", C100N))                                # VDD_1
s.decap(u300["9"], ("C303", "100nF", C100N), ("C304", "10uF 25V", C10U))    # VDD_A
# BOOT straps
s.pull(u300["20"], "R301", "10k", "GND", mode="out", **R10K)
# LSE 32.768 kHz
y301 = s.part(P + "FC-135R32.768kHz7.0pF20PPM", "Y301", (182.88, 132.08), value="32.768kHz 7pF")
s.nets(y301, {"2": "LSE_IN", "1": "LSE_OUT"}, label=True)
s.lead_out(y301["1"], 7.62)
s.lead_out(y301["2"], 7.62)
s.hang(y301["1"], "c", "C307", "6.8pF", "GND", **C6P8)
s.hang(y301["2"], "c", "C308", "6.8pF", "GND", **C6P8)
# HSE 8 MHz
y300 = s.part(P + "7B008000I01", "Y300", (182.88, 160.02), rot=180, value="8MHz 10pF")
s.nets(y300, {"IN": "HSE_IN", "OUT": "HSE_OUT", "GND": "GND"}, label=True)
s.hang(y300["IN"], "c", "C309", "12pF", "GND", mode="out", **C12P)
s.hang(y300["OUT"], "c", "C310", "12pF", "GND", **C12P)
s.tp("TP306", "+3V3_SW", (233.68, 254.0))
# service header (mirrored: even pins face the MCU)
j300 = s.part(P + "FTSH-105-01-F-DV-K", "J300", (353.06, 264.16), mirror="y", value="SWD + UART + BOOT0")
s.nets(j300, {"1": "+3V3_SW", "2": "SWDIO", "3": "GND", "4": "SWCLK", "5": "GND",
              "6": "UART1_RX", "7": "BOOT0", "8": "UART1_TX", "9": "GND", "10": "NRST"})
s.hang(j300["10"], "c", "C311", "100nF", "GND", tp="TP300", **C100N, fields={"Note": "place close to U300.7 (NRST)"})
s.pull(j300["7"], "R300", "10k", "GND", tp="TP301", mode="out", **R10K)
# FTDI programming header (3.3 V logic on PA9/PA10): 1 GND | 2 5V in | 3 TX | 4 RX
j301 = s.header("J301", 4, (320.04, 287.02), value="FTDI UART",
                lcsc="C492403", mpn="PZ254V-11-04P", mfr="XFCN")
s.nets(j301, {"1": "GND", "2": "FTDI_5V", "3": "FTDI_TX", "4": "FTDI_RX"})
s.lead_out(j301["4"], 2.54)   # short lead: the TX wire passes in front of it
s.d("D300", "B5819W", (292.1, 289.56), anode="FTDI_5V", cathode="+5V",
    lcsc="C8598", mpn="B5819W SL", mfr="JSCJ", fields={"Note": "adapter 5V -> board +5V; no back-feed into the adapter"})
s.r("R302", "1k", (299.72, 297.18), "UART1_TX", "FTDI_TX", rot=90, **R1K)
s.r("R303", "1k", (299.72, 304.8), "UART1_RX", "FTDI_RX", rot=90, **R1K)
# manual boot jumper: fitted = BOOT0 high (USART1 bootloader); open = R300 holds BOOT0 low
jp301 = s.part(P + "Conn_01x02", "JP301", (320.04, 312.42), value="BOOT0",
               footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
               lcsc="C492401", mpn="PZ254V-11-02P", mfr="XFCN")
s.nets(jp301, {"1": "BOOT0"}, label=True, anchor=False)
s.nets(jp301, {"2": "+3V3_SW"})
s.note("J301 FTDI (3.3 V logic): 1 GND | 2 5V in (D300) | 3 TX -> adapter RXD | 4 RX <- adapter TXD.\n"
       "Flash over USART1: fit JP301 (BOOT0), remove JP250, then plug in the adapter (it powers the board).", (264.16, 330.2))
s.tp_bank([("TP302", "SWDIO"), ("TP303", "SWCLK"), ("TP304", "UART1_TX"), ("TP305", "UART1_RX")],
          (335.28, 302.26), face="left")
s.note("J300 (Cortex 10-pin, custom): 1 +3V3_SW | 2 SWDIO | 3 GND | 4 SWCLK | 5 GND\n"
       "6 UART1_RX | 7 BOOT0 | 8 UART1_TX | 9 GND | 10 NRST\n"
       "Field update: pull pin 7 high + reset = USART1 bootloader (remove JP250 for SWD).\n"
       "PA0 (pin 10) = WDT_DONE (1 rising edge / 60 s). NRST = SWD debug reset only.", (160.02, 330.2))

# =====================================================================  RS-485
s.section("RS-485 MODBUS RTU (NON-ISOLATED)", (393.7, 121.92), (187.96, 106.68))
u400 = s.part(P + "SN65HVD72DR", "U400", (434.34, 172.72), mirror="x", value="SN65HVD72DR")
s.nets(u400, {"RO": "RS485_RX", "~{RE}": "RS485_DE", "DE": "RS485_DE", "DI": "RS485_TX",
              "VCC": "+3V3_SW", "GND": "GND", "A": "RS485_A", "B": "RS485_B"})
s.decap(u400["VCC"], ("C400", "100nF", C100N))
s.tp_on(u400["DI"], "TP400", side=-1)
s.tp_on(u400["RO"], "TP402", side=1)
s.tp_bank([("TP401", "RS485_DE")], (411.48, 154.94), face="left")
# bus: A runs straight to J400.1; B dips low so bias, termination and TVS fit between them
s.r("R400", "680", (467.36, 162.56), "+3V3_SW", "RS485_A", **R680, fields={"Note": "fail-safe bias"})
s.tp("TP403", "RS485_A", (477.52, 166.37))
s.r("R401", "680", (467.36, 203.2), "RS485_B", "GND", **R680, fields={"Note": "fail-safe bias"})
s.tp("TP404", "RS485_B", (482.6, 196.85), rot=180)
s.r("R402", "120", (490.22, 180.34), "RS485_A", "RS485_TERM", **R120)
jp400 = s.part(P + "Conn_01x02", "JP400", (497.84, 186.69), value="TERM 120R",
               footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
               lcsc="C492401", mpn="PZ254V-11-02P", mfr="XFCN")
s.nets(jp400, {"1": "RS485_TERM", "2": "RS485_B"})
d400 = s.part(P + "PSM712-LF-T7", "D400", (515.62, 182.88), value="PSM712")
s.nets(d400, {"1": "RS485_A", "2": "RS485_B", "3": "GND"})
j400 = s.part(P + "1715747", "J400", (556.26, 175.26), value="RS-485 A/B/COM/SHLD")
s.nets(j400, {"1": "RS485_A", "2": "RS485_B", "3": "GND", "4": "PE"})
s.spine("RS485_A", (449.58, 171.45), (547.37, 171.45))
s.spine("RS485_B", (449.58, 173.99), (462.28, 173.99), (462.28, 194.31), (535.94, 194.31),
        (535.94, 173.99), (547.37, 173.99))
s.note("Fit JP400 at the bus end only.", (487.68, 215.9))

# =====================================================================  LORA
s.section("LORA SX1262 MODULE (INNOV)", (393.7, 233.68), (187.96, 114.3))
u500 = s.part(P + "LORA_SMD_PAD", "U500", (487.68, 279.4), value="SX1262 module (Innov)",
              footprint=NAME + ":SX12XX", fields={"Note": "own module; no LCSC"})
s.nets(u500, {"VDD": "+3V3_SW", "ANT_SW": "LORA_ANT_SW", "DIO1": "LORA_DIO1", "BUSY": "LORA_BUSY",
              "NRST": "LORA_NRST", "MISO": "LORA_MISO", "MOSI": "LORA_MOSI", "NSS": "LORA_NSS",
              "SCK": "LORA_SCK", "GND": "GND"})
s.decap(u500["VDD"], ("C501", "100nF", C100N), ("C500", "10uF 25V", C10U))
s.tp_on(u500["NRST"], "TP503", side=1)
s.tp_on(u500["MISO"], "TP504", side=-1)
s.tp_bank([("TP500", "LORA_ANT_SW"), ("TP501", "LORA_DIO1"), ("TP502", "LORA_BUSY")], (444.5, 307.34), face="left")
s.tp_bank([("TP505", "LORA_MOSI"), ("TP506", "LORA_NSS"), ("TP507", "LORA_SCK")], (530.86, 307.34), face="left")

rep = s.save(NAME + ".kicad_sch")
print_report(rep)
