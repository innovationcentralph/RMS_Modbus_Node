"""Generate LoRa_Modbus_Node-placement.json (Mode A: free 4-layer board sizing)
directly from real KiCad footprints in lib/LoRa_Modbus_Node.pretty, KiCad 9
standard footprints, and out/LoRa_Modbus_Node.net.

Run:
  python build_placement.py
"""

import json
import os
import sys

PROJ = os.path.dirname(os.path.abspath(__file__))
SKILL_SCRIPTS = r"C:\rms\hw-product-dev\skills\hw-board-placement\scripts"
KICAD_STD_FP = r"C:\Program Files\KiCad\9.0\share\kicad\footprints"

sys.path.insert(0, SKILL_SCRIPTS)
import extract_footprints as ef  # noqa: E402
import placement_check as pc  # noqa: E402
import plan_svg as ps  # noqa: E402


def load_real_parts_and_nets():
    pretty_dir = os.path.join(PROJ, "lib", "LoRa_Modbus_Node.pretty")
    net_path = os.path.join(PROJ, "out", "LoRa_Modbus_Node.net")
    pretty_sizes = ef.scan_pretty(pretty_dir)
    data = ef.parse_netlist(net_path, pretty_sizes)

    std_cache = {}
    parts = {}
    for c in data["components"]:
        if c["w"] is None and ":" in c["footprint"]:
            lib, fp = c["footprint"].split(":", 1)
            key = c["footprint"]
            if key not in std_cache:
                p = os.path.join(KICAD_STD_FP, lib + ".pretty", fp + ".kicad_mod")
                if os.path.isfile(p):
                    std_cache[key] = ef.inspect_footprint_node(ef.parse_sexpr(open(p, encoding="utf-8").read()))
                else:
                    std_cache[key] = None
            info = std_cache[key]
            if info:
                for k in ("w", "h", "body_w", "body_h", "mount", "pin1", "size_source", "fp_offset"):
                    if k in info:
                        c[k] = info[k]
        # Merge fp_offset from pretty_sizes if present
        fp_short = c["footprint"].split(":", 1)[-1]
        if fp_short in pretty_sizes and "fp_offset" in pretty_sizes[fp_short]:
            c["fp_offset"] = pretty_sizes[fp_short]["fp_offset"]
        parts[c["ref"]] = c

    return parts, data["nets"]


def classify_net(name):
    low = name.lower()
    if any(k in low for k in ("gnd", "+5v", "+3v3", "pe", "ac_l", "ac_n")):
        return "power"
    if any(k in low for k in ("hse_", "lse_", "_sck")):
        return "clock"
    if "lora_" in low or "flash_" in low or "swd" in low or "rs485_a" in low or "rs485_b" in low:
        return "highspeed"
    return "signal"


