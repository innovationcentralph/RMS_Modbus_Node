#!/usr/bin/env python3
"""Generate 2-board AK-DR-103 DIN-rail enclosure placement JSONs for LoRa_Modbus_Node:
  - lora-modbus-base-placement.json      (Board A: 46.0 x 83.0 mm, 2L, Mains + PS1 + RS-485 + J_B2B)
  - lora-modbus-mezzanine-placement.json (Board B: 45.0 x 57.2 mm, 4L, LoRa + STM32 + Buck/LSW/WDT + UI + J_B2B)

Uses exact KiCad 9 courtyard sizes & fp_offset values (including true 28.90 x 44.30 mm SX12XX module outline).
Board B sits at z = 25.0 mm above Board A on 3x Nylon M2.5 standoffs (H1-H3) + 2x4 2.54mm B2B header (J_B2B):
  X_A = X_B + 0.50 mm
  Y_A = Y_B + 12.90 mm
"""

import json
import pathlib

RESOLVED = pathlib.Path(
    r"C:\Users\ckabiling\.gemini\antigravity\brain\0e227bc4-36ef-48d1-a13a-91862f0e6f0b\scratch\parts_nets_resolved_latest.json"
)
OUT_DIR = pathlib.Path(r"C:\rms\LoRa_Modbus_Node")

data = json.loads(RESOLVED.read_text(encoding="utf-8"))
fp_by_ref = {c["ref"]: c for c in data["components"]}
all_nets = data["nets"]

# Mechanical alignment offset: Board A = Board B + (DX, DY)
# Board A is 46.0 x 83.0 (center 23.0, 41.5); Board B is 45.0 x 57.2 (center 22.5, 28.6)
DX = 0.50
DY = 12.90

# Exact KiCad 9 footprint courtyard-center offsets (from pcbnew.FootprintLoad)
FP_OFFSETS = {
    "LoRa_Modbus_Node:CONN-TH_4P-P5.08_1715747": [0.00, -0.30],
    "LoRa_Modbus_Node:FUSE-TH_PTF-77_5x20mm": [11.25, 0.00],
    "LoRa_Modbus_Node:PWRM-TH_IRM-05-5": [0.00, -3.88],
    "LoRa_Modbus_Node:SX12XX": [-0.45, 25.13],
    "LoRa_Modbus_Node:HDR-SMD_FTSH-105-01-F-DV-K": [-0.23, 0.00],
    "Connector_PinHeader_2.54mm:PinHeader_2x04_P2.54mm_Vertical": [1.27, 3.81],
    "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical": [0.00, 3.81],
    "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical": [0.00, 1.27],
    "LED_THT:LED_D3.0mm": [1.27, 0.00],
}

# Shared 3x M3 Nylon standoffs (25 mm tall, non-plated; keepout_d=7.0 matches KiCad MountingHole_3.2mm_M3 real courtyard!)
# Plus H4 (Base-only M3 corner screw) so Base bolts down with 4x M3 screws into 3D-printed base heat-set inserts!
HOLES_B = [
    {"id": "H1", "x": 4.0,  "y": 4.1,  "drill_mm": 3.2, "keepout_d_mm": 7.0, "plated": False},
    {"id": "H2", "x": 4.0,  "y": 21.8, "drill_mm": 3.2, "keepout_d_mm": 7.0, "plated": False},
    {"id": "H3", "x": 41.4, "y": 53.6, "drill_mm": 3.2, "keepout_d_mm": 7.0, "plated": False},
]
HOLES_A = [
    {**h, "x": round(h["x"] + DX, 2), "y": round(h["y"] + DY, 2)}
    for h in HOLES_B
] + [
    {"id": "H4", "x": 41.5, "y": 5.5,  "drill_mm": 3.2, "keepout_d_mm": 7.0, "plated": False},
]

# Shared J_B2B (2x4 2.54mm elevated board-to-board stack header, 6.18 x 11.25 mm vertical courtyard at rot=0)
# 8 pins (100% SELV): +5V x2, GND x2, +3V3_SW, RS485_TX, RS485_RX, RS485_DE
B2B_X_B, B2B_Y_B = 34.50, 50.40
B2B_X_A, B2B_Y_A = round(B2B_X_B + DX, 2), round(B2B_Y_B + DY, 2)  # (35.00, 63.30)


def make_comp(ref, x, y, rot=0, **kw):
    src = fp_by_ref[ref]
    fp_name = kw.pop("fp_override", src["footprint"])
    w = round(float(kw.pop("w_override", src["w"])), 2)
    h = round(float(kw.pop("h_override", src["h"])), 2)
    bw = round(float(kw.pop("bw_override", src.get("body_w") or w)), 2)
    bh = round(float(kw.pop("bh_override", src.get("body_h") or h)), 2)
    c = {
        "ref": ref,
        "value": src["value"],
        "footprint": fp_name,
        "w": w,
        "h": h,
        "body_w": bw,
        "body_h": bh,
        "mount": kw.pop("mount_override", src.get("mount", "smd")),
        "side": kw.pop("side", "F"),
        "x": round(float(x), 2),
        "y": round(float(y), 2),
        "rot": rot,
        "pin1": src.get("pin1"),
    }
    if fp_name in FP_OFFSETS:
        c["fp_offset"] = FP_OFFSETS[fp_name]
    c.update(kw)
    return c


