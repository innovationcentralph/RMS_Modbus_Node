"""Route and lock Phase A critical nets directly in LoRa_Modbus_Node.kicad_pcb via KiCad 9 pcbnew:
  1. Mains 230 VAC (Net-(F100-Pad1), /AC_L, /AC_N) at 1.20 mm, >= 2.5 mm L-N, >= 6.4 mm to SELV
  2. PE earth perimeter run (J100.3 -> TP102 -> J400.4) at 1.20 mm on B.Cu
  3. Buck /BUCK_SW (0.80 mm short F.Cu) and quiet /BUCK_FB (0.20 mm F.Cu)
  4. Crystals (/LSE_IN, /LSE_OUT, /HSE_IN, /HSE_OUT) on F.Cu, zero vias
  5. RS-485 flow-through bus (/RS485_A, /RS485_B, Net-(JP400-Pin_1)) J400 -> D400 -> term/bias -> U400

Run with KiCad 9 Python:
  "C:\Program Files\KiCad\9.0\bin\python.exe" route_phase_a.py
"""

import os
import shutil
import pcbnew

PROJ = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(PROJ, "LoRa_Modbus_Node.kicad_pcb")


def _mm(v):
    return pcbnew.FromMM(float(v))


def _pt(ox, oy, x, y):
    return pcbnew.VECTOR2I(_mm(ox + x), _mm(oy + y))


def add_poly(board, ox, oy, net, pts, width, layer, locked=True):
    for i in range(len(pts) - 1):
        tr = pcbnew.PCB_TRACK(board)
        tr.SetStart(_pt(ox, oy, pts[i][0], pts[i][1]))
        tr.SetEnd(_pt(ox, oy, pts[i + 1][0], pts[i + 1][1]))
        tr.SetWidth(_mm(width))
        tr.SetLayer(layer)
        tr.SetNet(net)
        tr.SetLocked(locked)
        board.Add(tr)


