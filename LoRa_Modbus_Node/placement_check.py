#!/usr/bin/env python3
"""Deterministic pre-placement rule checker for <slug>-placement.json.

Turns physical, safety, SI/EMC, DFT (bed-of-nails), and DFM (JLCPCB) placement
rules into numeric checks. Must report ERROR 0 before sign-off.

Usage:
  placement_check.py <slug>-placement.json [--json report.json] [--strict]
Exit code 1 when there are errors (warnings don't fail unless --strict).
"""

import argparse
import json
import math
import sys
from collections import defaultdict


# ---- Geometry helpers ----

def eff_size(comp):
    """Return effective (w, h) bounding box in board coords after rotation."""
    w = float(comp.get("w", 0.0))
    h = float(comp.get("h", 0.0))
    rot = float(comp.get("rot", 0.0)) % 360.0
    if abs(rot % 180.0) < 0.01:
        return w, h
    if abs(rot % 180.0 - 90.0) < 0.01:
        return h, w
    rad = math.radians(rot)
    c, s = abs(math.cos(rad)), abs(math.sin(rad))
    return w * c + h * s, w * s + h * c


def comp_rect(comp):
    """Return (x1, y1, x2, y2) courtyard AABB."""
    cx, cy = float(comp["x"]), float(comp["y"])
    w, h = eff_size(comp)
    return (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)


def rect_dist(a, b):
    """Euclidean distance between two AABBs (0.0 if overlapping or touching)."""
    dx = max(0.0, b[0] - a[2], a[0] - b[2])
    dy = max(0.0, b[1] - a[3], a[1] - b[3])
    return math.hypot(dx, dy)


def rect_overlap_depth(a, b):
    """Return (ox, oy) positive overlap amounts if AABBs strictly overlap, else (0, 0)."""
    ox = min(a[2], b[2]) - max(a[0], b[0])
    oy = min(a[3], b[3]) - max(a[1], b[1])
    if ox > 1e-6 and oy > 1e-6:
        return ox, oy
    return 0.0, 0.0


def rect_point_dist(r, px, py):
    dx = max(r[0] - px, 0.0, px - r[2])
    dy = max(r[1] - py, 0.0, py - r[3])
    return math.hypot(dx, dy)


def center_dist(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["y"]) - float(b["y"]))


def manhattan_dist(a, b):
    return abs(float(a["x"]) - float(b["x"])) + abs(float(a["y"]) - float(b["y"]))


def board_edge_dist(rect, bw, bh):
    """Minimum distance from rect to the rectangular board outline (negative if outside)."""
    return min(rect[0], rect[1], bw - rect[2], bh - rect[3])


def sides_conflict(a, b):
    """True if two components occupy a conflicting copper/body side."""
    ma = a.get("mount", "smd")
    mb = b.get("mount", "smd")
    # Through-hole parts protrude through both sides
    if ma == "tht" or mb == "tht":
        return True
    return a.get("side", "F") == b.get("side", "F")


def _point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1):
            inside = not inside
    return inside


def _point_to_seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def polygon_edge_dist(rect, poly):
    """Approximate minimum clearance of rect corners to polygon outline (negative if any corner outside)."""
    corners = [(rect[0], rect[1]), (rect[2], rect[1]), (rect[2], rect[3]), (rect[0], rect[3])]
    min_d = float("inf")
    n = len(poly)
    for cx, cy in corners:
        inside = _point_in_poly(cx, cy, poly)
        d = min(_point_to_seg_dist(cx, cy, poly[i][0], poly[i][1], poly[(i + 1) % n][0], poly[(i + 1) % n][1])
                for i in range(n))
        signed = d if inside else -d
        if signed < min_d:
            min_d = signed
    return min_d


# ---- Main validation engine ----