def make_fid(ref, x, y, domain="lv"):
    return {
        "ref": ref,
        "value": "Fiducial",
        "footprint": "Fiducial:Fiducial_1mm_Mask2mm",
        "block": "dfm",
        "category": "other",
        "domain": domain,
        "role": "fiducial",
        "mount": "smd",
        "side": "F",
        "x": round(float(x), 2),
        "y": round(float(y), 2),
        "rot": 0,
        "w": 2.5,
        "h": 2.5,
        "body_w": 1.0,
        "body_h": 1.0,
        "height_mm": 0.0,
    }


def make_b2b(ref, x, y, side="F", domain="lv"):
    fp_name = "Connector_PinHeader_2.54mm:PinHeader_2x04_P2.54mm_Vertical"
    return {
        "ref": ref,
        "value": "B2B_2x4_SELV",
        "footprint": fp_name,
        "fp_offset": FP_OFFSETS[fp_name],
        "block": "b2b",
        "category": "comms",
        "domain": domain,
        "role": "connector",
        "mount": "tht",
        "side": side,
        "x": round(float(x), 2),
        "y": round(float(y), 2),
        "rot": 0,  # 6.18 x 11.25 vertical courtyard (clears M3 H3 + U7 + PS1 cleanly!)
        "w": 6.18,
        "h": 11.25,
        "body_w": 5.08,
        "body_h": 10.16,
        "height_mm": 25.0 if side == "F" else 8.5,
        "pin1": "tl",
        "locked": True,
        "user_label": {"text": "B2B", "prefer": "right"},
    }


def filter_nets(comp_refs, extra_b2b_nets=None):
    ref_set = set(comp_refs)
    extra = extra_b2b_nets or {}
    out = []
    for n in all_nets:
        name = n["name"]
        pins = sorted({p for p in n["pins"] if p in ref_set})
        if name in extra:
            pins = sorted(set(pins) | {extra[name]})
        if len(pins) < 2:
            continue
        kind = "signal"
        max_len = None
        if name in ("GND", "+5V", "+3V3_AO", "+3V3_SW", "PE", "/AC_L", "/AC_L_IN", "/AC_N"):
            kind = "power"
        elif any(k in name for k in ("HSE", "LSE")):
            kind = "clock"
            max_len = 15.0
        elif any(k in name for k in ("LORA_", "FLASH_")):
            kind = "highspeed"
            max_len = 38.0
        elif "RS485" in name and not name.startswith("LED_"):
            kind = "signal"
            max_len = 25.0
        entry = {"name": name, "kind": kind, "pins": pins}
        if max_len:
            entry["max_length_mm"] = max_len
        out.append(entry)
    return out


# ==============================================================================
# BOARD A: Base Power & Field I/O PCB (46.0 x 83.0 mm, 2-layer, top-only SMT)
# ==============================================================================
comps_a = [
    # --- Mains 230 VAC domain ---
    make_comp(
        "J1", 10.30, 77.80, rot=0, w_override=20.41, h_override=9.89,
        block="j_ac", category="field", domain="mains", role="edge_connector",
        height_mm=12.0, locked=True, edge_ok=True,
        pin_labels={"1": "L", "2": "N", "3": "NC", "4": "PE"}, pin_label_side="top", pin_label_layer="both",
        user_label={"text": "230VAC", "side": "B", "x": 10.30, "y": 71.00},
        waive="AK-DR-103 9-slot 5.08mm terminal row: J1 Pin3=NC, Pin4=PE, Slot5=empty + 2mm milled slot -> 18.5mm live AC_N to SELV J4.A creepage (plastic body gap 4.99mm)"
    ),
    make_comp("F1",  6.30,  56.80, rot=90, w_override=26.79, h_override=10.19, block="ac_prot", category="field", domain="mains", role="protection", height_mm=10.0, user_label={"text": "FUSE", "prefer": "top"}),
    make_comp("RV1", 14.80, 52.00, rot=90, block="ac_prot", category="field", domain="mains", role="protection", height_mm=20.0),

    # --- Isolation-bridging AC-DC (rot=270: AC pins TOP y=15.4, DC +5V/GND BOTTOM y=53.9) ---
    make_comp(
        "PS1", 31.90, 34.60, rot=270, w_override=45.79, h_override=25.49,
        block="acdc", category="power", domain="mains", role="power_module",
        bridges_domains=["mains", "lv"], height_mm=21.5, locked=True,
    ),

    # --- SELV Field I/O & Power output ---
    make_comp(
        "J4", 35.70, 77.80, rot=0, w_override=20.41, h_override=9.89,
        block="j_485", category="field", domain="lv", role="edge_connector",
        height_mm=12.0, locked=True, edge_ok=True,
        pin_labels={"1": "A", "2": "B", "3": "GND", "4": "PE"}, pin_label_side="top", pin_label_layer="B",
        user_label={"text": "RS-485", "side": "B", "x": 35.70, "y": 71.00},
    ),
    make_b2b("J_B2B_A", B2B_X_A, B2B_Y_A, side="F", domain="lv"),

    # +5V bypass right below PS1 DC pins (y_max=57.50) & above M3 H3_A (41.9, 66.5)
    make_comp("C3", 40.80, 58.65, rot=0, block="acdc", category="power", domain="lv", role="decoupling", target="PS1", height_mm=0.9),
    make_comp("C4", 40.80, 60.45, rot=0, block="acdc", category="power", domain="lv", role="decoupling", target="PS1", height_mm=1.0),

    # RS-485 protection chain right behind J4 (y_min=72.85) -> D7, R18, JP3 -> U6
    # U6 rot=0 puts Pin 8 (+3V3_SW) at TOP-LEFT right beside C21 (2.3 mm!) & Pins 1-4 facing J4/J_B2B_A!
    make_comp("D7",  29.85, 71.15, rot=0,   block="p_485", category="field", domain="lv", role="protection", height_mm=1.2),
    make_comp("R18", 39.65, 71.50, rot=0,   block="p_485", category="field", domain="lv", role="protection", height_mm=0.6),
    make_comp("C21", 27.60, 59.40, rot=0,   block="xcvr",  category="comms", domain="lv", role="decoupling", target="U6", height_mm=0.8),
    make_comp("JP3", 35.00, 70.90, rot=90,  w_override=3.63, h_override=6.18, block="p_485", category="field", domain="lv", role="connector", height_mm=8.5, user_label={"text": "120R", "side": "B", "x": 40.50, "y": 71.00, "rot": 0}),
    make_comp("R12", 29.85, 68.85, rot=0,   block="p_485", category="field", domain="lv", role="passive",    height_mm=0.6),
    make_comp("R13", 25.10, 65.00, rot=90,  block="p_485", category="field", domain="lv", role="passive",    height_mm=0.6),
    make_comp("U6",  28.60, 64.10, rot=0,   block="xcvr",  category="comms", domain="lv", role="ic",         height_mm=1.8),
]

