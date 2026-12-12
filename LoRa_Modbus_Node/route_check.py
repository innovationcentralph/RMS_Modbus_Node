#!/usr/bin/env python3
"""Deterministic post-route PCB audit for KiCad 9 .kicad_pcb files.

Checks JLCPCB Basic (zero-surcharge) compliance and catches engineering issues
that standard KiCad DRC often misses:
  - JLC-001: Track narrower than JLCPCB Basic floor (0.15 mm 2L / 0.127 mm 4L)
  - JLC-002: Via drill < 0.20 mm (surcharge ERROR) or < 0.30 mm basic target (WARN)
  - JLC-003: Via annular ring < 0.125 mm
  - JLC-004: Via-in-pad on regular SMD pads (POFV surcharge on 2L/4L basic)
  - PWR-001: Power or mains HV net routed with narrow signal-width tracks
  - SI-002 : Same-layer non-GND aggressor track within < 0.45 mm of crystal/FB net
  - EMC-001: Missing or unfilled GND reference plane / sparse GND via stitching

Usage:
  route_check.py <Name>.kicad_pcb [--oz 1.0] [--json report.json] [--strict]
"""

import argparse
import json
import math
import re
import sys
from collections import defaultdict

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse_sexpr(text):
    stack, root = [], []
    cur = root
    pos, n = 0, len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise ValueError(f"bad s-expr near {text[pos:pos + 40]!r}")
        pos = m.end()
        if m.group(1):
            new = []
            cur.append(new)
            stack.append(cur)
            cur = new
        elif m.group(2):
            cur = stack.pop()
        elif m.group(3) is not None:
            cur.append(m.group(3).replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\"))
        else:
            cur.append(m.group(4))
    return root[0] if len(root) == 1 else root


def find(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def find_all(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _seg_to_seg_dist(a1, a2, b1, b2):
    """Minimum Euclidean distance between two 2D segments."""
    def _pt_seg(p, s1, s2):
        dx, dy = s2[0] - s1[0], s2[1] - s1[1]
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(p[0] - s1[0], p[1] - s1[1])
        t = max(0.0, min(1.0, ((p[0] - s1[0]) * dx + (p[1] - s1[1]) * dy) / l2))
        return math.hypot(p[0] - (s1[0] + t * dx), p[1] - (s1[1] + t * dy))

    def _orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    # Quick intersection check
    o1, o2 = _orient(a1, a2, b1), _orient(a1, a2, b2)
    o3, o4 = _orient(b1, b2, a1), _orient(b1, b2, a2)
    if (o1 * o2 < 0) and (o3 * o4 < 0):
        return 0.0
    return min(_pt_seg(a1, b1, b2), _pt_seg(a2, b1, b2), _pt_seg(b1, a1, a2), _pt_seg(b2, a1, a2))


def _is_mains_net(name):
    u = name.upper()
    return any(k in u for k in ("AC_L", "AC_N", "MAINS_", "HV_"))


def _is_power_net(name):
    u = name.upper().lstrip("/")
    if u in ("GND", "GNDA", "VCC", "VDD", "VIN", "VBUS", "VBAT", "PE"):
        return True
    return u.startswith(("+", "PWR_", "VDD_", "VCC_", "V3V", "V5V"))


def _is_sensitive_net(name):
    u = name.upper()
    return any(k in u for k in ("HSE_", "LSE_", "XTAL", "_FB", "VREF"))


def _is_gnd_net(name):
    u = name.upper().lstrip("/")
    return u in ("GND", "GNDA", "AGND", "DGND", "PGND")


def check_routed_pcb(pcb_path, oz=1.0, min_lv_power_w=0.35, min_hv_w=0.75):
    with open(pcb_path, encoding="utf-8") as f:
        tree = parse_sexpr(f.read())

    findings = []

    def add(sev, rule, msg):
        findings.append({"severity": sev, "rule": rule, "message": msg})

    # Detect copper layer count
    layers_node = find(tree, "layers") or []
    copper_layers = [c[1] for c in layers_node[1:] if isinstance(c, list) and len(c) >= 3 and str(c[1]).endswith(".Cu")]
    n_layers = max(2, len(copper_layers))

    if oz >= 2.0:
        jlc_min_w = 0.20
    elif n_layers >= 4:
        jlc_min_w = 0.127
    else:
        jlc_min_w = 0.15

    # Net map: id -> name
    nets = {}
    for n in find_all(tree, "net"):
        if len(n) >= 3:
            nets[str(n[1])] = str(n[2])

    # Parse tracks (segment)
    segments = []
    thin_tracks = []
    narrow_power_by_net = defaultdict(list)
    narrow_hv_by_net = defaultdict(list)
    total_len_mm = 0.0

    for seg in find_all(tree, "segment"):
        s = find(seg, "start")
        e = find(seg, "end")
        w_n = find(seg, "width")
        ly_n = find(seg, "layer")
        net_n = find(seg, "net")
        if not (s and e and w_n and ly_n):
            continue
        x1, y1 = _f(s[1]), _f(s[2])
        x2, y2 = _f(e[1]), _f(e[2])
        w = _f(w_n[1])
        ly = str(ly_n[1])
        nid = str(net_n[1]) if net_n and len(net_n) >= 2 else "0"
        nname = nets.get(nid, "")
        length = math.hypot(x2 - x1, y2 - y1)
        total_len_mm += length
        segments.append({"p1": (x1, y1), "p2": (x2, y2), "w": w, "layer": ly, "net": nname, "len": length})

        if w < jlc_min_w - 1e-4:
            thin_tracks.append((nname or f"net#{nid}", ly, w))

        # Ignore tiny < 3.0 mm pad fan-out necks when checking LV power width
        if _is_mains_net(nname) and w < min_hv_w - 1e-4:
            narrow_hv_by_net[nname].append((w, length))
        elif _is_power_net(nname) and not _is_mains_net(nname) and w < min_lv_power_w - 1e-4 and length >= 3.0:
            narrow_power_by_net[nname].append((w, length))

    if thin_tracks:
        worst = min(t[2] for t in thin_tracks)
        sample = ", ".join(f"{n}({w:.3f}mm)" for n, _, w in thin_tracks[:5])
        add("ERROR", "JLC-001", f"{len(thin_tracks)} track segment(s) narrower than JLCPCB Basic {n_layers}L floor ({jlc_min_w} mm; min {worst:.3f} mm): {sample}")

    for nname, segs in sorted(narrow_hv_by_net.items()):
        wmin = min(w for w, _ in segs)
        add("ERROR", "PWR-001", f"Mains HV net '{nname}' has {len(segs)} segment(s) < {min_hv_w:.2f} mm (min {wmin:.2f} mm)")

    for nname, segs in sorted(narrow_power_by_net.items()):
        wmin = min(w for w, _ in segs)
        ltot = sum(l for _, l in segs)
        add("WARN", "PWR-001", f"Power net '{nname}' has {len(segs)} segment(s) ({ltot:.1f} mm total) narrower than {min_lv_power_w:.2f} mm (min {wmin:.2f} mm)")

    # Parse SMD pads for via-in-pad detection
    smd_pads = []
    for fp in find_all(tree, "footprint"):
        fat = find(fp, "at")
        if not fat or len(fat) < 3:
            continue
        fx, fy = _f(fat[1]), _f(fat[2])
        frot = _f(fat[3]) if len(fat) >= 4 else 0.0
        rad = math.radians(frot)
        ref = ""
        for p in find_all(fp, "property"):
            if len(p) >= 3 and p[1] == "Reference":
                ref = str(p[2])
                break
        for pad in find_all(fp, "pad"):
            if len(pad) < 4 or str(pad[2]) != "smd":
                continue
            # Bare test points and fiducials have no solder paste -> via-in-pad is normal & paste-free
            if ref.upper().startswith(("TP", "FID")):
                continue
            pat = find(pad, "at")
            psz = find(pad, "size")
            if not (pat and psz and len(pat) >= 3 and len(psz) >= 3):
                continue
            lx, ly = _f(pat[1]), _f(pat[2])
            pw, ph = _f(psz[1]), _f(psz[2])
            # Skip large thermal exposed pads (>= 3.0 x 3.0 mm) where thermal via arrays are intentional
            if pw >= 3.0 and ph >= 3.0:
                continue
            px = fx + lx * math.cos(rad) + ly * math.sin(rad)
            py = fy - lx * math.sin(rad) + ly * math.cos(rad)
            prot = _f(pat[3]) if len(pat) >= 4 else frot
            smd_pads.append((ref, str(pad[1]), px, py, pw / 2.0, ph / 2.0, math.radians(prot)))

    # Parse vias
    vias = find_all(tree, "via")
    min_drill, min_pad = None, None
    surcharge_vias = 0
    substandard_vias = 0
    annular_fails = 0
    via_in_pad_hits = []
    gnd_vias = 0

    for v in vias:
        at = find(v, "at")
        sz_n = find(v, "size")
        dr_n = find(v, "drill")
        net_n = find(v, "net")
        if not (at and sz_n and dr_n):
            continue
        vx, vy = _f(at[1]), _f(at[2])
        vsize = _f(sz_n[1])
        vdrill = _f(dr_n[1])
        nid = str(net_n[1]) if net_n and len(net_n) >= 2 else "0"
        nname = nets.get(nid, "")
        if _is_gnd_net(nname):
            gnd_vias += 1

        min_drill = vdrill if min_drill is None else min(min_drill, vdrill)
        min_pad = vsize if min_pad is None else min(min_pad, vsize)

        if vdrill < 0.20 - 1e-4:
            surcharge_vias += 1
        elif vdrill < 0.30 - 1e-4:
            substandard_vias += 1
        if (vsize - vdrill) / 2.0 < 0.125 - 1e-4:
            annular_fails += 1

        for ref, pnum, px, py, hpw, hph, prad in smd_pads:
            dx = vx - px
            dy = vy - py
            if abs(dx) > hpw + hph + vdrill and abs(dy) > hpw + hph + vdrill:
                continue
            # Rotate offset into pad-local coordinates (KiCad Y-down CCW angle)
            c, s = math.cos(prad), math.sin(prad)
            rx = dx * c - dy * s
            ry = dx * s + dy * c
            # Flag only if via drill edge actually overlaps the solderable SMD pad area
            margin = max(0.0, vdrill / 2.0 - 0.05)
            if abs(rx) <= hpw + margin and abs(ry) <= hph + margin:
                via_in_pad_hits.append(f"{ref}.{pnum}")
                break

    if surcharge_vias:
        add("ERROR", "JLC-002", f"{surcharge_vias} via(s) have drill < 0.20 mm (min {min_drill:.2f} mm) — triggers JLCPCB small-via surcharge")
    if substandard_vias:
        add("WARN", "JLC-002", f"{substandard_vias} via(s) have drill 0.20–0.29 mm (min {min_drill:.2f} mm; JLCPCB basic standard is 0.30 mm)")
    if annular_fails:
        add("ERROR", "JLC-003", f"{annular_fails} via(s) have annular ring < 0.125 mm (pad - drill < 0.25 mm)")
    if via_in_pad_hits:
        sample = ", ".join(via_in_pad_hits[:8])
        add("WARN", "JLC-004", f"{len(via_in_pad_hits)} via-in-pad hit(s) on SMD pads ({sample}) — POFV surcharge/solder-wicking risk on 2L/4L basic")

    # Crystal / FB same-layer crosstalk check (SI-002)
    sens_segs = [s for s in segments if _is_sensitive_net(s["net"])]
    xtalk_pairs = set()
    for ss in sens_segs:
        for ag in segments:
            if ag["layer"] != ss["layer"] or ag["net"] == ss["net"] or _is_gnd_net(ag["net"]) or not ag["net"]:
                continue
            # Bounding box quick reject
            if (max(ss["p1"][0], ss["p2"][0]) + 1.0 < min(ag["p1"][0], ag["p2"][0]) or
                min(ss["p1"][0], ss["p2"][0]) - 1.0 > max(ag["p1"][0], ag["p2"][0]) or
                max(ss["p1"][1], ss["p2"][1]) + 1.0 < min(ag["p1"][1], ag["p2"][1]) or
                min(ss["p1"][1], ss["p2"][1]) - 1.0 > max(ag["p1"][1], ag["p2"][1])):
                continue
            edge_gap = _seg_to_seg_dist(ss["p1"], ss["p2"], ag["p1"], ag["p2"]) - (ss["w"] + ag["w"]) / 2.0
            if 0.0 < edge_gap < 0.45:
                pair = (ss["net"], ag["net"], ss["layer"])
                if pair not in xtalk_pairs:
                    xtalk_pairs.add(pair)
                    add("WARN", "SI-002", f"Sensitive net '{ss['net']}' within {edge_gap:.2f} mm of '{ag['net']}' on {ss['layer']} (aim >= 0.45 mm)")

    # Ground plane, outer copper fills, easy-solder thermal reliefs & via stitching (EMC-001 / DFM-002)
    gnd_zones = 0
    gnd_zones_filled = 0
    gnd_zone_layers = set()
    solid_gnd_zones = []
    heavy_spoke_zones = []
    for z in find_all(tree, "zone"):
        if find(z, "keepout") is not None:
            continue
        nn = find(z, "net_name")
        if nn and len(nn) >= 2 and _is_gnd_net(str(nn[1])):
            gnd_zones += 1
            zlayer_n = find(z, "layer")
            zlayers_n = find(z, "layers")
            zlayers = []
            if zlayer_n and len(zlayer_n) >= 2:
                zlayers.append(str(zlayer_n[1]))
            if zlayers_n and len(zlayers_n) >= 2:
                zlayers.extend(str(x) for x in zlayers_n[1:])
            gnd_zone_layers.update(zlayers)
            if find(z, "filled_polygon") is not None:
                gnd_zones_filled += 1
            # Thermal relief check (easy hand / hot-plate soldering of GND pins)
            cp = find(z, "connect_pads")
            if cp and len(cp) >= 2 and str(cp[1]) == "yes":
                solid_gnd_zones.append("/".join(zlayers) or "GND")
            fill_n = find(z, "fill")
            if fill_n:
                tb = find(fill_n, "thermal_bridge_width")
                if tb and len(tb) >= 2:
                    sw = _f(tb[1])
                    is_outer = any(l in ("F.Cu", "B.Cu") for l in zlayers)
                    lim = 0.35 if is_outer else 0.40
                    if sw > lim + 1e-4:
                        heavy_spoke_zones.append(f"{'/'.join(zlayers)}({sw:.2f}mm)")

    if len(segments) > 0:
        if gnd_zones == 0:
            add("WARN", "EMC-001", f"No GND copper pour zone found (expected filled GND pours on {'F.Cu/In1.Cu/B.Cu' if n_layers >= 4 else 'F.Cu/B.Cu'})")
        elif gnd_zones_filled < gnd_zones:
            add("WARN", "EMC-001", f"{gnd_zones - gnd_zones_filled}/{gnd_zones} GND copper zone(s) unfilled — refill zones before DRC/Gerbers")
        else:
            missing_outer = [l for l in ("F.Cu", "B.Cu") if l not in gnd_zone_layers]
            if missing_outer:
                add("WARN", "DFM-002", f"Missing filled outer GND pour(s) on {', '.join(missing_outer)} — pour both outer layers for hot-plate copper balance")
        if solid_gnd_zones:
            add("WARN", "DFM-002", f"Solid pad connection on GND zone(s) ({', '.join(solid_gnd_zones)}) — use thermal reliefs (0.25 mm outer / 0.30 mm inner spokes) so ground pins solder easily")
        if heavy_spoke_zones:
            add("WARN", "DFM-002", f"Heavy GND thermal spokes on {', '.join(heavy_spoke_zones)} — reduce to <= 0.25 mm outer / 0.30 mm inner for easier soldering")
        if gnd_vias < 4:
            add("WARN", "EMC-001", f"Only {gnd_vias} GND via(s) found — add GND return & stitching vias across the board")

    # Clean 45-degree angle & jagged staircase audit (DFM-001)
    non_45_segs = []
    short_by_net_layer = defaultdict(list)
    for seg in segments:
        dx = seg["p2"][0] - seg["p1"][0]
        dy = seg["p2"][1] - seg["p1"][1]
        length = math.hypot(dx, dy)
        if length < 0.05:
            continue
        ang = abs(math.degrees(math.atan2(dy, dx))) % 45.0
        off_45 = min(ang, 45.0 - ang)
        if length >= 0.50 and off_45 > 2.5:
            non_45_segs.append((seg["net"], seg["layer"], off_45, length))
        if length <= 0.55:
            short_by_net_layer[(seg["net"], seg["layer"])].append((seg["p1"], seg["p2"], math.atan2(dy, dx)))

    staircase_nets = []
    for (nn, ln), slist in short_by_net_layer.items():
        if len(slist) < 4:
            continue
        # Detect connected chains of >= 4 short micro-segments with alternating directions
        def _q(pt):
            return (int(round(pt[0] * 100)), int(round(pt[1] * 100)))
        adj_s = defaultdict(list)
        for idx_, (p1, p2, ang_) in enumerate(slist):
            adj_s[_q(p1)].append((idx_, _q(p2), ang_))
            adj_s[_q(p2)].append((idx_, _q(p1), ang_))
        seen_idx = set()
        for start_v in list(adj_s.keys()):
            stack = [start_v]
            comp_edges = set()
            comp_angs = set()
            while stack:
                v = stack.pop()
                for idx_, nxt, ang_ in adj_s[v]:
                    if idx_ not in seen_idx:
                        seen_idx.add(idx_)
                        comp_edges.add(idx_)
                        comp_angs.add(int(round(math.degrees(ang_) / 15.0)) % 12)
                        stack.append(nxt)
            if len(comp_edges) >= 4 and len(comp_angs) >= 2:
                staircase_nets.append(f"{nn}({ln}:{len(comp_edges)} segs)")
                break

    if non_45_segs:
        sample = ", ".join(f"{n}({l}, {a:.0f}deg)" for n, l, a, _ in non_45_segs[:5])
        add("WARN", "DFM-001", f"{len(non_45_segs)} segment(s) >= 0.50 mm are off 0/45/90-deg angle ({sample}) — straighten to clean 45-deg miters")
    if staircase_nets:
        add("WARN", "DFM-001", f"Jagged micro-segment staircase(s) detected on {', '.join(staircase_nets[:6])} — run 45-deg trace polish")

    # Hot-plate reflow thermal balance check on 2-pin SMD passives (DFM-003)
    passive_pads = defaultdict(list)
    for fp in find_all(tree, "footprint"):
        fat = find(fp, "at")
        if not fat or len(fat) < 3:
            continue
        fx, fy = _f(fat[1]), _f(fat[2])
        frot = _f(fat[3]) if len(fat) >= 4 else 0.0
        rad = math.radians(frot)
        ref = ""
        for p in find_all(fp, "property"):
            if len(p) >= 3 and p[1] == "Reference":
                ref = str(p[2])
                break
        if not ref or not ref[0].upper() in ("R", "C", "L", "D"):
            continue
        fp_smd = [p for p in find_all(fp, "pad") if len(p) >= 4 and str(p[2]) == "smd"]
        if len(fp_smd) != 2:
            continue
        for pad in fp_smd:
            pat = find(pad, "at")
            psz = find(pad, "size")
            if not (pat and psz and len(pat) >= 3 and len(psz) >= 3):
                continue
            lx, ly = _f(pat[1]), _f(pat[2])
            pw, ph = _f(psz[1]), _f(psz[2])
            if max(pw, ph) > 2.2:  # Skip large power inductors/electrolytics
                passive_pads.pop(ref, None)
                break
            px = fx + lx * math.cos(rad) + ly * math.sin(rad)
            py = fy - lx * math.sin(rad) + ly * math.cos(rad)
            passive_pads[ref].append((px, py, max(pw, ph) / 2.0 + 0.15))

    asym_passives = []
    for ref, plist in sorted(passive_pads.items()):
        if len(plist) != 2:
            continue
        max_ws = []
        for px, py, pr in plist:
            ws = [
                s["w"] for s in segments
                if s["layer"] in ("F.Cu", "B.Cu") and (
                    math.hypot(s["p1"][0] - px, s["p1"][1] - py) <= pr or
                    math.hypot(s["p2"][0] - px, s["p2"][1] - py) <= pr
                )
            ]
            max_ws.append(max(ws) if ws else 0.0)
        if min(max_ws) > 0 and max(max_ws) >= 0.48 and min(max_ws) <= 0.22 and (max(max_ws) / min(max_ws)) >= 2.2:
            asym_passives.append(f"{ref}({max(max_ws):.2f}/{min(max_ws):.2f}mm)")

    if asym_passives:
        add("WARN", "DFM-003", f"{len(asym_passives)} 2-pin SMD passive(s) have asymmetric trace widths ({', '.join(asym_passives[:6])}) — neck pad entry to <= 0.25 mm for hot-plate self-alignment")

    err_n = sum(1 for f in findings if f["severity"] == "ERROR")
    warn_n = sum(1 for f in findings if f["severity"] == "WARN")
    stats = {
        "layers": n_layers,
        "oz": oz,
        "jlc_min_track_mm": jlc_min_w,
        "segments": len(segments),
        "total_length_mm": round(total_len_mm, 1),
        "vias": len(vias),
        "gnd_vias": gnd_vias,
        "min_via_drill_mm": round(min_drill, 3) if min_drill is not None else None,
        "min_via_pad_mm": round(min_pad, 3) if min_pad is not None else None,
        "gnd_zones": gnd_zones,
        "gnd_zones_filled": gnd_zones_filled,
        "errors": err_n,
        "warnings": warn_n,
        "verdict": "FAIL" if err_n else ("WARN" if warn_n else "PASS"),
    }
    return findings, stats


def main():
    ap = argparse.ArgumentParser(description="Post-route JLCPCB Basic & SI/EMC audit for KiCad 9 .kicad_pcb.")
    ap.add_argument("pcb", help="Path to <Name>.kicad_pcb")
    ap.add_argument("--oz", type=float, default=1.0, help="Outer copper weight in oz (default 1.0)")
    ap.add_argument("--min-power-w", type=float, default=0.35, help="Minimum LV power trace width in mm (default 0.35)")
    ap.add_argument("--min-hv-w", type=float, default=0.75, help="Minimum mains HV trace width in mm (default 0.75)")
    ap.add_argument("--json", dest="json_out", help="Write JSON report")
    ap.add_argument("--strict", action="store_true", help="Exit 1 on warnings as well as errors")
    a = ap.parse_args()

    findings, stats = check_routed_pcb(a.pcb, oz=a.oz, min_lv_power_w=a.min_power_w, min_hv_w=a.min_hv_w)
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda x: (order.get(x["severity"], 3), x["rule"]))

    for f_ in findings:
        print(f"{f_['severity']:<5} [{f_['rule']}] {f_['message']}")

    vd = f"{stats['min_via_pad_mm']:.2f}/{stats['min_via_drill_mm']:.2f} mm" if stats["min_via_drill_mm"] is not None else "n/a"
    print(
        f"\nROUTE CHECK: {stats['verdict']} | ERROR {stats['errors']} | WARN {stats['warnings']} | "
        f"{stats['layers']}L ({stats['oz']:g}oz, JLC min {stats['jlc_min_track_mm']} mm) | "
        f"Segments: {stats['segments']} ({stats['total_length_mm']} mm) | "
        f"Vias: {stats['vias']} (GND:{stats['gnd_vias']}, min {vd}) | "
        f"GND zones: {stats['gnd_zones_filled']}/{stats['gnd_zones']} filled"
    )

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump({"stats": stats, "findings": findings}, f, indent=2)

    if stats["errors"] > 0 or (a.strict and stats["warnings"] > 0):
        sys.exit(1)


if __name__ == "__main__":
    main()
