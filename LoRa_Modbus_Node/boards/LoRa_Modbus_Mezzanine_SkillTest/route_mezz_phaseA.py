#!/usr/bin/env python3
"""Phase A critical-net router for LoRa_Modbus_Mezzanine_SkillTest (4L, JLCPCB Basic JLC04161H-7628):
  1. Seeds 4L GND copper zones (F.Cu, In1.Cu [LT_POWER], B.Cu) with easy-solder thermal reliefs
     (0.22 mm outer / 0.30 mm inner spokes, 0.25 mm gap, islands removed) — KiCad automatically
     carves out HW_KO_ko_rf_ant (y <= 13.0) on all 4 layers.
  2. Hand-routes & LOCKS Stage 2 Buck hot loop (U3 TLV62569 + L1 + C9/C10/C14/C15 + quiet R5/R7 FB).
  3. Hand-routes & LOCKS Stage 3 Crystals Y1 (32.768 kHz LSE) & Y2 (8 MHz HSE) on F.Cu ONLY (0 vias!).

Then run official hw-board-routing/scripts/autoroute_freerouting.py for Phase B bulk digital + power routing!
"""

import pathlib
import shutil
import sys

import pcbnew

SKILL_SCRIPTS = pathlib.Path(
    r"C:\Users\ckabiling\.gemini\config\plugins\hw-product-dev\skills\hw-board-routing\scripts"
)
sys.path.insert(0, str(SKILL_SCRIPTS))
import setup_gnd_plane as sgp  # noqa: E402

DIR = pathlib.Path(r"C:\rms\LoRa_Modbus_Node\boards\LoRa_Modbus_Mezzanine_SkillTest")
PCB_PATH = DIR / "LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb"
PLAN_PATH = DIR / "lora-modbus-mezzanine-skilltest-placement.json"
OX, OY = 100.0, 60.0


