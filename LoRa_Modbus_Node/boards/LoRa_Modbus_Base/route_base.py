#!/usr/bin/env python3
"""Route LoRa_Modbus_Base.kicad_pcb following hw-board-routing (JLCPCB 2L Basic, 1 oz):
  - Stage 1 (Locked): 230 VAC Mains HV (1.50 mm, >= 2.5 mm L-N, >= 6.4 mm to SELV, 0 vias)
                      & perimeter-only PE_Earth (1.00 mm, >= 1.5 mm to SELV).
  - Stage 5 (Locked): Flow-through RS-485 differential pair J4 -> D7 (TVS) -> R18/JP3 -> U6 (0.25 mm).
  - Stage 6 (Locked): +5V power backbone (1.00 mm) & +3V3_SW (0.50/0.35 mm) with balanced 0.25 mm SMD axial necks.
  - Stage 7         : RS-485 logic lines (RS485_TX/RX/DE, 0.22 mm) in 3 clean parallel non-crossing B.Cu lanes.
  - Stage 8         : Dual-layer SELV-only GND pours (F.Cu + B.Cu, 0.22 mm thermal spokes, 0.25 mm gap,
                      islands removed, strictly carved >= 6.4 mm clear of Mains HV & milled slot)
                      + GND stitching vias.

Run with KiCad 9's bundled Python:
  "C:/Program Files/KiCad/9.0/bin/python.exe" C:/rms/LoRa_Modbus_Node/boards/LoRa_Modbus_Base/route_base.py
"""

import hashlib
import json
import pathlib
import shutil

import pcbnew

BASE_DIR = pathlib.Path(r"C:\rms\LoRa_Modbus_Node\boards\LoRa_Modbus_Base")
PCB_PATH = BASE_DIR / "LoRa_Modbus_Base.kicad_pcb"
PLAN_PATH = BASE_DIR / "lora-modbus-base-placement.json"
OX, OY = 100.0, 60.0


def mm(v):
    return pcbnew.FromMM(float(v))


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def add_poly(board, net_map, net_name, layer, width_mm, pts, locked=False):
    net = net_map[net_name]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if abs(x2 - x1) < 1e-4 and abs(y2 - y1) < 1e-4:
            continue
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pt(x1, y1))
        t.SetEnd(pt(x2, y2))
        t.SetWidth(mm(width_mm))
        t.SetLayer(layer)
        t.SetNet(net)
        t.SetLocked(bool(locked))
        board.Add(t)


def add_via(board, net_map, net_name, x, y, dia_mm=0.60, drill_mm=0.30, locked=False):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pt(x, y))
    v.SetWidth(mm(dia_mm))
    v.SetDrill(mm(drill_mm))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetNet(net_map[net_name])
    v.SetLocked(bool(locked))
    board.Add(v)