def check_placement(plan):
    findings = []

    def add(severity, rule, msg, refs=None, waived=False):
        if waived and severity != "INFO":
            findings.append({
                "severity": "INFO",
                "rule": rule,
                "message": f"WAIVED ({waived}): {msg}",
                "refs": refs or [],
            })
        else:
            findings.append({
                "severity": severity,
                "rule": rule,
                "message": msg,
                "refs": refs or [],
            })

    board = plan.get("board", {})
    bw = float(board.get("width", 0.0))
    bh = float(board.get("height", 0.0))
    outline = board.get("outline")
    cutouts = board.get("cutouts") or []
    default_edge_clr = float(board.get("edge_clearance_mm", 1.0))

    if bw <= 0 or bh <= 0:
        add("ERROR", "GEO-001", f"Invalid board dimensions: {bw} x {bh} mm")
        return findings, {}

    assembly = plan.get("assembly", {})
    smt_sides = (assembly.get("smt_sides") or "top").lower()
    tp_side = assembly.get("tp_side", "B")
    tp_min_pitch = float(assembly.get("tp_min_pitch_mm", 2.54))
    tp_edge_clr = float(assembly.get("tp_edge_clearance_mm", 3.0))

    domains = {d["id"]: d for d in plan.get("domains", [])}
    hazard_domains = {did for did, d in domains.items() if d.get("hazard")}
    keepouts = plan.get("keepouts", [])
    holes = plan.get("mounting_holes", [])
    comps_list = plan.get("components", [])

    # 1. Basic schema integrity & index
    comps = {}
    rects = {}
    for c in comps_list:
        ref = c.get("ref")
        if not ref:
            add("ERROR", "SCH-001", "Component missing 'ref'")
            continue
        if ref in comps:
            add("ERROR", "SCH-002", f"Duplicate component ref '{ref}'", [ref])
            continue
        if c.get("side", "F") not in ("F", "B"):
            add("ERROR", "SCH-003", f"{ref}: invalid side '{c.get('side')}' (use 'F' or 'B')", [ref])
        if float(c.get("w", 0)) <= 0 or float(c.get("h", 0)) <= 0:
            add("ERROR", "SCH-004", f"{ref}: invalid courtyard size {c.get('w')}x{c.get('h')} mm", [ref])
            continue
        dom = c.get("domain")
        if dom and domains and dom not in domains:
            add("ERROR", "SCH-005", f"{ref}: undeclared domain '{dom}'", [ref])
        comps[ref] = c
        rects[ref] = comp_rect(c)

    # 2. Board outline & edge clearance
    for ref, c in comps.items():
        r = rects[ref]
        role = c.get("role", "")
        edge_ok = bool(c.get("edge_ok")) or role in ("edge_connector", "rf_module", "rf_connector")
        ed = polygon_edge_dist(r, outline) if outline else board_edge_dist(r, bw, bh)
        waive = c.get("waive")
        if ed < -0.05 and not edge_ok:
            add("ERROR", "GEO-002", f"{ref} courtyard extends {-ed:.2f} mm outside board outline", [ref], waived=waive)
        elif ed < -5.0 and edge_ok:
            add("WARN", "GEO-003", f"{ref} overhangs board edge by {-ed:.2f} mm — verify enclosure clearance", [ref], waived=waive)
        elif not edge_ok and role != "testpoint":
            req = 0.5 if role == "fiducial" else default_edge_clr
            if ed < req - 1e-6:
                add("ERROR" if ed < 0.25 else "WARN", "GEO-004",
                    f"{ref} edge clearance {ed:.2f} mm < {req:.2f} mm", [ref], waived=waive)
        # Check internal board cutouts
        for ci, cut in enumerate(cutouts, 1):
            if len(cut) < 3:
                continue
            # If any corner or centre of component is inside cutout, or too close to cutout edge
            cx, cy = float(c["x"]), float(c["y"])
            pts = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]), (cx, cy)]
            if any(_point_in_poly(px, py, cut) for px, py in pts):
                add("ERROR", "GEO-005", f"{ref} falls inside internal board cutout #{ci}", [ref], waived=waive)
            else:
                n_c = len(cut)
                min_cd = min(
                    _point_to_seg_dist(px, py, cut[k][0], cut[k][1], cut[(k + 1) % n_c][0], cut[(k + 1) % n_c][1])
                    for px, py in pts[:4] for k in range(n_c)
                )
                if min_cd < default_edge_clr - 1e-6 and not edge_ok:
                    add("WARN", "GEO-005", f"{ref} is {min_cd:.2f} mm from internal cutout #{ci} (< {default_edge_clr:.2f} mm)", [ref], waived=waive)

    # 3. Courtyard-to-courtyard overlaps
    ref_keys = sorted(comps.keys())
    for i in range(len(ref_keys)):
        ra = ref_keys[i]
        ca = comps[ra]
        for j in range(i + 1, len(ref_keys)):
            rb = ref_keys[j]
            cb = comps[rb]
            if not sides_conflict(ca, cb):
                continue
            ox, oy = rect_overlap_depth(rects[ra], rects[rb])
            if ox > 0 and oy > 0:
                waive = ca.get("waive") or cb.get("waive")
                add("ERROR", "GEO-010",
                    f"Courtyard overlap between {ra} ({ca.get('side','F')},{ca.get('mount','smd')}) and "
                    f"{rb} ({cb.get('side','F')},{cb.get('mount','smd')}) by {ox:.2f}x{oy:.2f} mm",
                    [ra, rb], waived=waive)

    # 4. Mounting hole keepouts
    for h in holes:
        hid = h.get("id", "H?")
        hx, hy = float(h["x"]), float(h["y"])
        kr = float(h.get("keepout_d_mm", float(h.get("drill_mm", 3.2)) + 3.0)) / 2.0
        for ref, c in comps.items():
            d = rect_point_dist(rects[ref], hx, hy)
            if d < kr - 1e-6:
                add("ERROR", "MECH-001",
                    f"{ref} encroaches on mounting hole {hid} keepout (dist {d:.2f} mm < radius {kr:.2f} mm)",
                    [ref], waived=c.get("waive"))

    # 5. Keepout zones (antenna, mechanical, height)
    for ko in keepouts:
        kid = ko.get("id", ko.get("label", "keepout"))
        krect = (float(ko["x"]), float(ko["y"]), float(ko["x"]) + float(ko["w"]), float(ko["y"]) + float(ko["h"]))
        kside = ko.get("side", "both")
        allow = set(ko.get("allow_refs", []))
        max_h = ko.get("max_height_mm")
        for ref, c in comps.items():
            if ref in allow:
                continue
            cside = c.get("side", "F")
            if kside != "both" and cside != kside and c.get("mount") != "tht":
                continue
            ox, oy = rect_overlap_depth(rects[ref], krect)
            if ox > 0 and oy > 0:
                if ko.get("kind") == "height" and max_h is not None:
                    ch = c.get("height_mm")
                    if ch is not None and float(ch) <= float(max_h):
                        continue
                    add("ERROR", "MECH-003",
                        f"{ref} (height {ch or '?'} mm) exceeds height keepout '{kid}' (max {max_h} mm)",
                        [ref], waived=c.get("waive"))
                else:
                    add("ERROR", "MECH-002",
                        f"{ref} violates keepout '{kid}' ({ko.get('kind', 'general')})",
                        [ref], waived=c.get("waive"))

    # 6. Isolation / creepage between hazardous and non-hazardous domains
    barriers = list(plan.get("isolation_barriers", []))
    # Auto-add default 6.0 mm barrier if hazard domains exist and none explicitly listed
    if hazard_domains and not barriers:
        for hd in hazard_domains:
            for od in domains:
                if od not in hazard_domains:
                    barriers.append({"from_domain": hd, "to_domain": od, "min_creepage_mm": 6.0})

    for bar in barriers:
        d1 = bar["from_domain"]
        d2 = bar["to_domain"]
        min_c = float(bar.get("min_creepage_mm", 6.0))
        grp1 = [r for r, c in comps.items() if c.get("domain") == d1 and not (d1 in c.get("bridges_domains", []) and d2 in c.get("bridges_domains", []))]
        grp2 = [r for r, c in comps.items() if c.get("domain") == d2 and not (d1 in c.get("bridges_domains", []) and d2 in c.get("bridges_domains", []))]
        for ra in grp1:
            for rb in grp2:
                d = rect_dist(rects[ra], rects[rb])
                if d < min_c - 1e-6:
                    waive = comps[ra].get("waive") or comps[rb].get("waive")
                    add("ERROR", "SAFE-001",
                        f"Creepage violation ({d1} <-> {d2}): {ra} to {rb} is {d:.2f} mm < {min_c:.2f} mm",
                        [ra, rb], waived=waive)

    # 7. Electrical / SI / EMC placement rules
    switchers = [r for r, c in comps.items() if c.get("role") == "switcher"]
    rf_parts = [r for r, c in comps.items() if c.get("role") in ("rf_module", "rf_connector")]
    has_rf_keepout = any(k.get("kind") == "rf_antenna" for k in keepouts)

    for ref, c in comps.items():
        role = c.get("role", "")
        target = c.get("target")
        waive = c.get("waive")

        if role == "decoupling":
            if not target or target not in comps:
                add("WARN", "SI-001", f"{ref}: decoupling cap has no valid 'target' IC ref", [ref], waived=waive)
            else:
                d = rect_dist(rects[ref], rects[target])
                lim_w = float(c.get("max_dist_mm") or 3.0)
                lim_e = max(6.0, lim_w * 2.0)
                if d > lim_e:
                    add("ERROR", "SI-002", f"{ref} decoupling cap is {d:.2f} mm from {target} (must be <= {lim_w:.1f} mm)", [ref, target], waived=waive)
                elif d > lim_w:
                    add("WARN", "SI-002", f"{ref} decoupling cap is {d:.2f} mm from {target} (recommended <= {lim_w:.1f} mm)", [ref, target], waived=waive)
                if c.get("side", "F") != comps[target].get("side", "F"):
                    add("WARN", "SI-003", f"{ref} is on opposite side ({c.get('side')}) from target {target} ({comps[target].get('side')})", [ref, target], waived=waive)

        elif role == "crystal":
            if target and target in comps:
                d = rect_dist(rects[ref], rects[target])
                lim_w = float(c.get("max_dist_mm") or 5.0)
                if d > 10.0:
                    add("ERROR", "CK-001", f"{ref} crystal is {d:.2f} mm from {target} (max 10 mm, target <= {lim_w:.1f} mm)", [ref, target], waived=waive)
                elif d > lim_w:
                    add("WARN", "CK-001", f"{ref} crystal is {d:.2f} mm from {target} (recommended <= {lim_w:.1f} mm)", [ref, target], waived=waive)
            ed = board_edge_dist(rects[ref], bw, bh)
            if ed < 3.0:
                add("WARN", "CK-002", f"{ref} crystal is only {ed:.2f} mm from board edge (keep >= 3.0 mm for EMC)", [ref], waived=waive)
            for sw in switchers:
                ds = rect_dist(rects[ref], rects[sw])
                if ds < 8.0:
                    add("WARN", "CK-003", f"{ref} crystal is {ds:.2f} mm from switcher {sw} (recommended >= 8.0 mm)", [ref, sw], waived=waive)

        elif role == "rf_module":
            ed = board_edge_dist(rects[ref], bw, bh)
            if ed > 8.0:
                add("WARN", "RF-001", f"{ref} RF module is {ed:.2f} mm from nearest board edge — place antenna at edge", [ref], waived=waive)
            if not has_rf_keepout:
                add("WARN", "RF-002", f"{ref} RF module present but no 'rf_antenna' keepout zone is declared", [ref], waived=waive)

        elif role == "analog":
            for sw in switchers:
                ds = rect_dist(rects[ref], rects[sw])
                if ds < 8.0:
                    add("WARN", "AN-001", f"{ref} analog part is {ds:.2f} mm from switcher {sw} (keep >= 8.0 mm)", [ref, sw], waived=waive)
            for rf in rf_parts:
                dr = rect_dist(rects[ref], rects[rf])
                if dr < 8.0:
                    add("WARN", "AN-002", f"{ref} analog part is {dr:.2f} mm from RF {rf} (keep >= 8.0 mm)", [ref, rf], waived=waive)

    # 8. Switching hot-loop compactness
    hot_loops = defaultdict(list)
    for ref, c in comps.items():
        if c.get("hot_loop"):
            hot_loops[c["hot_loop"]].append(ref)
    for lname, lrefs in sorted(hot_loops.items()):
        if len(lrefs) < 2:
            continue
        sides = {comps[r].get("side", "F") for r in lrefs}
        if len(sides) > 1:
            add("WARN", "PWR-001", f"Hot loop '{lname}' ({', '.join(lrefs)}) spans both sides of the board", lrefs)
        max_gap = 0.0
        max_pair = None
        minx = min(rects[r][0] for r in lrefs)
        miny = min(rects[r][1] for r in lrefs)
        maxx = max(rects[r][2] for r in lrefs)
        maxy = max(rects[r][3] for r in lrefs)
        span = math.hypot(maxx - minx, maxy - miny)
        for i in range(len(lrefs)):
            for j in range(i + 1, len(lrefs)):
                d = rect_dist(rects[lrefs[i]], rects[lrefs[j]])
                if d > max_gap:
                    max_gap = d
                    max_pair = (lrefs[i], lrefs[j])
        if max_gap > 12.0:
            add("ERROR", "PWR-002",
                f"Hot loop '{lname}' gap {max_pair[0]}-{max_pair[1]} is {max_gap:.2f} mm (bbox diag {span:.1f} mm) — pack tightly",
                list(max_pair))
        elif max_gap > 6.0:
            add("WARN", "PWR-002",
                f"Hot loop '{lname}' gap {max_pair[0]}-{max_pair[1]} is {max_gap:.2f} mm (bbox diag {span:.1f} mm; aim <= 6 mm)",
                list(max_pair))

    # 9. Field entry protection chain ordering
    for ch in plan.get("protection_chains", []):
        cname = ch.get("name", "protection chain")
        conn = ch.get("connector")
        prots = ch.get("protection", [])
        target = ch.get("protected")
        max_entry = float(ch.get("max_entry_mm", 18.0))
        if conn not in comps:
            add("ERROR", "PROT-001", f"Protection chain '{cname}': connector '{conn}' not found")
            continue
        if target and target not in comps:
            add("ERROR", "PROT-001", f"Protection chain '{cname}': protected ref '{target}' not found")
            continue
        d_ct = center_dist(comps[conn], comps[target]) if target else None
        for p in prots:
            if p not in comps:
                add("ERROR", "PROT-001", f"Protection chain '{cname}': protection ref '{p}' not found")
                continue
            d_cp = center_dist(comps[conn], comps[p])
            e_cp = rect_dist(rects[conn], rects[p])
            if e_cp > max_entry:
                add("WARN", "PROT-002",
                    f"{cname}: {p} is {e_cp:.1f} mm from entry connector {conn} (keep <= {max_entry:.0f} mm)",
                    [conn, p], waived=comps[p].get("waive"))
            if target and d_ct is not None:
                d_pt = center_dist(comps[p], comps[target])
                # Protection must not sit behind the protected IC away from the connector
                if d_cp > d_ct + 2.0 and d_pt < d_cp:
                    add("ERROR", "PROT-003",
                        f"{cname}: {p} is behind {target} relative to {conn} (dist {conn}->{p}={d_cp:.1f} mm > {conn}->{target}={d_ct:.1f} mm)",
                        [conn, p, target], waived=comps[p].get("waive"))

    # 10. Bed-of-nails DFT rules
    tps = [r for r, c in comps.items() if c.get("role") == "testpoint" or r.upper().startswith("TP")]
    min_tp_pitch_found = None
    for ref in tps:
        c = comps[ref]
        waive = c.get("waive")
        if c.get("side", "B") != tp_side:
            add("ERROR", "DFT-001",
                f"Test point {ref} is on side '{c.get('side')}', expected '{tp_side}' (single-side bed-of-nails)",
                [ref], waived=waive)
        ed = board_edge_dist(rects[ref], bw, bh)
        if ed < tp_edge_clr - 1e-6:
            add("WARN", "DFT-002",
                f"Test point {ref} is {ed:.2f} mm from board edge (recommended >= {tp_edge_clr:.1f} mm for fixture rails)",
                [ref], waived=waive)
        # Clearance from THT pins and non-TP parts on the TP side
        for oref, oc in comps.items():
            if oref == ref or oref in tps:
                continue
            if oc.get("mount") == "tht" or oc.get("side", "F") == tp_side:
                d = rect_dist(rects[ref], rects[oref])
                if 0.0 < d < 2.0:
                    add("WARN", "DFT-003",
                        f"Test point {ref} is only {d:.2f} mm from {oref} ({oc.get('mount')},{oc.get('side')}) — keep >= 2.0 mm",
                        [ref, oref], waived=waive)

    for i in range(len(tps)):
        for j in range(i + 1, len(tps)):
            ta, tb = tps[i], tps[j]
            p = center_dist(comps[ta], comps[tb])
            if min_tp_pitch_found is None or p < min_tp_pitch_found:
                min_tp_pitch_found = p
            if p < tp_min_pitch - 1e-6:
                waive = comps[ta].get("waive") or comps[tb].get("waive")
                add("ERROR", "DFT-004",
                    f"Test point pitch {ta}<->{tb} is {p:.2f} mm < {tp_min_pitch:.2f} mm minimum",
                    [ta, tb], waived=waive)

    # 11. DFM / JLCPCB assembly rules
    smd_count = 0
    fids = []
    for ref, c in comps.items():
        role = c.get("role", "")
        mount = c.get("mount", "smd")
        side = c.get("side", "F")
        rot = float(c.get("rot", 0.0)) % 360.0
        waive = c.get("waive")

        if role == "fiducial":
            fids.append(ref)
            continue
        if mount == "smd" and role != "testpoint":
            smd_count += 1
            if smt_sides == "top" and side != "F":
                add("ERROR", "DFM-001",
                    f"{ref} is SMD on bottom ('B') but assembly.smt_sides='top' (double-sided SMT adds cost/risk)",
                    [ref], waived=waive)
        if not any(abs(rot - a) < 0.1 for a in (0.0, 90.0, 180.0, 270.0)):
            add("WARN", "DFM-002", f"{ref} uses non-orthogonal rotation {rot:.1f} deg", [ref], waived=waive)

    if smd_count >= 5 and len(fids) < 2:
        add("WARN", "DFM-003", f"Only {len(fids)} fiducial(s) placed for {smd_count} SMT parts (add 2-3 asymmetric global fiducials)")

    # 12. Ratsnest / critical net length estimates
    total_signal_mm = 0.0
    net_count = 0
    for net in plan.get("nets", []):
        nname = net.get("name", "?")
        kind = net.get("kind", "signal")
        pins = [p for p in net.get("pins", []) if p in comps]
        if len(pins) < 2 or kind == "power":
            continue
        # Half-perimeter bounding box (HPWL) estimate of wirelength
        xs = [float(comps[p]["x"]) for p in pins]
        ys = [float(comps[p]["y"]) for p in pins]
        hpwl = (max(xs) - min(xs)) + (max(ys) - min(ys))
        total_signal_mm += hpwl
        net_count += 1
        max_len = net.get("max_length_mm")
        if max_len is not None and hpwl > float(max_len):
            add("WARN", "NET-001",
                f"Net '{nname}' ({kind}) estimated HPWL {hpwl:.1f} mm > {float(max_len):.1f} mm limit ({' - '.join(pins)})",
                pins)

    # Summary stats
    err_n = sum(1 for f in findings if f["severity"] == "ERROR")
    warn_n = sum(1 for f in findings if f["severity"] == "WARN")
    info_n = sum(1 for f in findings if f["severity"] == "INFO")

    stats = {
        "board_mm": [bw, bh],
        "layers": board.get("layers", 2),
        "components": len(comps),
        "smd_top": sum(1 for c in comps.values() if c.get("mount") == "smd" and c.get("side", "F") == "F" and c.get("role") not in ("testpoint", "fiducial")),
        "smd_bottom": sum(1 for c in comps.values() if c.get("mount") == "smd" and c.get("side") == "B" and c.get("role") not in ("testpoint", "fiducial")),
        "tht": sum(1 for c in comps.values() if c.get("mount") == "tht"),
        "testpoints": len(tps),
        "min_tp_pitch_mm": round(min_tp_pitch_found, 2) if min_tp_pitch_found is not None else None,
        "fiducials": len(fids),
        "signal_nets": net_count,
        "ratsnest_hpwl_mm": round(total_signal_mm, 1),
        "errors": err_n,
        "warnings": warn_n,
        "info": info_n,
        "verdict": "FAIL" if err_n else ("WARN" if warn_n else "PASS"),
    }
    return findings, stats


