"""Compute a plan: SVG -> finished, evenly timed motion commands on the SD card.

Usage: python planner.py <file.svg> <settings.json> <output folder> <cache.npz>
Runs as its own process with low priority, so that a running plot never has to wait.
"""
import json
import math
import os
import struct
import sys
import time
import zlib

import numpy as np

import svgread
from messages import msg

STEPS = 80            # steps per mm (AxiDraw at 1/16 microstepping)
MACHINE = [430.0, 297.0]  # travel in mm if the settings do not name one
TICK_ACC = 0.020      # s, time slice while speeding up and slowing down
TICK_MAX = 0.100      # s, longest single command (sets how fast pause reacts)
TICK_MIN = 0.009      # s, shortest single command (otherwise the buffer in the plotter runs empty)
SIMPLIFY = 0.015      # mm
CUT = 0.03            # mm
OWN = ["#d9362b", "#1f8a4c", "#e08a00", "#8a3ffc", "#111111", "#00838f"]   # colors of layers the user made
EVERYTHING = "#all"    # name of the only layer when one pen draws everything

DEFAULTS = {
    "paper": [297.0, 420.0], "orient": "auto", "margin": 15.0, "fit": True, "scale": 100.0, "center": True,
    "dx": 0.0, "dy": 0.0, "rotate": 0, "clip": True, "layerMode": "auto",
    "sort": True, "join": 0.2, "minLen": 0.0,
    "speed": 50.0, "accel": 200.0, "travelSpeed": 150.0, "travelAccel": 400.0,
    "liftMs": 150, "dropMs": 150,
}


def sideways(w, h, machine):
    """Does the paper lie sideways in the machine? None means it does not fit at all.

    Paper may stick out a few mm (11 x 17 inch in an A3 machine), only lines there are cut off."""
    for spare in (0.5, 3):
        if w <= machine[0] + spare and h <= machine[1] + spare:
            return False
        if h <= machine[0] + spare and w <= machine[1] + spare:
            return True
    return None


def say(stage, pct):
    print(json.dumps({"stage": stage, "pct": pct}), flush=True)


# ---------- Geometry ----------

def simplify(pts, off, tol):
    """Douglas-Peucker for all lines at once (level by level, vectorized)."""
    n = len(pts)
    keep = np.zeros(n, bool)
    keep[off[:-1]] = True
    keep[off[1:] - 1] = True
    a, b = off[:-1].copy(), off[1:] - 1
    while True:
        m = b - a > 1
        a, b = a[m], b[m]
        if not len(a):
            return keep
        cnt = b - a - 1
        first = np.concatenate(([0], np.cumsum(cnt)[:-1]))
        seg = np.repeat(np.arange(len(a)), cnt)
        idx = np.arange(cnt.sum()) - first[seg] + a[seg] + 1
        d = pts[b] - pts[a]
        l2 = (d * d).sum(1)
        p = pts[idx] - pts[a][seg]
        dd = d[seg]
        ll = l2[seg]
        t = np.clip((p * dd).sum(1) / np.where(ll > 0, ll, 1), 0, 1)
        dist = np.hypot(p[:, 0] - t * dd[:, 0], p[:, 1] - t * dd[:, 1])
        mx = np.maximum.reduceat(dist, first)
        hit = np.flatnonzero(dist == mx[seg])
        _, u = np.unique(seg[hit], return_index=True)
        split = idx[hit[u]]
        m = mx > tol
        a, b, split = a[m], b[m], split[m]
        keep[split] = True
        a, b = np.concatenate((a, split)), np.concatenate((split, b))


def take(pts, off, sel):
    """Pick lines by index."""
    n = (off[1:] - off[:-1])[sel]
    new = np.concatenate(([0], np.cumsum(n)))
    if not len(sel):
        return pts[:0], new
    idx = np.arange(new[-1]) - np.repeat(new[:-1], n) + np.repeat(off[:-1][sel], n)
    return pts[idx], new


