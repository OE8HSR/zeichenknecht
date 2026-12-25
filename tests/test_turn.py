"""The button "Turn paper": whichever way the paper is put in, the same drawing ends up at the same place on it."""
import numpy as np
from rig import check, difference, finish, folder, make_plan, planned, write_svg

T = folder()
# a drawing without any symmetry, wider than tall
write_svg(T + "/a.svg", '<path fill="none" stroke="#000" d="M20 30H150V90L120 60L20 100ZM30 35h12v9"/>')


def lines(name, **settings):
    """Lines in the plotter (x to the right, y to the front) and the size of the paper as it lies there."""
    m = make_plan(T + "/a.svg", f"{T}/{name}", {"margin": 20, **settings}, T + "/cache.npz")
    w, h = m["settings"]["paper"]
    return planned(f"{T}/{name}", 0), (h, w) if m["turned"] else (w, h), m


def back(p, size, side):
    """Turn a paper that lies with its top edge at this side (0 back, 1 right, 2 front, 3 left) back to upright."""
    w, h = size
    for _ in range(side):
        p, (w, h) = np.column_stack((p[:, 1], w - p[:, 0])), (h, w)
    return p, (w, h)


# the page turns offsets and a fixed orientation together with the drawing, like quarterTurn() in drawing.js
for name, start, paper in (("A4", {}, [210, 297]), ("fixed", {"orient": "portrait"}, [210, 297]),
                           ("own", {"fit": False, "scale": 80}, [210, 297]), ("A3", {}, [297, 420])):
    s = {"paper": paper, "dx": 7, "dy": -4, "rotate": 0, "orient": "auto", **start}
    first, sides = None, []
    for q in range(4):
        got, size, m = lines(f"{name}{q}", **s)
        side = (q + (3 if m["turned"] else 0)) % 4
        sides.append(side)
        got, upright = back(got, size, side)
        first = first or (got, upright)
        worst = max(difference(got, first[0]))
        check(f"{name}, turned by {q * 90}°: same picture on the paper", upright == first[1] and worst < 0.1, f"{worst:.3f} mm")
        s.update(dx=-s["dy"], dy=s["dx"], rotate=(s["rotate"] + 90) % 360,
                 orient={"portrait": "landscape", "landscape": "portrait"}.get(s["orient"], "auto"))
    ways = 2 if name == "A3" else 4
    check(f"{name}: {ways} ways to put the paper in", len(set(sides)) == ways, str(sides))
finish()
