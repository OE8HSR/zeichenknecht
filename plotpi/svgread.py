"""Read an SVG: all visible shapes as polylines in millimetres."""
import math
import re
import xml.etree.ElementTree as ET

import numpy as np

from messages import Fault, msg

XLINK = "{http://www.w3.org/1999/xlink}href"
INK = "{http://www.inkscape.org/namespaces/inkscape}"
NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
CMD = re.compile(r"([MmZzLlHhVvCcSsQqTtAa])([^MmZzLlHhVvCcSsQqTtAa]*)")
PX = 25.4 / 96
UNITS = {"": PX, "px": PX, "mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "q": 0.25}
NAMED = {"black": "#000000", "red": "#ff0000", "green": "#008000", "blue": "#0000ff",
         "white": "#ffffff", "yellow": "#ffff00", "cyan": "#00ffff", "magenta": "#ff00ff",
         "orange": "#ffa500", "purple": "#800080", "gray": "#808080", "grey": "#808080",
         "brown": "#a52a2a", "pink": "#ffc0cb", "lime": "#00ff00", "navy": "#000080",
         "teal": "#008080", "maroon": "#800000", "olive": "#808000", "silver": "#c0c0c0",
         "gold": "#ffd700", "violet": "#ee82ee", "darkblue": "#00008b", "darkgreen": "#006400",
         "darkred": "#8b0000", "turquoise": "#40e0d0"}
SKIP = {"defs", "symbol", "clipPath", "mask", "pattern", "marker", "metadata", "title",
        "desc", "style", "script", "linearGradient", "radialGradient", "filter"}
TOL = 0.02  # mm, tolerance when curves are turned into lines
UNGROUPED = "#ungrouped"


class SvgError(Fault):
    pass


def length(s, default=None):
    if s is None:
        return default
    m = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([a-zA-Z%]*)", s)
    if not m or m[2] == "%" or m[2].lower() not in UNITS:
        return default
    return float(m[1]) * UNITS[m[2].lower()]


def user(s, default=0.0):
    """Length in user units (px)."""
    v = length(s)
    return default if v is None else v / PX


def mul(a, b):
    return (a[0]*b[0] + a[2]*b[1], a[1]*b[0] + a[3]*b[1],
            a[0]*b[2] + a[2]*b[3], a[1]*b[2] + a[3]*b[3],
            a[0]*b[4] + a[2]*b[5] + a[4], a[1]*b[4] + a[3]*b[5] + a[5])


def transform(s):
    m = (1, 0, 0, 1, 0, 0)
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        v = [float(x) for x in NUM.findall(args)]
        if name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name == "translate" and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            c, n = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            t = (c, n, -n, c, 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == "skewX" and v:
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY" and v:
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        m = mul(m, t)
    return m


def color(s):
    if not s:
        return None
    s = s.strip().lower()
    if s in ("none", "transparent"):
        return None
    if re.fullmatch(r"#[0-9a-f]{3,4}", s):
        return "#" + "".join(c * 2 for c in s[1:4])
    if re.fullmatch(r"#[0-9a-f]{6}([0-9a-f]{2})?", s):
        return s[:7]
    if s.startswith("rgb"):
        v = re.findall(r"([\d.]+)(%?)", s)[:3]
        if len(v) == 3:
            return "#" + "".join("%02x" % min(255, round(float(a) * (2.55 if p else 1))) for a, p in v)
    return NAMED.get(s, "#000000")


def cubic(out, p0, p1, p2, p3, tol):
    d = max(math.hypot(p0[0]-2*p1[0]+p2[0], p0[1]-2*p1[1]+p2[1]),
            math.hypot(p1[0]-2*p2[0]+p3[0], p1[1]-2*p2[1]+p3[1]))
    n = min(400, max(1, math.ceil(math.sqrt(0.75 * d / tol))))
    for i in range(1, n):
        t = i / n
        u = 1 - t
        a, b, c, e = u*u*u, 3*u*u*t, 3*u*t*t, t*t*t
        out.append((a*p0[0]+b*p1[0]+c*p2[0]+e*p3[0], a*p0[1]+b*p1[1]+c*p2[1]+e*p3[1]))
    out.append(p3)


def arc(out, p0, rx, ry, phi, large, sweep, p1, tol):
    rx, ry = abs(rx), abs(ry)
    if p0 == p1:
        return
    if rx == 0 or ry == 0:
        out.append(p1)
        return
    c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (p0[0]-p1[0])/2, (p0[1]-p1[1])/2
    x, y = c*dx + s*dy, -s*dx + c*dy
    lam = x*x/(rx*rx) + y*y/(ry*ry)
    if lam > 1:
        rx, ry = rx*math.sqrt(lam), ry*math.sqrt(lam)
    den = rx*rx*y*y + ry*ry*x*x
    k = math.sqrt(max(0, (rx*rx*ry*ry - den) / den)) * (-1 if large == sweep else 1)
    cx, cy = k*rx*y/ry, -k*ry*x/rx
    a0 = math.atan2((y-cy)/ry, (x-cx)/rx)
    da = math.atan2((-y-cy)/ry, (-x-cx)/rx) - a0
    if sweep and da < 0:
        da += 2*math.pi
    if not sweep and da > 0:
        da -= 2*math.pi
    mx, my = c*cx - s*cy + (p0[0]+p1[0])/2, s*cx + c*cy + (p0[1]+p1[1])/2
    step = 2*math.acos(max(0.5, 1 - tol/max(rx, ry)))
    n = min(2000, max(2, math.ceil(abs(da)/step)))
    for i in range(1, n):
        a = a0 + da*i/n
        u, v = rx*math.cos(a), ry*math.sin(a)
        out.append((c*u - s*v + mx, s*u + c*v + my))
    out.append(p1)


def arc_args(s):
    """Arc parameters; the two flags may stand without a separator."""
    out, i = [], 0
    s = s.strip()
    while i < len(s):
        if s[i] in " ,\t\r\n":
            i += 1
            continue
        if len(out) % 7 in (3, 4) and s[i] in "01":
            out.append(float(s[i]))
            i += 1
            continue
        m = NUM.match(s, i)
        if not m:
            break
        out.append(float(m[0]))
        i = m.end()
    return out


def path(d, tol):
    subs, cur = [], None
    p = start = (0.0, 0.0)
    prev, ctrl = "", None
    for c, rest in CMD.findall(d):
        up, rel = c.upper(), c.islower()
        if up == "Z":
            if cur and cur[-1] != start:
                cur.append(start)
            p, cur, prev = start, None, "Z"
            continue
        v = arc_args(rest) if up == "A" else [float(x) for x in NUM.findall(rest)]
        need = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7}[up]
        for i in range(0, len(v) - need + 1, need):
            a = v[i:i+need]
            ox, oy = p if rel else (0.0, 0.0)
            if up == "M" and i == 0:
                p = start = (a[0]+ox, a[1]+oy)
                cur = [p]
                subs.append(cur)
                prev = "M"
                continue
            if cur is None:
                cur = [p]
                subs.append(cur)
            if up in "ML":
                q = (a[0]+ox, a[1]+oy)
                cur.append(q)
            elif up == "H":
                q = (a[0]+ox, p[1])
                cur.append(q)
            elif up == "V":
                q = (p[0], a[0]+oy)
                cur.append(q)
            elif up in "CS":
                if up == "S":
                    c1 = (2*p[0]-ctrl[0], 2*p[1]-ctrl[1]) if prev in ("C", "S") else p
                    a = [0, 0] + a
                else:
                    c1 = (a[0]+ox, a[1]+oy)
                ctrl = (a[2]+ox, a[3]+oy)
                q = (a[4]+ox, a[5]+oy)
                cubic(cur, p, c1, ctrl, q, tol)
            elif up in "QT":
                if up == "T":
                    ctrl = (2*p[0]-ctrl[0], 2*p[1]-ctrl[1]) if prev in ("Q", "T") else p
                    q = (a[0]+ox, a[1]+oy)
                else:
                    ctrl = (a[0]+ox, a[1]+oy)
                    q = (a[2]+ox, a[3]+oy)
                cubic(cur, p, (p[0]+2/3*(ctrl[0]-p[0]), p[1]+2/3*(ctrl[1]-p[1])),
                      (q[0]+2/3*(ctrl[0]-q[0]), q[1]+2/3*(ctrl[1]-q[1])), q, tol)
            else:
                q = (a[5]+ox, a[6]+oy)
                arc(cur, p, a[0], a[1], a[2], bool(a[3]), bool(a[4]), q, tol)
            p, prev = q, up
    return [s for s in subs if len(s) > 1]


def tag(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def decl(s):
    return {k.strip(): v.replace("!important", "").strip()
            for k, _, v in (x.partition(":") for x in (s or "").split(";")) if v}


def css(root):
    rules = []
    for e in root.iter():
        if tag(e) == "style" and e.text:
            text = re.sub(r"/\*.*?\*/", "", e.text, flags=re.S)
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
                for s in sel.split(","):
                    rules.append((s.strip(), decl(body)))
    return rules


def matches(sel, t, e):
    if sel in ("*", t):
        return True
    if sel[:1] == "#":
        return sel[1:] == e.get("id")
    name, dot, cl = sel.partition(".")
    return bool(dot) and name in ("", t) and cl in (e.get("class") or "").split()


def read(filename):
    """pts (N,2) in mm, off (M+1), color and group index for each line, page size, warnings."""
    try:
        root = ET.parse(filename).getroot()
    except ET.ParseError as e:
        raise SvgError("svg.invalid", detail=str(e))
    if tag(root) != "svg":
        raise SvgError("svg.not_svg")
    rules = css(root)
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    vb = [float(x) for x in NUM.findall(root.get("viewBox", ""))]
    w, h = length(root.get("width")), length(root.get("height"))
    if len(vb) == 4 and vb[2] > 0 and vb[3] > 0:
        if w is None and h is None:
            w, h = vb[2]*PX, vb[3]*PX
        w = w if w is not None else h*vb[2]/vb[3]
        h = h if h is not None else w*vb[3]/vb[2]
        k = min(w/vb[2], h/vb[3])
        base = (k, 0, 0, k, (w-vb[2]*k)/2 - vb[0]*k, (h-vb[3]*k)/2 - vb[1]*k)
    else:
        w, h = w or 0, h or 0
        base = (PX, 0, 0, PX, 0, 0)

    chunks, cols, grps = [], [], []
    colors, groups, skipped, inks = {}, {}, {}, set()

    def emit(pts, m, st, group):
        a = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
        if len(a) < 2 or not np.isfinite(a).all():
            return
        c = color(st.get("stroke")) or color(st.get("fill", "black"))
        if c is None:
            return
        chunks.append(np.column_stack((a[:, 0]*m[0] + a[:, 1]*m[2] + m[4],
                                       a[:, 0]*m[1] + a[:, 1]*m[3] + m[5])))
        cols.append(colors.setdefault(c, len(colors)))
        grps.append(groups.setdefault(group or UNGROUPED, len(groups)))

    def walk(e, m, st, group, inlayer, depth):
        t = tag(e)
        if not t or t in SKIP or depth > 60:
            return
        st = {k: v for k, v in st.items() if k != "display"}
        for key in ("stroke", "fill", "display", "visibility"):
            if e.get(key):
                st[key] = e.get(key)
        for sel, d in rules:
            if matches(sel, t, e):
                st.update(d)
        if e.get("style"):
            st.update(decl(e.get("style")))
        if st.get("display") == "none":
            return
        if e.get("transform"):
            m = mul(m, transform(e.get("transform")))
        if t in ("g", "a", "svg", "switch"):
            if t == "svg" and depth > 0:
                m = mul(m, (1, 0, 0, 1, user(e.get("x")), user(e.get("y"))))
            if t == "g":
                if e.get(INK + "groupmode") == "layer":
                    group, inlayer = e.get(INK + "label") or e.get("id"), True
                    inks.add(group)
                elif not inlayer and group is None:
                    group = e.get(INK + "label") or e.get("id")
            for c in e:
                walk(c, m, st, group, inlayer, depth + 1)
            return
        if t == "use":
            ref = ids.get((e.get("href") or e.get(XLINK) or "")[1:])
            if ref is not None and ref is not e:
                m = mul(m, (1, 0, 0, 1, user(e.get("x")), user(e.get("y"))))
                for c in (list(ref) if tag(ref) == "symbol" else [ref]):
                    walk(c, m, st, group, inlayer, depth + 1)
            return
        if st.get("visibility") in ("hidden", "collapse"):
            return
        tol = TOL / (math.sqrt(abs(m[0]*m[3] - m[1]*m[2])) or 1.0)
        if t in ("polyline", "polygon"):
            v = np.array(NUM.findall(e.get("points", "")), dtype=np.float64)
            v = v[:len(v)//2*2].reshape(-1, 2)
            if t == "polygon" and len(v):
                v = np.vstack((v, v[:1]))
            emit(v, m, st, group)
        elif t == "path":
            for s in path(e.get("d", ""), tol):
                emit(s, m, st, group)
        elif t == "line":
            emit([(user(e.get("x1")), user(e.get("y1"))), (user(e.get("x2")), user(e.get("y2")))], m, st, group)
        elif t == "rect":
            x, y, rw, rh = (user(e.get(a)) for a in ("x", "y", "width", "height"))
            if rw <= 0 or rh <= 0:
                return
            rx, ry = user(e.get("rx"), None), user(e.get("ry"), None)
            rx = ry if rx is None else rx
            ry = rx if ry is None else ry
            rx, ry = min(rx or 0, rw/2), min(ry or 0, rh/2)
            if rx > 0 and ry > 0:
                pts = [(x+rx, y), (x+rw-rx, y)]
                for q, nxt in (((x+rw, y+ry), (x+rw, y+rh-ry)), ((x+rw-rx, y+rh), (x+rx, y+rh)),
                               ((x, y+rh-ry), (x, y+ry)), ((x+rx, y), None)):
                    arc(pts, pts[-1], rx, ry, 0, False, True, q, tol)
                    if nxt:
                        pts.append(nxt)
            else:
                pts = [(x, y), (x+rw, y), (x+rw, y+rh), (x, y+rh), (x, y)]
            emit(pts, m, st, group)
        elif t in ("circle", "ellipse"):
            rx = user(e.get("r")) if t == "circle" else user(e.get("rx"))
            ry = rx if t == "circle" else user(e.get("ry"))
            if rx <= 0 or ry <= 0:
                return
            cx, cy = user(e.get("cx")), user(e.get("cy"))
            pts = [(cx+rx, cy)]
            arc(pts, pts[0], rx, ry, 0, False, True, (cx-rx, cy), tol)
            arc(pts, pts[-1], rx, ry, 0, False, True, (cx+rx, cy), tol)
            emit(pts, m, st, group)
        elif t in ("text", "image"):
            skipped[t] = skipped.get(t, 0) + 1

    walk(root, base, {}, None, False, 0)
    warn = []
    if skipped.get("text"):
        warn.append(msg("svg.text_skipped", count=skipped["text"]))
    if skipped.get("image"):
        warn.append(msg("svg.images_skipped", count=skipped["image"]))
    if not chunks:
        raise SvgError("svg.only_text" if skipped.get("text") else "svg.no_lines")
    n = np.array([len(c) for c in chunks])
    return {"pts": np.concatenate(chunks), "off": np.concatenate(([0], np.cumsum(n))),
            "col": np.array(cols, np.int32), "grp": np.array(grps, np.int32),
            "colors": list(colors), "groups": list(groups), "inks": len(inks & set(groups)), "page": [w, h],
            "warn": warn}