def clip(pts, off, tags, box):
    """Clip to a rectangle (Liang-Barsky for each segment)."""
    x0, y0, x1, y1 = box
    ok = (pts[:, 0] >= x0 - 1e-6) & (pts[:, 0] <= x1 + 1e-6) & (pts[:, 1] >= y0 - 1e-6) & (pts[:, 1] <= y1 + 1e-6)
    if ok.all():
        return pts, off, tags, False
    allin = np.logical_and.reduceat(ok, off[:-1])
    out, ot, srcs = [], [], []
    for i in range(len(off) - 1):
        p = pts[off[i]:off[i + 1]]
        if allin[i]:
            out.append(p)
            srcs.append(i)
            continue
        cur = None
        pl = p.tolist()
        for (ax, ay), (bx, by) in zip(pl, pl[1:]):
            dx, dy = bx - ax, by - ay
            t0, t1, hit = 0.0, 1.0, True
            for q, r in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
                if q == 0:
                    if r < 0:
                        hit = False
                        break
                elif q < 0:
                    t0 = max(t0, r / q)
                else:
                    t1 = min(t1, r / q)
            if not hit or t0 > t1:
                cur = None
                continue
            if cur is None or t0 > 0:
                cur = [(ax + t0*dx, ay + t0*dy)]
                out.append(cur)
                srcs.append(i)
            cur.append((ax + t1*dx, ay + t1*dy))
            if t1 < 1:
                cur = None
    ot = tags[np.array(srcs, dtype=int)] if srcs else tags[:0]
    if not out:
        return pts[:0], np.array([0]), ot, True
    n = [len(o) for o in out]
    return np.concatenate([np.asarray(o, float) for o in out]), np.concatenate(([0], np.cumsum(n))), ot, True