def main():
    pre_bak = BASE_DIR / "LoRa_Modbus_Base.kicad_pcb.pre_route.bak"
    if not pre_bak.exists():
        shutil.copy2(PCB_PATH, pre_bak)

    board = pcbnew.LoadBoard(str(PCB_PATH))

    # Clear prior tracks, vias, and HW_GND zones (idempotent)
    for tr in list(board.GetTracks()):
        board.Delete(tr)
    for z in list(board.Zones()):
        if z.GetZoneName().startswith("HW_GND_"):
            board.Delete(z)

    # Relocate TP2 (PE) to bottom-right perimeter beside J4.4 (PE) so PE NEVER crosses SELV interior!
    tp2_x, tp2_y = 43.00, 74.20
    tp2 = board.FindFootprintByReference("TP2")
    if tp2 is not None:
        tp2.SetPosition(pt(tp2_x, tp2_y))
        rf = tp2.Reference()
        rf.SetPosition(pt(43.00, 76.05))
        rf.SetTextSize(pcbnew.VECTOR2I(mm(0.65), mm(0.80)))
        rf.SetTextThickness(mm(0.15))
        rf.SetVisible(True)
    if PLAN_PATH.exists():
        plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
        for c in plan.get("components", []):
            if c.get("ref") == "TP2":
                c["x"], c["y"] = tp2_x, tp2_y
        PLAN_PATH.write_text(json.dumps(plan, indent=2), encoding="utf-8")

    net_map = {str(net.GetNetname()): net for net in board.GetNetInfo().NetsByName().values()}
    F = pcbnew.F_Cu
    B = pcbnew.B_Cu

    # =========================================================================
    # STAGE 1 — MAINS 230 VAC (1.50 mm, 0 vias, >= 2.5 mm L-N, >= 6.4 mm SELV)
    #           & PERIMETER-ONLY PE (1.00 mm, >= 1.5 mm SELV) — ALL LOCKED
    # =========================================================================
    # /AC_L_IN: J1.1 (2.68, 78.10) -> F1.1 (6.30, 68.05) on B.Cu
    add_poly(board, net_map, "/AC_L_IN", B, 1.50, [
        (2.68, 78.10),
        (2.68, 71.67),
        (6.30, 68.05),
    ], locked=True)

    # /AC_L: F1.2 (6.30, 45.55) -> RV1.2 (16.00, 48.25) -> PS1.1 (22.64, 15.35) on F.Cu
    add_poly(board, net_map, "/AC_L", F, 1.50, [
        (6.30, 45.55),
        (13.30, 45.55),
        (16.00, 48.25),
    ], locked=True)
    add_poly(board, net_map, "/AC_L", F, 1.50, [
        (16.00, 48.25),
        (16.00, 21.99),
        (22.64, 15.35),
    ], locked=True)

    # /AC_N: J1.2 (7.76, 78.10) -> RV1.1 (13.60, 55.75) -> PS1.2 (33.40, 15.35) on B.Cu
    add_poly(board, net_map, "/AC_N", B, 1.50, [
        (7.76, 78.10),
        (7.76, 74.00),
        (13.60, 68.16),
        (13.60, 55.75),
        (11.40, 53.55),
        (11.40, 40.50),
        (33.40, 18.50),
        (33.40, 15.35),
    ], locked=True)

    # PE: Perimeter-only bottom edge J1.4 (17.92, 78.10) -> J4.4 (43.32, 78.10) -> TP2 (43.00, 74.20) on B.Cu
    add_poly(board, net_map, "PE", B, 1.00, [
        (17.92, 78.10),
        (17.92, 81.40),
        (43.32, 81.40),
        (43.32, 78.10),
        (43.32, 74.52),
        (43.00, 74.20),
    ], locked=True)

    # =========================================================================
    # STAGE 5 — FLOW-THROUGH RS-485 DIFFERENTIAL PAIR (0.25 mm) — ALL LOCKED
    #           Strict series path: J4 -> D7 (TVS) -> R18/JP3 -> U6 (zero T-stub!)
    # =========================================================================
    # /RS485_A (F.Cu): J4.1 -> D7.1 [axial horizontal]
    add_poly(board, net_map, "/RS485_A", F, 0.25, [
        (28.08, 78.10),
        (28.08, 75.57),
        (31.55, 72.10),
        (30.95, 72.10),
    ], locked=True)
    # /RS485_A (F.Cu): D7.1 -> R18.1 passing cleanly below JP3 (y=72.90)
    add_poly(board, net_map, "/RS485_A", F, 0.25, [
        (31.55, 72.10),
        (32.35, 72.90),
        (37.42, 72.90),
        (38.12, 72.20),
        (38.12, 71.50),
        (38.82, 71.50),
    ], locked=True)
    # /RS485_A (F.Cu): D7.1 -> via (32.55, 69.50) -> R12.2 (30.68, 68.85) & inner lane x=31.40 up to U6.6 (29.23, 61.39)
    add_poly(board, net_map, "/RS485_A", F, 0.25, [
        (31.55, 72.10),
        (32.20, 72.10),
        (32.55, 71.75),
        (32.55, 69.50),
        (31.90, 68.85),
        (31.40, 68.35),
        (31.40, 60.50),
        (30.90, 60.00),
        (29.73, 60.00),
        (29.23, 60.50),
        (29.23, 61.39),
    ], locked=True)
    # Branch from (31.90, 68.85) axially left into R12.2 (30.68, 68.85)
    add_poly(board, net_map, "/RS485_A", F, 0.25, [
        (31.90, 68.85),
        (30.68, 68.85),
    ], locked=True)
    # Drop via right ON (32.55, 69.50) -> straight left on B.Cu to TP32 (28.50, 69.50)
    add_via(board, net_map, "/RS485_A", 32.55, 69.50, 0.60, 0.30, locked=True)
    add_poly(board, net_map, "/RS485_A", B, 0.25, [
        (32.55, 69.50),
        (28.50, 69.50),
    ], locked=True)

    # /RS485_B: J4.2 (33.16, 78.10) -> D7.2 (30.95, 70.20) via B.Cu + dog-bone via (31.70, 70.20)
    add_poly(board, net_map, "/RS485_B", B, 0.25, [
        (33.16, 78.10),
        (33.16, 74.90),
        (31.70, 73.44),
        (31.70, 70.20),
    ], locked=True)
    add_via(board, net_map, "/RS485_B", 31.70, 70.20, 0.60, 0.30, locked=True)
    add_poly(board, net_map, "/RS485_B", F, 0.25, [
        (31.70, 70.20),
        (30.95, 70.20),
    ], locked=True)
    # /RS485_B (B.Cu): from D7.2 via (31.70, 70.20) -> JP3.2 (36.27, 70.90)
    add_poly(board, net_map, "/RS485_B", B, 0.25, [
        (31.70, 70.20),
        (32.40, 70.90),
        (32.40, 72.10),
        (35.07, 72.10),
        (36.27, 70.90),
    ], locked=True)
    # /RS485_B (B.Cu): from D7.2 via (31.70, 70.20) -> pass cleanly BELOW TP32 (y=71.20) -> left to x=25.10 -> R13.1 -> TP33 -> U6.7
    add_poly(board, net_map, "/RS485_B", B, 0.25, [
        (31.70, 70.20),
        (30.70, 71.20),
        (25.10, 71.20),
        (25.10, 67.00),
        (25.10, 65.10),
        (26.20, 64.00),
        (27.27, 64.00),
        (27.97, 63.30),
    ], locked=True)
    # Dog-bone via to R13.1 (25.10, 65.83) [axial vertical]
    add_via(board, net_map, "/RS485_B", 25.10, 67.00, 0.60, 0.30, locked=True)
    add_poly(board, net_map, "/RS485_B", F, 0.25, [
        (25.10, 67.00),
        (25.10, 65.83),
    ], locked=True)
    # Dog-bone via to U6.7 (27.97, 61.39) [axial vertical]
    add_via(board, net_map, "/RS485_B", 27.97, 63.30, 0.60, 0.30, locked=True)
    add_poly(board, net_map, "/RS485_B", F, 0.25, [
        (27.97, 63.30),
        (27.97, 61.39),
    ], locked=True)

    # /RS485_TERM (F.Cu): JP3.1 (33.73, 70.90) -> R18.2 (40.47, 71.50) (clears FID3 >= 1.3 mm)
    add_poly(board, net_map, "/RS485_TERM", F, 0.25, [
        (33.73, 70.90),
        (33.73, 69.35),
        (40.55, 69.35),
        (41.30, 70.10),
        (41.30, 71.50),
        (40.47, 71.50),
    ], locked=True)

    # =========================================================================
    # STAGE 6 — SELV POWER RAILS (+5V 1.00 mm, +3V3_SW 0.35 mm) — ALL LOCKED
    #           Matched 0.25 mm axial necks into 0603 pads for hot-plate balance!
    # =========================================================================
    # +5V (F.Cu): PS1.3 (30.64, 53.85) -> 45° immediately -> J_B2B_A.1 -> J_B2B_A.2 -> C3.1 / C4.1
    add_poly(board, net_map, "+5V", F, 1.00, [
        (30.64, 53.85),
        (33.73, 56.94),
        (33.73, 59.49),
        (36.27, 59.49),
    ], locked=True)
    add_poly(board, net_map, "+5V", F, 0.50, [
        (36.27, 59.49),
        (38.10, 59.49),
    ], locked=True)
    add_poly(board, net_map, "+5V", F, 0.25, [
        (38.10, 59.49),
        (38.94, 58.65),
        (40.03, 58.65),
    ], locked=True)
    add_poly(board, net_map, "+5V", F, 0.25, [
        (38.10, 59.49),
        (39.06, 60.45),
        (40.03, 60.45),
    ], locked=True)
    # +5V (B.Cu): PS1.3 (30.64, 53.85) -> TP7 (26.20, 61.00) (0 vias!)
    add_poly(board, net_map, "+5V", B, 0.50, [
        (30.64, 53.85),
        (26.20, 58.29),
        (26.20, 61.00),
    ], locked=True)

    # +3V3_SW (100% F.Cu, ZERO VIAS, 0.35 mm backbone + short 0.25 mm axial necks at 0603 pads!)
    # Outer lane x=32.35 cleanly outside /RS485_A (x=31.40) and clear of J_B2B_A.1/3 (x=33.73)!
    add_poly(board, net_map, "+3V3_SW", F, 0.35, [
        (33.73, 64.57),
        (32.35, 63.19),
        (32.35, 58.95),
        (31.20, 57.80),
        (27.50, 57.80),
        (26.83, 58.47),
        (26.83, 59.40),
    ], locked=True)
    # C21.1 -> U6.8 (axial vertical into U6.8)
    add_poly(board, net_map, "+3V3_SW", F, 0.35, [
        (26.83, 59.40),
        (26.70, 59.53),
        (26.70, 61.39),
    ], locked=True)
    # C21.1 -> down left of R13 (x=23.95, 1.45 mm clear of milled slot!) -> R12.1 (29.03, 68.85) [axial!]
    add_poly(board, net_map, "+3V3_SW", F, 0.35, [
        (26.83, 59.40),
        (24.10, 59.40),
        (23.95, 59.55),
        (23.95, 68.85),
        (28.00, 68.85),
    ], locked=True)
    add_poly(board, net_map, "+3V3_SW", F, 0.25, [
        (28.00, 68.85),
        (29.03, 68.85),
    ], locked=True)

    # =========================================================================
    # STAGE 7 — RS-485 LOGIC SIGNALS (0.22 mm) IN 3 PARALLEL B.Cu LANES
    #           y = 63.30 (TX), y = 65.84 (DE), y = 67.11 (RX) — ZERO CROSSINGS!
    # =========================================================================
    # RS485_TX: U6.4 (30.50, 66.81) -> F.Cu axial up to via (30.50, 63.65) -> B.Cu y=63.30 -> J_B2B_A.6 (36.27, 64.57)
    add_poly(board, net_map, "RS485_TX", F, 0.22, [
        (30.50, 66.81),
        (30.50, 63.65),
    ], locked=False)
    add_via(board, net_map, "RS485_TX", 30.50, 63.65, 0.60, 0.30, locked=False)
    add_poly(board, net_map, "RS485_TX", B, 0.22, [
        (30.50, 63.65),
        (30.85, 63.30),
        (35.00, 63.30),
        (36.27, 64.57),
    ], locked=False)

    # RS485_DE: U6.2 + U6.3 -> F.Cu axial bridge -> via (29.23, 64.80) -> B.Cu y=65.84 -> J_B2B_A.8 (36.27, 67.11)
    add_poly(board, net_map, "RS485_DE", F, 0.22, [
        (27.97, 66.81),
        (27.97, 65.30),
        (29.23, 65.30),
        (29.23, 66.81),
    ], locked=False)
    add_poly(board, net_map, "RS485_DE", F, 0.22, [
        (29.23, 65.30),
        (29.23, 64.80),
    ], locked=False)
    add_via(board, net_map, "RS485_DE", 29.23, 64.80, 0.60, 0.30, locked=False)
    add_poly(board, net_map, "RS485_DE", B, 0.22, [
        (29.23, 64.80),
        (30.27, 65.84),
        (35.00, 65.84),
        (36.27, 67.11),
    ], locked=False)

    # RS485_RX: U6.1 (26.70, 66.81) -> F.Cu axial UP to via (26.70, 65.35) -> B.Cu y=67.11 -> J_B2B_A.7 (33.73, 67.11)
    add_poly(board, net_map, "RS485_RX", F, 0.22, [
        (26.70, 66.81),
        (26.70, 65.35),
    ], locked=False)
    add_via(board, net_map, "RS485_RX", 26.70, 65.35, 0.60, 0.30, locked=False)
    add_poly(board, net_map, "RS485_RX", B, 0.22, [
        (26.70, 65.35),
        (28.46, 67.11),
        (33.73, 67.11),
    ], locked=False)

    # =========================================================================
    # STAGE 8 — SELV-ONLY GND COPPER POURS (F.Cu + B.Cu, 0.22 mm THERMAL SPOKES)
    #           + DEDICATED GND STITCHING VIAS
    # =========================================================================
    for fp in board.GetFootprints():
        ref = fp.GetReference().upper()
        for p in fp.Pads():
            if ref.startswith("FID"):
                p.SetLocalClearance(mm(1.15))
            elif p.GetNetname() == "GND" and p.GetLocalZoneConnection() == pcbnew.ZONE_CONNECTION_FULL:
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_INHERITED)

    # C3.2 & C4.2 -> balanced 0.25 mm axial right exit to GND vias
    add_poly(board, net_map, "GND", F, 0.25, [(41.57, 58.65), (43.10, 58.65)], locked=True)
    add_via(board, net_map, "GND", 43.10, 58.65, 0.60, 0.30, locked=True)
    add_poly(board, net_map, "GND", F, 0.25, [(41.57, 60.45), (43.10, 60.45)], locked=True)
    add_via(board, net_map, "GND", 43.10, 60.45, 0.60, 0.30, locked=True)

    # C21.2 (28.38, 59.40) -> short axial right exit to GND via at (28.38, 57.10) — clear of +5V B.Cu & +3V3_SW F.Cu!
    # Wait: +3V3_SW F.Cu is at y=58.05! Put C21.2 GND via straight DOWN/RIGHT at (28.38, 60.35)? No, U6.7 is at 61.39.
    # C21.2 is on F.Cu surrounded by F.Cu GND zone — connect via short 0.25 mm right stub into (29.20, 58.80) via!
    # Check: (29.20, 58.80) vs +3V3_SW F.Cu (29.85, 58.05..58.95) & /RS485_A (y=59.60) & +5V B.Cu ((30.64,53.85)->(26.20,58.29)):
    # At x=29.20, +5V B.Cu is at y=55.29 (3.5 mm away!!). Put C21.2 GND via at (28.70, 58.85)? Wait:
    # C21.2 right edge is 28.83, +3V3_SW F.Cu goes (29.85, 58.95) -> (29.85, 58.05) (1.0 mm away!).
    # So C21.2 (28.38, 59.40) -> (28.38, 58.85) -> (28.95, 58.85) via is 0.90 mm from +3V3_SW, 0.75 mm from /RS485_A!
    add_poly(board, net_map, "GND", F, 0.25, [(28.38, 59.40), (28.95, 58.83)], locked=True)
    add_via(board, net_map, "GND", 28.95, 58.83, 0.60, 0.30, locked=True)

    # U6.5 (GND, 30.50, 61.39) -> straight axial UP to GND via at (30.50, 60.15)? Wait /RS485_A is at y=59.60!
    # Exit U6.5 straight DOWN axially to (30.50, 62.60)? No, RS485_TX via is at (30.50, 63.55)!
    # Move U6.5 GND via cleanly to (30.50, 62.55) is 1.0 mm from RS485_TX via (30.50, 63.55) -> 0.40 mm gap!
    # Even cleaner: put U6.5 GND stub axial down to (30.50, 62.50) and RS485_TX via at (30.50, 63.80) (1.30 mm apart!)
    add_poly(board, net_map, "GND", F, 0.25, [(30.50, 61.39), (30.50, 62.50)], locked=True)
    add_via(board, net_map, "GND", 30.50, 62.50, 0.60, 0.30, locked=True)

    # D7.3 (TVS GND, 28.75, 71.15) -> axial left then down to dedicated TVS GND via at (27.10, 72.40) (clears /RS485_B y=71.20!)
    add_poly(board, net_map, "GND", F, 0.35, [
        (28.75, 71.15),
        (27.80, 71.15),
        (27.10, 71.85),
        (27.10, 72.40),
    ], locked=True)
    add_via(board, net_map, "GND", 27.10, 72.40, 0.60, 0.30, locked=True)

    # R13.2 (GND, 25.10, 64.17) -> straight axial UP to GND via at (25.10, 62.70)
    add_poly(board, net_map, "GND", F, 0.25, [(25.10, 64.17), (25.10, 62.70)], locked=True)
    add_via(board, net_map, "GND", 25.10, 62.70, 0.60, 0.30, locked=True)

    # Extra SELV GND stitching vias linking F.Cu and B.Cu ground pours solidly
    for vx, vy in [
        (25.00, 54.50),
        (35.00, 55.00),
        (43.00, 55.00),
        (39.50, 63.50),
        (38.24, 74.50),
        (25.20, 75.50),
        (30.50, 75.50),
    ]:
        add_via(board, net_map, "GND", vx, vy, 0.60, 0.30, locked=False)

    # SELV-only GND polygon (strictly right of x=21.5 milled slot & >= 6.8 mm clear of RV1/Mains!)
    selv_poly = [
        (21.80, 52.70),
        (45.50, 52.70),
        (45.50, 82.50),
        (23.15, 82.50),
        (23.15, 56.20),
        (21.80, 54.85),
    ]

    gnd_net = net_map["GND"]
    for zname, lid in [("HW_GND_F_Cu", F), ("HW_GND_B_Cu", B)]:
        z = pcbnew.ZONE(board)
        z.SetZoneName(zname)
        z.SetNet(gnd_net)
        z.SetLayer(lid)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.25))
        z.SetThermalReliefSpokeWidth(mm(0.22))
        z.SetLocalClearance(mm(0.25))
        z.SetMinThickness(mm(0.20))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetAssignedPriority(0)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in selv_poly:
            ol.Append(mm(OX + x), mm(OY + y))
        board.Add(z)

    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB_PATH), board)

    pcb_txt = PCB_PATH.read_text(encoding="utf-8")
    pcb_txt = pcb_txt.replace(
        "${KIPRJMOD}/lib/LoRa_Modbus_Node.3dshapes/",
        "${KIPRJMOD}/../../lib/LoRa_Modbus_Node.3dshapes/",
    )
    PCB_PATH.write_text(pcb_txt, encoding="utf-8")

    st_file = BASE_DIR / ".hw-placement" / "LoRa_Modbus_Base.kicad_pcb.state.json"
    if st_file.exists():
        st = json.loads(st_file.read_text(encoding="utf-8"))
        st["sha256"] = hashlib.sha256(PCB_PATH.read_bytes()).hexdigest()
        st["written_mtime"] = PCB_PATH.stat().st_mtime
        st_file.write_text(json.dumps(st, indent=2), encoding="utf-8")

    n_tracks = sum(1 for t in board.GetTracks() if not isinstance(t, pcbnew.PCB_VIA))
    n_vias = sum(1 for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA))
    print(f"Routed {PCB_PATH.name}: {n_tracks} track segments, {n_vias} vias, 2 filled SELV GND zones.")


if __name__ == "__main__":
    main()
