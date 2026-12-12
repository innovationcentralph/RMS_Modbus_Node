#!/usr/bin/env python3
"""Apply <slug>-placement.json using KiCad 9's native pcbnew Python API.

Run with KiCad 9's bundled Python (e.g., from the KiCad 9 Command Prompt):
  python apply_pcbnew.py <slug>-placement.json <Name>.kicad_pcb [--keep-outline] [--force]

Uses native pcbnew methods (fp.Flip, SetPosition, SetOrientationDegrees,
SetLocked, SetCopperLayerCount, ZONE rule areas) so footprint mirroring,
pad layers, and 3D models follow KiCad 9's exact internal geometry.
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import sys

try:
    import pcbnew
except ImportError:
    print("ERROR: pcbnew not available. Run from the KiCad 9 Command Prompt, or use apply_kicad_pcb.py.", file=sys.stderr)
    sys.exit(2)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import placement_check as pc  # noqa: E402


def _mm(v):
    return pcbnew.FromMM(float(v))


def _pt(x, y):
    return pcbnew.VECTOR2I(_mm(x), _mm(y))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _state_path(pcb_path):
    d = os.path.join(os.path.dirname(os.path.abspath(pcb_path)), ".hw-placement")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, os.path.basename(pcb_path) + ".state.json")


def _check_mtime_guard(pcb_path, force=False):
    sp = _state_path(pcb_path)
    if not os.path.isfile(pcb_path) or not os.path.isfile(sp):
        return
    st = json.load(open(sp, encoding="utf-8"))
    if _sha256(pcb_path) != st.get("sha256") and not force:
        raise RuntimeError(
            f"{pcb_path} was modified in KiCad since last run. "
            "Refusing to overwrite manual edits — pass --force after user approval."
        )


def _save_state(pcb_path, ox, oy):
    with open(_state_path(pcb_path), "w", encoding="utf-8") as f:
        json.dump({
            "pcb": os.path.basename(pcb_path),
            "sha256": _sha256(pcb_path),
            "written_mtime": os.path.getmtime(pcb_path),
            "origin_mm": [ox, oy],
            "engine": "pcbnew",
        }, f, indent=2)


def _add_seg(board, x1, y1, x2, y2, layer, width=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(layer)
    s.SetWidth(_mm(width))
    s.SetStart(_pt(x1, y1))
    s.SetEnd(_pt(x2, y2))
    board.Add(s)


def _add_arc(board, sx, sy, mx, my, ex, ey, layer, width=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_ARC)
    s.SetLayer(layer)
    s.SetWidth(_mm(width))
    s.SetArcGeometry(_pt(sx, sy), _pt(mx, my), _pt(ex, ey))
    board.Add(s)


def _add_rect(board, x1, y1, x2, y2, layer, width=0.12):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetLayer(layer)
    s.SetWidth(_mm(width))
    s.SetStart(_pt(x1, y1))
    s.SetEnd(_pt(x2, y2))
    board.Add(s)


def _add_text(board, text, x, y, layer, size=1.2):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(_pt(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(_mm(size), _mm(size)))
    t.SetTextThickness(_mm(0.15))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    board.Add(t)


def _add_rounded_rect_outline(board, ox, oy, bw, bh, cr):
    r = min(float(cr), bw / 2.0 - 0.1, bh / 2.0 - 0.1)
    if r <= 0.05:
        pts = [(ox, oy), (ox + bw, oy), (ox + bw, oy + bh), (ox, oy + bh)]
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            _add_seg(board, a[0], a[1], b[0], b[1], pcbnew.Edge_Cuts, 0.1)
        return
    k = r * (1.0 - math.sqrt(0.5))
    _add_seg(board, ox + r, oy, ox + bw - r, oy, pcbnew.Edge_Cuts, 0.1)
    _add_arc(board, ox + bw - r, oy, ox + bw - k, oy + k, ox + bw, oy + r, pcbnew.Edge_Cuts, 0.1)
    _add_seg(board, ox + bw, oy + r, ox + bw, oy + bh - r, pcbnew.Edge_Cuts, 0.1)
    _add_arc(board, ox + bw, oy + bh - r, ox + bw - k, oy + bh - k, ox + bw - r, oy + bh, pcbnew.Edge_Cuts, 0.1)
    _add_seg(board, ox + bw - r, oy + bh, ox + r, oy + bh, pcbnew.Edge_Cuts, 0.1)
    _add_arc(board, ox + r, oy + bh, ox + k, oy + bh - k, ox, oy + bh - r, pcbnew.Edge_Cuts, 0.1)
    _add_seg(board, ox, oy + bh - r, ox, oy + r, pcbnew.Edge_Cuts, 0.1)
    _add_arc(board, ox, oy + r, ox + k, oy + k, ox + r, oy, pcbnew.Edge_Cuts, 0.1)


def _add_slot(board, ox, oy, x1, y1, x2, y2, width_mm):
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 0.2:
        return
    r = max(0.5, width_mm / 2.0)
    ux, uy = dx / length, dy / length
    nx, ny = -uy * r, ux * r
    p1a = (ox + x1 + nx, oy + y1 + ny)
    p2a = (ox + x2 + nx, oy + y2 + ny)
    p2b = (ox + x2 - nx, oy + y2 - ny)
    p1b = (ox + x1 - nx, oy + y1 - ny)
    m2 = (ox + x2 + ux * r, oy + y2 + uy * r)
    m1 = (ox + x1 - ux * r, oy + y1 - uy * r)
    _add_seg(board, p1a[0], p1a[1], p2a[0], p2a[1], pcbnew.Edge_Cuts, 0.1)
    _add_arc(board, p2a[0], p2a[1], m2[0], m2[1], p2b[0], p2b[1], pcbnew.Edge_Cuts, 0.1)
    _add_seg(board, p2b[0], p2b[1], p1b[0], p1b[1], pcbnew.Edge_Cuts, 0.1)
    _add_arc(board, p1b[0], p1b[1], m1[0], m1[1], p1a[0], p1a[1], pcbnew.Edge_Cuts, 0.1)


def _existing_edge_origin(board):
    bbox = board.GetBoardEdgesBoundingBox()
    if bbox.GetWidth() > 0 and bbox.GetHeight() > 0:
        return pcbnew.ToMM(bbox.GetX()), pcbnew.ToMM(bbox.GetY())
    return None


def main():
    ap = argparse.ArgumentParser(description="Apply placement JSON to KiCad 9 .kicad_pcb via native pcbnew.")
    ap.add_argument("placement", help="Path to <slug>-placement.json")
    ap.add_argument("pcb", help="Path to target <Name>.kicad_pcb")
    ap.add_argument("--init", action="store_true", help="Create a new .kicad_pcb if missing")
    ap.add_argument("--origin", nargs=2, type=float, metavar=("OX", "OY"))
    ap.add_argument("--keep-outline", action="store_true")
    ap.add_argument("--no-zone-guides", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    with open(a.placement, encoding="utf-8") as f:
        plan = json.load(f)

    findings, stats = pc.check_placement(plan)
    if stats["errors"] > 0 and not a.force:
        print(f"ERROR: placement_check reported {stats['errors']} ERROR(s). Fix before writing PCB (or pass --force).", file=sys.stderr)
        sys.exit(1)

    if a.init and not os.path.isfile(a.pcb):
        board = pcbnew.BOARD()
    else:
        if not os.path.isfile(a.pcb):
            print(f"ERROR: {a.pcb} not found. Run Tools -> Update PCB from Schematic in KiCad 9 first, or pass --init.", file=sys.stderr)
            sys.exit(1)
        _check_mtime_guard(a.pcb, force=a.force)
        shutil.copy2(a.pcb, a.pcb + ".bak")
        board = pcbnew.LoadBoard(a.pcb)

    bcfg = plan["board"]
    layers_n = int(bcfg.get("layers", 2))
    if layers_n in (2, 4, 6):
        board.SetCopperLayerCount(layers_n)

    if a.origin:
        ox, oy = float(a.origin[0]), float(a.origin[1])
    else:
        ex = _existing_edge_origin(board)
        ox, oy = ex if ex else (100.0, 60.0)

    # Clear old Edge.Cuts (unless --keep-outline) and old HW_KO_* keepouts / zone guides
    for item in list(board.GetDrawings()):
        ly = item.GetLayer()
        if not a.keep_outline and ly == pcbnew.Edge_Cuts:
            board.Delete(item)
        elif not a.no_zone_guides and ly in (pcbnew.Dwgs_User, pcbnew.Eco1_User):
            if isinstance(item, pcbnew.PCB_SHAPE) or (isinstance(item, pcbnew.PCB_TEXT) and item.GetText().startswith("[")):
                board.Delete(item)

    for z in list(board.Zones()):
        if z.GetZoneName().startswith("HW_KO_"):
            board.Delete(z)

    # 1. Board outline, cutouts, slots
    if not a.keep_outline:
        outline = bcfg.get("outline")
        if outline and len(outline) >= 3:
            for i in range(len(outline)):
                p1, p2 = outline[i], outline[(i + 1) % len(outline)]
                _add_seg(board, ox + p1[0], oy + p1[1], ox + p2[0], oy + p2[1], pcbnew.Edge_Cuts, 0.1)
        else:
            _add_rounded_rect_outline(board, ox, oy, float(bcfg["width"]), float(bcfg["height"]), bcfg.get("corner_radius", 0.0))

        for cut in bcfg.get("cutouts") or []:
            if len(cut) >= 3:
                for i in range(len(cut)):
                    p1, p2 = cut[i], cut[(i + 1) % len(cut)]
                    _add_seg(board, ox + p1[0], oy + p1[1], ox + p2[0], oy + p2[1], pcbnew.Edge_Cuts, 0.1)

        for bar in plan.get("isolation_barriers") or []:
            sl = bar.get("slot")
            if sl:
                _add_slot(board, ox, oy, float(sl["x1"]), float(sl["y1"]),
                          float(sl["x2"]), float(sl["y2"]), float(sl.get("width_mm", 2.0)))

    # 2. Keepout rule-area zones & guides
    for ko in plan.get("keepouts") or []:
        kx1, ky1 = ox + float(ko["x"]), oy + float(ko["y"])
        kx2, ky2 = kx1 + float(ko["w"]), ky1 + float(ko["h"])
        if ko.get("kind") in ("rf_antenna", "no_copper"):
            z = pcbnew.ZONE(board)
            z.SetZoneName(f"HW_KO_{ko.get('id', 'KO')}")
            z.SetIsRuleArea(True)
            z.SetDoNotAllowCopperPour(True)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowVias(True)
            z.SetDoNotAllowPads(True)
            z.SetDoNotAllowFootprints(not bool(ko.get("allow_refs")))
            ls = pcbnew.LSET()
            side = ko.get("side", "both")
            if side == "F":
                ls.AddLayer(pcbnew.F_Cu)
            elif side == "B":
                ls.AddLayer(pcbnew.B_Cu)
            else:
                ls.AddLayer(pcbnew.F_Cu)
                ls.AddLayer(pcbnew.B_Cu)
                if layers_n >= 4:
                    ls.AddLayer(pcbnew.In1_Cu)
                    ls.AddLayer(pcbnew.In2_Cu)
                if layers_n >= 6:
                    ls.AddLayer(pcbnew.In3_Cu)
                    ls.AddLayer(pcbnew.In4_Cu)
            z.SetLayerSet(ls)
            ol = z.Outline()
            ol.NewOutline()
            for x, y in [(kx1, ky1), (kx2, ky1), (kx2, ky2), (kx1, ky2)]:
                ol.Append(_mm(x), _mm(y))
            board.Add(z)
        if not a.no_zone_guides:
            _add_rect(board, kx1, ky1, kx2, ky2, pcbnew.Eco1_User, 0.15)
            lbl = f"[{ko.get('label', ko.get('id', 'KEEPOUT'))}]"
            if ko.get("max_height_mm") is not None:
                lbl += f" MAX H {float(ko['max_height_mm']):g}mm"
            _add_text(board, lbl, kx1 + 0.8, ky1 + 1.8, pcbnew.Eco1_User, 1.1)

    if not a.no_zone_guides:
        for z in plan.get("zones") or []:
            zx1, zy1 = ox + float(z["x"]), oy + float(z["y"])
            zx2, zy2 = zx1 + float(z["w"]), zy1 + float(z["h"])
            _add_rect(board, zx1, zy1, zx2, zy2, pcbnew.Dwgs_User, 0.12)
            _add_text(board, f"[{z.get('label', z.get('id', 'ZONE'))}]", zx1 + 0.8, zy1 + 1.8, pcbnew.Dwgs_User, 1.2)

    # 3. Move, rotate, lock, and natively flip footprints
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    placed, flipped, locked, missing = [], [], [], []

    for c in plan.get("components") or []:
        ref = c.get("ref")
        if not ref:
            continue
        fp = fps.get(ref)
        if fp is None:
            missing.append(ref)
            continue
        tx = ox + float(c["x"])
        ty = oy + float(c["y"])
        trot = float(c.get("rot", 0.0)) % 360.0
        target_side = c.get("side", "F")
        if c.get("fp_offset"):
            ocx, ocy = float(c["fp_offset"][0]), float(c["fp_offset"][1])
            if target_side == "B":
                ocy = -ocy
            rad = math.radians(trot)
            tx -= ocx * math.cos(rad) + ocy * math.sin(rad)
            ty -= -ocx * math.sin(rad) + ocy * math.cos(rad)
        pos = _pt(tx, ty)
        fp.SetPosition(pos)
        cur_side = "B" if fp.IsFlipped() else "F"
        if cur_side != target_side:
            fp.Flip(pos, False)
            flipped.append(f"{ref} ({cur_side}->{target_side})")
        fp.SetOrientationDegrees(trot)
        if c.get("locked"):
            fp.SetLocked(True)
            locked.append(ref)
        placed.append(ref)

    for h in plan.get("mounting_holes") or []:
        hid = h.get("id", "H1")
        if hid in fps:
            fps[hid].SetPosition(_pt(ox + float(h["x"]), oy + float(h["y"])))
            fps[hid].SetLocked(True)
            placed.append(hid)

    pcbnew.SaveBoard(a.pcb, board)
    _save_state(a.pcb, ox, oy)

    plan_refs = {c["ref"] for c in plan.get("components") or [] if c.get("ref")} | {h.get("id") for h in plan.get("mounting_holes") or []}
    unplaced = sorted(r for r in fps if r not in plan_refs)

    print(f"Applied placement via native pcbnew -> {a.pcb} (origin {ox:g}, {oy:g} mm)")
    print(f"  Placed: {len(placed)} | Flipped F<->B: {len(flipped)} | Locked: {len(locked)}")
    if flipped:
        print(f"  Flipped refs: {', '.join(flipped)}")
    if missing:
        print(f"  WARN  In placement JSON but missing from PCB ({len(missing)}): {', '.join(missing)}")
    if unplaced:
        print(f"  WARN  In PCB but not in placement JSON ({len(unplaced)}): {', '.join(unplaced)}")


if __name__ == "__main__":
    main()
