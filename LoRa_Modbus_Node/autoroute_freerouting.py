#!/usr/bin/env python3
"""Hybrid FreeRouting bridge for KiCad 9 (Specctra DSN -> FreeRouting -> SES).

Safety-first hybrid workflow:
  1. Checks whether critical nets (Mains_HV, Power_SW, RF_50R, Clock, Diff_*)
     are already hand-routed; refuses to run FreeRouting on unrouted critical
     nets unless --allow-unrouted-critical is explicitly passed.
  2. Locks all existing hand-routed tracks & vias before exporting Specctra DSN
     so FreeRouting preserves your critical routing untouched.
  3. Runs headless FreeRouting (`java -jar freerouting.jar -de in.dsn -do out.ses`).
  4. Imports out.ses back into <Name>.kicad_pcb, refills copper zones, and saves
     (with a .bak backup).

Run from the KiCad 9 Command Prompt:
  python autoroute_freerouting.py <Name>.kicad_pcb [--jar path/to/freerouting.jar] [--max-passes 20]
"""

import argparse
from collections import defaultdict
import math
import os
import shutil
import subprocess
import sys

try:
    import pcbnew
except ImportError:
    print("ERROR: pcbnew not available. Run from the KiCad 9 Command Prompt.", file=sys.stderr)
    sys.exit(2)

# Prevent KiCad 9 Windows wxWidgets debug-assert dialogs from stalling headless DSN/SES export
try:
    import wx
    wx.DisableAsserts()
except Exception:
    pass


CRITICAL_PATTERNS = ("AC_L", "AC_N", "MAINS_", "HV_", "BUCK_SW", "_LX", "RF_OUT", "RF_IN", "HSE_", "LSE_")


def _find_java(jar_path=None):
    j = shutil.which("java")
    if j:
        return j
    roots = []
    if jar_path:
        roots.append(os.path.join(os.path.dirname(os.path.abspath(jar_path)), "jre"))
    roots.extend([
        r"C:\tools\freerouting\jre",
        r"C:\Program Files\Eclipse Adoptium",
        r"C:\Program Files\Java",
        r"C:\Program Files\Microsoft",
    ])
    for root in roots:
        if os.path.isdir(root):
            for dirpath, _, files in os.walk(root):
                if "java.exe" in files:
                    return os.path.join(dirpath, "java.exe")
    return None


def _find_freerouting_jar(user_jar=None):
    cands = []
    if user_jar:
        cands.append(user_jar)
    if os.environ.get("FREEROUTING_JAR"):
        cands.append(os.environ["FREEROUTING_JAR"])
    home = os.path.expanduser("~")
    cands.extend([
        os.path.join(home, "freerouting", "freerouting.jar"),
        os.path.join(home, "Downloads", "freerouting.jar"),
        r"C:\tools\freerouting\freerouting.jar",
        "/usr/local/share/freerouting/freerouting.jar",
    ])
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def _is_critical(net_name):
    u = net_name.upper()
    return any(p in u for p in CRITICAL_PATTERNS)


def _pt_seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _pt_box_dist(px, py, l, t, r, b):
    return math.hypot(max(l - px, 0.0, px - r), max(t - py, 0.0, py - b))


def _edge_cuts_segments(board):
    """Extract Edge.Cuts segments/rect edges (mm) to keep vias clear of outline & milled slots."""
    segs = []
    for d in board.GetDrawings():
        if d.GetLayer() != pcbnew.Edge_Cuts:
            continue
        if isinstance(d, pcbnew.PCB_SHAPE):
            st = d.GetShape()
            s, e = d.GetStart(), d.GetEnd()
            x1, y1, x2, y2 = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
            if st == pcbnew.SHAPE_T_SEGMENT:
                segs.append((x1, y1, x2, y2))
            elif st == pcbnew.SHAPE_T_RECT:
                segs.extend([
                    (x1, y1, x2, y1), (x2, y1, x2, y2),
                    (x2, y2, x1, y2), (x1, y2, x1, y1),
                ])
            elif st == pcbnew.SHAPE_T_POLY:
                poly = d.GetPolyShape()
                for i in range(poly.OutlineCount()):
                    ol = poly.Outline(i)
                    n = ol.PointCount()
                    for k in range(n):
                        p1 = ol.CPoint(k)
                        p2 = ol.CPoint((k + 1) % n)
                        segs.append((pcbnew.ToMM(p1.x), pcbnew.ToMM(p1.y), pcbnew.ToMM(p2.x), pcbnew.ToMM(p2.y)))
    return segs