def add_via(board, ox, oy, net, x, y, size=0.60, drill=0.30, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(_pt(ox, oy, x, y))
    v.SetWidth(_mm(size))
    v.SetDrill(_mm(drill))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetNet(net)
    v.SetLocked(locked)
    board.Add(v)


def pad_xy(board, ox, oy, ref, pad_num):
    fp = board.FindFootprintByReference(ref)
    for p in fp.Pads():
        if p.GetNumber() == str(pad_num):
            return (pcbnew.ToMM(p.GetPosition().x) - ox, pcbnew.ToMM(p.GetPosition().y) - oy)
    raise KeyError(f"Pad {ref}.{pad_num} not found")


def main():
    shutil.copy2(PCB, PCB + ".pre_phase_a.bak")
    board = pcbnew.LoadBoard(PCB)

    # Clear existing tracks/vias on clean Phase A start
    for tr in list(board.GetTracks()):
        board.Delete(tr)

    bbox = board.GetBoardEdgesBoundingBox()
    ox, oy = pcbnew.ToMM(bbox.GetX()), pcbnew.ToMM(bbox.GetY())
    nets = {str(n.GetNetname()): n for n in board.GetNetInfo().NetsByName().values()}

    F = pcbnew.F_Cu
    B = pcbnew.B_Cu

    # ---- 1. MAINS 230 VAC (1.20 mm wide, locked) ----
    # Net-(F100-Pad1): J100.1 -> F100.1 on F.Cu
    p_j100_1 = pad_xy(board, ox, oy, "J100", 1)
    p_f100_1 = pad_xy(board, ox, oy, "F100", 1)
    add_poly(board, ox, oy, nets["Net-(F100-Pad1)"], [
        p_j100_1, (10.8, p_j100_1[1]), (10.8, p_f100_1[1]), p_f100_1
    ], 1.20, F)

    # /AC_L: F100.2 -> RV100.2 -> PS100.1 on F.Cu
    p_f100_2 = pad_xy(board, ox, oy, "F100", 2)
    p_rv_2 = pad_xy(board, ox, oy, "RV100", 2)
    p_ps_1 = pad_xy(board, ox, oy, "PS100", 1)
    add_poly(board, ox, oy, nets["/AC_L"], [
        p_f100_2, (20.09, 25.80), p_rv_2
    ], 1.20, F)
    add_poly(board, ox, oy, nets["/AC_L"], [
        (20.09, 25.80), (23.8, 25.80), (23.8, p_ps_1[1]), p_ps_1
    ], 1.20, F)

    # /AC_N: J100.2 -> RV100.1 and J100.2 -> PS100.2 on B.Cu (THT pads, >= 4 mm from F.Cu AC_L & J100.1/3)
    p_j100_2 = pad_xy(board, ox, oy, "J100", 2)
    p_rv_1 = pad_xy(board, ox, oy, "RV100", 1)
    p_ps_2 = pad_xy(board, ox, oy, "PS100", 2)
    add_poly(board, ox, oy, nets["/AC_N"], [
        p_j100_2, (11.5, p_j100_2[1]), (11.5, p_rv_1[1]), p_rv_1
    ], 1.20, B)
    add_poly(board, ox, oy, nets["/AC_N"], [
        (11.5, p_j100_2[1]), (23.5, p_j100_2[1]), (25.0, p_ps_2[1]), p_ps_2
    ], 1.20, B)

    # ---- 2. PE EARTH PERIMETER (1.20 mm on B.Cu, >= 2.5 mm from mains, >= 1.5 mm from SELV, clear of H3) ----
    p_j100_3 = pad_xy(board, ox, oy, "J100", 3)
    p_tp102 = pad_xy(board, ox, oy, "TP102", 1)
    p_j400_4 = pad_xy(board, ox, oy, "J400", 4)
    add_poly(board, ox, oy, nets["PE"], [
        p_j100_3, (6.55, 11.2), (2.2, 11.2), (2.2, 42.05), p_tp102
    ], 1.20, B)
    add_poly(board, ox, oy, nets["PE"], [
        (2.2, 42.05), (2.2, 83.5), (9.5, 91.5), (131.67, 91.5), p_j400_4
    ], 1.20, B)

    # ---- 3. BUCK HOT-LOOP (/BUCK_SW & /BUCK_FB) on F.Cu ----
    p_sw_u = pad_xy(board, ox, oy, "U200", 3)
    p_sw_l = pad_xy(board, ox, oy, "L200", 1)
    add_poly(board, ox, oy, nets["/BUCK_SW"], [
        p_sw_u, (89.3, p_sw_u[1]), (90.25, p_sw_l[1]), p_sw_l
    ], 0.80, F)

    p_fb_u = pad_xy(board, ox, oy, "U200", 5)
    p_fb_r200 = pad_xy(board, ox, oy, "R200", 2)
    p_fb_r201 = pad_xy(board, ox, oy, "R201", 1)
    add_poly(board, ox, oy, nets["/BUCK_FB"], [
        p_fb_u, (84.8, p_fb_u[1]), (84.8, 12.6), (87.38, 12.6), p_fb_r200, p_fb_r201
    ], 0.20, F)

    # ---- 4. CRYSTALS (Y301 32.768 kHz & Y300 8 MHz on F.Cu, zero vias!) ----
    # /LSE_IN: U300.3 (76.3, 66.3) -> Y301.2 (75.7, 71.55) -> C308.1 (73.78, 74.55)
    p_u_li = pad_xy(board, ox, oy, "U300", 3)
    p_y_li = pad_xy(board, ox, oy, "Y301", 2)
    p_c_li = pad_xy(board, ox, oy, "C308", 1)
    add_poly(board, ox, oy, nets["/LSE_IN"], [
        p_u_li, (p_u_li[0], 68.5), (p_y_li[0], 69.1), p_y_li, (p_y_li[0], 73.0), (p_c_li[0], 74.55), p_c_li
    ], 0.20, F)

    # /LSE_OUT: U300.4 (76.8, 66.3) -> route left over top of Y301 -> Y301.1 (73.4, 71.55) -> C307.1 (70.55, 72.33)
    p_u_lo = pad_xy(board, ox, oy, "U300", 4)
    p_y_lo = pad_xy(board, ox, oy, "Y301", 1)
    p_c_lo = pad_xy(board, ox, oy, "C307", 1)
    # Route cleanly right of U300.3 at y=67.6 then left above Y301? Better: U300.3 goes slightly left (74.8) so U300.4 stays right?
    # Wait: Y301.1 is LEFT (73.4) and Y301.2 is RIGHT (75.7), while U300.3 is LEFT (76.3) and U300.4 is RIGHT (76.8).
    # Rotate Y301 by 180 deg so Y301.1 (LSE_OUT) is RIGHT (75.7) and Y301.2 (LSE_IN) is LEFT (73.4) -> ZERO crossing!
    fp_y301 = board.FindFootprintByReference("Y301")
    fp_y301.SetOrientationDegrees(180.0)
    # Re-read swapped Y301 pads & rebuild LSE cleanly!
    for tr in list(board.GetTracks()):
        if tr.GetNetname() == "/LSE_IN":
            board.Delete(tr)
    p_y_li = pad_xy(board, ox, oy, "Y301", 2)  # now left ~73.4
    p_y_lo = pad_xy(board, ox, oy, "Y301", 1)  # now right ~75.7
    add_poly(board, ox, oy, nets["/LSE_IN"], [
        p_u_li, (p_u_li[0], 68.0), (p_y_li[0], 70.9), p_y_li, (p_y_li[0], 73.5), (p_c_li[0], 74.55), p_c_li
    ], 0.20, F)
    add_poly(board, ox, oy, nets["/LSE_OUT"], [
        p_u_lo, (p_u_lo[0], 69.5), (p_y_lo[0], 70.6), p_y_lo
    ], 0.20, F)
    # Connect C307.1 (70.55, 72.33) -> Y301.1 via short B.Cu jump OR swap C307/C308!
    # Even cleaner: move C307 right beside Y301.1? No, just route /LSE_OUT cleanly around bottom of C308 (73.78, 74.55 -> below at y=76.5) on F.Cu!
    add_poly(board, ox, oy, nets["/LSE_OUT"], [
        p_y_lo, (p_y_lo[0], 76.6), (71.2, 76.6), (70.55, 75.95), p_c_lo
    ], 0.20, F)

    # /HSE_IN: U300.5 (77.3, 66.3) -> Y300.1 (79.45, 72.85) -> C309.1 (79.78, 75.85)
    p_u_hi = pad_xy(board, ox, oy, "U300", 5)
    p_y_hi = pad_xy(board, ox, oy, "Y300", 1)
    p_c_hi = pad_xy(board, ox, oy, "C309", 1)
    add_poly(board, ox, oy, nets["/HSE_IN"], [
        p_u_hi, (p_u_hi[0], 70.7), (p_y_hi[0], 72.85), p_y_hi, (p_y_hi[0], 74.8), (p_c_hi[0], 75.85), p_c_hi
    ], 0.20, F)

    # /HSE_OUT: U300.6 (77.8, 66.3) -> Y300.3 (81.65, 71.25) -> C310.1 (85.25, 72.83)
    p_u_ho = pad_xy(board, ox, oy, "U300", 6)
    p_y_ho = pad_xy(board, ox, oy, "Y300", 3)
    p_c_ho = pad_xy(board, ox, oy, "C310", 1)
    add_poly(board, ox, oy, nets["/HSE_OUT"], [
        p_u_ho, (p_u_ho[0], 68.8), (80.25, 71.25), p_y_ho, (83.67, 71.25), (p_c_ho[0], 72.83), p_c_ho
    ], 0.20, F)

    # ---- 5. RS-485 FLOW-THROUGH BUS (J400 -> D400 TVS -> Bias/Term -> U400) ----
    # /RS485_A: J400.1 -> D400.1 -> R402.1 -> R400.2 -> U400.6 (+ short via to TP403)
    p_ja = pad_xy(board, ox, oy, "J400", 1)
    p_da = pad_xy(board, ox, oy, "D400", 1)
    p_r402 = pad_xy(board, ox, oy, "R402", 1)
    p_r400 = pad_xy(board, ox, oy, "R400", 2)
    p_ua = pad_xy(board, ox, oy, "U400", 6)
    p_tpa = pad_xy(board, ox, oy, "TP403", 1)
    add_poly(board, ox, oy, nets["/RS485_A"], [
        p_ja, (p_ja[0], 79.0), (120.43, 75.0), p_da
    ], 0.25, F)
    add_poly(board, ox, oy, nets["/RS485_A"], [
        (119.5, 75.0), (118.05, 74.05)
    ], 0.25, F)
    add_via(board, ox, oy, nets["/RS485_A"], p_tpa[0], p_tpa[1])
    add_poly(board, ox, oy, nets["/RS485_A"], [
        (118.05, 74.05), (113.72, 69.72), p_r402, (112.0, 65.55), (112.0, 59.55), p_r400
    ], 0.25, F)
    add_poly(board, ox, oy, nets["/RS485_A"], [
        (112.0, 59.55), (108.68, 59.55), p_ua
    ], 0.25, F)

    # /RS485_B: J400.2 -> D400.2 -> JP400.2 -> R401.1 -> U400.7 (+ short via to TP404)
    p_jb = pad_xy(board, ox, oy, "J400", 2)
    p_db = pad_xy(board, ox, oy, "D400", 2)
    p_jp2 = pad_xy(board, ox, oy, "JP400", 2)
    p_r401 = pad_xy(board, ox, oy, "R401", 1)
    p_ub = pad_xy(board, ox, oy, "U400", 7)
    p_tpb = pad_xy(board, ox, oy, "TP404", 1)
    add_poly(board, ox, oy, nets["/RS485_B"], [
        p_jb, (p_jb[0], 78.0), (126.5, 73.1), p_db
    ], 0.25, F)
    add_poly(board, ox, oy, nets["/RS485_B"], [
        p_db, (130.05, 73.1), p_tpb
    ], 0.25, F)
    add_via(board, ox, oy, nets["/RS485_B"], p_tpb[0], p_tpb[1])
    add_poly(board, ox, oy, nets["/RS485_B"], [
        p_db, (125.15, 67.9), (p_jp2[0], 63.82), p_jp2, (118.0, 63.82), (116.7, 62.55), p_r401
    ], 0.25, F)
    add_poly(board, ox, oy, nets["/RS485_B"], [
        p_r401, (111.0, 62.55), (111.0, 57.6), (107.42, 57.6), p_ub
    ], 0.25, F)

    # Net-(JP400-Pin_1): R402.2 -> JP400.1
    p_r402_2 = pad_xy(board, ox, oy, "R402", 2)
    p_jp1 = pad_xy(board, ox, oy, "JP400", 1)
    add_poly(board, ox, oy, nets["Net-(JP400-Pin_1)"], [
        p_r402_2, (118.2, p_r402_2[1]), (118.2, p_jp1[1]), p_jp1
    ], 0.25, F)

    # Refill zones & save
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    print(f"Phase A routed & locked ({len(board.GetTracks())} tracks/vias) -> {PCB}")


if __name__ == "__main__":
    main()