# 4 Bottom TPs on Board A (SELV region, >= 2.0 mm clear of ALL THT parts, >= 2.54mm pitch!)
tps_a = [
    ("TP7",  26.20, 61.00),  # +5V
    ("TP33", 26.20, 64.00),  # RS485_B
    ("TP2",  26.20, 66.80),  # PE
    ("TP32", 28.50, 69.50),  # RS485_A
]
for ref, tx, ty in tps_a:
    comps_a.append(
        make_comp(ref, tx, ty, rot=0, side="B", block="svc", category="other", domain="lv", role="testpoint", height_mm=0.0)
    )

# 3 asymmetric global fiducials on Board A (FID2 shifted left of new H4 M3 corner hole at (41.5, 5.5)!)
comps_a.extend([
    make_fid("FID1",  5.00,  5.00, domain="lv"),
    make_fid("FID2", 34.50,  5.50, domain="lv"),
    make_fid("FID3", 43.20, 71.35, domain="lv"),
])

plan_a = {
    "project": "LoRa Modbus Base (Board A)",
    "revision": "C-AKDR103",
    "architecture": "lora-modbus-node-architecture.json",
    "stack_role": "base_board",
    "mating_board": "lora-modbus-mezzanine-placement.json",
    "stack_offset_mm": {"dx_to_mezzanine": -DX, "dy_to_mezzanine": -DY, "standoff_z_mm": 28.0},
    "board": {
        "width": 46.0,
        "height": 83.0,
        "corner_radius": 1.0,
        "layers": 2,
        "thickness_mm": 1.6,
        "edge_clearance_mm": 1.0,
        "fit_mode": "enclosure",
        "mechanical_source": "AK-DR-103_(1).dxf (internal bottom PCB cavity 46.34 x 83.31 mm)",
        "datum": "top-left",
        "outline": None,
        "cutouts": [],
    },
    "assembly": {
        "channel": "JLCPCB assembly",
        "smt_sides": "top",
        "tp_side": "B",
        "tp_min_pitch_mm": 2.54,
        "tp_edge_clearance_mm": 3.0,
    },
    "silkscreen": {
        "height_mm": 0.8,
        "width_mm": 0.7,
        "thickness_mm": 0.15,
        "label_height_mm": 0.9,
        "label_width_mm": 0.7,
        "min_height_mm": 0.8,
        "min_width_mm": 0.6,
        "group_bank_labels": True,
        "keep_values_hidden": True,
        "hide_if_blocked": True,
    },
    "silk_labels": [
        {"text": "LoRa Modbus Base", "side": "F", "x": 15.0, "y": 5.0, "rot": 0, "height_mm": 1.0, "width_mm": 0.7},
        {"text": "230VAC HAZARD", "side": "F", "x": 11.0, "y": 41.0, "rot": 0, "height_mm": 1.0, "width_mm": 0.7},
    ],
    "mounting_holes": HOLES_A,
    "domains": [
        {"id": "mains", "label": "Mains 230 VAC (HAZARD)", "hazard": True},
        {"id": "lv",    "label": "SELV 5 V / 3.3 V & RS-485", "hazard": False},
    ],
    "isolation_barriers": [
        {
            "from_domain": "mains",
            "to_domain": "lv",
            "min_creepage_mm": 6.4,
            "note": "IEC 62368-1 reinforced 230 VAC -> SELV; 2.0 mm milled slot at x=21.5 mm + empty AK-DR-103 terminal Slot 5 + J1 Pin 3 NC",
            "slot": {"x1": 21.5, "y1": 57.0, "x2": 21.5, "y2": 76.5, "width_mm": 2.0},
        }
    ],
    "zones": [
        {"id": "z_mains", "label": "MAINS 230 VAC (J1, F1, RV1)", "category": "field", "domain": "mains", "x": 1.0,  "y": 42.5, "w": 17.5, "h": 39.5},
        {"id": "z_acdc",  "label": "ISOLATED AC-DC (PS1 IRM-05-5)", "category": "power", "domain": "mains", "x": 18.8, "y": 12.0, "w": 26.2, "h": 46.6},
        {"id": "z_selv",  "label": "SELV RS-485 & B2B HEADER",    "category": "comms", "domain": "lv",    "x": 24.5, "y": 58.5, "w": 21.0, "h": 24.1},
    ],
    "keepouts": [
        {
            "id": "ko_top_hood",
            "label": "TOP TERMINAL HOOD (max 10 mm Z)",
            "kind": "height",
            "side": "F",
            "x": 0.0, "y": 0.0, "w": 46.0, "h": 11.5,
            "max_height_mm": 10.0,
            "allow_refs": [],
        },
        {
            "id": "ko_bot_hood",
            "label": "BOTTOM TERMINAL BAY (J1/J4, max 14 mm Z)",
            "kind": "height",
            "side": "F",
            "x": 0.0, "y": 72.5, "w": 46.0, "h": 10.5,
            "max_height_mm": 14.0,
            "allow_refs": ["J1", "J4"],
        },
    ],
    "components": comps_a,
    "protection_chains": [
        {"name": "AC Mains Entry Protection",    "connector": "J1", "protection": ["F1", "RV1"], "protected": "PS1", "max_entry_mm": 18.0},
        {"name": "RS-485 Field Entry Protection", "connector": "J4", "protection": ["D7", "R18"], "protected": "U6",  "max_entry_mm": 12.0},
    ],
    "nets": filter_nets(
        [c["ref"] for c in comps_a],
        extra_b2b_nets={
            "+5V": "J_B2B_A", "GND": "J_B2B_A", "+3V3_SW": "J_B2B_A",
            "RS485_TX": "J_B2B_A", "RS485_RX": "J_B2B_A", "RS485_DE": "J_B2B_A",
        },
    ),
}