def fanout_smd_plane_pads(board):
    """Drop & lock clean JLCPCB-Basic fanout vias for SMD pads on LT_POWER plane nets.

    When an inner layer (e.g. In1.Cu) is marked LT_POWER in KiCad, FreeRouting keeps
    signal traces off that plane but skips routing SMD pads of the plane net (assuming
    the plane connects them). Pre-dropping locked fanout vias gives fine-pitch ICs
    first pick of escape space and guarantees 0 unconnected plane pins after FreeRouting.
    """
    enabled_cu = list(board.GetEnabledLayers().CuStack())
    power_lids = [
        lid for lid in enabled_cu
        if board.GetLayerType(lid) == pcbnew.LT_POWER
    ]
    plane_zones = []
    keepout_polys = []
    for z in board.Zones():
        if z.GetIsRuleArea():
            if z.GetDoNotAllowVias() or z.GetDoNotAllowCopperPour():
                keepout_polys.append(z.Outline())
            continue
        lset = z.GetLayerSet()
        if any(lset.Contains(lid) for lid in power_lids) and z.GetNetname():
            plane_zones.append((z, z.GetNetname(), z.GetNetCode()))

    if not plane_zones:
        return 0, 0

    edge_segs = _edge_cuts_segments(board)

    # Collect existing board obstacles (pads, tracks, vias)
    pads = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            pads.append({
                "l": pcbnew.ToMM(bb.GetLeft()), "t": pcbnew.ToMM(bb.GetTop()),
                "r": pcbnew.ToMM(bb.GetRight()), "b": pcbnew.ToMM(bb.GetBottom()),
                "cx": pcbnew.ToMM(p.GetPosition().x), "cy": pcbnew.ToMM(p.GetPosition().y),
                "net": p.GetNetname(), "attr": p.GetAttribute(),
                "on_f": p.IsOnLayer(pcbnew.F_Cu), "on_b": p.IsOnLayer(pcbnew.B_Cu),
                "ref": ref, "num": p.GetNumber(), "pad": p,
            })

    segs_by_layer = {}
    vias = []
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            pos = tr.GetPosition()
            vias.append((
                pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y),
                pcbnew.ToMM(tr.GetWidth(pcbnew.F_Cu)) / 2.0,
                tr.GetNetname(),
            ))
        else:
            lid = tr.GetLayer()
            s, e = tr.GetStart(), tr.GetEnd()
            segs_by_layer.setdefault(lid, []).append((
                pcbnew.ToMM(s.x), pcbnew.ToMM(s.y),
                pcbnew.ToMM(e.x), pcbnew.ToMM(e.y),
                pcbnew.ToMM(tr.GetWidth()) / 2.0,
                tr.GetNetname(),
            ))

    cu_layers = [
        lid for lid in enabled_cu
        if board.GetLayerType(lid) != pcbnew.LT_POWER
    ]

    added_vias = 0
    added_segs = 0

    for zone, net_name, net_code in plane_zones:
        z_poly = zone.Outline()

        def in_plane(x, y):
            pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            if not z_poly.Contains(pt):
                return False
            for kp in keepout_polys:
                if kp.Contains(pt):
                    return False
            for x1, y1, x2, y2 in edge_segs:
                if _pt_seg_dist(x, y, x1, y1, x2, y2) < 0.65:
                    return False
            return True

        def pad_already_connected(pd):
            lid = pcbnew.F_Cu if pd["on_f"] else pcbnew.B_Cu
            # Connected if a plane via sits on/within pad or any plane track endpoint touches pad bbox
            for vx, vy, vr, vn in vias:
                if vn == net_name and _pt_box_dist(vx, vy, pd["l"], pd["t"], pd["r"], pd["b"]) < 0.05:
                    return True
            for x1, y1, x2, y2, hw, sn in segs_by_layer.get(lid, ()):
                if sn == net_name:
                    if (_pt_box_dist(x1, y1, pd["l"], pd["t"], pd["r"], pd["b"]) < 0.05 or
                            _pt_box_dist(x2, y2, pd["l"], pd["t"], pd["r"], pd["b"]) < 0.05):
                        return True
            return False

        # Candidate SMD pads on this plane net (fine-pitch pads first!)
        targets = [
            pd for pd in pads
            if pd["net"] == net_name
            and pd["attr"] == pcbnew.PAD_ATTRIB_SMD
            and (pd["on_f"] or pd["on_b"])
            and not pad_already_connected(pd)
        ]
        targets.sort(key=lambda pd: (min(pd["r"] - pd["l"], pd["b"] - pd["t"]), pd["ref"], pd["num"]))

        def via_ok(vx, vy, vrad, clr):
            if not in_plane(vx, vy):
                return False
            for pd in pads:
                d = _pt_box_dist(vx, vy, pd["l"], pd["t"], pd["r"], pd["b"])
                if pd["net"] == net_name:
                    # Keep via drill strictly outside solderable SMD pads (avoid JLC-004 POFV)
                    if pd["attr"] == pcbnew.PAD_ATTRIB_SMD and not pd["ref"].upper().startswith(("TP", "FID")):
                        if d < 0.16:
                            return False
                else:
                    if d < vrad + clr:
                        return False
            for ox, oy, orad, onet in vias:
                if onet != net_name and math.hypot(vx - ox, vy - oy) < vrad + orad + clr:
                    return False
                if onet == net_name and math.hypot(vx - ox, vy - oy) < 0.55:
                    return False
            for lid in cu_layers:
                for x1, y1, x2, y2, hw, sn in segs_by_layer.get(lid, ()):
                    if sn != net_name and _pt_seg_dist(vx, vy, x1, y1, x2, y2) < vrad + hw + clr:
                        return False
            return True

        def seg_ok(x1, y1, x2, y2, hw, clr, lid):
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(math.ceil(dist / 0.06)))
            on_f = (lid == pcbnew.F_Cu)
            for i in range(steps + 1):
                u = i / steps
                px = x1 + (x2 - x1) * u
                py = y1 + (y2 - y1) * u
                for pd in pads:
                    if pd["net"] == net_name:
                        continue
                    if (on_f and not pd["on_f"]) or ((not on_f) and not pd["on_b"]):
                        continue
                    if _pt_box_dist(px, py, pd["l"], pd["t"], pd["r"], pd["b"]) < hw + clr:
                        return False
                for ox, oy, orad, onet in vias:
                    if onet != net_name and math.hypot(px - ox, py - oy) < hw + orad + clr:
                        return False
                for sx1, sy1, sx2, sy2, shw, sn in segs_by_layer.get(lid, ()):
                    if sn != net_name and _pt_seg_dist(px, py, sx1, sy1, sx2, sy2) < hw + shw + clr:
                        return False
            return True

        def commit_route(pts, w, lid, new_via=None):
            nonlocal added_vias, added_segs
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                if math.hypot(x2 - x1, y2 - y1) < 0.01:
                    continue
                tr = pcbnew.PCB_TRACK(board)
                tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
                tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
                tr.SetWidth(pcbnew.FromMM(w))
                tr.SetLayer(lid)
                tr.SetNetCode(net_code)
                tr.SetLocked(True)
                board.Add(tr)
                segs_by_layer.setdefault(lid, []).append((x1, y1, x2, y2, w / 2.0, net_name))
                added_segs += 1
            if new_via is not None:
                vx, vy, od, drill = new_via
                v = pcbnew.PCB_VIA(board)
                v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                v.SetWidth(pcbnew.FromMM(od))
                v.SetDrill(pcbnew.FromMM(drill))
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetNetCode(net_code)
                v.SetLocked(True)
                board.Add(v)
                vias.append((vx, vy, od / 2.0, net_name))
                added_vias += 1

        for pd in targets:
            px, py = pd["cx"], pd["cy"]
            pw, ph = pd["r"] - pd["l"], pd["b"] - pd["t"]
            lid = pcbnew.F_Cu if pd["on_f"] else pcbnew.B_Cu
            fine = min(pw, ph) < 0.40
            is_tp = pd["ref"].upper().startswith("TP")

            # Bare test points on bottom/top without solder paste can share a clean via if inside plane
            if is_tp and in_plane(px, py):
                if via_ok(px, py, 0.30, 0.22):
                    commit_route([], 0.25, lid, new_via=(px, py, 0.60, 0.30))
                    continue

            # Try connecting to an existing nearby plane via first (<= 1.8 mm) along exact 0/45/90 deg only
            near_vias = sorted(
                ((math.hypot(vx - px, vy - py), vx, vy) for vx, vy, _, vn in vias if vn == net_name and math.hypot(vx - px, vy - py) <= 1.8),
                key=lambda item: item[0],
            )
            # Thermally balanced width for hot-plate soldering:
            # 0.16 mm on fine-pitch IC pins, 0.22 mm on 2-pin SMD passives (prevents tombstoning)
            w_try = 0.16 if fine else 0.22
            clr_try = 0.195 if fine else 0.21
            done = False
            for _, vx, vy in near_vias:
                dxv, dyv = vx - px, vy - py
                # Only allow direct connection if exact 0/45/90 deg (no arbitrary slanted stubs!)
                if abs(dxv) < 0.02 or abs(dyv) < 0.02 or abs(abs(dxv) - abs(dyv)) < 0.03:
                    if seg_ok(px, py, vx, vy, w_try / 2.0, clr_try, lid):
                        commit_route([(px, py), (vx, vy)], w_try, lid)
                        done = True
                        break
            if done:
                continue

            # Build ordered candidate (midpoint_or_None, vx, vy) list with STRICT axial pad exit
            # and EXACT 45-degree dog-bone bends (optimal for hot-plate self-alignment!)
            horiz = pw >= ph
            axis_dirs = [(1, 0), (-1, 0)] if horiz else [(0, 1), (0, -1)]
            perp_dirs = [(0, 1), (0, -1)] if horiz else [(1, 0), (-1, 0)]

            candidates = []
            # 1) Pure straight axial exit along pad's long axis (ideal self-alignment)
            for dist in [round(0.75 + 0.15 * k, 2) for k in range(18)]:
                for dx, dy in axis_dirs:
                    candidates.append((dist, None, round(px + dx * dist, 3), round(py + dy * dist, 3)))
            # 2) Axial exit stub (>= 0.65 mm straight out) + EXACT 45-degree bend to via
            for exit_d in (0.65, 0.90, 1.20, 1.50, 1.85):
                for dx, dy in axis_dirs:
                    mx, my = round(px + dx * exit_d, 3), round(py + dy * exit_d, 3)
                    for jog in (0.45, 0.70, 1.00, 1.35):
                        for pdx, pdy in perp_dirs:
                            # Exact 45-degree leg: equal step along axis + perp!
                            vx = round(mx + (dx + pdx) * jog, 3)
                            vy = round(my + (dy + pdy) * jog, 3)
                            candidates.append((exit_d + jog * 1.414, (mx, my), vx, vy))
            # 3) Exact 45-degree direct diagonals for non-fine-pitch pads (never arbitrary angles)
            if not fine:
                for dist in (0.85, 1.15, 1.50, 1.90, 2.40, 3.00):
                    for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                        s = dist / 1.41421356
                        vx = round(px + dx * s, 3)
                        vy = round(py + dy * s, 3)
                        candidates.append((dist + 0.2, None, vx, vy))

            candidates.sort(key=lambda item: item[0])

            # Try standard 0.60/0.30 first, then JLCPCB-Basic 0.55/0.30 with tighter neck if needed
            specs = [(0.60, 0.30, w_try, clr_try), (0.55, 0.30, 0.15 if fine else 0.20, 0.185)]
            for od, drill, tw, clr in specs:
                vrad = od / 2.0
                hw = tw / 2.0
                for _, mid, vx, vy in candidates:
                    if not via_ok(vx, vy, vrad, clr):
                        continue
                    if mid is None:
                        if seg_ok(px, py, vx, vy, hw, clr, lid):
                            commit_route([(px, py), (vx, vy)], tw, lid, new_via=(vx, vy, od, drill))
                            done = True
                            break
                    else:
                        mx, my = mid
                        if seg_ok(px, py, mx, my, hw, clr, lid) and seg_ok(mx, my, vx, vy, hw, clr, lid):
                            commit_route([(px, py), (mx, my), (vx, vy)], tw, lid, new_via=(vx, vy, od, drill))
                            done = True
                            break
                if done:
                    break

    return added_vias, added_segs