def order(starts, ends, progress, begin=(0.0, 0.0)):
    """Nearest neighbour, lines may be reversed. Returns the order and the reversal flags."""
    n = len(starts)
    if n < 2:
        return np.arange(n), np.zeros(n, bool)
    P = np.concatenate((starts, ends))
    span = P.max(0) - P.min(0)
    cell = max(0.5, math.sqrt(max(1e-6, float(span[0] * span[1])) / n) * 1.5, float(span.max()) / 1000)
    lo = P.min(0)
    gx = ((P[:, 0] - lo[0]) / cell).astype(int).tolist()
    gy = ((P[:, 1] - lo[1]) / cell).astype(int).tolist()
    grid = {}
    for i, k in enumerate(zip(gx, gy)):
        grid.setdefault(k, set()).add(i)
    px, py = P[:, 0].tolist(), P[:, 1].tolist()
    left = np.ones(2 * n, bool)
    seq, rev = [], []
    x, y = begin
    for step in range(n):
        cx, cy = int((x - lo[0]) // cell), int((y - lo[1]) // cell)
        best, bd = -1, 1e18
        r = 0
        while r <= 6:
            if r == 0:
                cells = ((cx, cy),)
            else:
                cells = [(cx + i, cy + j) for i in range(-r, r + 1) for j in (-r, r)] + \
                        [(cx + i, cy + j) for j in range(-r + 1, r) for i in (-r, r)]
            for c in cells:
                g = grid.get(c)
                if g:
                    for i in g:
                        d = (px[i] - x) ** 2 + (py[i] - y) ** 2
                        if d < bd or d == bd and i < best:
                            best, bd = i, d
            if best >= 0 and bd <= (r * cell) ** 2:
                break
            r += 1
        else:
            if best < 0:
                cand = np.flatnonzero(left)
                q = P[cand]
                best = int(cand[np.argmin((q[:, 0] - x) ** 2 + (q[:, 1] - y) ** 2)])
        k = best % n
        flip = best >= n
        seq.append(k)
        rev.append(flip)
        for i in (k, k + n):
            left[i] = False
            c = (gx[i], gy[i])
            g = grid[c]
            g.discard(i)
            if not g:
                del grid[c]
        o = k if flip else k + n
        x, y = px[o], py[o]
        if step % 4000 == 3999:
            progress(step / n)
    return np.array(seq), np.array(rev)


def arrange(pts, off, seq, rev):
    n = (off[1:] - off[:-1])[seq]
    new = np.concatenate(([0], np.cumsum(n)))
    pos = np.arange(new[-1]) - np.repeat(new[:-1], n)
    r = np.repeat(rev, n)
    a, e = np.repeat(off[:-1][seq], n), np.repeat(off[1:][seq] - 1, n)
    return pts[np.where(r, e - pos, a + pos)], new


# ---------- Motion ----------

def lengths(pts, off):
    d = np.zeros(len(pts))
    d[1:] = np.hypot(*(pts[1:] - pts[:-1]).T)
    d[off[:-1]] = 0
    return d


def profile(pts, off, vmax, acc, corner=0.127):
    """Speed at every point, exact and without a loop."""
    d = lengths(pts, off)
    v2 = np.zeros(len(pts))
    if len(pts) > 2:
        a, b = pts[1:-1] - pts[:-2], pts[2:] - pts[1:-1]
        la, lb = np.hypot(*a.T), np.hypot(*b.T)
        cos = -(a * b).sum(1) / np.maximum(la * lb, 1e-12)
        s = np.sqrt(np.clip((1 - cos) / 2, 0, 1))
        v2[1:-1] = np.where(s > 0.9999, vmax ** 2, acc * corner * s / np.maximum(1 - s, 1e-9))
        # Slow enough at corners that a single command cuts them by CUT at most
        cap = 2 * CUT / (TICK_MIN * np.sqrt(np.maximum(1 - s * s, 1e-12)))
        v2[1:-1] = np.minimum(v2[1:-1], cap ** 2)
    v2 = np.minimum(v2, vmax ** 2)
    v2[off[:-1]] = 0
    v2[off[1:] - 1] = 0
    s = 2 * acc * np.cumsum(d)
    fwd = np.minimum.accumulate(v2 - s) + s
    bwd = np.minimum.accumulate((v2 + s)[::-1])[::-1] - s
    v = np.sqrt(np.clip(np.minimum(fwd, bwd), 0, None))
    v[off[:-1]] = 0
    v[off[1:] - 1] = 0
    return d, v


def slices(pts, off, vmax, acc):
    """Split into motion commands. Returns start points, limits and (ms, dx, dy) in steps."""
    d, v = profile(pts, off, vmax, acc)
    m = d > 1e-9                      # segment ends at point i
    e = np.flatnonzero(m)
    L, v0, v1 = d[e], v[e - 1], v[e]
    vp = np.maximum(np.minimum(vmax, np.sqrt((v0**2 + v1**2) / 2 + acc * L)), np.maximum(v0, v1))
    ta, td = (vp - v0) / acc, (vp - v1) / acc
    la, ld = (v0 + vp) / 2 * ta, (v1 + vp) / 2 * td
    lc = np.maximum(0, L - la - ld)
    tc = lc / np.maximum(vp, 1e-9)
    T = np.stack((ta, tc, td), 1).ravel()
    A = np.stack((np.full(len(e), acc), np.zeros(len(e)), np.full(len(e), -acc)), 1).ravel()
    V = np.stack((v0, vp, vp), 1).ravel()
    S = np.stack((np.zeros(len(e)), la, la + lc), 1).ravel()
    tick = np.tile([TICK_ACC, TICK_MAX, TICK_ACC], len(e))
    n = np.ceil(T / tick - 1e-9).astype(np.int64)
    n[T < 1e-7] = 0
    ph = np.repeat(np.arange(len(T)), n)
    first = np.cumsum(n) - n
    k = np.arange(len(ph)) - first[ph] + 1
    tt = T[ph] * k / n[ph]
    sg = ph // 3
    frac = np.clip((S[ph] + V[ph] * tt + A[ph] * tt * tt / 2) / L[sg], 0, 1)
    last = np.concatenate((sg[1:] != sg[:-1], [True])) if len(sg) else np.zeros(0, bool)
    frac[last] = 1.0
    P = pts[e[sg] - 1] + (pts[e[sg]] - pts[e[sg] - 1]) * frac[:, None]
    dt = T[ph] / n[ph]
    pathno = np.searchsorted(off, e[sg], "right") - 1

    # merge commands that are too short, the end of a line always stays
    keep, ms = [], []
    np_ = len(off) - 1
    cnt = np.zeros(np_, np.int64)
    tl, pl = dt.tolist(), pathno.tolist()
    acc_t, i, N = 0.0, 0, len(tl)
    for i in range(N):
        acc_t += tl[i]
        end = i + 1 == N or pl[i + 1] != pl[i]
        if end or acc_t >= TICK_MIN:
            p = pl[i]
            if end and acc_t < TICK_MIN and cnt[p]:
                acc_t += keep_t
                keep.pop()
                ms.pop()
                cnt[p] -= 1
            keep.append(i)
            ms.append(max(int(TICK_MIN * 1000), round(acc_t * 1000)))
            keep_t = acc_t
            cnt[p] += 1
            acc_t = 0.0
    keep = np.array(keep, np.int64)
    st = np.rint(pts[off[:-1]] * STEPS).astype(np.int32)
    q = np.rint(P[keep] * STEPS).astype(np.int32) if len(keep) else np.zeros((0, 2), np.int32)
    o = np.concatenate(([0], np.cumsum(cnt)))
    prev = np.zeros_like(q)
    if len(q):
        prev[1:] = q[:-1]
        has = np.flatnonzero(cnt)
        prev[o[:-1][has]] = st[has]
    sl = np.zeros((0, 3), np.int16)
    if len(q):
        sl = np.column_stack((np.array(ms, np.int32), q - prev)).astype(np.int16)
    return st, o, sl


def travel_time(dist, v, a):
    dist = np.asarray(dist, float)
    full = v * v / a
    return np.where(dist >= full, dist / v + v / a, 2 * np.sqrt(np.maximum(dist, 0) / a))


# ---------- Steps ----------

def load(svg, cache):
    if os.path.exists(cache):
        try:
            z = np.load(cache, allow_pickle=False)
            info = json.loads(str(z["info"]))
            if "inks" not in info:       # cache of an older version
                raise ValueError
            return {**info, "pts": z["pts"], "off": z["off"], "col": z["col"], "grp": z["grp"]}
        except Exception:
            pass
    d = svgread.read(svg)
    tmp = cache + f".{os.getpid()}.npz"
    np.savez(tmp, pts=d["pts"], off=d["off"], col=d["col"], grp=d["grp"],
             info=json.dumps({k: d[k] for k in ("colors", "groups", "inks", "page", "warn")}))
    os.replace(tmp, cache)
    return d


def place(pts, page, s):
    """Rotate, scale and place on the paper. Works on a copy."""
    W, H = s["paper"]
    a = math.radians(s["rotate"])
    if s["rotate"]:
        c, n = round(math.cos(a), 12), round(math.sin(a), 12)
        x, y = pts[:, 0] - page[0] / 2, pts[:, 1] - page[1] / 2
        q = np.column_stack((c*x - n*y, n*x + c*y))
        pw, ph = abs(c)*page[0] + abs(n)*page[1], abs(n)*page[0] + abs(c)*page[1]
        q += (pw / 2, ph / 2)
    else:
        q = pts.copy()
    lo, hi = q.min(0), q.max(0)
    size = np.maximum(hi - lo, 1e-6)
    if s["fit"]:
        m = s["margin"]
        k = min((W - 2*m) / size[0], (H - 2*m) / size[1])
        if size[0] < 1e-3 or size[1] < 1e-3:
            k = min((W - 2*m), (H - 2*m)) / size.max()
        if k <= 0:
            raise svgread.SvgError("plan.margin_too_big")
    else:
        k = s["scale"] / 100
    q *= k
    move = np.array([W, H]) / 2 - (lo + hi) / 2 * k if s["fit"] or s["center"] else np.zeros(2)
    q += move
    q += (s["dx"], s["dy"])
    # file -> paper: x' = m0*x + m1*y + m2, y' = m3*x + m4*y + m5
    c, n = (round(math.cos(a), 12), round(math.sin(a), 12)) if s["rotate"] else (1.0, 0.0)
    pw, ph = abs(c)*page[0] + abs(n)*page[1], abs(n)*page[0] + abs(c)*page[1]
    if not s["rotate"]:
        pw, ph = page[0], page[1]
    tx = pw / 2 - (c*page[0] - n*page[1]) / 2
    ty = ph / 2 - (n*page[0] + c*page[1]) / 2
    return q, k, [c*k, -n*k, float(tx*k + move[0] + s["dx"]), n*k, c*k, float(ty*k + move[1] + s["dy"])]


def inside(x, y, poly):
    """Which points are inside the polygon? (even-odd rule)"""
    r = np.zeros(len(x), bool)
    x1, y1 = poly[-1]
    for x2, y2 in poly:
        if y1 != y2:
            r ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
        x1, y1 = x2, y2
    return r


def own_layers(d, key, names, shade, src, areas):
    """Move circled lines to layers of their own. A line belongs where its larger part is."""
    pts, off = d["pts"], d["off"].astype(np.int64)
    first = len(names)
    names, shade = list(names), list(shade)
    to = np.full(len(off) - 1, -1)
    if len(pts) < 2:
        return key, names, shade, first
    ln = np.hypot(*np.diff(pts, axis=0).T)
    ln[off[1:-1] - 1] = 0                       # jumps between lines do not count
    ln = np.append(ln, 0.0) + 1e-9
    mid = pts.copy()
    mid[:-1] = (pts[:-1] + pts[1:]) / 2
    mid[off[1:] - 1] = pts[off[1:] - 1]
    whole = np.add.reduceat(ln, off[:-1])
    for a in areas:
        poly = np.array(a["poly"], float)
        lo, hi = poly.min(0), poly.max(0)
        near = np.flatnonzero((mid[:, 0] >= lo[0]) & (mid[:, 0] <= hi[0])
                              & (mid[:, 1] >= lo[1]) & (mid[:, 1] <= hi[1]))
        w = np.zeros(len(pts))
        w[near] = ln[near] * inside(mid[near, 0], mid[near, 1], poly)
        hit = np.add.reduceat(w, off[:-1]) > whole / 2
        if a["to"] and a["to"] not in names[first:]:
            names.append(a["to"])
            shade.append(OWN[(len(names) - first - 1) % len(OWN)])
        to[hit] = names.index(a["to"], first) if a["to"] else -1
    t = to[src]
    return np.where(t >= 0, t, key), names, shade, first


def picture(path, W, H, parts):
    """Small preview picture as PNG. parts: (points, line starts, color) for each layer."""
    k = 220 / max(W, H)
    w, h = max(1, round(W * k)), max(1, round(H * k))
    img = np.full((h, w, 3), 255.0)
    for p, o, col in parts:
        a, b = p[:-1] * k, p[1:] * k
        ln = np.hypot(*(b - a).T)
        ln[o[1:-1] - 1] = -1
        n = np.where(ln < 0, 0, np.ceil(ln * 1.5) + 1).astype(np.int64)
        i = np.repeat(np.arange(len(n)), n)
        t = (np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[i]
        q = a[i] + (b[i] - a[i]) * t[:, None]
        x, y = np.clip(q[:, 0].astype(int), 0, w - 1), np.clip(q[:, 1].astype(int), 0, h - 1)
        ink = np.bincount(y * w + x, weights=(np.maximum(ln, 0) / np.maximum(n, 1))[i], minlength=w * h).reshape(h, w)
        f = (1 - np.exp(-0.75 * ink))[:, :, None]
        rgb = np.array([int(col[j:j + 2], 16) for j in (1, 3, 5)], float)
        img = img * (1 - f) + rgb * f
    raw = np.hstack((np.zeros((h, 1), np.uint8), img.astype(np.uint8).reshape(h, w * 3))).tobytes()
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def main(svg, settings, out, cache):
    t0 = time.time()
    s = {**DEFAULTS, "machine": MACHINE, **json.load(open(settings))}
    machine = s["machine"]
    os.makedirs(out, exist_ok=True)
    say("stage.read", 2)
    d = load(svg, cache)
    warn = list(d["warn"])
    if s["orient"] != "free":
        size = d["pts"].max(0) - d["pts"].min(0)
        wide = bool(size[0] > size[1]) != (s["rotate"] % 180 == 90)
        wide = wide if s["orient"] == "auto" else s["orient"] == "landscape"
        s["paper"] = sorted(s["paper"], reverse=wide)
    W, H = s["paper"]
    say("stage.place", 12)
    pts, k, xf = place(d["pts"], d["page"], s)
    off = d["off"].astype(np.int64)
    src = np.arange(len(off) - 1)
    say("stage.simplify", 16)
    keep = simplify(pts, off, SIMPLIFY)
    c = np.concatenate(([0], np.cumsum(keep)))
    pts, off = pts[keep], c[off]

    # If the paper is too tall for the machine it lies sideways: top edge on the left.
    turned = sideways(W, H, machine)
    if turned is None:
        turned = H > machine[1]
        warn.append(msg("plan.paper_too_big", width=round(machine[0]), height=round(machine[1])))
    m = max(0.0, s["margin"]) if s["clip"] else 0.0
    box = [m, m, W - m, H - m]
    if turned:
        box[3], box[2] = min(box[3], machine[0]), min(box[2], machine[1])
    else:
        box[2], box[3] = min(box[2], machine[0]), min(box[3], machine[1])
    if box[0] >= box[2] or box[1] >= box[3]:
        raise svgread.SvgError("plan.margin_too_big")
    pts, off, src, cut = clip(pts, off, src, box)
    if cut:
        warn.append(msg("plan.clipped"))

    mode = s["layerMode"]
    if mode == "auto":
        # Real Inkscape layers come first, then colors, then plain groups
        ng, nc = len(d["groups"]), len(d["colors"])
        layered = d["inks"] and ng <= 30 and (d["inks"] > 1 or nc == 1)
        mode = "group" if layered or 1 < ng <= 30 and nc == 1 else "color"
    if mode == "group":
        key, names = d["grp"][src], d["groups"]
        shade = [d["colors"][int(np.bincount(d["col"][d["grp"] == i]).argmax())] for i in range(len(names))]
    elif mode == "color":
        key, names, shade = d["col"][src], d["colors"], d["colors"]
    else:
        key, names, shade = np.zeros(len(src), int), [EVERYTHING], [d["colors"][0]]

    first = len(names)
    if s.get("areas"):
        say("stage.layers", 19)
        key, names, shade, first = own_layers(d, key, names, shade, src, s["areas"])

    begin = (W, 0.0) if turned else (0.0, 0.0)      # home corner in paper coordinates
    layers, parts = [], []
    total = max(1, len(pts))
    done = 0
    for li, name in enumerate(names):
        sel = np.flatnonzero(key == li)
        base = 20 + 78 * done / total
        p, o = take(pts, off, sel)
        span = 78 * len(p) / total
        done += len(p)
        if s["minLen"] > 0 and len(o) > 1:
            L = np.add.reduceat(lengths(p, o), o[:-1])
            p, o = take(p, o, np.flatnonzero(L >= s["minLen"]))
        if len(o) < 2:
            layers.append({"id": li, "name": name, "own": li >= first, "color": shade[li], "paths": 0,
                           "seconds": 0, "drawMm": 0, "travelMm": 0})
            continue
        if s["sort"]:
            say("stage.sort", round(base))
            seq, rev = order(p[o[:-1]], p[o[1:] - 1],
                             lambda f: say("stage.sort", round(base + span * 0.5 * f)), begin)
            p, o = arrange(p, o, seq, rev)
        if s["join"] > 0 and len(o) > 2:
            gap = np.hypot(*(p[o[1:-1]] - p[o[1:-1] - 1]).T)
            o = np.concatenate((o[:1], o[1:-1][gap > s["join"]], o[-1:]))
        say("stage.motion", round(base + span * 0.6))
        mp = np.column_stack((p[:, 1], W - p[:, 0])) if turned else p
        st, so, sl = slices(mp, o, float(s["speed"]), float(s["accel"]))
        for nm, arr in (("start", st), ("off", so), ("slices", sl)):
            np.save(os.path.join(out, f"l{li}_{nm}.npy"), arr)
        ends = p[o[1:] - 1]
        hop = np.hypot(*(p[o[:-1]] - np.vstack(([begin], ends[:-1]))).T)
        tt = travel_time(hop, s["travelSpeed"], s["travelAccel"])
        cs = np.concatenate(([0], np.cumsum(sl[:, 0].astype(np.int64)))) / 1000
        draw = cs[so[1:]] - cs[so[:-1]]
        # Preview: simplified more, with start time and drawing time for each line
        kp = simplify(p, o, 0.06)
        cc = np.concatenate(([0], np.cumsum(kp)))
        vp, vo = p[kp], cc[o]
        parts.append((vp, vo, shade[li]))
        pen = (s["liftMs"] + s["dropMs"]) / 1000
        t_start = np.cumsum(tt + pen + draw) - draw - s["liftMs"] / 1000
        head = np.array([len(o) - 1, len(vp)], np.uint32)
        with open(os.path.join(out, f"l{li}.bin"), "wb") as f:
            for arr in (head, vo.astype(np.uint32), t_start.astype(np.float32), draw.astype(np.float32),
                        vp.astype(np.float32)):
                f.write(arr.tobytes())
        lo, hi = mp.min(0), mp.max(0)
        layers.append({"id": li, "name": name, "own": li >= first, "color": shade[li], "paths": len(o) - 1,
                       "commands": len(sl), "seconds": round(float((tt + pen + draw).sum()), 1),
                       "drawMm": round(float(lengths(p, o).sum())), "travelMm": round(float(hop.sum())),
                       "bbox": [float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])]})
    if not any(l["paths"] for l in layers):
        raise svgread.SvgError("plan.nothing_left")
    try:
        picture(os.path.join(out, "thumb.png"), W, H, parts)
    except Exception as e:                      # only decoration, must never prevent the plan
        print("Preview picture:", repr(e), file=sys.stderr)
    meta = {"layers": layers, "count": {"color": len(d["colors"]), "group": len(d["groups"])}, "settings": s,
            "machine": machine, "turned": turned, "scale": round(k * 100, 2), "layerMode": mode, "xf": xf,
            "page": d["page"], "warnings": warn, "computeSeconds": round(time.time() - t0, 1)}
    tmp = os.path.join(out, "meta.tmp")
    with open(tmp, "w") as f:
        json.dump(meta, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, os.path.join(out, "meta.json"))
    say("stage.done", 100)


if __name__ == "__main__":
    try:                       # if memory runs out, give up the planning, never the plot
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("900")
    except OSError:
        pass
    try:
        main(*sys.argv[1:5])
    except svgread.SvgError as e:
        print(json.dumps({"error": e.message}), flush=True)
        sys.exit(2)
    except MemoryError:
        print(json.dumps({"error": msg("plan.out_of_memory")}), flush=True)
        sys.exit(3)