# ==============================================================================
# BOARD B: Mezzanine Logic, LoRa RF (BOTTOM), Buck/WDT & UI PCB (45.0 x 57.2 mm, 4-layer)
# ==============================================================================
# U7 (SX1262 LoRa, 28.90 x 44.30 mm) sits on BOTTOM (B.Cu, rot=180 -> u.FL at TOP!) for easy hand-soldering!
# Standoffs bumped 25 -> 28 mm so U7 (3.5 mm tall on B.Cu) has 3.0 mm air gap above Base PS1 (21.5 mm)!
# TOP (F.Cu) is 100% single-pass hot-plate SMD:
#   - x=[15.2..44.4], y=[0..13.0]: RF u.FL/antenna keepout (clear on ALL 4 layers!)
#   - Left strip x=[1.0..14.6]: 5x 3mm THT LEDs (x=3.60, y=27.60..45.80), J2 (FTDI), J3 (SWD), JP1 (BOOT0), JP2 (WDT)
#   - Center x=[16.0..33.0], y=[14.0..55.5]: U2 (Flash), U4 (STM32 dead-center!), Y1/Y2 crystals, SW1/SW2 buttons!
#   - Right x=[34.5..44.0], y=[14.0..44.0]: Clean vertical power chain (U3/L1 3.3V Buck, U5 Load Switch, U1 WDT) feeding from J_B2B_B!
# BOTTOM (B.Cu): ONLY U7 (hand-soldered LoRa module) + all 35 bed-of-nails Test Points (all >= 2.6mm pitch, >= 2.0mm clear of U7 & THT)!