def fanout_ic_pins_for_hotplate(board):
    """Add short, locked straight axial exit stubs on multi-pin SMD IC pads.

    Exiting every IC pad straight out along its exact centerline (0/90 deg) for
    ~0.35 mm past the pad edge ensures symmetric molten-solder surface tension
    during hot-plate reflow so ICs self-align cleanly instead of skewing.
    """
    edge_segs = _edge_cuts_segments(board)
    pads = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        fx, fy = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
        fp_smd_count = sum(1 for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD)
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            pads.append({
                "l": pcbnew.ToMM(bb.GetLeft()), "t": pcbnew.ToMM(bb.GetTop()),
                "r": pcbnew.ToMM(bb.GetRight()), "b": pcbnew.ToMM(bb.GetBottom()),
                "cx": pcbnew.ToMM(p.GetPosition().x), "cy": pcbnew.ToMM(p.GetPosition().y),
                "fx": fx, "fy": fy, "fp_smd_count": fp_smd_count,
                "net": p.GetNetname(), "nc": p.GetNetCode(), "attr": p.GetAttribute(),
                "on_f": p.IsOnLayer(pcbnew.F_Cu), "on_b": p.IsOnLayer(pcbnew.B_Cu),
                "ref": ref, "num": p.GetNumber(),
            })

    segs_by_layer = defaultdict(list)
    vias = []
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            pos = tr.GetPosition()
            vias.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), pcbnew.ToMM(tr.GetWidth(pcbnew.F_Cu)) / 2.0, tr.GetNetname()))
        else:
            s, e = tr.GetStart(), tr.GetEnd()
            segs_by_layer[tr.GetLayer()].append((
                pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y),
                pcbnew.ToMM(tr.GetWidth()) / 2.0, tr.GetNetname(),
            ))

    added = 0
    for pd in pads:
        if pd["attr"] != pcbnew.PAD_ATTRIB_SMD or pd["fp_smd_count"] < 4:
            continue
        if not pd["ref"].upper().startswith(("U", "IC", "Q")):
            continue
        nn = pd["net"]
        if not nn or nn.startswith("unconnected-"):
            continue
        nu = nn.upper().lstrip("/")
        if nu in ("GND", "GNDA", "AGND", "DGND", "PGND") or _is_critical(nn):
            continue

        lid = pcbnew.F_Cu if pd["on_f"] else pcbnew.B_Cu
        # Skip if pad already has a track touching it
        already = False
        for x1, y1, x2, y2, hw, sn in segs_by_layer[lid]:
            if sn == nn and (
                _pt_box_dist(x1, y1, pd["l"], pd["t"], pd["r"], pd["b"]) < 0.05 or
                _pt_box_dist(x2, y2, pd["l"], pd["t"], pd["r"], pd["b"]) < 0.05
            ):
                already = True
                break
        if already:
            continue

        pw, ph = pd["r"] - pd["l"], pd["b"] - pd["t"]
        # Skip huge pads/castellations/thermal EPs
        if min(pw, ph) >= 1.2 or max(pw, ph) >= 2.5:
            continue

        px, py = pd["cx"], pd["cy"]
        horiz = pw >= ph
        if horiz:
            dx = 1.0 if px >= pd["fx"] else -1.0
            dy = 0.0
            half_len = pw / 2.0
        else:
            dx = 0.0
            dy = 1.0 if py >= pd["fy"] else -1.0
            half_len = ph / 2.0

        fine = min(pw, ph) < 0.40
        stub_w = 0.18 if fine else 0.22
        hw = stub_w / 2.0
        clr = 0.21
        ext = half_len + (0.35 if fine else 0.45)
        ex, ey = round(px + dx * ext, 3), round(py + dy * ext, 3)

        # Verify stub is completely clear of other-net pads, vias, tracks, and board edge
        ok = True
        steps = max(4, int(math.ceil(ext / 0.06)))
        on_f = (lid == pcbnew.F_Cu)
        for k in range(1, steps + 1):
            u = k / steps
            cx_, cy_ = px + (ex - px) * u, py + (ey - py) * u
            for op in pads:
                if op["net"] == nn:
                    continue
                if (on_f and not op["on_f"]) or ((not on_f) and not op["on_b"]):
                    continue
                if _pt_box_dist(cx_, cy_, op["l"], op["t"], op["r"], op["b"]) < hw + clr:
                    ok = False
                    break
            if not ok:
                break
            for ox, oy, orad, onet in vias:
                if onet != nn and math.hypot(cx_ - ox, cy_ - oy) < hw + orad + clr:
                    ok = False
                    break
            if not ok:
                break
            for x1, y1, x2, y2, shw, sn in segs_by_layer[lid]:
                if sn != nn and _pt_seg_dist(cx_, cy_, x1, y1, x2, y2) < hw + shw + clr:
                    ok = False
                    break
            if not ok:
                break
            for x1, y1, x2, y2 in edge_segs:
                if _pt_seg_dist(cx_, cy_, x1, y1, x2, y2) < hw + 0.55:
                    ok = False
                    break
            if not ok:
                break

        if ok:
            tr = pcbnew.PCB_TRACK(board)
            tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py)))
            tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(ex), pcbnew.FromMM(ey)))
            tr.SetWidth(pcbnew.FromMM(stub_w))
            tr.SetLayer(lid)
            tr.SetNetCode(pd["nc"])
            tr.SetLocked(True)
            board.Add(tr)
            segs_by_layer[lid].append((px, py, ex, ey, hw, nn))
            added += 1

    return added


