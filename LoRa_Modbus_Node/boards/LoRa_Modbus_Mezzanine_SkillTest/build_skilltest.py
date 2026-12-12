#!/usr/bin/env python3
"""Build LoRa_Modbus_Mezzanine_SkillTest in a separate folder to test the updated
hw-board-placement skill (IC-local islands, horizontal combs of vertical 0603s,
parallel-axis 1-to-1 bank labels, 2-part pair sandwiching, QFP corner pockets,
and hiding redundant mechanical/user-labeled refdes).

NEVER modifies boards/LoRa_Modbus_Mezzanine/!

Run with KiCad 9's bundled Python:
  "C:/Program Files/KiCad/9.0/bin/python.exe" C:/rms/LoRa_Modbus_Node/boards/LoRa_Modbus_Mezzanine_SkillTest/build_skilltest.py
"""

import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

import pcbnew

PROJ_DIR = pathlib.Path(r"C:\rms\LoRa_Modbus_Node")
SRC_MEZZ_DIR = PROJ_DIR / "boards" / "LoRa_Modbus_Mezzanine"
SRC_PLAN = SRC_MEZZ_DIR / "lora-modbus-mezzanine-placement.json"
SRC_NET = SRC_MEZZ_DIR / "out" / "LoRa_Modbus_Mezzanine.net"
FALLBACK_NET = pathlib.Path(
    r"C:\Users\ckabiling\.gemini\antigravity\brain\0e227bc4-36ef-48d1-a13a-91862f0e6f0b\scratch\LoRa_Modbus_Node_latest.net"
)

TEST_NAME = "LoRa_Modbus_Mezzanine_SkillTest"
TEST_DIR = PROJ_DIR / "boards" / TEST_NAME
OUT_DIR = TEST_DIR / "out"
TEST_PLAN = TEST_DIR / "lora-modbus-mezzanine-skilltest-placement.json"
TEST_SVG = TEST_DIR / "lora-modbus-mezzanine-skilltest-placement.svg"
TEST_PCB = TEST_DIR / f"{TEST_NAME}.kicad_pcb"

PROJ_PRETTY = PROJ_DIR / "lib" / "LoRa_Modbus_Node.pretty"
KICAD_FP_ROOT = pathlib.Path(r"C:\Program Files\KiCad\9.0\share\kicad\footprints")
SKILL_SCRIPTS = pathlib.Path(
    r"C:\Users\ckabiling\.gemini\config\plugins\hw-product-dev\skills\hw-board-placement\scripts"
)
KICAD_PYTHON = r"C:\Program Files\KiCad\9.0\bin\python.exe"

B2B_PINOUT = {
    "1": "+5V",
    "2": "+5V",
    "3": "GND",
    "4": "GND",
    "5": "+3V3_SW",
    "6": "RS485_TX",
    "7": "RS485_RX",
    "8": "RS485_DE",
}