def mm(v):
    return pcbnew.FromMM(float(v))


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def add_poly(board, net_map, net_name, layer, width_mm, pts, locked=True):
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
    pre_bak = DIR / "LoRa_Modbus_Mezzanine_SkillTest.kicad_pcb.pre_route.bak"
    shutil.copy2(PCB_PATH, pre_bak)

    board = pcbnew.LoadBoard(str(PCB_PATH))

    # Clear any prior tracks/vias so Phase A is idempotent
    for tr in list(board.GetTracks()):
        board.Delete(tr)

    net_map = {str(net.GetNetname()): net for net in board.GetNetInfo().NetsByName().values()}
    F = pcbnew.F_Cu

    # =========================================================================
    # STAGE 2 — BUCK HOT LOOP (U3 TLV62569 + L1 + C9/C10/C14/C15 + QUIET FB)
    # =========================================================================
    # /BUCK_SW: Compact fat F.Cu bar (0.60 mm axial exit from U3.3 -> 1.00 mm into L1.1, 0 vias!)
    add_poly(board, net_map, "/BUCK_SW", F, 0.60, [
        (38.55, 40.50),
        (39.40, 40.50),
    ], locked=True)
    add_poly(board, net_map, "/BUCK_SW", F, 1.00, [
        (39.40, 40.50),
        (39.70, 40.80),
        (41.60, 40.80),
    ], locked=True)

    # /BUCK_FB: Quiet feedback on left/top side strictly away from L1 & BUCK_SW (0.20 mm, F.Cu)
    # U3.5 (36.65, 37.90) -> R7.2 (36.32, 34.83) & R5.1 (34.60, 34.83)
    add_poly(board, net_map, "/BUCK_FB", F, 0.20, [
        (36.65, 37.90),
        (36.65, 35.16),
        (36.32, 34.83),
    ], locked=True)
    add_poly(board, net_map, "/BUCK_FB", F, 0.20, [
        (36.32, 34.83),
        (36.32, 35.75),
        (35.52, 35.75),
        (34.60, 34.83),
    ], locked=True)

    # +5V Buck input hot loop: U3.4 (VIN, 38.55, 37.90) -> C10.1 (38.04, 34.78) & C9.1 (39.76, 34.78)
    # Use 0.50 mm bus bar with balanced 0.24 mm axial necks into C10.1 & C9.1!
    add_poly(board, net_map, "+5V", F, 0.50, [
        (38.55, 37.90),
        (38.55, 36.15),
    ], locked=True)
    add_poly(board, net_map, "+5V", F, 0.50, [
        (38.04, 36.15),
        (39.76, 36.15),
    ], locked=True)
    add_poly(board, net_map, "+5V", F, 0.24, [(38.04, 36.15), (38.04, 34.78)], locked=True)
    add_poly(board, net_map, "+5V", F, 0.24, [(39.76, 36.15), (39.76, 34.78)], locked=True)

    # +3V3_AO Buck output hot loop: L1.2 (41.60, 37.60) -> C14.1 (41.48, 34.78) & C15.1 (43.20, 34.78)
    add_poly(board, net_map, "+3V3_AO", F, 0.80, [
        (41.60, 37.60),
        (41.60, 36.15),
        (43.20, 36.15),
    ], locked=True)
    add_poly(board, net_map, "+3V3_AO", F, 0.24, [(41.48, 36.15), (41.48, 34.78)], locked=True)
    add_poly(board, net_map, "+3V3_AO", F, 0.24, [(43.20, 36.15), (43.20, 34.78)], locked=True)

    # Dedicated Buck hot-loop GND vias right next to U3.2, C10.2, C9.2, C14.2, C15.2 (straight to In1.Cu!)
    # Note: C15.2 via placed at y=31.05 cleanly between bottom U7.10 pads (32.22 & 29.68) -> 0 via-in-pad!
    for gx, gy, vx, vy in [
        (37.60, 40.50, 37.60, 41.80),  # U3.2 GND
        (38.04, 33.22, 38.04, 32.00),  # C10.2 GND
        (39.76, 33.22, 39.76, 32.00),  # C9.2 GND
        (41.48, 33.22, 41.48, 32.00),  # C14.2 GND
        (43.20, 33.22, 43.20, 31.05),  # C15.2 GND (clears U7.10!)
    ]:
        add_poly(board, net_map, "GND", F, 0.24, [(gx, gy), (vx, vy)], locked=True)
        add_via(board, net_map, "GND", vx, vy, 0.60, 0.30, locked=True)

    # =========================================================================
    # STAGE 6 — U4.9 (0.5 mm-pitch VDD_A) clean 0.20 mm axial escape stub + via
    #           (leaves U4.7 /NRST & U4.10 WDT_DONE wide open!)
    #           FreeRouting routes all Power_LV rails cleanly at 0.50 mm on In2.Cu/F.Cu/B.Cu!
    # =========================================================================
    add_poly(board, net_map, "+3V3_SW", F, 0.20, [(19.95, 41.05), (21.55, 41.05)], locked=True)
    add_via(board, net_map, "+3V3_SW", 21.55, 41.05, 0.60, 0.30, locked=True)

    # =========================================================================
    # STAGE 3 — CRYSTALS Y1 (32.768 kHz LSE) & Y2 (8 MHz HSE) — 100% F.Cu, 0 VIAS!
    # =========================================================================
    # /LSE_IN: U4.3 (19.95, 38.05) -> Y1.2 (17.65, 35.85) -> C7.1 (17.80, 33.97) [x=18.90 clears Y1.1 right edge 18.50!]
    add_poly(board, net_map, "/LSE_IN", F, 0.20, [
        (19.95, 38.05),
        (18.90, 38.05),
        (18.90, 35.85),
        (17.65, 35.85),
        (17.80, 35.70),
        (17.80, 33.97),
    ], locked=True)

    # /LSE_OUT: U4.4 (19.95, 38.55) -> Y1.1 (17.65, 38.15) -> C6.1 (16.05, 33.97)
    add_poly(board, net_map, "/LSE_OUT", F, 0.20, [
        (19.95, 38.55),
        (18.05, 38.55),
        (17.65, 38.15),
        (16.05, 38.15),
        (16.05, 33.97),
    ], locked=True)

    # /HSE_IN (with Y2 rot=270: Y2.1 at 16.30, 40.50; Y2.4 GND at 17.90, 40.50; C12.1 at 17.70, 46.83):
    # Elbow at (17.10, 39.05) -> (16.30, 39.85) stays >= 0.55 mm clear of Y2.4 (17.90, 40.50)!
    add_poly(board, net_map, "/HSE_IN", F, 0.20, [
        (19.95, 39.05),
        (17.10, 39.05),
        (16.30, 39.85),
        (16.30, 40.50),
        (14.95, 40.50),
        (14.95, 44.50),
        (17.28, 46.83),
        (17.70, 46.83),
    ], locked=True)

    # /HSE_OUT (with Y2 rot=270: Y2.3 at 17.90, 42.70; C5.1 at 19.45, 46.83):
    # U4.6 (19.95, 39.55) -> Y2.3 (17.90, 42.70) -> C5.1 (19.45, 46.83)
    add_poly(board, net_map, "/HSE_OUT", F, 0.20, [
        (19.95, 39.55),
        (18.92, 39.55),
        (18.92, 41.68),
        (17.90, 42.70),
        (17.90, 43.95),
        (19.45, 45.50),
        (19.45, 46.83),
    ], locked=True)

    # /LSW_CT: Short clean F.Cu trace U5.4 (37.85, 27.75) -> C23.1 (43.10, 27.17) staying >= 1.5 mm inside right edge!
    add_poly(board, net_map, "/LSW_CT", F, 0.20, [
        (37.85, 27.75),
        (37.85, 29.00),
        (42.50, 29.00),
        (43.10, 28.40),
        (43.10, 27.17),
    ], locked=True)

    # Dedicated GND vias for crystal load caps + Y2 case GND pads (Y2.2, Y2.4) straight to In1.Cu
    for gx, gy, vx, vy in [
        (16.05, 32.42, 16.05, 31.15),  # C6.2 GND
        (17.80, 32.42, 17.80, 31.15),  # C7.2 GND
        (17.70, 48.38, 17.70, 49.65),  # C12.2 GND
        (19.45, 48.38, 19.45, 49.65),  # C5.2 GND
        (16.30, 42.70, 16.30, 44.05),  # Y2.2 GND (at rot=270: bottom-left)
        (17.90, 40.50, 17.90, 41.48),  # Y2.4 GND (at rot=270: top-right -> clean gap to In1.Cu!)
    ]:
        add_poly(board, net_map, "GND", F, 0.24, [(gx, gy), (vx, vy)], locked=True)
        add_via(board, net_map, "GND", vx, vy, 0.60, 0.30, locked=True)

    # Keep Y2 case GND pads tied cleanly via their dedicated In1.Cu vias (no 1-spoke F.Cu starved_thermal!)
    y2_fp = board.FindFootprintByReference("Y2")
    if y2_fp is not None:
        for p in y2_fp.Pads():
            if p.GetNetname() == "GND":
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)

    # Seed 4L GND zones (F.Cu, In1.Cu [LT_POWER], B.Cu) with easy-solder thermal reliefs!
    # NOTE: HW_KO_ko_rf_ant (y <= 13.0) already forbids copper pours on all 4 layers automatically.
    created, carve = sgp.ensure_filled_gnd_zones(
        board,
        net_name="GND",
        layers=["F.Cu", "In1.Cu", "B.Cu"],
        placement_path=str(PLAN_PATH),
        inset=0.5,
        outer_spoke=0.22,
        inner_spoke=0.30,
        thermal_gap=0.25,
        outer_clearance=0.25,
        inner_clearance=0.25,
        fill=True,
    )

    pcbnew.SaveBoard(str(PCB_PATH), board)
    print(f"Phase A complete -> {PCB_PATH.name}: locked Buck hot-loop + LSE/HSE crystals + seeded {len(created)} GND zones.")


if __name__ == "__main__":
    main()