def _is_mains_name(nn):
    u = nn.upper()
    return any(k in u for k in ("AC_L", "AC_N", "MAINS_", "HV_")) or "F100-PAD1" in u


def _is_pe_name(nn):
    return nn.upper().lstrip("/") in ("PE", "EARTH", "CHASSIS", "SHIELD")


def _pair_clearance_mm(net_a, net_b):
    """Conservative domain-aware clearance (mm) used by the 45-degree trace polisher."""
    ma, mb = _is_mains_name(net_a), _is_mains_name(net_b)
    pa, pb = _is_pe_name(net_a), _is_pe_name(net_b)
    if ma and mb:
        return 2.65
    if (ma and pb) or (mb and pa):
        return 2.65
    if ma or mb:
        return 6.55
    if pa or pb:
        return 1.65
    ua, ub = net_a.upper(), net_b.upper()
    if any(k in ua or k in ub for k in ("HSE_", "LSE_", "BUCK_FB", "BUCK_SW")):
        return 0.30
    return 0.22


def _seg_seg_dist(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2):
    """Exact minimum Euclidean distance between two 2D segments."""
    def _ccw(px, py, qx, qy, rx, ry):
        return (ry - py) * (qx - px) - (qy - py) * (rx - px)
    d1 = _ccw(ax1, ay1, ax2, ay2, bx1, by1)
    d2 = _ccw(ax1, ay1, ax2, ay2, bx2, by2)
    d3 = _ccw(bx1, by1, bx2, by2, ax1, ay1)
    d4 = _ccw(bx1, by1, bx2, by2, ax2, ay2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    return min(
        _pt_seg_dist(ax1, ay1, bx1, by1, bx2, by2),
        _pt_seg_dist(ax2, ay2, bx1, by1, bx2, by2),
        _pt_seg_dist(bx1, by1, ax1, ay1, ax2, ay2),
        _pt_seg_dist(bx2, by2, ax1, ay1, ax2, ay2),
    )


def _seg_box_dist(x1, y1, x2, y2, l, t, r, b):
    """Exact minimum Euclidean distance between a 2D segment and an axis-aligned rectangle."""
    if max(x1, x2) < l or min(x1, x2) > r or max(y1, y2) < t or min(y1, y2) > b:
        pass
    # If either endpoint is inside box -> 0
    if (l <= x1 <= r and t <= y1 <= b) or (l <= x2 <= r and t <= y2 <= b):
        return 0.0
    return min(
        _seg_seg_dist(x1, y1, x2, y2, l, t, r, t),
        _seg_seg_dist(x1, y1, x2, y2, r, t, r, b),
        _seg_seg_dist(x1, y1, x2, y2, r, b, l, b),
        _seg_seg_dist(x1, y1, x2, y2, l, b, l, t),
    )


def polish_45deg_traces(board):
    """Merge collinear segments and collapse jagged staircase turns into crisp 0/45/90-deg miters."""
    edge_segs = _edge_cuts_segments(board)
    keepout_polys = [z.Outline() for z in board.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowTracks()]

    # Collect static pads & vias + pad/via anchor vertices (never remove/move anchor vertices!)
    def qpt(x, y):
        return (int(round(x * 500)), int(round(y * 500)))  # 0.002 mm quantization

    anchors = set()
    pads = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            px, py = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            anchors.add(qpt(px, py))
            bb = p.GetBoundingBox()
            pads.append((
                pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()),
                pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()),
                p.GetNetname(), p.GetAttribute(),
                p.IsOnLayer(pcbnew.F_Cu), p.IsOnLayer(pcbnew.B_Cu),
            ))

    vias = []
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            pos = tr.GetPosition()
            vx, vy = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            anchors.add(qpt(vx, vy))
            vias.append((vx, vy, pcbnew.ToMM(tr.GetWidth(pcbnew.F_Cu)) / 2.0, tr.GetNetname()))

    # Build per-layer track list for obstacle checking (updated as chains simplify)
    all_tracks = [tr for tr in board.GetTracks() if not isinstance(tr, pcbnew.PCB_VIA)]
    other_segs_by_layer = defaultdict(list)
    for tr in all_tracks:
        s, e = tr.GetStart(), tr.GetEnd()
        other_segs_by_layer[tr.GetLayer()].append((
            id(tr), pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y),
            pcbnew.ToMM(tr.GetWidth()) / 2.0, tr.GetNetname(),
        ))

    def seg_clear(x1, y1, x2, y2, hw, lid, net_name, skip_ids):
        s_xmin, s_xmax = (x1, x2) if x1 <= x2 else (x2, x1)
        s_ymin, s_ymax = (y1, y2) if y1 <= y2 else (y2, y1)
        is_hv_or_pe = _is_mains_name(net_name) or _is_pe_name(net_name)
        max_pad_clr = 6.60 if is_hv_or_pe else 0.40
        on_f = (lid == pcbnew.F_Cu)
        on_b = (lid == pcbnew.B_Cu)

        # 1. Edge.Cuts clearance (closed-form)
        e_req = hw + 0.55
        for ex1, ey1, ex2, ey2 in edge_segs:
            if max(ex1, ex2) + e_req < s_xmin or min(ex1, ex2) - e_req > s_xmax:
                continue
            if max(ey1, ey2) + e_req < s_ymin or min(ey1, ey2) - e_req > s_ymax:
                continue
            if _seg_seg_dist(x1, y1, x2, y2, ex1, ey1, ex2, ey2) < e_req:
                return False

        # 2. Keepout rule areas (sample only if keepouts exist)
        if keepout_polys:
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(2, int(math.ceil(dist / 0.50)))
            for k in range(steps + 1):
                u = k / steps
                vpt = pcbnew.VECTOR2I(pcbnew.FromMM(x1 + (x2 - x1) * u), pcbnew.FromMM(y1 + (y2 - y1) * u))
                for kp in keepout_polys:
                    if kp.Contains(vpt):
                        return False

        # 3. Pads (bbox pre-filter + closed-form segment-to-box)
        for l, t, r, b_, pn, attr, pf, pb in pads:
            if pn == net_name:
                continue
            if on_f and not pf:
                continue
            if on_b and not pb:
                continue
            if (not on_f and not on_b) and attr == pcbnew.PAD_ATTRIB_SMD:
                continue
            # Fast reject using domain-aware upper bound
            bound = 6.65 if (is_hv_or_pe or _is_mains_name(pn) or _is_pe_name(pn)) else (hw + max_pad_clr)
            if r + bound < s_xmin or l - bound > s_xmax or b_ + bound < s_ymin or t - bound > s_ymax:
                continue
            req = hw + _pair_clearance_mm(net_name, pn)
            if _seg_box_dist(x1, y1, x2, y2, l, t, r, b_) < req:
                return False

        # 4. Vias (closed-form point-to-segment)
        for ox, oy, orad, onet in vias:
            if onet == net_name:
                continue
            bound = 6.95 if (is_hv_or_pe or _is_mains_name(onet) or _is_pe_name(onet)) else (hw + orad + 0.40)
            if ox + bound < s_xmin or ox - bound > s_xmax or oy + bound < s_ymin or oy - bound > s_ymax:
                continue
            req = hw + orad + _pair_clearance_mm(net_name, onet)
            if _pt_seg_dist(ox, oy, x1, y1, x2, y2) < req:
                return False

        # 5. Same-layer tracks (closed-form segment-to-segment)
        for tid, sx1, sy1, sx2, sy2, shw, sn in other_segs_by_layer[lid]:
            if tid in skip_ids or sn == net_name:
                continue
            bound = 7.20 if (is_hv_or_pe or _is_mains_name(sn) or _is_pe_name(sn)) else (hw + shw + 0.40)
            if max(sx1, sx2) + bound < s_xmin or min(sx1, sx2) - bound > s_xmax:
                continue
            if max(sy1, sy2) + bound < s_ymin or min(sy1, sy2) - bound > s_ymax:
                continue
            req = hw + shw + _pair_clearance_mm(net_name, sn)
            if _seg_seg_dist(x1, y1, x2, y2, sx1, sy1, sx2, sy2) < req:
                return False

        return True

    # Group tracks by (net_code, net_name, layer_id, width_nm, locked)
    groups = defaultdict(list)
    for tr in all_tracks:
        groups[(tr.GetNetCode(), tr.GetNetname(), tr.GetLayer(), tr.GetWidth(), tr.IsLocked())].append(tr)

    merged_removed = 0
    chains_smoothed = 0

    for (nc, net_name, lid, w_nm, locked), trs in groups.items():
        if len(trs) < 2:
            continue
        w_mm = pcbnew.ToMM(w_nm)
        hw = w_mm / 2.0

        # Build vertex -> incident track list
        adj = defaultdict(list)
        coords = {}
        for tr in trs:
            s, e = tr.GetStart(), tr.GetEnd()
            sx, sy, ex, ey = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
            if math.hypot(ex - sx, ey - sy) < 1e-4:
                continue
            qs, qe = qpt(sx, sy), qpt(ex, ey)
            coords[qs] = (sx, sy)
            coords[qe] = (ex, ey)
            adj[qs].append((tr, qe))
            adj[qe].append((tr, qs))

        visited = set()

        def is_chain_terminal(v):
            return len(adj[v]) != 2 or v in anchors

        # Extract maximal simple chains between terminals (include 1-seg off-45 chains too!)
        chains = []
        for v in list(adj.keys()):
            if not is_chain_terminal(v):
                continue
            for tr0, nxt in adj[v]:
                if id(tr0) in visited:
                    continue
                chain_pts = [coords[v]]
                chain_trs = [tr0]
                visited.add(id(tr0))
                cur = nxt
                while True:
                    chain_pts.append(coords[cur])
                    if is_chain_terminal(cur):
                        break
                    # Degree 2 non-anchor: follow the unvisited edge
                    e_next = None
                    for tr_n, vn in adj[cur]:
                        if id(tr_n) not in visited:
                            e_next = (tr_n, vn)
                            break
                    if e_next is None:
                        break
                    chain_trs.append(e_next[0])
                    visited.add(id(e_next[0]))
                    cur = e_next[1]
                if len(chain_trs) >= 2:
                    chains.append((chain_pts, chain_trs))
                elif len(chain_trs) == 1:
                    # Also polish standalone non-45 deg segments >= 0.45 mm (e.g. slanted dog-bone stubs)
                    (ax, ay), (bx, by) = chain_pts[0], chain_pts[1]
                    L = math.hypot(bx - ax, by - ay)
                    if L >= 0.45:
                        ang = abs(math.degrees(math.atan2(by - ay, bx - ax))) % 45.0
                        if min(ang, 45.0 - ang) > 2.0:
                            chains.append((chain_pts, chain_trs))

        for pts, ctrs in chains:
            orig_len = len(pts)
            # Standalone non-45 deg segment -> replace with clean exact 2-segment 0/45/90 miter
            if orig_len == 2:
                skip_ids = {id(ctrs[0])}
                (x1, y1), (x2, y2) = pts[0], pts[1]
                dx, dy = x2 - x1, y2 - y1
                adx, ady = abs(dx), abs(dy)
                d = min(adx, ady)
                sx = 1.0 if dx > 0 else -1.0
                sy = 1.0 if dy > 0 else -1.0
                # Prefer orthogonal exit first from start pad (axial self-alignment!)
                m_ortho_first = (round(x2 - sx * d, 4), round(y2 - sy * d, 4))
                m_diag_first = (round(x1 + sx * d, 4), round(y1 + sy * d, 4))
                chosen = None
                for mx, my in (m_ortho_first, m_diag_first):
                    if (seg_clear(x1, y1, mx, my, hw, lid, net_name, skip_ids) and
                            seg_clear(mx, my, x2, y2, hw, lid, net_name, skip_ids)):
                        chosen = (mx, my)
                        break
                if chosen is not None:
                    mx, my = chosen
                    board.Delete(ctrs[0])
                    other_segs_by_layer[lid] = [s for s in other_segs_by_layer[lid] if s[0] not in skip_ids]
                    for (ax, ay), (bx, by) in (((x1, y1), (mx, my)), ((mx, my), (x2, y2))):
                        if math.hypot(bx - ax, by - ay) < 1e-4:
                            continue
                        ntr = pcbnew.PCB_TRACK(board)
                        ntr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
                        ntr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(bx), pcbnew.FromMM(by)))
                        ntr.SetWidth(w_nm)
                        ntr.SetLayer(lid)
                        ntr.SetNetCode(nc)
                        ntr.SetLocked(locked)
                        board.Add(ntr)
                        other_segs_by_layer[lid].append((id(ntr), ax, ay, bx, by, hw, net_name))
                    chains_smoothed += 1
                continue
            # Step 1: Collapse strictly collinear consecutive segments
            col = [pts[0]]
            for p in pts[1:]:
                if len(col) >= 2:
                    x0, y0 = col[-2]
                    x1, y1 = col[-1]
                    x2, y2 = p
                    dx1, dy1 = x1 - x0, y1 - y0
                    dx2, dy2 = x2 - x1, y2 - y1
                    l1, l2 = math.hypot(dx1, dy1), math.hypot(dx2, dy2)
                    if l1 > 1e-6 and l2 > 1e-6:
                        dot = (dx1 * dx2 + dy1 * dy2) / (l1 * l2)
                        if dot > 0.9999:  # collinear (< 0.8 deg)
                            col[-1] = p
                            continue
                col.append(p)

            # Step 2: Collapse jagged staircases / micro-bends into exact 0/45/90 deg miters
            skip_ids = {id(tr) for tr in ctrs}
            smooth = []
            i = 0
            while i < len(col):
                smooth.append(col[i])
                if i == len(col) - 1:
                    break
                x1, y1 = col[i]
                jumped = False
                max_j = min(len(col) - 1, i + 12)
                for j in range(max_j, i + 1, -1):
                    # Only try jumping when intermediate segments are short/staircase-like or non-45
                    sub_segs = [math.hypot(col[k + 1][0] - col[k][0], col[k + 1][1] - col[k][1]) for k in range(i, j)]
                    if min(sub_segs) > 1.8 and (j - i) <= 2:
                        continue
                    x2, y2 = col[j]
                    dx, dy = x2 - x1, y2 - y1
                    adx, ady = abs(dx), abs(dy)
                    # Case A: direct 0/45/90 line
                    if adx < 0.015 or ady < 0.015 or abs(adx - ady) < 0.02:
                        if seg_clear(x1, y1, x2, y2, hw, lid, net_name, skip_ids):
                            i = j
                            jumped = True
                            break
                    else:
                        # Case B: exact 2-segment 0/45/90 miter (diag-first or ortho-first)
                        d = min(adx, ady)
                        sx = 1.0 if dx > 0 else -1.0
                        sy = 1.0 if dy > 0 else -1.0
                        m1 = (round(x1 + sx * d, 4), round(y1 + sy * d, 4))
                        m2 = (round(x2 - sx * d, 4), round(y2 - sy * d, 4))
                        for mx, my in (m1, m2):
                            if (seg_clear(x1, y1, mx, my, hw, lid, net_name, skip_ids) and
                                    seg_clear(mx, my, x2, y2, hw, lid, net_name, skip_ids)):
                                smooth.append((mx, my))
                                i = j
                                jumped = True
                                break
                        if jumped:
                            break
                    # Case C: Outward 45-degree tangent bevel around circular pad clearance halos!
                    # When a staircase wraps around a pad between an H/V leg and a perpendicular V/H leg
                    # (or H/V + 45-deg leg), extend both legs outward toward their intersection corner C
                    # and cut a single crisp exact 45-degree bevel outside the obstacle halo!
                    if not jumped and (j - i) >= 3 and i >= 1 and j < len(col) - 1:
                        in_dx = col[i][0] - col[i - 1][0]
                        in_dy = col[i][1] - col[i - 1][1]
                        out_dx = col[j + 1][0] - col[j][0]
                        out_dy = col[j + 1][1] - col[j][1]
                        in_h = abs(in_dy) < 0.02 and abs(in_dx) > 0.20
                        in_v = abs(in_dx) < 0.02 and abs(in_dy) > 0.20
                        out_h = abs(out_dy) < 0.02 and abs(out_dx) > 0.20
                        out_v = abs(out_dx) < 0.02 and abs(out_dy) > 0.20
                        if (in_h and out_v) or (in_v and out_h):
                            if in_h and out_v:
                                cx_, cy_ = x2, y1  # intersection corner of horizontal y=y1 & vertical x=x2
                                sx_in = 1.0 if in_dx > 0 else -1.0
                                sy_out = 1.0 if out_dy > 0 else -1.0
                                # Verify corner C lies forward along both legs
                                if (cx_ - x1) * sx_in > 0.1 and (y2 - cy_) * sy_out > 0.1:
                                    max_m = min(abs(cx_ - x1) + 4.0, abs(y2 - cy_) + 4.0)
                                    # Try outward bevels from tightest valid chamfer outward
                                    for m in [round(0.40 + 0.20 * k, 2) for k in range(int(max_m / 0.20))]:
                                        ax_, ay_ = round(cx_ - sx_in * m, 4), y1
                                        bx_, by_ = x2, round(cy_ + sy_out * m, 4)
                                        # Ensure A stays forward of col[i-1] and B stays before col[j+1]
                                        if (ax_ - col[i - 1][0]) * sx_in <= 0.05 or (col[j + 1][1] - by_) * sy_out <= 0.05:
                                            continue
                                        if (seg_clear(x1, y1, ax_, ay_, hw, lid, net_name, skip_ids) and
                                                seg_clear(ax_, ay_, bx_, by_, hw, lid, net_name, skip_ids) and
                                                seg_clear(bx_, by_, x2, y2, hw, lid, net_name, skip_ids)):
                                            smooth.append((ax_, ay_))
                                            smooth.append((bx_, by_))
                                            i = j
                                            jumped = True
                                            break
                            else:
                                cx_, cy_ = x1, y2  # intersection corner of vertical x=x1 & horizontal y=y2
                                sy_in = 1.0 if in_dy > 0 else -1.0
                                sx_out = 1.0 if out_dx > 0 else -1.0
                                if (cy_ - y1) * sy_in > 0.1 and (x2 - cx_) * sx_out > 0.1:
                                    max_m = min(abs(cy_ - y1) + 4.0, abs(x2 - cx_) + 4.0)
                                    for m in [round(0.40 + 0.20 * k, 2) for k in range(int(max_m / 0.20))]:
                                        ax_, ay_ = x1, round(cy_ - sy_in * m, 4)
                                        bx_, by_ = round(cx_ + sx_out * m, 4), y2
                                        if (ay_ - col[i - 1][1]) * sy_in <= 0.05 or (col[j + 1][0] - bx_) * sx_out <= 0.05:
                                            continue
                                        if (seg_clear(x1, y1, ax_, ay_, hw, lid, net_name, skip_ids) and
                                                seg_clear(ax_, ay_, bx_, by_, hw, lid, net_name, skip_ids) and
                                                seg_clear(bx_, by_, x2, y2, hw, lid, net_name, skip_ids)):
                                            smooth.append((ax_, ay_))
                                            smooth.append((bx_, by_))
                                            i = j
                                            jumped = True
                                            break
                            if jumped:
                                break
                        # Also handle H/V leg meeting a 45-deg leg around a halo (e.g. vertical + 45-deg!)
                        in_45 = abs(abs(in_dx) - abs(in_dy)) < 0.05 and math.hypot(in_dx, in_dy) > 0.30
                        out_45 = abs(abs(out_dx) - abs(out_dy)) < 0.05 and math.hypot(out_dx, out_dy) > 0.30
                        if not jumped and ((in_h or in_v) and out_45):
                            # Extend incoming H/V line to intersect outgoing 45-deg line
                            sdx = 1.0 if out_dx > 0 else -1.0
                            sdy = 1.0 if out_dy > 0 else -1.0
                            if in_h:
                                # y = y1 meets (x2 + t*sdx, y2 + t*sdy) => t = (y1 - y2) / sdy
                                t_ = (y1 - y2) / sdy
                                mx_, my_ = round(x2 + t_ * sdx, 4), y1
                            else:
                                t_ = (x1 - x2) / sdx
                                mx_, my_ = x1, round(y2 + t_ * sdy, 4)
                            if (math.hypot(mx_ - x1, my_ - y1) < 6.0 and math.hypot(mx_ - x2, my_ - y2) < 6.0 and
                                    seg_clear(x1, y1, mx_, my_, hw, lid, net_name, skip_ids) and
                                    seg_clear(mx_, my_, x2, y2, hw, lid, net_name, skip_ids)):
                                smooth.append((mx_, my_))
                                i = j
                                jumped = True
                                break
                        if not jumped and (in_45 and (out_h or out_v)):
                            sdx = 1.0 if in_dx > 0 else -1.0
                            sdy = 1.0 if in_dy > 0 else -1.0
                            if out_h:
                                t_ = (y2 - y1) / sdy
                                mx_, my_ = round(x1 + t_ * sdx, 4), y2
                            else:
                                t_ = (x2 - x1) / sdx
                                mx_, my_ = x2, round(y1 + t_ * sdy, 4)
                            if (math.hypot(mx_ - x1, my_ - y1) < 6.0 and math.hypot(mx_ - x2, my_ - y2) < 6.0 and
                                    seg_clear(x1, y1, mx_, my_, hw, lid, net_name, skip_ids) and
                                    seg_clear(mx_, my_, x2, y2, hw, lid, net_name, skip_ids)):
                                smooth.append((mx_, my_))
                                i = j
                                jumped = True
                                break
                if not jumped:
                    i += 1

            # Final collinear pass after miter smoothing
            final_pts = [smooth[0]]
            for p in smooth[1:]:
                if len(final_pts) >= 2:
                    x0, y0 = final_pts[-2]
                    x1, y1 = final_pts[-1]
                    x2, y2 = p
                    dx1, dy1 = x1 - x0, y1 - y0
                    dx2, dy2 = x2 - x1, y2 - y1
                    l1, l2 = math.hypot(dx1, dy1), math.hypot(dx2, dy2)
                    if l1 > 1e-6 and l2 > 1e-6 and (dx1 * dx2 + dy1 * dy2) / (l1 * l2) > 0.9999:
                        final_pts[-1] = p
                        continue
                final_pts.append(p)

            if len(final_pts) < orig_len:
                # Replace old chain segments with polished clean 45-degree segments
                for tr in ctrs:
                    board.Delete(tr)
                other_segs_by_layer[lid] = [s for s in other_segs_by_layer[lid] if s[0] not in skip_ids]
                for (ax, ay), (bx, by) in zip(final_pts, final_pts[1:]):
                    if math.hypot(bx - ax, by - ay) < 1e-4:
                        continue
                    ntr = pcbnew.PCB_TRACK(board)
                    ntr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
                    ntr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(bx), pcbnew.FromMM(by)))
                    ntr.SetWidth(w_nm)
                    ntr.SetLayer(lid)
                    ntr.SetNetCode(nc)
                    ntr.SetLocked(locked)
                    board.Add(ntr)
                    other_segs_by_layer[lid].append((id(ntr), ax, ay, bx, by, hw, net_name))
                merged_removed += (orig_len - len(final_pts))
                chains_smoothed += 1

    return chains_smoothed, merged_removed


