"""Reading SVG files: shapes, transformations, styles, broken files."""
import numpy as np
from rig import check, finish, folder

import svgread

T = folder()


def read(body, size='width="200mm" height="200mm" viewBox="0 0 200 200"'):
    with open(T + "/f.svg", "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                f"{size}>{body}</svg>")
    return svgread.read(T + "/f.svg")


def round_error(d):
    return abs(np.hypot(*(d["pts"] - (50, 60)).T) - 20).max()


check("circle", round_error(read('<circle cx="50" cy="60" r="20"/>')) < 0.01)
check("arcs", round_error(read('<path d="M30 60a20 20 0 1 0 40 0a20 20 0 1 0-40 0z"/>')) < 0.01)
d = read('<path d="M30,60a20,20 0 0140,0"/>')
check("arcs without separators", round_error(d) < 0.01 and np.allclose(d["pts"][-1], (70, 60)))
d = read('<g transform="translate(10 5) rotate(90) scale(2)"><line x1="0" y1="0" x2="10" y2="0"/></g>')
check("nested transformations", np.allclose(d["pts"], [(10, 5), (10, 25)], atol=1e-6))
d = read('<defs><path id="a" d="M0 0h10"/></defs><use xlink:href="#a" x="5" y="7" stroke="red"/>')
check("reused shape", np.allclose(d["pts"], [(5, 7), (15, 7)]) and d["colors"] == ["#ff0000"])
d = read('<style>.k{stroke:#0a0;fill:none}</style><path class="k" d="M0 0L5 5"/>'
         '<path style="display:none" d="M0 0L9 9"/><text>x</text>')
check("CSS and hidden shapes", d["colors"] == ["#00aa00"] and len(d["off"]) == 2)
check("warning about text", [w["key"] for w in d["warn"]] == ["svg.text_skipped"], str(d["warn"]))
d = read('<path d="M0 0 C0 10 10 10 10 0 S20 -10 20 0 Q25 10 30 0 T40 0 M5 5 l1 1 2 0"/>')
check("curves and partial paths", len(d["off"]) == 3 and np.allclose(d["pts"][-1], (8, 6)))
d = read('<rect x="1" y="1" width="8" height="8" rx="2"/>', 'width="10cm" viewBox="0 0 10 10"')
check("size in cm", np.allclose(d["pts"].min(0), 10) and np.allclose(d["pts"].max(0), 90))
for bad, reason in (("<svg", "svg.invalid"), ("<html></html>", "svg.not_svg"),
                    ('<svg xmlns="http://www.w3.org/2000/svg"/>', "svg.no_lines"),
                    ('<svg xmlns="http://www.w3.org/2000/svg"><text>x</text></svg>', "svg.only_text")):
    with open(T + "/b.svg", "w") as f:
        f.write(bad)
    try:
        svgread.read(T + "/b.svg")
        got = None
    except svgread.SvgError as e:
        got = e.message["key"]
    check("broken file is explained", got == reason, str(got))
finish()