def parse_netlist_pin_map(net_path):
    txt = net_path.read_text(encoding="utf-8", errors="replace")
    pin_map = {}
    for block in re.split(r'\(net\s+\(code\s+"[^"]+"\)', txt)[1:]:
        m = re.search(r'\(name\s+"([^"]+)"\)', block)
        if not m:
            continue
        net_name = m.group(1)
        if net_name.startswith("unconnected-"):
            continue
        for nm in re.finditer(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', block):
            pin_map[(nm.group(1), nm.group(2))] = net_name
    return pin_map


def load_footprint(fp_str):
    lib, name = fp_str.split(":", 1) if ":" in fp_str else ("", fp_str)
    if (PROJ_PRETTY / f"{name}.kicad_mod").exists():
        return pcbnew.FootprintLoad(str(PROJ_PRETTY), name)
    std = KICAD_FP_ROOT / f"{lib}.pretty"
    if (std / f"{name}.kicad_mod").exists():
        return pcbnew.FootprintLoad(str(std), name)
    raise FileNotFoundError(f"Footprint not found: {fp_str}")


def build_skilltest_plan():
    plan = json.loads(SRC_PLAN.read_text(encoding="utf-8"))
    plan["project"] = "LoRa Modbus Mezzanine (SkillTest — IC-Local Islands & Parallel Combs)"
    plan["revision"] = "E-SKILLTEST-ISLANDS"

    # Enable all new Section 8 silkscreen rules
    plan["silkscreen"] = {
        "height_mm": 0.8,
        "width_mm": 0.7,
        "thickness_mm": 0.15,
        "label_height_mm": 0.9,
        "label_width_mm": 0.7,
        "min_height_mm": 0.8,
        "min_width_mm": 0.6,
        "group_bank_labels": True,
        "hide_mechanical_refs": True,
        "hide_user_labeled_refs": True,
        "keep_values_hidden": True,
        "hide_if_blocked": True,
    }

    plan["silk_labels"] = [
        {
            "text": "LoRa Modbus Mezz v2",
            "side": "F",
            "x": 18.0,
            "y": 53.8,
            "rot": 0,
            "height_mm": 0.9,
            "width_mm": 0.7,
        },
        {
            "text": "RF ANT KEEPOUT",
            "side": "F",
            "x": 29.8,
            "y": 5.2,
            "rot": 0,
            "height_mm": 0.9,
            "width_mm": 0.7,
        },
    ]

    # New IC-local islands & horizontal combs of vertical (rot=90/270) 0603s
    # while keeping exact AK-DR-103 outline, H1-H3, U7 bottom, J_B2B_B, and D1/D3-D6 locked!
    overrides = {
        # --- 1. MCU Island (U4 rot=270: Pin 1 top-left, OSC left, SPI/UART top, VDD/RS485 right/bottom) ---
        "U4":  {"x": 24.20, "y": 39.80, "rot": 270},
        # MCU Top Horizontal Comb: 6x vertical (rot=90) 0603s spanning U4's exact width (1.80 mm X-pitch)
        "R8":  {"x": 19.70, "y": 32.10, "rot": 90},
        "R9":  {"x": 21.50, "y": 32.10, "rot": 90},
        "C11": {"x": 23.30, "y": 32.10, "rot": 90},
        "R6":  {"x": 25.10, "y": 32.10, "rot": 90},
        "C13": {"x": 26.90, "y": 32.10, "rot": 90},
        "C19": {"x": 28.70, "y": 32.10, "rot": 90},
        # MCU Right Vertical Column: 3x horizontal (rot=0) 0603s right beside U4's right pin row
        "C24": {"x": 31.70, "y": 37.95, "rot": 0},
        "C8":  {"x": 31.70, "y": 39.80, "rot": 0},
        "C18": {"x": 31.70, "y": 41.65, "rot": 0},

        # --- 2. Buck Island (U3 + L1 side-by-side + 6-part horizontal comb directly above) ---
        "U3":  {"x": 37.60, "y": 39.20, "rot": 270},
        "L1":  {"x": 41.60, "y": 39.20, "rot": 90},
        # Buck Top Horizontal Comb: 6x vertical (rot=90/270) 0603s (1.72 mm X-pitch, 1.07 mm from right edge)
        "R5":  {"x": 34.60, "y": 34.00, "rot": 90},
        "R7":  {"x": 36.32, "y": 34.00, "rot": 270},
        "C10": {"x": 38.04, "y": 34.00, "rot": 90},
        "C9":  {"x": 39.76, "y": 34.00, "rot": 90},
        "C14": {"x": 41.48, "y": 34.00, "rot": 90},
        "C15": {"x": 43.20, "y": 34.00, "rot": 90},

        # --- 3. Load Switch Island (U5 wrapped on both sides by vertical pin-side passives) ---
        "U5":  {"x": 38.80, "y": 26.40, "rot": 90},
        "R10": {"x": 34.50, "y": 26.40, "rot": 270},
        "C20": {"x": 36.25, "y": 26.40, "rot": 270},
        "C22": {"x": 41.35, "y": 26.40, "rot": 90},
        "C23": {"x": 43.10, "y": 26.40, "rot": 90},

        # --- 4. Watchdog Island (U1 + 3-part horizontal comb directly above, all below ko_rf_ant y=13) ---
        "U1":  {"x": 38.60, "y": 18.40, "rot": 0},
        "R3":  {"x": 36.85, "y": 14.80, "rot": 90},
        "R1":  {"x": 38.60, "y": 14.80, "rot": 90},
        "C1":  {"x": 40.35, "y": 14.80, "rot": 90},

        # --- 5. Buttons + Debounce Pair + Flash Island ---
        "SW1": {"x": 19.60, "y": 17.50, "rot": 0},
        "SW2": {"x": 29.40, "y": 17.50, "rot": 0},
        # Tight 2-part horizontal comb of vertical 0603s directly below SW1
        "R19": {"x": 16.70, "y": 22.80, "rot": 90},
        "C27": {"x": 18.45, "y": 22.80, "rot": 90},
        # Flash U2 + tight 2-part vertical pair [C2, R2] right of U2 (sandwiched top+bottom labels!)
        "U2":  {"x": 24.40, "y": 25.00, "rot": 90},
        "C2":  {"x": 30.30, "y": 24.10, "rot": 0},
        "R2":  {"x": 30.30, "y": 25.95, "rot": 0},

        # --- 6. Clocks Island (Y1 + C6/C7 comb directly above; Y2 + C5/C12 comb cleanly below with Y2 label pocket) ---
        "Y1":  {"x": 17.65, "y": 37.00, "rot": 90},
        "C6":  {"x": 16.05, "y": 33.20, "rot": 90},
        "C7":  {"x": 17.80, "y": 33.20, "rot": 90},
        "Y2":  {"x": 17.10, "y": 41.60, "rot": 270},
        "C12": {"x": 17.70, "y": 47.60, "rot": 270},
        "C5":  {"x": 19.45, "y": 47.60, "rot": 270},

        # --- 7. Left UI & Service Column (clean 4.1 mm corridor right of R11/R4/R14-R17) ---
        "J2":  {
            "x": 7.50, "y": 12.10, "rot": 90,
            "user_label": {"text": "FTDI", "x": 10.60, "y": 7.50},
        },
        "D2":  {"x": 4.20, "y": 15.80, "rot": 0},
        "JP2": {
            "x": 10.80, "y": 16.00, "rot": 90, "keep_ref": True,
            "user_label": {"text": "WDT", "prefer": "bottom"},
        },
        "JP1": {
            "x": 10.80, "y": 21.10, "rot": 90, "keep_ref": True,
            "user_label": {"text": "BOOT0", "prefer": "bottom"},
        },
        "J3":  {
            "x": 10.60, "y": 28.60, "rot": 0, "keep_ref": True,
            "user_label": {"text": "SWD", "prefer": "bottom"},
        },
        # Single crisp vertical column of 6 horizontal (rot=180) 0603s (1.90 mm Y-pitch)
        "R11": {"x": 9.65, "y": 35.90, "rot": 180},
        "R4":  {"x": 9.65, "y": 37.80, "rot": 180},
        "R14": {"x": 9.65, "y": 39.70, "rot": 180},
        "R15": {"x": 9.65, "y": 41.60, "rot": 180},
        "R16": {"x": 9.65, "y": 43.50, "rot": 180},
        "R17": {"x": 9.65, "y": 45.40, "rot": 180},

        # --- 8. Bottom U7 Decoupling Caps (clean vertical pairs <= 3.0 mm from U7, room below above H3) ---
        "C16": {"x": 39.35, "y": 45.60, "rot": 0},
        "C17": {"x": 42.50, "y": 45.60, "rot": 0},
        "C25": {"x": 39.35, "y": 47.35, "rot": 0},
        "C26": {"x": 42.50, "y": 47.35, "rot": 0},
    }

    for c in plan["components"]:
        ref = c["ref"]
        if ref in overrides:
            for k, v in overrides[ref].items():
                c[k] = v

    # Sync test points to the slimmed-down 5-TP Mezzanine schematic (TP8 GND, TP2 +5V, TP12 +3V3_AO, TP24 +3V3_SW, TP13 WDT_RSTN)
    # Placed in one crisp, widely spaced (3.50 mm pitch) bottom row cleanly below U7 & left of J_B2B_B!
    plan["components"] = [c for c in plan["components"] if c.get("role") != "testpoint"]
    minimal_tps = [
        ("TP8",  "GND",      14.00, 52.00),
        ("TP2",  "+5V",      17.50, 52.00),
        ("TP12", "+3V3_AO",  21.00, 52.00),
        ("TP24", "+3V3_SW",  24.50, 52.00),
        ("TP13", "WDT_RSTN", 28.00, 52.00),
    ]
    for tref, tval, tx, ty in minimal_tps:
        plan["components"].append({
            "ref": tref,
            "value": tval,
            "footprint": "TestPoint:TestPoint_Pad_D1.5mm",
            "w": 2.5,
            "h": 2.5,
            "body_w": 1.5,
            "body_h": 1.5,
            "mount": "smd",
            "side": "B",
            "x": tx,
            "y": ty,
            "rot": 0,
            "pin1": None,
            "block": "svc",
            "category": "other",
            "domain": "lv",
            "role": "testpoint",
            "height_mm": 0.0,
        })
    keep_refs = {c["ref"] for c in plan["components"]}
    for n in plan.get("nets", []):
        n["pins"] = [p for p in n.get("pins", []) if p in keep_refs]
        if n["name"] == "+5V" and "TP2" not in n["pins"]:
            n["pins"].append("TP2")

    # Update zones to match the clean new island boundaries
    plan["zones"] = [
        {"id": "z_rf",  "label": "U7 SX1262 LORA ON BOTTOM (u.FL TOP)", "category": "comms",      "domain": "lv", "x": 15.1, "y": 0.2,  "w": 29.4, "h": 44.4},
        {"id": "z_ui",  "label": "5-LED ROW, LED Rs & SVC HEADERS",    "category": "user",       "domain": "lv", "x": 0.8,  "y": 8.0,  "w": 13.6, "h": 40.5},
        {"id": "z_mcu", "label": "STM32, CLOCKS, FLASH & BTNs (TOP)",  "category": "processing", "domain": "lv", "x": 14.8, "y": 14.0, "w": 18.8, "h": 34.2},
        {"id": "z_pwr", "label": "BUCK, LSW & WDT ISLANDS (TOP RIGHT)","category": "power",      "domain": "lv", "x": 33.8, "y": 13.2, "w": 10.4, "h": 30.2},
        {"id": "z_b2b", "label": "B2B STACK HEADER (FEMALE DOWN)",     "category": "comms",      "domain": "lv", "x": 31.2, "y": 44.6, "w": 6.8,  "h": 11.8},
    ]

    TEST_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TEST_PLAN.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return plan


def main():
    plan = build_skilltest_plan()
    print(f"[1/5] Wrote SkillTest placement JSON -> {TEST_PLAN}")

    # 2. Run placement_check.py
    r = subprocess.run(
        [KICAD_PYTHON, str(SKILL_SCRIPTS / "placement_check.py"), str(TEST_PLAN)],
        capture_output=True, text=True,
    )
    print("[2/5] placement_check.py:")
    print(r.stdout.strip())
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    if r.returncode != 0:
        sys.exit(r.returncode)

    # 3. Generate 1:1 SVG
    r = subprocess.run(
        [KICAD_PYTHON, str(SKILL_SCRIPTS / "plan_svg.py"), str(TEST_PLAN), "-o", str(TEST_SVG)],
        capture_output=True, text=True,
    )
    print(f"[3/5] plan_svg.py -> {TEST_SVG} ({r.stdout.strip()})")
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        sys.exit(r.returncode)

    # 4. Copy project scaffolding & build fresh .kicad_pcb
    src_pro = SRC_MEZZ_DIR / "LoRa_Modbus_Mezzanine.kicad_pro"
    if not src_pro.exists():
        src_pro = PROJ_DIR / "LoRa_Modbus_Node.kicad_pro"
    if src_pro.exists():
        shutil.copy2(src_pro, TEST_DIR / f"{TEST_NAME}.kicad_pro")
    src_sch = SRC_MEZZ_DIR / "LoRa_Modbus_Mezzanine.kicad_sch"
    if src_sch.exists():
        shutil.copy2(src_sch, TEST_DIR / f"{TEST_NAME}.kicad_sch")

    (TEST_DIR / "fp-lib-table").write_text(
        '(fp_lib_table\n  (version 7)\n'
        '  (lib (name "LoRa_Modbus_Node")(type "KiCad")(uri "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.pretty")(options "")(descr "Shared project footprints"))\n'
        ')\n',
        encoding="utf-8",
    )
    (TEST_DIR / "sym-lib-table").write_text(
        '(sym_lib_table\n  (version 7)\n'
        '  (lib (name "LoRa_Modbus_Node")(type "KiCad")(uri "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.kicad_sym")(options "")(descr "Shared project symbols"))\n'
        ')\n',
        encoding="utf-8",
    )

    net_src = SRC_NET if SRC_NET.exists() else FALLBACK_NET
    pin_map = parse_netlist_pin_map(net_src)
    print(f"[4/5] Loaded {len(pin_map)} pad-net assignments from {net_src.name}")

    st_dir = TEST_DIR / ".hw-placement"
    if st_dir.exists():
        shutil.rmtree(st_dir)

    board = pcbnew.BOARD()
    net_objs = {}

    def get_net(name):
        if not name:
            return None
        if name not in net_objs:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            net_objs[name] = ni
        return net_objs[name]

    loaded = 0
    for c in plan["components"]:
        ref = c["ref"]
        fp = load_footprint(c["footprint"])
        fp.SetReference(ref)
        fp.SetValue(c.get("value", ""))
        for m in fp.Models():
            if "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/" in m.m_Filename:
                m.m_Filename = m.m_Filename.replace(
                    "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/",
                    "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/",
                )
        if ref == "U7":
            fp.Reference().SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(0.0), pcbnew.FromMM(24.0)))
            fp.Value().SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(0.0), pcbnew.FromMM(26.5)))
            if len(fp.Models()) == 0:
                m3d = pcbnew.FP_3DMODEL()
                m3d.m_Filename = "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/SX1262_LoRa_Module.step"
                m3d.m_Offset = pcbnew.VECTOR3D(0.0, -25.13, 0.0)
                fp.Add3DModel(m3d)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(100.0), pcbnew.FromMM(60.0)))
        board.Add(fp)
        loaded += 1

        for pad in fp.Pads():
            pnum = pad.GetNumber()
            nname = B2B_PINOUT.get(pnum) if ref.startswith("J_B2B") else pin_map.get((ref, pnum))
            if nname:
                pad.SetNet(get_net(nname))

    for h in plan.get("mounting_holes", []):
        fp = load_footprint("MountingHole:MountingHole_3.2mm_M3")
        fp.SetReference(h["id"])
        fp.SetValue("M3_Insert_Standoff")
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(100.0), pcbnew.FromMM(60.0)))
        board.Add(fp)
        loaded += 1

    pcbnew.SaveBoard(str(TEST_PCB), board)
    print(f"      Created fresh PCB ({loaded} footprints, {len(net_objs)} nets) -> {TEST_PCB}")

    # 5. Apply placement + updated clean_silkscreen.py via native apply_pcbnew.py
    r = subprocess.run(
        [
            KICAD_PYTHON,
            str(SKILL_SCRIPTS / "apply_pcbnew.py"),
            str(TEST_PLAN),
            str(TEST_PCB),
            "--origin", "100", "60",
            "--force",
        ],
        capture_output=True, text=True,
    )
    print("[5/5] apply_pcbnew.py:")
    print(r.stdout.strip())
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    if r.returncode != 0:
        sys.exit(r.returncode)

    # Rewrite 3D model paths directly in S-expr so KiCad GUI & kicad-cli resolve all custom models
    pcb_txt = TEST_PCB.read_text(encoding="utf-8")
    pcb_txt = pcb_txt.replace(
        "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/",
        "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/",
    )
    TEST_PCB.write_text(pcb_txt, encoding="utf-8")

    st_file = TEST_DIR / ".hw-placement" / f"{TEST_NAME}.kicad_pcb.state.json"
    if st_file.exists():
        st = json.loads(st_file.read_text(encoding="utf-8"))
        st["sha256"] = hashlib.sha256(TEST_PCB.read_bytes()).hexdigest()
        st["written_mtime"] = TEST_PCB.stat().st_mtime
        st_file.write_text(json.dumps(st, indent=2), encoding="utf-8")

    print("DONE!")


if __name__ == "__main__":
    main()
