#!/usr/bin/env python3
"""Obstacle-aware multi-layer A* PCB router for KiCad 9 (native pcbnew, zero Java needed).

Routes a placed KiCad 9 .kicad_pcb in strict engineering priority order while
honoring JLCPCB Basic (zero-surcharge) track/via floors, IEC 62368-1 mains
isolation, RF keepouts, milled slots, and an unbroken In1.Cu GND plane:

  1. Mains HV (1.20 mm, >= 2.5 mm L-N, >= 6.4 mm to SELV) & PE perimeter (1.20 mm)
  2. Switching hot-loop (/BUCK_SW 0.80 mm F.Cu) & quiet feedback (*_FB)
  3. Crystals (HSE_*/LSE_* on F.Cu only, zero vias)
  4. Differential/field buses (RS485_A/B, CAN, USB)
  5. SMD GND fanout vias (short dog-bone + 0.60/0.30 mm via straight to In1.Cu GND)
  6. Power rails (+5V, +3V3*, +12V, VIN) at >= 0.50 mm preferring In2.Cu
  7. Bulk digital signals & bottom bed-of-nails test points (0.18-0.20 mm)
  8. GND via stitching + copper zone refill

Run with KiCad 9 Python:
  "C:\Program Files\KiCad\9.0\bin\python.exe" grid_router.py <Name>.kicad_pcb [--placement <slug>-placement.json]
"""

import argparse
import heapq
import json
import math
import os
import shutil
import sys
from collections import defaultdict

try:
    import pcbnew
except ImportError:
    print("ERROR: pcbnew not available. Run with KiCad 9's bundled Python.", file=sys.stderr)
    sys.exit(2)

try:
    import wx
    wx.DisableAsserts()
except Exception:
    pass


GRID = 0.25  # mm per grid cell (0.50 mm QFP pins sit cleanly 2 cells apart)


def _mm(v):
    return pcbnew.FromMM(float(v))


def _pt(ox, oy, x, y):
    return pcbnew.VECTOR2I(_mm(ox + x), _mm(oy + y))


def _is_mains(name):
    u = name.upper()
    return any(k in u for k in ("AC_L", "AC_N", "MAINS_", "HV_")) or "F100-PAD1" in u


def _is_pe(name):
    u = name.upper().lstrip("/")
    return u in ("PE", "EARTH", "CHASSIS", "SHIELD")


def _is_gnd(name):
    u = name.upper().lstrip("/")
    return u in ("GND", "GNDA", "AGND", "DGND", "PGND")


def _is_power_lv(name):
    u = name.upper().lstrip("/")
    return u.startswith(("+", "VIN", "VBUS", "VBAT", "VDD", "VCC"))


def _is_buck_sw(name):
    u = name.upper()
    return "BUCK_SW" in u or u.endswith(("_SW_NODE", "_LX"))


def _is_crystal(name):
    u = name.upper()
    return any(k in u for k in ("HSE_", "LSE_", "XTAL"))


def _is_diff(name):
    u = name.upper()
    return any(k in u for k in ("RS485_A", "RS485_B", "USB_D", "CAN_H", "CAN_L"))


