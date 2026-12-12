#!/usr/bin/env python3
"""Build fresh KiCad 9 .kicad_pcb files for Board A (Base) and Board B (Mezzanine)
from the latest schematic netlist + resolved footprints, then apply placement via
hw-board-placement's native apply_pcbnew.py.

Run with KiCad 9's bundled Python:
  "C:\Program Files\KiCad\9.0\bin\python.exe" C:\rms\LoRa_Modbus_Node\create_2board_pcbs.py
"""

import json
import pathlib
import re
import shutil
import subprocess
import sys

import pcbnew

PROJ_DIR = pathlib.Path(r"C:\rms\LoRa_Modbus_Node")
PROJ_PRETTY = PROJ_DIR / "lib" / "LoRa_Modbus_Node.pretty"
KICAD_FP_ROOT = pathlib.Path(r"C:\Program Files\KiCad\9.0\share\kicad\footprints")
NET_PATH = pathlib.Path(
    r"C:\Users\ckabiling\.gemini\antigravity\brain\0e227bc4-36ef-48d1-a13a-91862f0e6f0b\scratch\LoRa_Modbus_Node_latest.net"
)
APPLY_PCBNEW = pathlib.Path(
    r"C:\Users\ckabiling\.gemini\config\plugins\hw-product-dev\skills\hw-board-placement\scripts\apply_pcbnew.py"
)
KICAD_PYTHON = r"C:\Program Files\KiCad\9.0\bin\python.exe"

# Exact 8-pin pinout for J_B2B_A and J_B2B_B (100% SELV, identical pin numbering so boards mate straight)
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
    """Return dict[(ref, pin_str)] -> net_name from KiCad S-expr netlist."""
    txt = net_path.read_text(encoding="utf-8", errors="replace")
    pin_map = {}
    # Split by (net (code ...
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


def build_board(board_name, plan_path, pin_map):
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    bdir = PROJ_DIR / "boards" / board_name
    out_dir = bdir / "out"
    bdir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy .kicad_pro and create fp-lib-table pointing to shared project library
    src_pro = PROJ_DIR / "LoRa_Modbus_Node.kicad_pro"
    if src_pro.exists():
        shutil.copy2(src_pro, bdir / f"{board_name}.kicad_pro")
    (bdir / "fp-lib-table").write_text(
        '(fp_lib_table\n  (version 7)\n'
        '  (lib (name "LoRa_Modbus_Node")(type "KiCad")(uri "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.pretty")(options "")(descr "Shared project footprints"))\n'
        ')\n',
        encoding="utf-8",
    )

    pcb_path = bdir / f"{board_name}.kicad_pcb"
    # Clean any stale placement state since we are building from scratch
    st_dir = bdir / ".hw-placement"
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

    # Add all planned components
    loaded_count = 0
    for c in plan["components"]:
        ref = c["ref"]
        fp = load_footprint(c["footprint"])
        fp.SetReference(ref)
        fp.SetValue(c.get("value", ""))
        # Fix 3D model paths for boards living in boards/<BoardName>/ (2 levels below project root)
        for m in fp.Models():
            if "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/" in m.m_Filename:
                m.m_Filename = m.m_Filename.replace(
                    "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/",
                    "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/",
                )
        # Keep U7 (SX12XX) Ref/Val inside body and attach SX1262_LoRa_Module.step 3D model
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
        loaded_count += 1

        # Assign pad nets
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if ref.startswith("J_B2B"):
                nname = B2B_PINOUT.get(pnum)
            else:
                nname = pin_map.get((ref, pnum))
            if nname:
                pad.SetNet(get_net(nname))

    # Add mounting holes H1..H4 (non-plated M3 3.2mm drill for 3D-printed base heat-set inserts + M3 standoffs)
    for h in plan.get("mounting_holes", []):
        hid = h["id"]
        fp = load_footprint("MountingHole:MountingHole_3.2mm_M3")
        fp.SetReference(hid)
        fp.SetValue("M3_Insert_Standoff")
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(100.0), pcbnew.FromMM(60.0)))
        board.Add(fp)
        loaded_count += 1

    pcbnew.SaveBoard(str(pcb_path), board)
    print(f"[{board_name}] Created fresh PCB ({loaded_count} footprints, {len(net_objs)} nets) -> {pcb_path}")

    # Apply approved placement via official apply_pcbnew.py
    cmd = [KICAD_PYTHON, str(APPLY_PCBNEW), str(plan_path), str(pcb_path), "--origin", "100", "60", "--force"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr, file=sys.stderr)
        sys.exit(res.returncode)

    # Fix 3D model paths directly in saved .kicad_pcb (SWIG fp.Models() returns value copies,
    # so rewriting the S-expression guarantees KiCad 9 GUI 3D Viewer & kicad-cli resolve EVERY custom 3D model!)
    pcb_txt = pcb_path.read_text(encoding="utf-8")
    pcb_txt = pcb_txt.replace(
        "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/",
        "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/",
    )
    pcb_path.write_text(pcb_txt, encoding="utf-8")

    # Update .hw-placement state sha256 so future apply_pcbnew runs match cleanly
    import hashlib
    st_file = bdir / ".hw-placement" / f"{board_name}.kicad_pcb.state.json"
    if st_file.exists():
        st = json.loads(st_file.read_text(encoding="utf-8"))
        st["sha256"] = hashlib.sha256(pcb_path.read_bytes()).hexdigest()
        st["written_mtime"] = pcb_path.stat().st_mtime
        st_file.write_text(json.dumps(st, indent=2), encoding="utf-8")

    # Copy placement JSON & SVG into board folder too for self-contained handoff to hw-board-routing
    shutil.copy2(plan_path, bdir / plan_path.name)
    svg_src = plan_path.with_suffix(".svg")
    if svg_src.exists():
        shutil.copy2(svg_src, bdir / svg_src.name)

    return pcb_path, out_dir


def main():
    pin_map = parse_netlist_pin_map(NET_PATH)
    print(f"Loaded {len(pin_map)} pad-net assignments from {NET_PATH.name}")
    build_board("LoRa_Modbus_Base", PROJ_DIR / "lora-modbus-base-placement.json", pin_map)
    build_board("LoRa_Modbus_Mezzanine", PROJ_DIR / "lora-modbus-mezzanine-placement.json", pin_map)


if __name__ == "__main__":
    main()