def build():
    real_parts, raw_nets = load_real_parts_and_nets()

    # Board dimensions (Mode A - Free Placement, 4-layer FR4, single-side SMT top, bed-of-nails bottom)
    # 150 x 94 mm gives generous >= 7.5 mm mains creepage, clean RF antenna keepout on right edge,
    # zero cramped THT/TP collisions, and short straight signal paths around U300 (rot=0).
    BW, BH = 150.0, 94.0

    # Placement table: ref -> (x, y, rot, side, category, domain, role, extras)
    # Coordinates are component body centres in mm from top-left (0, 0).
    LAYOUT = {
        # ---- 1. MAINS 230 VAC INPUT & PROTECTION (top-left, hazardous domain, x <= 24, y <= 39) ----
        "J100":  (6.5,   22.0,  90, "F", "power", "mains", "edge_connector", {"locked": True, "edge_ok": True, "height_mm": 13.5}),
        "F100":  (17.5,  14.5,   0, "F", "power", "mains", "protection",     {"height_mm": 8.5}),
        "RV100": (17.5,  29.5,  90, "F", "power", "mains", "protection",     {"height_mm": 20.0}),

        # ---- 2. ISOLATED AC-DC MODULE (bridges mains -> lv across x=25..71, milled slot at x=30) ----
        # IRM-05-5 is 45.7 x 25.4 mm; AC pins on left (-19.25 mm), +5V/GND on right (+19.25 mm)
        "PS100": (48.0,  22.0,   0, "F", "power", "mains", "power_module",   {"bridges_domains": ["mains", "lv"], "height_mm": 15.0}),

        # ---- 3. +5V FILTER/LED & 3.3V ALWAYS-ON BUCK (+3V3_AO) (top-center-right, x=72..106, y=7..38) ----
        "C100":  (73.2,  16.0,  90, "F", "power", "lv", "decoupling", {"target": "PS100"}),
        "C101":  (73.2,  19.8,  90, "F", "power", "lv", "decoupling", {"target": "PS100"}),
        "R100":  (73.2,  24.5,  90, "F", "power", "lv", "passive",    {}),
        "D100":  (73.2,  28.3,  90, "F", "power", "lv", "indicator",  {}),

        # TLV62569DBVR buck hot loop (tight cluster <= 5.5 mm gaps, zero overlaps)
        "R200":  (86.5,  10.2,   0, "F", "power", "lv", "passive",    {}),
        "R201":  (90.5,  10.2,   0, "F", "power", "lv", "passive",    {}),
        "C200":  (81.6,  15.0,  90, "F", "power", "lv", "decoupling", {"target": "U200"}),
        "C201":  (83.6,  15.0,  90, "F", "power", "lv", "decoupling", {"target": "U200", "hot_loop": "buck_3v3"}),
        "U200":  (86.8,  15.0,   0, "F", "power", "lv", "switcher",   {"hot_loop": "buck_3v3"}),
        "L200":  (92.0,  15.0,   0, "F", "power", "lv", "switcher",   {"hot_loop": "buck_3v3", "height_mm": 3.0}),
        "C202":  (89.8,  19.0,   0, "F", "power", "lv", "passive",    {"hot_loop": "buck_3v3"}),
        "C203":  (86.0,  19.0,   0, "F", "power", "lv", "passive",    {"hot_loop": "buck_3v3"}),

        # ---- 4. 3.3V LOAD SWITCH (+3V3_SW) & WDT JUMPER (x=78..102, y=24..37) ----
        "C250":  (82.0,  27.5,  90, "F", "power", "lv", "decoupling", {"target": "U250"}),
        "U250":  (86.0,  27.5,   0, "F", "power", "lv", "ic",         {}),
        "C251":  (90.0,  27.5,  90, "F", "power", "lv", "decoupling", {"target": "U250"}),
        "C252":  (86.0,  31.5,   0, "F", "power", "lv", "passive",    {}),
        "R250":  (82.0,  31.5,   0, "F", "power", "lv", "passive",    {}),
        "JP250": (96.0,  29.5,   0, "F", "power", "lv", "connector",  {"height_mm": 8.5}),

        # ---- 5. LORA SX1262 MODULE (right edge, rot=270 -> pins face LEFT toward MCU, antenna sits inside keepout) ----
        # SX12XX pads span X=107.2..136.1 mm, antenna end sits X=136.5..149.5 mm over ko_rf_ant
        "U500":  (121.5, 29.0, 270, "F", "comms", "lv", "rf_module",  {"edge_ok": True, "height_mm": 3.5}),
        "C501":  (104.2, 25.5,  90, "F", "comms", "lv", "decoupling", {"target": "U500"}),
        "C500":  (104.2, 31.0,  90, "F", "comms", "lv", "decoupling", {"target": "U500"}),

        # ---- 6. HANG TIMER / POWER-CYCLE WATCHDOG (left-middle, safely >= 8 mm below mains) ----
        "U800":  (41.0,  51.0,   0, "F", "power", "lv", "ic",         {}),
        "C800":  (37.0,  51.0,  90, "F", "power", "lv", "decoupling", {"target": "U800"}),
        "R800":  (41.0,  55.0,   0, "F", "power", "lv", "passive",    {}),
        "R801":  (46.0,  51.0,  90, "F", "power", "lv", "passive",    {}),

        # ---- 7. INDICATORS & BUTTONS (bottom-left edge for easy user/enclosure visibility & press) ----
        "D700":  (14.0,  62.0,   0, "F", "user", "lv", "indicator",  {}),
        "R700":  (14.0,  65.0,   0, "F", "user", "lv", "passive",    {}),
        "D701":  (20.0,  62.0,   0, "F", "user", "lv", "indicator",  {}),
        "R701":  (20.0,  65.0,   0, "F", "user", "lv", "passive",    {}),
        "D702":  (26.0,  62.0,   0, "F", "user", "lv", "indicator",  {}),
        "R702":  (26.0,  65.0,   0, "F", "user", "lv", "passive",    {}),
        "D703":  (32.0,  62.0,   0, "F", "user", "lv", "indicator",  {}),
        "R703":  (32.0,  65.0,   0, "F", "user", "lv", "passive",    {}),
        "SW700": (18.0,  78.0,   0, "F", "user", "lv", "switch",     {"height_mm": 3.5}),
        "R704":  (25.5,  76.5,   0, "F", "user", "lv", "passive",    {}),
        "C700":  (25.5,  79.5,   0, "F", "user", "lv", "passive",    {}),
        "SW701": (36.0,  78.0,   0, "F", "user", "lv", "switch",     {"height_mm": 3.5}),

        # ---- 8. DATA BUFFER FLASH (directly above U300 pins 25..28) ----
        "U600":  (71.5,  48.0,   0, "F", "processing", "lv", "ic",         {}),
        "C600":  (66.5,  48.0,  90, "F", "processing", "lv", "decoupling", {"target": "U600"}),
        "R600":  (76.5,  48.0,  90, "F", "processing", "lv", "passive",    {}),

        # ---- 9. MICROCONTROLLER CORE (STM32F103CBT6 at rot=0, center of board) ----
        # U300 is 10.6 x 10.6 mm at (78.0, 62.0): x=72.7..83.3, y=56.7..67.3
        "U300":  (78.0,  62.0,   0, "F", "processing", "lv", "mcu",        {"height_mm": 1.6}),
        # Decoupling caps tightly ringing U300 (edge-to-edge <= 2.5 mm)
        "C300":  (74.5,  54.6,   0, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C301":  (78.5,  54.6,   0, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C302":  (85.2,  58.5,  90, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C303":  (85.2,  62.5,  90, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C304":  (85.2,  66.5,  90, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C305":  (70.8,  59.0,  90, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C306":  (70.8,  63.0,  90, "F", "processing", "lv", "decoupling", {"target": "U300"}),
        "C311":  (70.8,  67.0,  90, "F", "processing", "lv", "passive",    {}),  # NRST cap
        # Crystals tucked directly below U300 pins 3..6 (edge-to-edge ~3.0 mm, far from edges & buck)
        "Y301":  (74.5,  71.5,   0, "F", "processing", "lv", "crystal",    {"target": "U300"}),
        "C307":  (70.5,  71.5,  90, "F", "processing", "lv", "passive",    {}),
        "C308":  (74.5,  74.5,   0, "F", "processing", "lv", "passive",    {}),
        "Y300":  (80.5,  72.0,   0, "F", "processing", "lv", "crystal",    {"target": "U300"}),
        "C309":  (80.5,  75.8,   0, "F", "processing", "lv", "passive",    {}),
        "C310":  (85.2,  72.0,  90, "F", "processing", "lv", "passive",    {}),
        # Straps & Service header (J300 directly above-right of U300 pins 30..37, easy cable plug-in)
        "R300":  (82.5,  54.6,   0, "F", "processing", "lv", "passive",    {}),  # BOOT0
        "R301":  (88.5,  66.5,  90, "F", "processing", "lv", "passive",    {}),  # BOOT1
        "J300":  (88.0,  47.0,   0, "F", "processing", "lv", "connector",  {"height_mm": 6.0}),

        # ---- 10. RS-485 MODBUS RTU (bottom-right: U400 -> bias/term -> D400 TVS -> J400 bottom edge) ----
        "U400":  (108.0, 62.0,   0, "F", "field", "lv", "ic",             {}),
        "C400":  (103.0, 62.0,  90, "F", "field", "lv", "decoupling",     {"target": "U400"}),
        "R400":  (114.5, 59.5,   0, "F", "field", "lv", "passive",        {}),
        "R401":  (114.5, 62.5,   0, "F", "field", "lv", "passive",        {}),
        "R402":  (114.5, 65.5,   0, "F", "field", "lv", "passive",        {}),
        "JP400": (121.0, 62.5,   0, "F", "field", "lv", "connector",      {"height_mm": 8.5}),
        "D400":  (124.0, 74.0,   0, "F", "field", "lv", "protection",     {}),
        "J400":  (124.0, 86.0,   0, "F", "field", "lv", "edge_connector", {"locked": True, "edge_ok": True, "height_mm": 12.0}),

        # ---- 11. BED-OF-NAILS TEST POINTS (ALL 35 on Bottom B.Cu, >= 3.5 mm pitch, >= 3 mm edge, clear of THT) ----
        # Power / AC section TPs (safely >= 3 mm clear of PS100 THT y=9..35 and mains)
        "TP100": (74.0,  38.5,   0, "B", "power",      "lv",    "testpoint", {}),
        "TP101": (78.0,  38.5,   0, "B", "power",      "lv",    "testpoint", {}),
        "TP102": (12.0,  42.0,   0, "B", "power",      "mains", "testpoint", {"waive": "PE earth pad near mains entry"}),
        "TP200": (90.0,  22.5,   0, "B", "power",      "lv",    "testpoint", {}),
        "TP250": (86.0,  36.5,   0, "B", "power",      "lv",    "testpoint", {}),
        "TP251": (90.0,  36.5,   0, "B", "power",      "lv",    "testpoint", {}),
        "TP252": (94.0,  36.5,   0, "B", "power",      "lv",    "testpoint", {}),

        # Watchdog TPs (under U800 area)
        "TP800": (44.0,  46.0,   0, "B", "power",      "lv", "testpoint", {}),
        "TP801": (44.0,  50.0,   0, "B", "power",      "lv", "testpoint", {}),
        "TP802": (44.0,  54.0,   0, "B", "power",      "lv", "testpoint", {}),

        # Indicators & Buttons TPs (under user I/O area)
        "TP700": (14.0,  70.0,   0, "B", "user",       "lv", "testpoint", {}),
        "TP701": (18.5,  70.0,   0, "B", "user",       "lv", "testpoint", {}),
        "TP702": (23.0,  70.0,   0, "B", "user",       "lv", "testpoint", {}),
        "TP703": (27.5,  70.0,   0, "B", "user",       "lv", "testpoint", {}),
        "TP704": (36.0,  70.0,   0, "B", "user",       "lv", "testpoint", {}),

        # Flash SPI TPs (row under U600)
        "TP600": (56.0,  52.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP601": (60.0,  52.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP602": (64.0,  52.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP603": (68.0,  52.0,   0, "B", "processing", "lv", "testpoint", {}),

        # MCU SWD / UART / BOOT / NRST / +3V3_SW TPs (clean 4 mm grid below/beside U300)
        "TP300": (62.0,  66.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP301": (62.0,  70.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP302": (66.0,  81.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP303": (70.0,  81.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP304": (74.0,  81.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP305": (78.0,  81.0,   0, "B", "processing", "lv", "testpoint", {}),
        "TP306": (82.0,  81.0,   0, "B", "processing", "lv", "testpoint", {}),

        # RS-485 TPs (under U400 / D400, clear of JP400 & J400 THT pads)
        "TP400": (104.0, 69.0,   0, "B", "field",      "lv", "testpoint", {}),
        "TP401": (108.0, 69.0,   0, "B", "field",      "lv", "testpoint", {}),
        "TP402": (112.0, 69.0,   0, "B", "field",      "lv", "testpoint", {}),
        "TP403": (118.0, 74.0,   0, "B", "field",      "lv", "testpoint", {}),
        "TP404": (130.0, 74.0,   0, "B", "field",      "lv", "testpoint", {}),

        # LoRa SX1262 interface TPs (2x4 grid on 4 mm pitch under U500 signal side, outside antenna keepout!)
        "TP500": (106.0, 44.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP501": (110.0, 44.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP502": (114.0, 44.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP503": (118.0, 44.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP504": (106.0, 48.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP505": (110.0, 48.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP506": (114.0, 48.0,   0, "B", "comms",      "lv", "testpoint", {}),
        "TP507": (118.0, 48.0,   0, "B", "comms",      "lv", "testpoint", {}),
    }

    # Verify 100% coverage of schematic parts
    missing_from_layout = sorted(set(real_parts.keys()) - set(LAYOUT.keys()))
    extra_in_layout = sorted(set(LAYOUT.keys()) - set(real_parts.keys()))
    if missing_from_layout or extra_in_layout:
        raise RuntimeError(f"Layout mismatch! Missing: {missing_from_layout}, Extra: {extra_in_layout}")

    components = []
    for ref in sorted(LAYOUT.keys()):
        x, y, rot, side, cat, dom, role, extras = LAYOUT[ref]
        rp = real_parts[ref]
        comp = {
            "ref": ref,
            "value": rp["value"],
            "footprint": rp["footprint"],
            "category": cat,
            "domain": dom,
            "role": role,
            "mount": "pad" if role == "testpoint" else rp["mount"],
            "side": side,
            "x": x,
            "y": y,
            "rot": rot,
            "w": rp["w"],
            "h": rp["h"],
            "body_w": rp["body_w"],
            "body_h": rp["body_h"],
            "pin1": rp.get("pin1"),
        }
        if rp.get("fp_offset"):
            comp["fp_offset"] = rp["fp_offset"]
        comp.update(extras)
        components.append(comp)

    # Add 3 asymmetric global fiducials for JLCPCB top-side SMT assembly (all in SELV domain, >= 6.4 mm from mains)
    components.extend([
        {"ref": "FID1", "value": "Fiducial", "footprint": "Fiducial:Fiducial_1mm_Mask2mm", "category": "other", "domain": "lv", "role": "fiducial", "mount": "pad", "side": "F", "x": 12.0,  "y": 87.0, "rot": 0, "w": 2.0, "h": 2.0},
        {"ref": "FID2", "value": "Fiducial", "footprint": "Fiducial:Fiducial_1mm_Mask2mm", "category": "other", "domain": "lv", "role": "fiducial", "mount": "pad", "side": "F", "x": 98.0,  "y": 5.5,  "rot": 0, "w": 2.0, "h": 2.0},
        {"ref": "FID3", "value": "Fiducial", "footprint": "Fiducial:Fiducial_1mm_Mask2mm", "category": "other", "domain": "lv", "role": "fiducial", "mount": "pad", "side": "F", "x": 143.0, "y": 80.0, "rot": 0, "w": 2.0, "h": 2.0},
    ])

    nets = []
    for n in raw_nets:
        kind = classify_net(n["name"])
        # Filter out TP pins from ratsnest display so signal bundles stay clean
        pins = [p for p in n["pins"] if not p.startswith("TP")]
        if len(pins) >= 2:
            entry = {"name": n["name"], "kind": kind, "pins": pins}
            if n["name"].startswith(("HSE_", "LSE_")):
                entry["max_length_mm"] = 18.0
            elif kind == "clock":
                entry["max_length_mm"] = 95.0  # SPI SCK <= 8 MHz on 4L solid-GND board
            nets.append(entry)

    plan = {
        "project": "LoRa Modbus End Node (Non-Isolated, Rev B-test3)",
        "revision": "B",
        "board": {
            "width": BW,
            "height": BH,
            "corner_radius": 2.5,
            "layers": 4,
            "thickness_mm": 1.6,
            "edge_clearance_mm": 1.0,
            "fit_mode": "free",
            "datum": "top-left",
        },
        "assembly": {
            "channel": "JLCPCB assembly",
            "smt_sides": "top",
            "tp_side": "B",
            "tp_min_pitch_mm": 2.54,
            "tp_edge_clearance_mm": 3.0,
        },
        "mounting_holes": [
            {"id": "H1", "x": 4.5,   "y": 4.5,  "drill_mm": 3.2, "keepout_d_mm": 6.5, "plated": False},
            {"id": "H2", "x": 124.0, "y": 4.5,  "drill_mm": 3.2, "keepout_d_mm": 6.5, "plated": False},  # pulled left of RF antenna keepout
            {"id": "H3", "x": 4.5,   "y": 89.5, "drill_mm": 3.2, "keepout_d_mm": 6.5, "plated": False},
            {"id": "H4", "x": 145.5, "y": 89.5, "drill_mm": 3.2, "keepout_d_mm": 6.5, "plated": False},
        ],
        "domains": [
            {"id": "mains", "label": "Mains 230 VAC (HAZARD)", "hazard": True},
            {"id": "lv",    "label": "SELV 5V / 3.3V",         "hazard": False},
        ],
        "isolation_barriers": [
            {
                "from_domain": "mains",
                "to_domain": "lv",
                "min_creepage_mm": 6.4,
                "note": "IEC 62368-1 reinforced 230 VAC mains to SELV (>= 6.4 mm)",
                "slot": {"x1": 42.0, "y1": 11.0, "x2": 42.0, "y2": 37.0, "width_mm": 2.0},
            }
        ],
        "zones": [
            {"id": "z_mains", "label": "MAINS 230VAC (HAZARD)", "category": "power",      "domain": "mains", "x": 1.5,   "y": 9.0,  "w": 24.0, "h": 31.0},
            {"id": "z_acdc",  "label": "AC-DC & 3V3 BUCK/LSW",  "category": "power",      "domain": "lv",    "x": 26.5,  "y": 8.0,  "w": 72.5, "h": 31.5},
            {"id": "z_wdt",   "label": "HANG TIMER (TPL5010)",  "category": "power",      "domain": "lv",    "x": 34.0,  "y": 44.0, "w": 16.0, "h": 14.5},
            {"id": "z_user",  "label": "LEDS & BUTTONS",        "category": "user",       "domain": "lv",    "x": 9.5,   "y": 58.0, "w": 33.5, "h": 27.0},
            {"id": "z_mcu",   "label": "MCU + FLASH + SWD",     "category": "processing", "domain": "lv",    "x": 54.0,  "y": 41.5, "w": 40.5, "h": 42.5},
            {"id": "z_rs485", "label": "RS-485 MODBUS RTU",     "category": "field",      "domain": "lv",    "x": 100.0, "y": 55.0, "w": 38.0, "h": 36.5},
            {"id": "z_lora",  "label": "LORA SX1262 (INNOV)",   "category": "comms",      "domain": "lv",    "x": 102.0, "y": 11.5, "w": 47.0, "h": 34.0},
        ],
        "keepouts": [
            {
                "id": "ko_rf_ant",
                "label": "RF ANTENNA KEEPOUT",
                "kind": "rf_antenna",
                "side": "both",
                "x": 137.5, "y": 11.5, "w": 12.0, "h": 34.0,
                "allow_refs": ["U500"],
            }
        ],
        "components": components,
        "protection_chains": [
            {
                "name": "Mains 230VAC Entry",
                "connector": "J100",
                "protection": ["F100", "RV100"],
                "protected": "PS100",
                "max_entry_mm": 18.0,
            },
            {
                "name": "RS-485 Field Entry",
                "connector": "J400",
                "protection": ["D400"],
                "protected": "U400",
                "max_entry_mm": 18.0,
            },
        ],
        "nets": nets,
    }

    plan_path = os.path.join(PROJ, "LoRa_Modbus_Node-placement.json")
    svg_path = os.path.join(PROJ, "out", "LoRa_Modbus_Node-placement.svg")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    print(f"Wrote {plan_path} ({len(components)} parts incl. 3 fiducials)")

    findings, stats = pc.check_placement(plan)
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda x: (order.get(x["severity"], 3), x["rule"]))
    for f_ in findings:
        print(f"{f_['severity']:<5} [{f_['rule']}] {f_['message']}")
    tp_pitch = f"{stats['min_tp_pitch_mm']:.2f} mm" if stats.get("min_tp_pitch_mm") is not None else "n/a"
    print(
        f"\nSUMMARY: {stats['verdict']} | ERROR {stats['errors']} | WARN {stats['warnings']} | INFO {stats['info']} | "
        f"Board {stats['board_mm'][0]:g}x{stats['board_mm'][1]:g} mm ({stats['layers']}L) | "
        f"Parts {stats['components']} (SMD F:{stats['smd_top']} B:{stats['smd_bottom']}, THT:{stats['tht']}, "
        f"TP:{stats['testpoints']} min-pitch {tp_pitch}) | Ratsnest HPWL {stats['ratsnest_hpwl_mm']} mm"
    )

    svg_text, _ = ps.render_svg(plan)
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg_text + "\n")
    print(f"Wrote {svg_path}")


if __name__ == "__main__":
    build()