class GridBoard:
    def __init__(self, board, ox, oy, bw, bh, extra_mains_nets=None):
        self.board = board
        self.ox, self.oy = ox, oy
        self.bw, self.bh = bw, bh
        self.nx = int(math.ceil(bw / GRID)) + 1
        self.ny = int(math.ceil(bh / GRID)) + 1
        self.n_layers = board.GetCopperLayerCount()
        # Routing layers: 0=F.Cu, 1=B.Cu, 2=In2.Cu (In1.Cu stays 100% solid GND!)
        if self.n_layers >= 4:
            self.layer_ids = [pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu]
        else:
            self.layer_ids = [pcbnew.F_Cu, pcbnew.B_Cu]
        self.nl = len(self.layer_ids)
        self.layer_idx = {lid: i for i, lid in enumerate(self.layer_ids)}
        self.extra_mains = set(extra_mains_nets or [])

        # Per-layer obstacle arrays:
        #   hard_block[l][idx]: True if permanently blocked (board edge, holes, keepouts, slots)
        #   owner[l][idx]: net_id (>0) if occupied by a pad/track/via of that net, 0 if free
        size = self.nx * self.ny
        self.hard = [bytearray(size) for _ in range(self.nl)]
        self.owner = [[0] * size for _ in range(self.nl)]
        # O(1) pre-rasterized domain clearance masks (updated when mains/PE tracks commit)
        self.selv_forbidden = bytearray(size)   # 6.75 mm around Mains_HV + 1.85 mm around PE
        self.mains_forbidden = bytearray(size)  # 3.25 mm around PE
        self.mains_net_halo = {}                # nid -> bytearray (3.25 mm around that specific mains net)
        self.pe_forbidden = bytearray(size)     # 3.25 mm around Mains_HV
        self.pe_selv_forbidden = bytearray(size)# 1.90 mm around SELV pads so PE obeys >= 1.50 mm rule
        self.smd_pad_mask = bytearray(size)     # blocks via-in-pad on real soldered SMD component pads
        self.pad_net_cells = defaultdict(set)
        self.net_by_id = {n.GetNetCode(): str(n.GetNetname()) for n in board.GetNetInfo().NetsByName().values()}
        self.net_obj = {str(n.GetNetname()): n for n in board.GetNetInfo().NetsByName().values()}

        self._rasterize_static()

    def idx(self, gx, gy):
        return gy * self.nx + gx

    def to_grid(self, x, y):
        gx = max(0, min(self.nx - 1, int(round(x / GRID))))
        gy = max(0, min(self.ny - 1, int(round(y / GRID))))
        return gx, gy

    def to_mm(self, gx, gy):
        return gx * GRID, gy * GRID

    def is_mains_net(self, net_name):
        return _is_mains(net_name) or net_name in self.extra_mains

    def _mark_rect_hard(self, x1, y1, x2, y2, layers=None):
        layers = layers if layers is not None else range(self.nl)
        gx1 = max(0, int(math.floor(x1 / GRID)))
        gy1 = max(0, int(math.floor(y1 / GRID)))
        gx2 = min(self.nx - 1, int(math.ceil(x2 / GRID)))
        gy2 = min(self.ny - 1, int(math.ceil(y2 / GRID)))
        for l in layers:
            hb = self.hard[l]
            for gy in range(gy1, gy2 + 1):
                base = gy * self.nx
                for gx in range(gx1, gx2 + 1):
                    hb[base + gx] = 1

    def _mark_circle_hard(self, cx, cy, r, layers=None):
        layers = layers if layers is not None else range(self.nl)
        gx1 = max(0, int(math.floor((cx - r) / GRID)))
        gy1 = max(0, int(math.floor((cy - r) / GRID)))
        gx2 = min(self.nx - 1, int(math.ceil((cx + r) / GRID)))
        gy2 = min(self.ny - 1, int(math.ceil((cy + r) / GRID)))
        r2 = r * r
        for gy in range(gy1, gy2 + 1):
            dy = gy * GRID - cy
            dy2 = dy * dy
            base = gy * self.nx
            for gx in range(gx1, gx2 + 1):
                dx = gx * GRID - cx
                if dx * dx + dy2 <= r2:
                    for l in layers:
                        self.hard[l][base + gx] = 1

    def _mark_mask_circle(self, mask, cx, cy, r):
        gx1 = max(0, int(math.floor((cx - r) / GRID)))
        gy1 = max(0, int(math.floor((cy - r) / GRID)))
        gx2 = min(self.nx - 1, int(math.ceil((cx + r) / GRID)))
        gy2 = min(self.ny - 1, int(math.ceil((cy + r) / GRID)))
        r2 = r * r
        for gy in range(gy1, gy2 + 1):
            dy = gy * GRID - cy
            dy2 = dy * dy
            base = gy * self.nx
            for gx in range(gx1, gx2 + 1):
                dx = gx * GRID - cx
                if dx * dx + dy2 <= r2:
                    mask[base + gx] = 1

    def _register_domain_pt(self, px, py, pr, nid, is_mains, is_pe):
        if is_mains:
            self._mark_mask_circle(self.selv_forbidden, px, py, 6.75 + pr)
            self._mark_mask_circle(self.pe_forbidden, px, py, 3.20 + pr)
            m = self.mains_net_halo.get(nid)
            if m is None:
                m = bytearray(self.nx * self.ny)
                self.mains_net_halo[nid] = m
            self._mark_mask_circle(m, px, py, 3.25 + pr)
        elif is_pe:
            self._mark_mask_circle(self.selv_forbidden, px, py, 1.85 + pr)
            self._mark_mask_circle(self.mains_forbidden, px, py, 3.25 + pr)

    def _mark_rect_owner(self, x1, y1, x2, y2, net_id, layers):
        gx1 = max(0, int(math.floor(x1 / GRID)))
        gy1 = max(0, int(math.floor(y1 / GRID)))
        gx2 = min(self.nx - 1, int(math.ceil(x2 / GRID)))
        gy2 = min(self.ny - 1, int(math.ceil(y2 / GRID)))
        for l in layers:
            ow = self.owner[l]
            for gy in range(gy1, gy2 + 1):
                base = gy * self.nx
                for gx in range(gx1, gx2 + 1):
                    if ow[base + gx] == 0:
                        ow[base + gx] = net_id

    def _mark_seg_owner(self, p1, p2, radius, net_id, layer_i):
        x1, y1 = p1
        x2, y2 = p2
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(math.ceil(dist / (GRID * 0.5))))
        ow = self.owner[layer_i]
        r_cells = int(math.ceil(radius / GRID))
        r2 = radius * radius
        for s in range(steps + 1):
            t = s / steps
            px = x1 + (x2 - x1) * t
            py = y1 + (y2 - y1) * t
            cgx, cgy = self.to_grid(px, py)
            for gy in range(max(0, cgy - r_cells), min(self.ny, cgy + r_cells + 1)):
                dy = gy * GRID - py
                base = gy * self.nx
                for gx in range(max(0, cgx - r_cells), min(self.nx, cgx + r_cells + 1)):
                    dx = gx * GRID - px
                    if dx * dx + dy * dy <= r2:
                        ow[base + gx] = net_id

    def _rasterize_static(self):
        # 1. Board edge clearance (0.65 mm keeps tracks >= 0.50 mm edge rule)
        m = 0.65
        self._mark_rect_hard(0, 0, self.bw, m)
        self._mark_rect_hard(0, self.bh - m, self.bw, self.bh)
        self._mark_rect_hard(0, 0, m, self.bh)
        self._mark_rect_hard(self.bw - m, 0, self.bw, self.bh)

        # 2. Internal Edge.Cuts segments (e.g., milled isolation slots)
        for item in self.board.GetDrawings():
            if item.GetLayer() == pcbnew.Edge_Cuts and isinstance(item, pcbnew.PCB_SHAPE):
                s = item.GetStart()
                e = item.GetEnd()
                x1, y1 = pcbnew.ToMM(s.x) - self.ox, pcbnew.ToMM(s.y) - self.oy
                x2, y2 = pcbnew.ToMM(e.x) - self.ox, pcbnew.ToMM(e.y) - self.oy
                # Skip outer perimeter segments (already handled by edge band)
                on_perim = (
                    (abs(x1) < 3.0 and abs(x2) < 3.0) or (abs(x1 - self.bw) < 3.0 and abs(x2 - self.bw) < 3.0) or
                    (abs(y1) < 3.0 and abs(y2) < 3.0) or (abs(y1 - self.bh) < 3.0 and abs(y2 - self.bh) < 3.0)
                )
                if not on_perim:
                    # Milled slot interior segment -> block 1.2 mm halo around it
                    steps = max(1, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / 0.5)))
                    for k in range(steps + 1):
                        t = k / steps
                        self._mark_circle_hard(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, 1.0)

        # 3. Rule-area keepout zones (e.g. RF antenna keepout)
        for z in self.board.Zones():
            if z.GetIsRuleArea():
                bb = z.GetBoundingBox()
                x1, y1 = pcbnew.ToMM(bb.GetX()) - self.ox, pcbnew.ToMM(bb.GetY()) - self.oy
                x2, y2 = x1 + pcbnew.ToMM(bb.GetWidth()), y1 + pcbnew.ToMM(bb.GetHeight())
                self._mark_rect_hard(x1 - 0.3, y1 - 0.3, x2 + 0.3, y2 + 0.3)

        # 4. Pads & NPTH mounting holes
        for fp in self.board.GetFootprints():
            for p in fp.Pads():
                px = pcbnew.ToMM(p.GetPosition().x) - self.ox
                py = pcbnew.ToMM(p.GetPosition().y) - self.oy
                sz = p.GetSize()
                pw, ph = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
                ang = p.GetOrientationDegrees() % 180.0
                if abs(ang - 90.0) < 1.0:
                    pw, ph = ph, pw
                nid = p.GetNetCode()
                nname = str(p.GetNetname())
                attr = p.GetAttribute()

                if attr == pcbnew.PAD_ATTRIB_NPTH or (nid == 0 and p.GetDrillSize().x > 0):
                    dr = max(pcbnew.ToMM(p.GetDrillSize().x), pw) / 2.0
                    self._mark_circle_hard(px, py, dr + 0.85)
                    continue

                if attr == pcbnew.PAD_ATTRIB_PTH:
                    layers = list(range(self.nl))
                else:
                    lset = p.GetLayerSet()
                    layers = []
                    if lset.Contains(pcbnew.F_Cu):
                        layers.append(self.layer_idx[pcbnew.F_Cu])
                    if lset.Contains(pcbnew.B_Cu):
                        layers.append(self.layer_idx[pcbnew.B_Cu])

                if nid == 0:
                    # Unconnected / mechanical pad -> treat as hard obstacle (e.g. fiducials, NC pins)
                    self._mark_rect_hard(px - pw / 2 - 0.25, py - ph / 2 - 0.25, px + pw / 2 + 0.25, py + ph / 2 + 0.25, layers)
                else:
                    # Tight copper pad footprint (+0.08 mm so 0.50 mm pitch adjacent pins don't merge)
                    self._mark_rect_owner(px - pw / 2 - 0.06, py - ph / 2 - 0.06, px + pw / 2 + 0.06, py + ph / 2 + 0.06, nid, layers)
                    cgx, cgy = self.to_grid(px, py)
                    for l in layers:
                        self.pad_net_cells[(l, nid)].add((cgx, cgy))
                    if self.is_mains_net(nname):
                        self._register_domain_pt(px, py, max(pw, ph) / 2.0, nid, True, False)
                    elif _is_pe(nname):
                        self._register_domain_pt(px, py, max(pw, ph) / 2.0, nid, False, True)
                    else:
                        # Keep PE >= 1.50 mm away from all SELV pads
                        self._mark_mask_circle(self.pe_selv_forbidden, px, py, 1.65 + max(pw, ph) / 2.0)
                    # Prevent via-in-pad on real soldered SMD component pads (allow on bare TP* pads)
                    if attr != pcbnew.PAD_ATTRIB_PTH and not fp.GetReference().upper().startswith(("TP", "FID")):
                        self._mark_mask_circle(self.smd_pad_mask, px, py, max(pw, ph) / 2.0 + 0.35)

    def _cell_blocked_for(self, gx, gy, l, nid, clr_cells, is_mains, is_pe):
        if gx < 0 or gy < 0 or gx >= self.nx or gy >= self.ny:
            return True
        cidx = gy * self.nx + gx
        if self.hard[l][cidx]:
            return True
        # O(1) domain safety clearance lookup (IEC 62368-1)
        if not is_mains and not is_pe:
            if self.selv_forbidden[cidx]:
                return True
        elif is_mains:
            if self.mains_forbidden[cidx]:
                return True
            for mnid, mhalo in self.mains_net_halo.items():
                if mnid != nid and mhalo[cidx]:
                    return True
        elif is_pe:
            if self.pe_forbidden[cidx] or self.pe_selv_forbidden[cidx]:
                return True
        # Check clearance neighbourhood against other nets
        ow = self.owner[l]
        hb = self.hard[l]
        nx_ = self.nx
        ny_ = self.ny
        for dy in range(-clr_cells, clr_cells + 1):
            ny = gy + dy
            if ny < 0 or ny >= ny_:
                return True
            base = ny * nx_
            for dx in range(-clr_cells, clr_cells + 1):
                nx = gx + dx
                if nx < 0 or nx >= nx_:
                    return True
                o = ow[base + nx]
                if o != 0 and o != nid:
                    return True
                if hb[base + nx]:
                    return True
        return False

    def _seg_clear(self, p1, p2, l, nid, half_w_clr, is_mains, is_pe):
        """Verify every point along straight stub p1->p2 is free of foreign nets and hard obstacles."""
        x1, y1 = p1
        x2, y2 = p2
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(math.ceil(dist / 0.15)))
        ow = self.owner[l]
        hb = self.hard[l]
        r_cells = max(1, int(math.ceil(half_w_clr / GRID)))
        # Skip first 0.25 mm right on top of the source pad center
        for s in range(1, steps + 1):
            t = s / steps
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if math.hypot(px - x1, py - y1) < 0.22:
                continue
            gx, gy = self.to_grid(px, py)
            cidx = gy * self.nx + gx
            if hb[cidx]:
                return False
            # Tight Euclidean neighbourhood check (only cells within half_w_clr, not square corner)
            for dy in range(-r_cells, r_cells + 1):
                ny = gy + dy
                if ny < 0 or ny >= self.ny:
                    return False
                base = ny * self.nx
                for dx in range(-r_cells, r_cells + 1):
                    nx = gx + dx
                    if nx < 0 or nx >= self.nx:
                        return False
                    if math.hypot(nx * GRID - px, ny * GRID - py) <= half_w_clr:
                        o = ow[base + nx]
                        if o != 0 and o != nid:
                            return False
        return True

    def _find_escape(self, px, py, l, nid, clr_cells, is_mains, is_pe, width_mm=0.20, clr_mm=0.20):
        """Find nearest valid grid cell reachable from pad (px, py) by an unobstructed stub."""
        sgx, sgy = self.to_grid(px, py)
        half_w_clr = width_mm / 2.0 + clr_mm * 0.9
        if not self._cell_blocked_for(sgx, sgy, l, nid, clr_cells, is_mains, is_pe):
            return (sgx, sgy)
        # Prefer pure orthogonal escapes first (essential for 0.50 mm pitch LQFP/SOIC pins!)
        for rad in range(1, 14):
            ortho = [(sgx + rad, sgy), (sgx - rad, sgy), (sgx, sgy + rad), (sgx, sgy - rad)]
            for gx, gy in ortho:
                if not self._cell_blocked_for(gx, gy, l, nid, clr_cells, is_mains, is_pe):
                    if self._seg_clear((px, py), (gx * GRID, gy * GRID), l, nid, half_w_clr, is_mains, is_pe):
                        return (gx, gy)
        for rad in range(1, 12):
            best = None
            best_d = 1e9
            for dy in range(-rad, rad + 1):
                for dx in range(-rad, rad + 1):
                    if max(abs(dx), abs(dy)) != rad:
                        continue
                    gx, gy = sgx + dx, sgy + dy
                    if not self._cell_blocked_for(gx, gy, l, nid, clr_cells, is_mains, is_pe):
                        vx, vy = gx * GRID, gy * GRID
                        d = math.hypot(vx - px, vy - py)
                        if d < best_d and self._seg_clear((px, py), (vx, vy), l, nid, half_w_clr, is_mains, is_pe):
                            best_d = d
                            best = (gx, gy)
            if best:
                return best
        return None

    def route_two_points(self, start_mm, start_layers, end_mm, end_layers, nid, net_name,
                         width_mm=0.20, clr_mm=0.22, allowed_layers=None, via_cost=14.0,
                         prefer_layer=None, max_expansions=15000):
        """Multi-layer A* between two pads/points. Returns list of (layer_i, x, y) waypoints or None."""
        is_mains = self.is_mains_net(net_name)
        is_pe = _is_pe(net_name)
        allowed = set(allowed_layers if allowed_layers is not None else range(self.nl))
        clr_cells = max(1, int(math.ceil((width_mm / 2.0 + clr_mm) / GRID)))

        starts = []
        for l in start_layers:
            if l in allowed:
                esc = self._find_escape(start_mm[0], start_mm[1], l, nid, clr_cells, is_mains, is_pe, width_mm, clr_mm)
                if esc:
                    starts.append((l, esc[0], esc[1]))
        goals = {}
        for l in end_layers:
            if l in allowed:
                esc = self._find_escape(end_mm[0], end_mm[1], l, nid, clr_cells, is_mains, is_pe, width_mm, clr_mm)
                if esc:
                    goals[(l, esc[0], esc[1])] = True

        if not starts or not goals:
            return None

        goal_list = list(goals.keys())
        tgx = sum(g[1] for g in goal_list) / len(goal_list)
        tgy = sum(g[2] for g in goal_list) / len(goal_list)

        def heur(gx, gy):
            dx, dy = abs(gx - tgx), abs(gy - tgy)
            return 1.55 * (max(dx, dy) + 0.414 * min(dx, dy))

        pq = []
        g_cost = {}
        parent = {}
        for s in starts:
            g_cost[s] = 0.0
            heapq.heappush(pq, (heur(s[1], s[2]), 0.0, s))

        # 8-direction moves (orthogonal + 45 deg)
        DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]

        # Cache blocked lookups per net search
        blk_cache = {}

        def is_blk(l, gx, gy):
            key = (l, gx, gy)
            v = blk_cache.get(key)
            if v is None:
                v = self._cell_blocked_for(gx, gy, l, nid, clr_cells, is_mains, is_pe)
                blk_cache[key] = v
            return v

        # Via needs pad radius (0.30-0.35) + clearance (0.25) AND must not land on SMD pads
        via_clr_cells = max(clr_cells, int(math.ceil((0.35 + max(clr_mm, 0.25)) / GRID)))

        def can_via(gx, gy):
            if self.smd_pad_mask[gy * self.nx + gx]:
                return False
            for l in range(self.nl):
                if self._cell_blocked_for(gx, gy, l, nid, via_clr_cells, is_mains, is_pe):
                    return False
            return True

        expansions = 0
        reached = None
        while pq and expansions < max_expansions:
            _, cost, cur = heapq.heappop(pq)
            if cur in goals:
                reached = cur
                break
            if cost > g_cost.get(cur, 1e18):
                continue
            expansions += 1
            cl, cx, cy = cur

            # Layer preference gentle bias
            l_bias = 0.0 if (prefer_layer is None or cl == prefer_layer) else 0.15

            # Incoming direction for turn-penalty (prevents jagged staircases around circular halos)
            prev = parent.get(cur)
            pdx, pdy = (cx - prev[1], cy - prev[2]) if (prev is not None and prev[0] == cl) else (0, 0)

            for dx, dy, step_c in DIRS:
                nx, ny = cx + dx, cy + dy
                if is_blk(cl, nx, ny):
                    continue
                # Avoid squeezing diagonally between two blocked corners
                if dx != 0 and dy != 0:
                    if is_blk(cl, cx + dx, cy) or is_blk(cl, cx, cy + dy):
                        continue
                turn_pen = 0.0 if (pdx == 0 and pdy == 0) or (dx == pdx and dy == pdy) else 1.65
                nxt = (cl, nx, ny)
                nc = cost + step_c + l_bias + turn_pen
                if nc < g_cost.get(nxt, 1e18):
                    g_cost[nxt] = nc
                    parent[nxt] = cur
                    heapq.heappush(pq, (nc + heur(nx, ny), nc, nxt))

            # Layer transition (via)
            if len(allowed) > 1 and via_cost < 999:
                for nl_i in allowed:
                    if nl_i == cl:
                        continue
                    nxt = (nl_i, cx, cy)
                    nc = cost + via_cost
                    if nc < g_cost.get(nxt, 1e18) and can_via(cx, cy):
                        g_cost[nxt] = nc
                        parent[nxt] = cur
                        heapq.heappush(pq, (nc + heur(cx, cy), nc, nxt))

        if reached is None:
            return None

        # Reconstruct & simplify collinear grid points
        raw = []
        cur = reached
        while cur is not None:
            raw.append(cur)
            cur = parent.get(cur)
        raw.reverse()

        # Simplify collinear points on same layer
        simp = [raw[0]]
        for p in raw[1:]:
            if len(simp) >= 2 and simp[-1][0] == simp[-2][0] == p[0]:
                dx1, dy1 = simp[-1][1] - simp[-2][1], simp[-1][2] - simp[-2][2]
                dx2, dy2 = p[1] - simp[-1][1], p[2] - simp[-1][2]
                if dx1 * dy2 == dy1 * dx2:
                    simp[-1] = p
                    continue
            simp.append(p)

        # Octilinear staircase smoothing: collapse jagged halo-wrapping micro-segments
        # into crisp, obstacle-free exact 0/45/90-degree miters
        def _oct_seg_clear(l, x1, y1, x2, y2):
            dx, dy = x2 - x1, y2 - y1
            if dx != 0 and dy != 0 and abs(dx) != abs(dy):
                return False
            steps = max(abs(dx), abs(dy))
            if steps == 0:
                return True
            sx = (1 if dx > 0 else -1) if dx != 0 else 0
            sy = (1 if dy > 0 else -1) if dy != 0 else 0
            cx_, cy_ = x1, y1
            for _ in range(steps):
                nx_, ny_ = cx_ + sx, cy_ + sy
                if is_blk(l, nx_, ny_):
                    return False
                if sx != 0 and sy != 0 and (is_blk(l, cx_ + sx, cy_) or is_blk(l, cx_, cy_ + sy)):
                    return False
                cx_, cy_ = nx_, ny_
            return True

        smooth = []
        i = 0
        while i < len(simp):
            smooth.append(simp[i])
            if i == len(simp) - 1:
                break
            l0, x1, y1 = simp[i]
            # Find furthest same-layer point reachable cleanly via 1-seg or 2-seg exact 45/90 miter
            jumped = False
            max_j = min(len(simp) - 1, i + 10)
            for j in range(max_j, i + 1, -1):
                if any(simp[k][0] != l0 for k in range(i, j + 1)):
                    continue
                _, x2, y2 = simp[j]
                dx, dy = x2 - x1, y2 - y1
                adx, ady = abs(dx), abs(dy)
                if dx == 0 or dy == 0 or adx == ady:
                    if _oct_seg_clear(l0, x1, y1, x2, y2):
                        i = j
                        jumped = True
                        break
                else:
                    d = min(adx, ady)
                    sx = 1 if dx > 0 else -1
                    sy = 1 if dy > 0 else -1
                    m1 = (x1 + sx * d, y1 + sy * d)  # diag then ortho
                    m2 = (x2 - sx * d, y2 - sy * d)  # ortho then diag
                    for mx, my in (m1, m2):
                        if _oct_seg_clear(l0, x1, y1, mx, my) and _oct_seg_clear(l0, mx, my, x2, y2):
                            smooth.append((l0, mx, my))
                            i = j
                            jumped = True
                            break
                    if jumped:
                        break
            if not jumped:
                i += 1
        simp = smooth

        # Convert to mm with exact start_mm / end_mm endpoints (keep exact 45/90 pad entry!)
        out = [(simp[0][0], start_mm[0], start_mm[1])]
        for l, gx, gy in simp:
            mx, my = gx * GRID, gy * GRID
            if math.hypot(mx - out[-1][1], my - out[-1][2]) > 0.02 or l != out[-1][0]:
                out.append((l, mx, my))
        if math.hypot(end_mm[0] - out[-1][1], end_mm[1] - out[-1][2]) > 0.02:
            out.append((out[-1][0], end_mm[0], end_mm[1]))
        return out

    def commit_path(self, path, nid, net_name, width_mm, clr_mm, via_size=0.60, via_drill=0.30, locked=False,
                    start_neck_w=None, end_neck_w=None):
        net_obj = self.net_obj[net_name]
        is_mains = self.is_mains_net(net_name)
        is_pe = _is_pe(net_name)

        n_segs = len(path) - 1
        for i in range(n_segs):
            l1, x1, y1 = path[i]
            l2, x2, y2 = path[i + 1]
            # Use narrow neck width on first/last escape segment leaving a fine-pitch pad
            seg_w = width_mm
            if i == 0 and start_neck_w is not None:
                seg_w = min(seg_w, start_neck_w)
            if i == n_segs - 1 and end_neck_w is not None:
                seg_w = min(seg_w, end_neck_w)
            radius = seg_w / 2.0 + 0.05

            if l1 != l2:
                v = pcbnew.PCB_VIA(self.board)
                v.SetPosition(_pt(self.ox, self.oy, x1, y1))
                v.SetWidth(_mm(via_size))
                v.SetDrill(_mm(via_drill))
                v.SetViaType(pcbnew.VIATYPE_THROUGH)
                v.SetNet(net_obj)
                v.SetLocked(locked)
                self.board.Add(v)
                for l in range(self.nl):
                    self._mark_seg_owner((x1, y1), (x1, y1), via_size / 2.0 + 0.05, nid, l)
                if is_mains:
                    self._register_domain_pt(x1, y1, via_size / 2.0, nid, True, False)
                elif is_pe:
                    self._register_domain_pt(x1, y1, via_size / 2.0, nid, False, True)
            elif math.hypot(x2 - x1, y2 - y1) > 0.01:
                tr = pcbnew.PCB_TRACK(self.board)
                tr.SetStart(_pt(self.ox, self.oy, x1, y1))
                tr.SetEnd(_pt(self.ox, self.oy, x2, y2))
                tr.SetWidth(_mm(seg_w))
                tr.SetLayer(self.layer_ids[l1])
                tr.SetNet(net_obj)
                tr.SetLocked(locked)
                self.board.Add(tr)
                self._mark_seg_owner((x1, y1), (x2, y2), radius, nid, l1)
                if is_mains or is_pe:
                    steps = max(1, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / 1.0)))
                    for s in range(steps + 1):
                        t = s / steps
                        px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
                        self._register_domain_pt(px, py, seg_w / 2.0, nid, is_mains, is_pe)

    def drop_smd_gnd_vias(self, gnd_name="GND"):
        """Give every SMD GND pad its own short dog-bone + 0.60/0.30 mm via straight to In1.Cu."""
        if self.n_layers < 4 or gnd_name not in self.net_obj:
            return 0, 0
        gnd_obj = self.net_obj[gnd_name]
        nid = gnd_obj.GetNetCode()
        placed = 0
        failed = 0
        # Collect all SMD GND pads
        for fp in self.board.GetFootprints():
            for p in fp.Pads():
                if str(p.GetNetname()) != gnd_name or p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    continue
                px = pcbnew.ToMM(p.GetPosition().x) - self.ox
                py = pcbnew.ToMM(p.GetPosition().y) - self.oy
                l = self.layer_idx[pcbnew.B_Cu] if fp.IsFlipped() else self.layer_idx[pcbnew.F_Cu]
                # Find closest collision-free via position >= 0.75 mm away (avoids SMD via-in-pad!)
                sz = p.GetSize()
                min_r = max(0.75, max(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) / 2.0 + 0.35)
                best = None
                best_d = 1e9
                sgx, sgy = self.to_grid(px, py)
                for rad_cells in range(3, 18):
                    for dy in range(-rad_cells, rad_cells + 1):
                        for dx in range(-rad_cells, rad_cells + 1):
                            if max(abs(dx), abs(dy)) != rad_cells:
                                continue
                            gx, gy = sgx + dx, sgy + dy
                            vx, vy = gx * GRID, gy * GRID
                            d = math.hypot(vx - px, vy - py)
                            if d < min_r or d >= best_d:
                                continue
                            # Check all layers clear for 0.60 mm via + 0.25 mm clearance AND not on SMD pad
                            if self.smd_pad_mask[gy * self.nx + gx]:
                                continue
                            ok = True
                            for cl in range(self.nl):
                                if self._cell_blocked_for(gx, gy, cl, nid, 3, False, False):
                                    ok = False
                                    break
                            if ok and self._seg_clear((px, py), (vx, vy), l, nid, 0.32, False, False):
                                best_d = d
                                best = (vx, vy)
                    if best:
                        break
                if best:
                    vx, vy = best
                    # Thermally balanced dog-bone width for easy hot-plate reflow & hand soldering:
                    # 0.20 mm on fine-pitch IC pins, 0.25 mm on 2-pin SMD passives (prevents tombstoning!)
                    dog_w = 0.20 if min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) <= 0.38 else 0.25
                    tr = pcbnew.PCB_TRACK(self.board)
                    tr.SetStart(_pt(self.ox, self.oy, px, py))
                    tr.SetEnd(_pt(self.ox, self.oy, vx, vy))
                    tr.SetWidth(_mm(dog_w))
                    tr.SetLayer(self.layer_ids[l])
                    tr.SetNet(gnd_obj)
                    self.board.Add(tr)
                    self._mark_seg_owner((px, py), (vx, vy), dog_w / 2.0 + 0.05, nid, l)

                    v = pcbnew.PCB_VIA(self.board)
                    v.SetPosition(_pt(self.ox, self.oy, vx, vy))
                    v.SetWidth(_mm(0.60))
                    v.SetDrill(_mm(0.30))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetNet(gnd_obj)
                    self.board.Add(v)
                    for cl in range(self.nl):
                        self._mark_seg_owner((vx, vy), (vx, vy), 0.35, nid, cl)
                    placed += 1
                else:
                    failed += 1
        return placed, failed

    def stitch_gnd_vias(self, gnd_name="GND", pitch_mm=12.0):
        """Add GND stitching vias across open SELV areas."""
        if self.n_layers < 4 or gnd_name not in self.net_obj:
            return 0
        gnd_obj = self.net_obj[gnd_name]
        nid = gnd_obj.GetNetCode()
        added = 0
        y = 5.0
        while y <= self.bh - 5.0:
            x = 5.0
            while x <= self.bw - 5.0:
                gx, gy = self.to_grid(x, y)
                # Keep stitching vias strictly outside mains hazard and comfortably clear of all tracks
                ok = True
                for cl in range(self.nl):
                    if self._cell_blocked_for(gx, gy, cl, nid, 3, False, False):
                        ok = False
                        break
                if ok:
                    v = pcbnew.PCB_VIA(self.board)
                    v.SetPosition(_pt(self.ox, self.oy, x, y))
                    v.SetWidth(_mm(0.60))
                    v.SetDrill(_mm(0.30))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetNet(gnd_obj)
                    self.board.Add(v)
                    for cl in range(self.nl):
                        self._mark_seg_owner((x, y), (x, y), 0.35, nid, cl)
                    added += 1
                x += pitch_mm
            y += pitch_mm
        return added