comps_b = [
    # --- Shared B2B header (exact 0.00mm mate with Board A J_B2B_A! Female socket hangs DOWN on B.Cu -> <= 1.5mm pins on TOP!) ---
    make_b2b("J_B2B_B", B2B_X_B, B2B_Y_B, side="F", domain="lv"),

    # --- LoRa RF module on BOTTOM (B.Cu, rot=180 keeps u.FL at TOP, pads at y=17..44 directly under U4 STM32!) ---
    make_comp(
        "U7", 29.80, 22.30, rot=180, side="B",
        w_override=28.90, h_override=44.30, bw_override=26.40, bh_override=43.00,
        block="lora", category="comms", domain="lv", role="rf_module",
        height_mm=3.5, locked=True, edge_ok=True,
    ),
    # U7 decoupling caps on BOTTOM (B.Cu) right below U7 VDD/GND pins (0.2..2.0mm from U7, clear of J_B2B_B, H3 & all TPs!)
    make_comp("C16", 39.35, 45.40, rot=0, side="B", block="lora", category="comms", domain="lv", role="decoupling", target="U7", height_mm=1.0),
    make_comp("C17", 42.50, 45.40, rot=0, side="B", block="lora", category="comms", domain="lv", role="decoupling", target="U7", height_mm=0.8),
    make_comp("C25", 39.35, 47.20, rot=0, side="B", block="lora", category="comms", domain="lv", role="decoupling", target="U7", height_mm=1.0),
    make_comp("C26", 42.50, 47.20, rot=0, side="B", block="lora", category="comms", domain="lv", role="decoupling", target="U7", height_mm=0.8),

    # --- Clean Vertical Power Rail (3 visually distinct, tightly clustered sub-blocks with 2.8mm label corridor on left!) ---
    # Sub-block 3: 3.3V Sync Buck (+3V3_AO) at y=33.0..42.1 (>= 18 mm from Y1/Y2 crystals!)
    make_comp("U3",  41.20, 39.20, rot=0,  block="buck", category="power", domain="lv", role="switcher", hot_loop="buck_3v3", height_mm=1.4),
    make_comp("L1",  41.20, 34.40, rot=90, block="buck", category="power", domain="lv", role="switcher", hot_loop="buck_3v3", height_mm=3.0),
    make_comp("R5",  41.20, 42.10, rot=0,  block="buck", category="power", domain="lv", role="passive", height_mm=0.6),
    make_comp("R7",  36.80, 33.00, rot=0,  block="buck", category="power", domain="lv", role="passive", height_mm=0.6),
    make_comp("C15", 36.80, 34.90, rot=0,  block="buck", category="power", domain="lv", role="passive", height_mm=1.2),
    make_comp("C14", 36.80, 36.80, rot=0,  block="buck", category="power", domain="lv", role="passive", height_mm=1.2),
    make_comp("C10", 36.80, 38.70, rot=0,  block="buck", category="power", domain="lv", role="decoupling", target="U3", hot_loop="buck_3v3", height_mm=1.0),
    make_comp("C9",  36.80, 40.60, rot=0,  block="buck", category="power", domain="lv", role="decoupling", target="U3", hot_loop="buck_3v3", height_mm=0.8),

    # Sub-block 2: Load Switch (U5) cleanly separated above Buck (y=24.9..29.0)
    make_comp("U5",  41.20, 27.80, rot=0,  block="lsw", category="power", domain="lv", role="ic", height_mm=1.4),
    make_comp("R10", 41.20, 24.90, rot=0,  block="lsw", category="power", domain="lv", role="passive", height_mm=0.6),
    make_comp("C23", 36.80, 25.20, rot=0,  block="lsw", category="power", domain="lv", role="passive", height_mm=0.8),
    make_comp("C22", 36.80, 27.10, rot=0,  block="lsw", category="power", domain="lv", role="decoupling", target="U5", height_mm=0.8),
    make_comp("C20", 36.80, 29.00, rot=0,  block="lsw", category="power", domain="lv", role="decoupling", target="U5", height_mm=1.0),

    # Sub-block 1: Watchdog Timer (U1 TPL5010) cleanly separated below ko_rf_ant (y=16.3..19.6)
    make_comp("U1",  41.20, 19.20, rot=0,  block="tpl", category="processing", domain="lv", role="ic", height_mm=1.4),
    make_comp("C1",  41.20, 16.30, rot=0,  block="tpl", category="processing", domain="lv", role="decoupling", target="U1", height_mm=0.8),
    make_comp("R1",  36.80, 17.40, rot=0,  block="tpl", category="processing", domain="lv", role="passive", height_mm=0.6),
    make_comp("R3",  36.80, 19.40, rot=0,  block="tpl", category="processing", domain="lv", role="passive", height_mm=0.6),

    # --- THT Service Connectors (ALL inside 12.9mm-tall center flat-cover bay y=[8.6..46.2] & clear of U7 x>=15.35!) ---
    make_comp(
        "J2", 7.50, 12.10, rot=90, w_override=3.63, h_override=11.25,
        block="svc", category="processing", domain="lv", role="connector", height_mm=8.5, locked=True,
        pin_labels={"1": "GND", "2": "5V", "3": "TX", "4": "RX"}, pin_label_side="top",
        user_label={"text": "FTDI", "prefer": "top", "x": 7.50, "y": 8.40},
    ),
    make_comp("JP2", 10.80, 16.50, rot=90, w_override=3.63, h_override=6.18,  block="tpl", category="processing", domain="lv", role="connector", height_mm=6.5, user_label={"text": "WDT", "prefer": "right"}),
    make_comp("JP1", 11.20, 21.50, rot=90, w_override=3.63, h_override=6.18,  block="svc", category="processing", domain="lv", role="connector", height_mm=6.5, user_label={"text": "BOOT0", "prefer": "right"}),
    make_comp("J3",  10.80, 28.40, rot=0,  w_override=7.17, h_override=6.87,  block="svc", category="processing", domain="lv", role="connector", height_mm=6.0, locked=True, user_label={"text": "SWD", "prefer": "right"}),
    make_comp("D2",   4.20, 15.80, rot=0,  block="svc", category="power",      domain="lv", role="passive",   height_mm=1.2),
    # FTDI series resistors grouped tightly above J2 (ordered bank [R8, R9])
    make_comp("R8",  11.40,  4.80, rot=0,  block="svc", category="processing", domain="lv", role="passive",   height_mm=0.6),
    make_comp("R9",  11.40,  6.70, rot=0,  block="svc", category="processing", domain="lv", role="passive",   height_mm=0.6),
    # SWD/BOOT0/NRST pull resistors grouped tightly below J3 (ordered bank [R11, R6])
    make_comp("R11", 10.60, 33.20, rot=0,  block="svc", category="processing", domain="lv", role="passive",   height_mm=0.6),
    make_comp("R6",  10.60, 35.10, rot=0,  block="mcu", category="processing", domain="lv", role="passive",   height_mm=0.6),

    # --- User Buttons (SW1 USER, SW2 RESET) RIGHT ON TOP (F.Cu) inside 12.9mm center bay (y=17.5)! ---
    make_comp("SW1", 19.60, 17.50, rot=0, side="F", block="button", category="user", domain="lv", role="switch",  height_mm=3.5, locked=True, user_label={"text": "USER", "prefer": "top"}),
    make_comp("SW2", 29.40, 17.50, rot=0, side="F", block="button", category="user", domain="lv", role="switch",  height_mm=3.5, locked=True, user_label={"text": "RST",  "prefer": "top"}),
    # Button debounce RC tightly grouped as aligned pair under SW1
    make_comp("R19", 17.80, 22.00, rot=0, block="button", category="user", domain="lv", role="passive", height_mm=0.6),
    make_comp("C27", 21.40, 22.00, rot=0, block="button", category="user", domain="lv", role="passive", height_mm=0.8),

    # --- Data Buffer Flash (U2 W25Q32 SPI2) right above U4 STM32 (leaves clean 1.7mm corridor for [C11, C13, C19] ordered row!) ---
    make_comp("U2",  25.20, 26.20, rot=90, block="flash", category="processing", domain="lv", role="ic", height_mm=1.8),
    make_comp("C2",  31.20, 26.20, rot=90, block="flash", category="processing", domain="lv", role="decoupling", target="U2", height_mm=0.8),
    make_comp("R2",  19.20, 26.20, rot=90, block="flash", category="processing", domain="lv", role="passive", height_mm=0.6),

    # --- STM32F103CBT6 MCU DEAD-CENTER ON TOP (rot=90, directly over U7 B.Cu SPI1 & <= 20.5mm to J_B2B_B!) ---
    make_comp("U4",  25.20, 39.20, rot=90, block="mcu", category="processing", domain="lv", role="mcu", height_mm=1.6),
    # STM32 top decoupling row (uniform 3.6mm pitch -> ordered horizontal bank [C11, C13, C19])
    make_comp("C11", 21.60, 32.30, rot=0,  block="mcu", category="processing", domain="lv", role="decoupling", target="U4", height_mm=0.8),
    make_comp("C13", 25.20, 32.30, rot=0,  block="mcu", category="processing", domain="lv", role="decoupling", target="U4", height_mm=0.8),
    make_comp("C19", 28.80, 32.30, rot=0,  block="mcu", category="processing", domain="lv", role="decoupling", target="U4", height_mm=0.8),
    # STM32 right decoupling column (ordered vertical pair [C24, C8])
    make_comp("C24", 31.70, 37.30, rot=90, block="mcu", category="processing", domain="lv", role="decoupling", target="U4", height_mm=0.8),
    make_comp("C8",  31.70, 40.90, rot=90, block="mcu", category="processing", domain="lv", role="decoupling", target="U4", height_mm=1.0),

    # --- Clocks (Y2 8MHz HSE + Y1 32.768kHz LSE) snugly on U4's LEFT & BOTTOM (>= 19 mm from U3/L1 Buck, HPWL <= 11mm!) ---
    make_comp("Y1",  17.80, 36.80, rot=90, block="clocks", category="processing", domain="lv", role="crystal", target="U4", height_mm=0.9),
    make_comp("C7",  17.80, 32.10, rot=0,  block="clocks", category="processing", domain="lv", role="passive", height_mm=0.6),
    make_comp("C6",  17.80, 33.90, rot=0,  block="clocks", category="processing", domain="lv", role="passive", height_mm=0.6),
    make_comp("Y2",  17.50, 41.60, rot=90, block="clocks", category="processing", domain="lv", role="crystal", target="U4", height_mm=0.8),
    # Bottom aligned 3-cap row under U4/Y2 ([C18, C5, C12] -> crisp horizontal ordered row!)
    make_comp("C18", 18.00, 46.20, rot=0,  block="mcu",    category="processing", domain="lv", role="passive", height_mm=0.8),
    make_comp("C5",  21.60, 46.20, rot=0,  block="clocks", category="processing", domain="lv", role="passive", height_mm=0.6),
    make_comp("C12", 25.20, 46.20, rot=0,  block="clocks", category="processing", domain="lv", role="passive", height_mm=0.6),

    # --- 5x 3mm THT Status LEDs (LED_D3.0mm) in a straight drill-ready row inside AK-DR-103 topmost flat cover ---
    # Exact 4.55 mm uniform pitch at x_B = 3.60 mm (4.55 mm from left edge of 46.9x40.0 mm flat cover; Ø3.2 mm drill holes!)
    make_comp("D1", 3.60, 27.60, rot=0, fp_override="LED_THT:LED_D3.0mm", mount_override="tht", w_override=4.93, h_override=4.51, bw_override=3.00, bh_override=3.00, block="leds", category="user", domain="lv", role="indicator", height_mm=15.0, locked=True, user_label={"text": "5V",   "x": 6.40, "y": 24.40, "rot": 0}),
    make_comp("D3", 3.60, 32.15, rot=0, fp_override="LED_THT:LED_D3.0mm", mount_override="tht", w_override=4.93, h_override=4.51, bw_override=3.00, bh_override=3.00, block="leds", category="user", domain="lv", role="indicator", height_mm=15.0, locked=True, user_label={"text": "PWR",  "prefer": "right"}),
    make_comp("D4", 3.60, 36.70, rot=0, fp_override="LED_THT:LED_D3.0mm", mount_override="tht", w_override=4.93, h_override=4.51, bw_override=3.00, bh_override=3.00, block="leds", category="user", domain="lv", role="indicator", height_mm=15.0, locked=True, user_label={"text": "LORA", "prefer": "right"}),
    make_comp("D5", 3.60, 41.25, rot=0, fp_override="LED_THT:LED_D3.0mm", mount_override="tht", w_override=4.93, h_override=4.51, bw_override=3.00, bh_override=3.00, block="leds", category="user", domain="lv", role="indicator", height_mm=15.0, locked=True, user_label={"text": "485",  "prefer": "right"}),
    make_comp("D6", 3.60, 45.80, rot=0, fp_override="LED_THT:LED_D3.0mm", mount_override="tht", w_override=4.93, h_override=4.51, bw_override=3.00, bh_override=3.00, block="leds", category="user", domain="lv", role="indicator", height_mm=15.0, locked=True, user_label={"text": "FLT",  "prefer": "right"}),
    # Series 1k LED resistors tightly stacked in uniform bank (rot=180: Pad 2 LED_A faces LEFT into D1..D6, Pad 1 faces RIGHT into U4!)
    # Wide 2.8mm corridor on RIGHT for crisp ordered vertical refdes column [R4, R14, R15, R16, R17]!
    make_comp("R4",  10.60, 37.80, rot=180, block="leds", category="user", domain="lv", role="passive", height_mm=0.6),
    make_comp("R14", 10.60, 39.70, rot=180, block="leds", category="user", domain="lv", role="passive", height_mm=0.6),
    make_comp("R15", 10.60, 41.60, rot=180, block="leds", category="user", domain="lv", role="passive", height_mm=0.6),
    make_comp("R16", 10.60, 43.50, rot=180, block="leds", category="user", domain="lv", role="passive", height_mm=0.6),
    make_comp("R17", 10.60, 45.40, rot=180, block="leds", category="user", domain="lv", role="passive", height_mm=0.6),
]

