"""Every AxiDraw model: paper is placed correctly and the pen never leaves the machine."""
import numpy as np
from rig import Rig, check, difference, drawn, finish, folder, make_plan, planned, write_svg

import config
import planner

A = config.MODELS["a3"]["size"]
for w, h, machine, want in (
        (297, 420, A, True), (420, 297, A, False), (210, 297, A, False), (279.4, 431.8, A, True),
        (300, 400, A, True), (400, 300, A, False), (240, 300, A, True), (420, 594, A, None),
        (210, 297, [300, 218], True), (297, 420, [300, 218], None), (420, 594, [594, 432], True),
        (594, 841, [864, 594], True), (125, 176, [190, 140], True), (100, 150, [160, 101.6], True)):
    got = planner.sideways(w, h, machine)
    check(f"{w} x {h} in {machine[0]} x {machine[1]}", got is want, str(got))

T = folder()
frame = '<path d="M5 5H95V145H5Z"/><path d="M5 5L95 145M95 5L5 145"/><circle cx="50" cy="75" r="40"/>'
write_svg(T + "/a.svg", f'<g fill="none" stroke="#000">{frame}</g>', 100, 150)
for name, model in config.MODELS.items():
    size, out = model["size"], f"{T}/{name}"
    m = make_plan(T + "/a.svg", out, {"paper": model["paper"], "machine": size, "margin": 5, "speed": 100,
                                      "accel": 1000}, T + "/cache.npz")
    check(f"{name}: start format fits", m["turned"] and not m["warnings"], str(m["warnings"]))
    rig = Rig(T + "/data-" + name, 40, name)
    rig.cmd("home")
    rig.plot(dir=out, file="a", layers=[0])
    trace = rig.ebb()["trace"]
    x = max(difference(planned(out, 0), drawn(trace)))
    check(f"{name}: drawing is exact", x < 0.12, f"{x:.3f} mm")
    rig.cmd("frame", bbox=[0, 0, size[0] + 50, size[1] + 50])
    for _ in range(3):
        rig.cmd("jog", dx=1000, dy=1000)
    s = rig.wait(lambda s: s["state"] == "ready" and s["pos"][0] > 1, 90)
    t = np.array(rig.ebb()["trace"])[:, 1:]
    good = t.min() > -0.31 and t[:, 0].max() < size[0] + 0.31 and t[:, 1].max() < size[1] + 0.31
    check(f"{name}: stays inside {size[0]} x {size[1]}", good, f"{t[:, 0].max():.1f} x {t[:, 1].max():.1f}")
    rig.kill(rig.motor)
    rig.kill(rig.plotter)
finish()