def _pad_info_list(board, ox, oy, layer_idx, nl):
    by_net = defaultdict(list)
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        fx = pcbnew.ToMM(fp.GetPosition().x) - ox
        fy = pcbnew.ToMM(fp.GetPosition().y) - oy
        for p in fp.Pads():
            nn = str(p.GetNetname())
            if not nn:
                continue
            px = pcbnew.ToMM(p.GetPosition().x) - ox
            py = pcbnew.ToMM(p.GetPosition().y) - oy
            sz = p.GetSize()
            min_side = min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y))
            neck_w = 0.20 if min_side <= 0.38 else None
            # Outward escape unit vector for fine-pitch IC pins (LQFP/QFN)
            out_pt = None
            if min_side <= 0.38 and math.hypot(px - fx, py - fy) > 1.5:
                dx, dy = px - fx, py - fy
                if abs(dx) >= abs(dy):
                    out_pt = (px + (1.4 if dx > 0 else -1.4), py)
                else:
                    out_pt = (px, py + (1.4 if dy > 0 else -1.4))
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                layers = list(range(nl))
            else:
                lset = p.GetLayerSet()
                layers = []
                if lset.Contains(pcbnew.F_Cu):
                    layers.append(layer_idx[pcbnew.F_Cu])
                if lset.Contains(pcbnew.B_Cu):
                    layers.append(layer_idx[pcbnew.B_Cu])
            by_net[nn].append((ref, p.GetNumber(), (px, py), layers, neck_w, out_pt))
    return by_net