# --- 35 Bottom Test Points on Board B: ALL on B.Cu, >= 2.60mm pitch, >= 3.0mm edge clearance, >= 2.0mm clear of U7 & ALL THT pins! ---
tp_b_coords = [
    # Upper-left pocket (4 TPs: y=4.30..6.90 -> >= 3.05mm from top edge & >= 2.04mm from J2 y_min=10.19!)
    ("TP5",   9.2,  4.30),  # WDT_MRST
    ("TP38", 12.0,  4.30),  # WDT_MRST
    ("TP9",   9.2,  6.90),  # WDT_DONE
    ("TP13", 12.0,  6.90),  # WDT_RSTN

    # Mid-left strip (6 TPs: below J3 y_max=31.84, right of D4..D6 x<=6.07, left of U7 x>=15.35)
    ("TP19",  9.4, 35.40),  # WDT_ON
    ("TP1",  12.0, 35.40),  # +3V3_AO
    ("TP3",   9.4, 38.40),  # FLASH_MISO
    ("TP4",  12.0, 38.40),  # FLASH_SCK
    ("TP6",   9.4, 41.40),  # FLASH_CS
    ("TP10", 12.0, 41.40),  # FLASH_MOSI

    # Bottom strip Row y=47.75 (8 TPs: >= 2.05mm below U7 y_max=44.45, right of D6 x<=6.07, left of J_B2B_B x>=31.41)
    # LoRa SPI1 TPs grouped at x=17.5..28.1 (keeps ALL LORA_* HPWL <= 36.5mm < 38.0mm!)
    ("TP12",  9.4, 47.75),  # +3V3_AO
    ("TP8",  12.1, 47.75),  # GND
    ("TP11", 14.8, 47.75),  # +3V3_SW
    ("TP25", 17.5, 47.75),  # LORA_ANT_SW
    ("TP26", 20.2, 47.75),  # LORA_DIO1
    ("TP27", 22.9, 47.75),  # LORA_BUSY
    ("TP21", 25.5, 47.75),  # RS485_DE  (right between U4 & J_B2B_B -> HPWL 20.5mm!)
    ("TP22", 28.1, 47.75),  # RS485_TX  (right between U4 & J_B2B_B -> HPWL 20.5mm!)

    # Bottom strip Row y=50.35 (8 TPs: x=9.4..28.1 -> clear of D6 x<=6.07!)
    ("TP24",  9.4, 50.35),  # +3V3_SW
    ("TP16", 12.1, 50.35),  # UART1_TX
    ("TP17", 14.8, 50.35),  # UART1_RX
    ("TP14", 17.5, 50.35),  # SWDIO
    ("TP34", 20.2, 50.35),  # LORA_MISO
    ("TP35", 22.9, 50.35),  # LORA_MOSI
    ("TP36", 25.5, 50.35),  # LORA_NSS
    ("TP23", 28.1, 50.35),  # RS485_RX  (right between U4 & J_B2B_B -> HPWL 20.5mm!)

    # Bottom strip Row y=52.95 (9 TPs: >= 3.00mm from bottom edge 57.2 & >= 3.65mm below D6 y_max=48.06!)
    ("TP15",  4.3, 52.95),  # SWCLK
    ("TP18",  7.0, 52.95),  # NRST
    ("TP20",  9.7, 52.95),  # BOOT0
    ("TP28", 12.4, 52.95),  # LED_LORA
    ("TP29", 15.1, 52.95),  # LED_RS485
    ("TP30", 17.8, 52.95),  # LED_FAULT
    ("TP39", 20.5, 52.95),  # BTN_USER
    ("TP31", 23.2, 52.95),  # LORA_NRST
    ("TP37", 25.9, 52.95),  # LORA_SCK
]
for ref, tx, ty in tp_b_coords:
    comps_b.append(
        make_comp(ref, tx, ty, rot=0, side="B", block="svc", category="other", domain="lv", role="testpoint", height_mm=0.0)
    )