def main():
    ap = argparse.ArgumentParser(description="Validate a PCB placement plan JSON.")
    ap.add_argument("placement", help="Path to <slug>-placement.json")
    ap.add_argument("--json", dest="json_out", help="Write full structured report JSON")
    ap.add_argument("--strict", action="store_true", help="Exit 1 on warnings as well as errors")
    a = ap.parse_args()

    with open(a.placement, encoding="utf-8") as f:
        plan = json.load(f)

    findings, stats = check_placement(plan)

    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda x: (order.get(x["severity"], 3), x["rule"]))

    for f_ in findings:
        print(f"{f_['severity']:<5} [{f_['rule']}] {f_['message']}")

    print("")
    tp_pitch = f"{stats['min_tp_pitch_mm']:.2f} mm" if stats.get("min_tp_pitch_mm") is not None else "n/a"
    print(
        f"SUMMARY: {stats['verdict']} | "
        f"ERROR {stats['errors']} | WARN {stats['warnings']} | INFO {stats['info']} | "
        f"Board {stats['board_mm'][0]:g}x{stats['board_mm'][1]:g} mm ({stats['layers']}L) | "
        f"Parts {stats['components']} (SMD F:{stats['smd_top']} B:{stats['smd_bottom']}, THT:{stats['tht']}, TP:{stats['testpoints']} min-pitch {tp_pitch}) | "
        f"Ratsnest HPWL {stats['ratsnest_hpwl_mm']} mm ({stats['signal_nets']} nets)"
    )

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump({"stats": stats, "findings": findings}, f, indent=2)

    if stats["errors"] > 0 or (a.strict and stats["warnings"] > 0):
        sys.exit(1)


if __name__ == "__main__":
    main()