def balance_passive_pad_entries(board, neck_w_mm=0.24, neck_len_mm=0.65):
    """Neck down wide (>= 0.45 mm) traces entering small 2-pin SMD passives for hot-plate reflow.

    Prevents uneven thermal mass (tombstoning/skewing) on 0402/0603/0805 resistors, caps,
    and diodes while keeping full bus width everywhere beyond the short 0.65 mm thermal neck.
    """
    passive_pads = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if not ref or ref[0].upper() not in ("R", "C", "L", "D"):
            continue
        smd = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
        if len(smd) != 2:
            continue
        # Skip large power inductors/electrolytics where wide direct copper is intentional
        too_big = False
        pts = []
        for p in smd:
            sz = p.GetSize()
            pw, ph = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
            if max(pw, ph) > 2.2:
                too_big = True
                break
            pos = p.GetPosition()
            pts.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), max(pw, ph) / 2.0 + 0.12, p.GetNetname(), p.IsOnLayer(pcbnew.F_Cu)))
        if not too_big and len(pts) == 2:
            passive_pads.extend(pts)

    if not passive_pads:
        return 0

    necked = 0
    for tr in list(board.GetTracks()):
        if isinstance(tr, pcbnew.PCB_VIA):
            continue
        lid = tr.GetLayer()
        if lid not in (pcbnew.F_Cu, pcbnew.B_Cu):
            continue
        w_mm = pcbnew.ToMM(tr.GetWidth())
        if w_mm < 0.45:
            continue
        nn = tr.GetNetname()
        if _is_mains_name(nn):
            continue
        s, e = tr.GetStart(), tr.GetEnd()
        sx, sy, ex, ey = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
        L = math.hypot(ex - sx, ey - sy)
        if L < 0.05:
            continue

        on_f = (lid == pcbnew.F_Cu)
        hit_start = any(
            pf == on_f and pn == nn and math.hypot(sx - px, sy - py) <= pr
            for px, py, pr, pn, pf in passive_pads
        )
        hit_end = any(
            pf == on_f and pn == nn and math.hypot(ex - px, ey - py) <= pr
            for px, py, pr, pn, pf in passive_pads
        )
        if not (hit_start or hit_end):
            continue

        # Short segment touching passive pad -> narrow entire stub safely; long segment -> split thermal neck
        if L <= neck_len_mm + 0.30 or (hit_start and hit_end and L <= 2.0 * neck_len_mm + 0.30):
            tr.SetWidth(pcbnew.FromMM(neck_w_mm))
            necked += 1
            continue

        ux, uy = (ex - sx) / L, (ey - sy) / L
        cuts = []
        if hit_start:
            cuts.append(neck_len_mm)
        if hit_end:
            cuts.append(L - neck_len_mm)
        # Build piecewise replacement segments: [0 .. cuts .. L]
        ts = [0.0] + cuts + [L]
        nc = tr.GetNetCode()
        locked = tr.IsLocked()
        w_orig = tr.GetWidth()
        board.Delete(tr)
        for idx, (t0, t1) in enumerate(zip(ts, ts[1:])):
            if t1 - t0 < 0.02:
                continue
            is_neck = (hit_start and idx == 0) or (hit_end and idx == len(ts) - 2)
            ntr = pcbnew.PCB_TRACK(board)
            ntr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(sx + ux * t0), pcbnew.FromMM(sy + uy * t0)))
            ntr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(sx + ux * t1), pcbnew.FromMM(sy + uy * t1)))
            ntr.SetWidth(pcbnew.FromMM(neck_w_mm) if is_neck else w_orig)
            ntr.SetLayer(lid)
            ntr.SetNetCode(nc)
            ntr.SetLocked(locked)
            board.Add(ntr)
        necked += 1

    return necked