# 3 asymmetric global fiducials on Board B TOP (passes kicad-happy FD-001 >= 3 fiducials!)
comps_b.extend([
    make_fid("FID1", 11.00,  2.20, domain="lv"),
    make_fid("FID2",  4.00, 53.50, domain="lv"),
    make_fid("FID3", 41.20, 47.00, domain="lv"),
])

plan_b = {
    "project": "LoRa Modbus Mezzanine (Board B)",
    "revision": "D-AKDR103-BOTLORA",
    "architecture": "lora-modbus-node-architecture.json",
    "stack_role": "mezzanine_board",
    "mating_board": "lora-modbus-base-placement.json",
    "stack_offset_mm": {"dx_to_base": DX, "dy_to_base": DY, "standoff_z_mm": 28.0},
    "board": {
        "width": 45.0,
        "height": 57.2,
        "corner_radius": 1.0,
        "layers": 4,
        "thickness_mm": 1.6,
        "edge_clearance_mm": 1.0,
        "fit_mode": "enclosure",
        "mechanical_source": "AK-DR-103_(1).dxf (upper middle tower 45.5 x 58.0 mm at z=28 mm above base PCB)",
        "datum": "top-left",
        "outline": None,
        "cutouts": [],
    },
    "assembly": {
        "channel": "100% TOP Hot-Plate SMD + Hand-Solder BOTTOM LoRa (U7) & THT LEDs/Headers",
        "smt_sides": "both",
        "tp_side": "B",
        "tp_min_pitch_mm": 2.54,
        "tp_edge_clearance_mm": 3.0,
    },
    "silkscreen": {
        "height_mm": 0.8,
        "width_mm": 0.7,
        "thickness_mm": 0.15,
        "label_height_mm": 0.9,
        "label_width_mm": 0.7,
        "min_height_mm": 0.8,
        "min_width_mm": 0.6,
        "group_bank_labels": True,
        "keep_values_hidden": True,
        "hide_if_blocked": True,
    },
    "silk_labels": [
        {"text": "LoRa Modbus Mezz", "side": "F", "x": 19.0, "y": 53.5, "rot": 0, "height_mm": 0.9, "width_mm": 0.7},
        {"text": "RF ANT KEEPOUT", "side": "F", "x": 29.8, "y": 6.5, "rot": 0, "height_mm": 0.9, "width_mm": 0.7},
    ],
    "mounting_holes": HOLES_B,
    "domains": [
        {"id": "lv", "label": "SELV 5 V / 3.3 V Logic & LoRa RF", "hazard": False},
    ],
    "isolation_barriers": [],
    "zones": [
        {"id": "z_rf",    "label": "U7 SX1262 LORA ON BOTTOM (u.FL TOP)", "category": "comms",      "domain": "lv", "x": 15.1, "y": 0.2,  "w": 29.4, "h": 44.4},
        {"id": "z_ui",    "label": "5-LED ROW & FTDI/SWD/JMP",             "category": "user",       "domain": "lv", "x": 0.8,  "y": 8.0,  "w": 13.8, "h": 40.5},
        {"id": "z_mcu",   "label": "STM32, FLASH, CLOCKS & BTNs (TOP)",    "category": "processing", "domain": "lv", "x": 15.2, "y": 14.0, "w": 18.0, "h": 40.0},
        {"id": "z_pwr",   "label": "3.3V BUCK, LSW & WDT (TOP RIGHT)",     "category": "power",      "domain": "lv", "x": 34.0, "y": 14.0, "w": 10.2, "h": 30.0},
        {"id": "z_b2b",   "label": "B2B STACK HEADER (FEMALE DOWN)",       "category": "comms",      "domain": "lv", "x": 31.2, "y": 44.6, "w": 6.8,  "h": 11.8},
    ],
    "keepouts": [
        {
            "id": "ko_rf_ant",
            "label": "RF u.FL / ANTENNA EXIT KEEPOUT",
            "kind": "rf_antenna",
            "side": "both",
            "x": 15.2, "y": 0.0, "w": 29.2, "h": 13.0,
            "max_height_mm": None,
            "allow_refs": ["U7"],
        },
        {
            "id": "ko_top_shoulder",
            "label": "AK-DR-103 TOP SHOULDER (max 4.0 mm Z @ 28mm standoff)",
            "kind": "height",
            "side": "F",
            "x": 0.0, "y": 0.0, "w": 45.0, "h": 8.6,
            "max_height_mm": 4.0,
            "allow_refs": [],
        },
        {
            "id": "ko_bot_shoulder",
            "label": "AK-DR-103 BOTTOM SHOULDER (max 4.0 mm Z @ 28mm standoff)",
            "kind": "height",
            "side": "F",
            "x": 0.0, "y": 48.6, "w": 45.0, "h": 8.6,
            "max_height_mm": 4.0,
            "allow_refs": ["J_B2B_B"],
        },
    ],
    "components": comps_b,
    "protection_chains": [],
    "nets": filter_nets(
        [c["ref"] for c in comps_b],
        extra_b2b_nets={
            "+5V": "J_B2B_B", "GND": "J_B2B_B", "+3V3_SW": "J_B2B_B",
            "RS485_TX": "J_B2B_B", "RS485_RX": "J_B2B_B", "RS485_DE": "J_B2B_B",
        },
    ),
}

# Verify 100% schematic component coverage
refs_a = {c["ref"] for c in comps_a if c["ref"] in fp_by_ref}
refs_b = {c["ref"] for c in comps_b if c["ref"] in fp_by_ref}
all_sch = set(fp_by_ref.keys())
missing = sorted(all_sch - (refs_a | refs_b))
dups = sorted(refs_a & refs_b)
print(f"Coverage check: schematic={len(all_sch)}, Board A={len(refs_a)}, Board B={len(refs_b)}, missing={missing}, dups={dups}")
assert not missing and not dups, f"Mismatch! missing={missing}, dups={dups}"

p_a = OUT_DIR / "lora-modbus-base-placement.json"
p_b = OUT_DIR / "lora-modbus-mezzanine-placement.json"
p_a.write_text(json.dumps(plan_a, indent=2), encoding="utf-8")
p_b.write_text(json.dumps(plan_b, indent=2), encoding="utf-8")
print(f"Wrote {p_a} ({len(comps_a)} items)")
print(f"Wrote {p_b} ({len(comps_b)} items)")