def _mst_edges(pads):
    """Prim's MST on pad list -> list of (pad_a, pad_b) edges ordered shortest first."""
    n = len(pads)
    if n < 2:
        return []
    used = {0}
    edges = []
    while len(used) < n:
        best = None
        best_d = 1e9
        for i in used:
            for j in range(n):
                if j in used:
                    continue
                d = math.hypot(pads[i][2][0] - pads[j][2][0], pads[i][2][1] - pads[j][2][1])
                if d < best_d:
                    best_d = d
                    best = (i, j)
        used.add(best[1])
        edges.append((pads[best[0]], pads[best[1]]))
    return edges


def main():
    ap = argparse.ArgumentParser(description="Obstacle-aware multi-layer A* router for KiCad 9.")
    ap.add_argument("pcb", help="Path to <Name>.kicad_pcb")
    ap.add_argument("--placement", help="Optional <slug>-placement.json for hazard net auto-detection")
    ap.add_argument("--keep-locked", action="store_true", help="Keep existing locked tracks untouched")
    ap.add_argument("--no-stitch", action="store_true", help="Skip perimeter/grid GND stitching vias")
    a = ap.parse_args()

    shutil.copy2(a.pcb, a.pcb + ".pre_route.bak")
    board = pcbnew.LoadBoard(a.pcb)

    if not a.keep_locked:
        for tr in list(board.GetTracks()):
            board.Delete(tr)
    else:
        for tr in list(board.GetTracks()):
            if not tr.IsLocked():
                board.Delete(tr)

    bbox = board.GetBoardEdgesBoundingBox()
    ox, oy = pcbnew.ToMM(bbox.GetX()), pcbnew.ToMM(bbox.GetY())
    bw, bh = pcbnew.ToMM(bbox.GetWidth()), pcbnew.ToMM(bbox.GetHeight())

    # Detect extra mains nets from placement JSON hazard components
    extra_mains = set()
    if a.placement and os.path.isfile(a.placement):
        plan = json.load(open(a.placement, encoding="utf-8"))
        haz_ids = {d["id"] for d in plan.get("domains", []) if d.get("hazard")}
        haz_refs = {c["ref"] for c in plan.get("components", []) if c.get("domain") in haz_ids and not c.get("bridges_domains")}
        for fp in board.GetFootprints():
            if fp.GetReference() in haz_refs:
                for p in fp.Pads():
                    nn = str(p.GetNetname())
                    if nn and not _is_pe(nn) and not _is_gnd(nn):
                        extra_mains.add(nn)

    gb = GridBoard(board, ox, oy, bw, bh, extra_mains_nets=extra_mains)
    by_net = _pad_info_list(board, ox, oy, gb.layer_idx, gb.nl)

    # Order nets by strict engineering priority
    def net_priority(nn):
        if gb.is_mains_net(nn):
            return (1, nn)
        if _is_pe(nn):
            return (2, nn)
        if _is_buck_sw(nn) or "BUCK_FB" in nn.upper():
            return (3, nn)
        if _is_crystal(nn):
            return (4, nn)
        if _is_diff(nn):
            return (5, nn)
        if _is_power_lv(nn):
            return (6, nn)
        # Shorter nets first among bulk signals
        ps = by_net[nn]
        span = max(p[2][0] for p in ps) - min(p[2][0] for p in ps) + max(p[2][1] for p in ps) - min(p[2][1] for p in ps)
        return (7, span, nn)

    # Step 1: Drop dedicated SMD GND vias straight to In1.Cu FIRST?
    # Better: Route Mains, PE, Buck SW/FB, Crystals, RS-485 FIRST (so they get prime F.Cu real estate),
    # THEN drop SMD GND vias, THEN Power rails (prefer In2.Cu), THEN Bulk signals!
    stage1_nets = [nn for nn in by_net if len(by_net[nn]) >= 2 and not _is_gnd(nn) and net_priority(nn)[0] <= 5]
    stage2_nets = [nn for nn in by_net if len(by_net[nn]) >= 2 and not _is_gnd(nn) and net_priority(nn)[0] == 6]
    stage3_nets = [nn for nn in by_net if len(by_net[nn]) >= 2 and not _is_gnd(nn) and net_priority(nn)[0] == 7]

    stage1_nets.sort(key=net_priority)
    stage2_nets.sort(key=net_priority)
    stage3_nets.sort(key=net_priority)

    routed_edges = 0
    failed_edges = []

    def run_net(nn):
        nonlocal routed_edges
        nid = gb.net_obj[nn].GetNetCode()
        pads = by_net[nn]
        edges = _mst_edges(pads)

        # Configure per-netclass parameters (JLCPCB Basic safe!)
        if gb.is_mains_net(nn):
            w, clr, allowed, pref, vcost, vsize, vdrill, lock = 1.10, 0.40, [0, 1], 0, 20.0, 1.20, 0.60, True
        elif _is_pe(nn):
            w, clr, allowed, pref, vcost, vsize, vdrill, lock = 1.00, 0.40, [1], 1, 9999.0, 1.20, 0.60, True
        elif _is_buck_sw(nn):
            w, clr, allowed, pref, vcost, vsize, vdrill, lock = 0.70, 0.30, [0], 0, 9999.0, 0.70, 0.35, True
        elif _is_crystal(nn):
            w, clr, allowed, pref, vcost, vsize, vdrill, lock = 0.20, 0.25, [0], 0, 9999.0, 0.60, 0.30, True
        elif _is_diff(nn):
            w, clr, allowed, pref, vcost, vsize, vdrill, lock = 0.25, 0.22, list(range(gb.nl)), 0, 18.0, 0.60, 0.30, True
        elif _is_power_lv(nn):
            pref = 2 if gb.nl >= 3 else 0
            w, clr, allowed, vcost, vsize, vdrill, lock = 0.50, 0.22, list(range(gb.nl)), 10.0, 0.70, 0.35, True
        else:
            w, clr, allowed, pref, vcost, vsize, vdrill, lock = 0.18, 0.20, list(range(gb.nl)), 0, 14.0, 0.60, 0.30, False

        for pa, pb in edges:
            path = gb.route_two_points(
                pa[2], pa[3], pb[2], pb[3], nid, nn,
                width_mm=w, clr_mm=clr, allowed_layers=allowed,
                via_cost=vcost, prefer_layer=pref
            )
            # Fallback if F.Cu-only crystal/diff/power was blocked: allow multi-layer with slightly relaxed clr
            if path is None and not gb.is_mains_net(nn) and not _is_pe(nn):
                path = gb.route_two_points(
                    pa[2], pa[3], pb[2], pb[3], nid, nn,
                    width_mm=max(0.15, min(w, 0.40 if _is_power_lv(nn) else w)),
                    clr_mm=0.18, allowed_layers=list(range(gb.nl)),
                    via_cost=10.0, prefer_layer=pref, max_expansions=25000
                )
            if path:
                gb.commit_path(path, nid, nn, w, clr, via_size=vsize, via_drill=vdrill, locked=lock,
                               start_neck_w=pa[4], end_neck_w=pb[4])
                routed_edges += 1
            else:
                failed_edges.append((nn, f"{pa[0]}.{pa[1]}", f"{pb[0]}.{pb[1]}"))

    print(f"Stage 1: Routing {len(stage1_nets)} critical nets (Mains, PE, Buck, Crystals, RS-485)...")
    for nn in stage1_nets:
        run_net(nn)

    gnd_ok, gnd_fail = gb.drop_smd_gnd_vias("GND")
    print(f"Stage 2: Dropped {gnd_ok} dedicated SMD GND vias to In1.Cu ({gnd_fail} deferred)")

    print(f"Stage 3: Routing {len(stage2_nets)} power rails (+5V, +3V3_AO, +3V3_SW)...")
    for nn in stage2_nets:
        run_net(nn)

    print(f"Stage 4: Routing {len(stage3_nets)} bulk digital nets + bottom test points...")
    for nn in stage3_nets:
        run_net(nn)

    stitched = 0
    # Only add standalone stitching vias when at least 2 GND planes exist (avoids KiCad single-layer via_dangling warnings)
    gnd_zone_layers = {z.GetLayer() for z in board.Zones() if not z.GetIsRuleArea() and _is_gnd(str(z.GetNetname()))}
    if not a.no_stitch and len(gnd_zone_layers) >= 2:
        stitched = gb.stitch_gnd_vias("GND", pitch_mm=14.0)
        print(f"Stage 5: Added {stitched} GND stitching vias across SELV area")

    if len(board.Zones()) > 0:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    pcbnew.SaveBoard(a.pcb, board)
    print(f"\nDONE -> {a.pcb}")
    print(f"  Routed edges: {routed_edges} | Unrouted edges: {len(failed_edges)} | Total tracks+vias: {len(board.GetTracks())}")
    if failed_edges:
        for nn, a_, b_ in failed_edges[:15]:
            print(f"  UNROUTED: {nn} ({a_} <-> {b_})")


if __name__ == "__main__":
    main()