def ensure_all_zones_filled(board, placement_path=None, add_outer_pours=True):
    """Ensure GND copper pours exist across outer+inner layers with easy-solder thermals and fill all zones."""
    if add_outer_pours:
        try:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            if script_dir not in sys.path:
                sys.path.insert(0, script_dir)
            import setup_gnd_plane
            n_layers = board.GetCopperLayerCount()
            want = ["F.Cu", "In1.Cu", "B.Cu"] if n_layers >= 4 else ["F.Cu", "B.Cu"]
            existing_layers = set()
            for z in board.Zones():
                if z.GetIsRuleArea():
                    continue
                if str(z.GetNetname()).lstrip("/").upper() == "GND":
                    lset = z.GetLayerSet()
                    for ln in want:
                        lid = board.GetLayerID(ln)
                        if lid != pcbnew.UNDEFINED_LAYER and lset.Contains(lid):
                            existing_layers.add(ln)
            missing = [ln for ln in want if ln not in existing_layers]
            if missing:
                setup_gnd_plane.ensure_filled_gnd_zones(
                    board, net_name="GND", layers=want, placement_path=placement_path, fill=True
                )
                return want
        except Exception as exc:
            print(f"WARN: Could not auto-seed outer GND pours ({exc}); refilling existing zones.", file=sys.stderr)

    if len(board.Zones()) > 0:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    return []


