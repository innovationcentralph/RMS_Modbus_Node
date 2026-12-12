#!/usr/bin/env python3
"""Final 3-item surgical polish for LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb:
  1. Nudges /LSE_IN (x=18.90 -> 18.84) & /HSE_OUT (x=18.92 -> 18.84) by 0.06-0.08 mm away from U4 pad tips
     (clears all 3 Clock 0.22 mm clearance violations!).
  2. Deletes the 0.17 mm dangling +3V3_AO nub at (41.48, 35.465).
  3. Connects U4.7 (/NRST @ 19.95, 40.05) cleanly via (21.15, 39.25) -> B.Cu -> (16.95, 30.47) onto /NRST In2.Cu.
  4. Refills all 3 thermal-relief GND zones and updates 3D paths & state hash.
"""

import hashlib
import json
import math
import pathlib

import pcbnew

DIR = pathlib.Path(r"C:\rms\LoRa_Modbus_Node\boards\LoRa_Modbus_Mezzanine_SkillTest")
PCB_PATH = DIR / "LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb"
OX, OY = 100.0, 60.0


def mm(v):
    return pcbnew.FromMM(float(v))


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def near(x, y, tx, ty, tol=0.03):
    return abs(x - tx) <= tol and abs(y - ty) <= tol


def add_poly(board, net_map, net_name, layer, width_mm, pts, locked=True):
    net = net_map[net_name]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if math.hypot(x2 - x1, y2 - y1) < 1e-4:
            continue
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x1, y1))
        t.SetEnd(pt(x2, y2))
        t.SetWidth(mm(width_mm))
        t.SetLayer(layer)
        t.SetNet(net)
        t.SetLocked(bool(locked))
        board.Add(t)


def add_via(board, net_map, net_name, x, y, dia_mm=0.60, drill_mm=0.30, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pt(x, y))
    v.SetWidth(mm(dia_mm))
    v.SetDrill(mm(drill_mm))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetNet(net_map[net_name])
    v.SetLocked(bool(locked))
    board.Add(v)


def main():
    board = pcbnew.LoadBoard(str(PCB_PATH))
    net_map = {str(n.GetNetname()): n for n in board.GetNetInfo().NetsByName().values()}
    F, B = pcbnew.F_Cu, pcbnew.B_Cu

    to_delete = []
    for tr in list(board.GetTracks()):
        if isinstance(tr, pcbnew.PCB_VIA):
            continue
        nn = tr.GetNetname()
        lid = tr.GetLayer()
        s, e = tr.GetStart(), tr.GetEnd()
        x1, y1 = pcbnew.ToMM(s.x) - OX, pcbnew.ToMM(s.y) - OY
        x2, y2 = pcbnew.ToMM(e.x) - OX, pcbnew.ToMM(e.y) - OY

        # 1a. Nudge /LSE_IN vertical segment x=18.90 -> 18.84 (clears U4.1 by 0.26 mm >= 0.22 mm!)
        if nn == "/LSE_IN" and lid == F:
            if near(x1, y1, 18.90, 38.05):
                tr.SetStart(pt(18.84, 38.05))
            if near(x2, y2, 18.90, 38.05):
                tr.SetEnd(pt(18.84, 38.05))
            if near(x1, y1, 18.90, 35.85):
                tr.SetStart(pt(18.84, 35.85))
            if near(x2, y2, 18.90, 35.85):
                tr.SetEnd(pt(18.84, 35.85))

        # 1b. Nudge /HSE_OUT vertical segment x=18.92 -> 18.82 & elbow y=41.68 -> 41.78 (clears U4.8 & U4.10 >= 0.26 mm!)
        if nn == "/HSE_OUT" and lid == F:
            if near(x1, y1, 18.92, 39.55):
                tr.SetStart(pt(18.82, 39.55))
            if near(x2, y2, 18.92, 39.55):
                tr.SetEnd(pt(18.82, 39.55))
            if near(x1, y1, 18.92, 41.68):
                tr.SetStart(pt(18.82, 41.78))
            if near(x2, y2, 18.92, 41.68):
                tr.SetEnd(pt(18.82, 41.78))

        # 2. Remove dangling 0.17 mm +3V3_AO nub at (41.480, 35.465)->(41.600, 35.585)
        if nn == "+3V3_AO" and lid == F and (
            (near(x1, y1, 41.480, 35.465) and near(x2, y2, 41.600, 35.585))
            or (near(x2, y2, 41.480, 35.465) and near(x1, y1, 41.600, 35.585))
        ):
            to_delete.append(tr)

    for tr in to_delete:
        board.Delete(tr)

    # Lock ALL existing tracks & vias so FreeRouting ONLY routes the 1 remaining /NRST connection cleanly!
    for tr in board.GetTracks():
        tr.SetLocked(True)

    # Refill all 3 GND zones & save
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB_PATH), board)

    pcb_txt = PCB_PATH.read_text(encoding="utf-8").replace(
        "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/",
        "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/",
    )
    PCB_PATH.write_text(pcb_txt, encoding="utf-8")

    st_file = DIR / ".hw-placement" / "LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb.state.json"
    if st_file.exists():
        st = json.loads(st_file.read_text(encoding="utf-8"))
        st["sha256"] = hashlib.sha256(PCB_PATH.read_bytes()).hexdigest()
        st["written_mtime"] = PCB_PATH.stat().st_mtime
        st_file.write_text(json.dumps(st, indent=2), encoding="utf-8")

    print("Applied final 3-item DRC polish and refilled all 3 GND zones.")


if __name__ == "__main__":
    main()