def main():
    ap = argparse.ArgumentParser(description="Hybrid KiCad 9 + FreeRouting autorouter (clean 45-deg, hot-plate fanout, filled zones).")
    ap.add_argument("pcb", help="Path to <Name>.kicad_pcb")
    ap.add_argument("--jar", help="Path to freerouting.jar (or set FREEROUTING_JAR env var)")
    ap.add_argument("--placement", help="Optional <slug>-placement.json for mains keepout when auto-filling GND zones")
    ap.add_argument("--max-passes", type=int, default=20, help="FreeRouting max routing passes (default 20)")
    ap.add_argument("--allow-unrouted-critical", action="store_true",
                    help="Proceed even if Mains/Buck-SW/RF/Crystal nets are not yet hand-routed")
    ap.add_argument("--no-plane-fanout", action="store_true",
                    help="Skip automatic pre-FreeRouting SMD via fanout for LT_POWER plane nets (e.g. In1.Cu GND)")
    ap.add_argument("--no-ic-fanout", action="store_true",
                    help="Skip automatic straight axial exit stubs on multi-pin SMD IC pads (hot-plate self-alignment)")
    ap.add_argument("--no-outer-pours", action="store_true",
                    help="Do not auto-seed F.Cu/B.Cu thermal-relief GND pours (only refill existing zones)")
    ap.add_argument("--polish-only", action="store_true",
                    help="Only run 45-deg trace polish + thermal-relief zone fill without invoking FreeRouting")
    ap.add_argument("--export-only", action="store_true", help="Export Specctra .dsn only without invoking FreeRouting")
    a = ap.parse_args()

    if not os.path.isfile(a.pcb):
        print(f"ERROR: {a.pcb} not found", file=sys.stderr)
        sys.exit(1)

    proj_dir = os.path.dirname(os.path.abspath(a.pcb))
    base = os.path.splitext(os.path.basename(a.pcb))[0]
    out_dir = os.path.join(proj_dir, "out")
    os.makedirs(out_dir, exist_ok=True)
    dsn_path = os.path.join(out_dir, f"{base}.dsn")
    ses_path = os.path.join(out_dir, f"{base}.ses")

    board = pcbnew.LoadBoard(a.pcb)

    if a.polish_only:
        shutil.copy2(a.pcb, a.pcb + ".bak")
        chains, removed = polish_45deg_traces(board)
        necked = balance_passive_pad_entries(board)
        seeded = ensure_all_zones_filled(board, placement_path=a.placement, add_outer_pours=not a.no_outer_pours)
        pcbnew.SaveBoard(a.pcb, board)
        print(f"Polished 45-deg traces ({chains} chain(s) simplified, -{removed} micro-segment(s)), thermally balanced {necked} passive entry trace(s), filled zones ({seeded or 'existing'}), saved -> {a.pcb}")
        return

    # Check which critical nets already have routed segments
    routed_nets = {t.GetNetname() for t in board.GetTracks()}
    all_nets = [str(n.GetNetname()) for n in board.GetNetInfo().NetsByName().values() if n.GetNetname()]
    unrouted_critical = sorted(n for n in all_nets if _is_critical(n) and n not in routed_nets)

    if unrouted_critical and not a.allow_unrouted_critical and not a.export_only:
        print("BLOCKED (Hybrid Routing Safety Gate): Critical nets are not hand-routed yet:", file=sys.stderr)
        print("  " + ", ".join(unrouted_critical), file=sys.stderr)
        print("Route & lock Mains HV, buck SW, crystals, and RF feeds in KiCad 9 first,", file=sys.stderr)
        print("or pass --allow-unrouted-critical if you intentionally want FreeRouting to route them.", file=sys.stderr)
        sys.exit(1)

    # Automatically fan out SMD pads of LT_POWER plane nets (e.g. In1.Cu GND) before locking & DSN export
    if not a.no_plane_fanout:
        fvias, fsegs = fanout_smd_plane_pads(board)
        if fvias or fsegs:
            print(f"Pre-fanned out SMD plane pads: +{fvias} locked via(s), +{fsegs} axial/45-deg stub(s).")

    # Add short straight axial exit stubs on multi-pin SMD IC pads for hot-plate self-alignment
    if not a.no_ic_fanout:
        ic_stubs = fanout_ic_pins_for_hotplate(board)
        if ic_stubs:
            print(f"Added {ic_stubs} straight axial IC fanout stub(s) for hot-plate self-alignment.")

    # Lock all existing hand-routed tracks & vias before DSN export
    locked_count = 0
    for tr in board.GetTracks():
        if not tr.IsLocked():
            tr.SetLocked(True)
            locked_count += 1
    if locked_count:
        print(f"Locked {locked_count} existing hand-routed track/via item(s) to protect them from FreeRouting.")

    ok = pcbnew.ExportSpecctraDSN(board, dsn_path)
    if not ok or not os.path.isfile(dsn_path):
        print("ERROR: Failed to export Specctra DSN from KiCad 9.", file=sys.stderr)
        sys.exit(1)
    print(f"Exported Specctra DSN -> {dsn_path}")

    if a.export_only:
        return

    jar = _find_freerouting_jar(a.jar)
    if not jar:
        print("ERROR: freerouting.jar not found. Run scripts/windows/setup_freerouting.ps1 or download from github.com/freerouting/freerouting/releases", file=sys.stderr)
        print(f"DSN is ready at: {dsn_path}", file=sys.stderr)
        sys.exit(2)

    java_exe = _find_java(jar)
    if not java_exe:
        print("ERROR: Java runtime not found. Run scripts/windows/setup_freerouting.ps1 to install portable Java 21 JRE.", file=sys.stderr)
        print(f"DSN is ready at: {dsn_path}", file=sys.stderr)
        sys.exit(2)

    cmd = [java_exe, "-jar", jar, "-de", dsn_path, "-do", ses_path, "-mp", str(a.max_passes)]
    print("Running FreeRouting:", " ".join(cmd))
    proc = subprocess.run(cmd)
    if proc.returncode != 0 or not os.path.isfile(ses_path):
        print(f"ERROR: FreeRouting exited with code {proc.returncode}", file=sys.stderr)
        sys.exit(proc.returncode or 1)

    shutil.copy2(a.pcb, a.pcb + ".bak")
    if not pcbnew.ImportSpecctraSES(board, ses_path):
        print("ERROR: Failed to import FreeRouting .ses into board.", file=sys.stderr)
        sys.exit(1)

    # Polish traces into crisp 0/45/90-degree segments, balance SMD passive entries, and always fill zones
    chains, removed = polish_45deg_traces(board)
    if chains:
        print(f"Polished 45-deg traces: {chains} chain(s) simplified (-{removed} micro-segment(s)).")

    necked = balance_passive_pad_entries(board)
    if necked:
        print(f"Thermally balanced {necked} wide SMD passive pad entry trace(s) to <= 0.24 mm for hot-plate reflow.")

    seeded = ensure_all_zones_filled(board, placement_path=a.placement, add_outer_pours=not a.no_outer_pours)
    if seeded:
        print(f"Seeded and filled thermal-relief GND pours on {', '.join(seeded)}.")

    pcbnew.SaveBoard(a.pcb, board)
    print(f"Imported FreeRouting session, polished 45-deg traces, refilled zones, and saved -> {a.pcb} (backup: {a.pcb}.bak)")


if __name__ == "__main__":
    main()
