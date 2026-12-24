"""Creates the example drawings in this folder. Usage: python3 make_examples.py

mountains.svg     A4 landscape with three Inkscape layers, one pen each
three-colors.svg  A4 portrait without layers, the pens follow from the line colors
moon.svg          A3 portrait, one pen, many lines
"""
import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))


def path(points):
    return '<path d="M' + "L".join(f"{x:.2f} {y:.2f}" for x, y in points) + '"/>'


def write(name, width, height, body):
    with open(os.path.join(HERE, name), "w") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" '
                f'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
                f'width="{width}mm" height="{height}mm" viewBox="0 0 {width} {height}">\n{body}\n</svg>\n')


def layer(name, color, paths):
    return (f'<g inkscape:groupmode="layer" inkscape:label="{name}" fill="none" stroke="{color}" '
            'stroke-width="0.4">\n' + "\n".join(paths) + "\n</g>")


def noise(rng, waves):
    """A smooth random curve made of sine waves: [(length, height), ...]."""
    parts = [(2 * math.pi / length, height, rng.uniform(0, 7)) for length, height in waves]
    return lambda x: sum(h * math.sin(k * x + p) for k, h, p in parts)


def mountains():
    rng = random.Random(5)
    left, right, bottom, step = 20, 277, 185, 0.5
    xs = [left + i * step for i in range(int((right - left) / step) + 1)]
    ridges = []
    for base, height in ((92, 1.0), (118, 0.8), (146, 0.55)):
        curve = noise(rng, [(170, 13 * height), (71, 9 * height), (31, 5 * height), (13, 2 * height), (5, 0.6)])
        ridges.append([base + curve(x) for x in xs])

    blue = []
    for i, ridge in enumerate(ridges):
        # the next ridge hides what lies behind it
        front = ridges[i + 1] if i + 1 < len(ridges) else [bottom] * len(xs)
        blue.append(path(zip(xs, ridge)))
        for k in range(1, 40):
            drop, run = k * (1.5 + 0.5 * i) * (1 + k * 0.035), []
            for x, y, limit in zip(xs, ridge, front):
                y2 = y + drop + 0.12 * drop * math.sin(x / 9 + i * 2)
                if y2 < limit - 0.8:
                    run.append((x, y2))
                elif len(run) > 4:
                    blue.append(path(run))
                    run = []
                else:
                    run = []
            if len(run) > 4:
                blue.append(path(run))

    cx, cy, gold = 205, 55, []
    for r in [1.5 * k for k in range(1, 15)]:
        arc = [(cx + r * math.cos(a / 60 * math.pi), cy + r * math.sin(a / 60 * math.pi)) for a in range(121)]
        run = []
        for x, y in arc:
            if y < ridges[0][min(len(xs) - 1, round((x - left) / step))] - 1:
                run.append((x, y))
            elif len(run) > 1:
                gold.append(path(run))
                run = []
        if len(run) > 1:
            gold.append(path(run))

    green = []
    for _ in range(26):
        x = rng.uniform(left + 8, right - 8)
        foot, size = rng.uniform(172, 184), rng.uniform(9, 19)
        green.append(path([(x, foot), (x, foot - size)]))
        for j in range(1, 7):
            y, w = foot - size + j * size / 7.5, j * size / 26
            green.append(path([(x - w, y + w * 0.7), (x, y), (x + w, y + w * 0.7)]))
    write("mountains.svg", 297, 210, "\n".join((
        layer("1-blue", "#1d4fd7", blue), layer("2-gold", "#b88a1b", gold), layer("3-green", "#1f8a4c", green))))


def three_colors():
    body, n = [], 720
    for color, turn, radius in (("#d9362b", 0, 1), ("#1d4fd7", math.pi / 9, 0.86), ("#1f8a4c", math.pi / 4.5, 0.72)):
        for k in range(16):
            r = radius * (14 + 4.6 * k)
            curve = []
            for i in range(n + 1):
                a = 2 * math.pi * i / n
                rr = r * (1 + 0.16 * math.sin(6 * a + turn * 6 + k * 0.09) + 0.03 * math.sin(18 * a))
                curve.append((105 + rr * math.cos(a), 148.5 + rr * math.sin(a)))
            body.append(path(curve).replace("<path", f'<path fill="none" stroke="{color}" stroke-width="0.4"'))
    write("three-colors.svg", 210, 297, "\n".join(body))


def moon():
    """A cratered moon out of horizontal lines, above a calm sea."""
    rng = random.Random(11)
    cx, cy, radius, lines = 148.5, 165, 105, []
    craters = []
    while len(craters) < 46:
        a, d, r = rng.uniform(0, 7), radius * math.sqrt(rng.random()) * 0.93, rng.choice((4, 6, 8, 12, 19))
        x, y = d * math.cos(a), d * math.sin(a)
        if all(math.hypot(x - u, y - v) > (r + w) * 0.85 for u, v, w in craters):
            craters.append((x, y, r))
    y = -radius + 0.8
    while y < radius:
        half, run = math.sqrt(radius ** 2 - y ** 2), []
        for i in range(int(2 * half / 0.6) + 1):
            x = -half + i * 0.6
            z = 0
            for u, v, r in craters:
                q = math.hypot(x - u, y - v) / r
                if q < 1.3:
                    z += r * 0.24 * (math.exp(-((q - 0.95) / 0.16) ** 2) - 0.75 * max(0, 1 - q ** 4))
            edge = min(1, (half - abs(x)) / 6)
            run.append((cx + x, cy + y - z * edge))
        lines.append(path(run))
        y += 1.55
    for k in range(34):
        y, x = 300 + k * 2.6, 24.0
        while x < 270:
            length = rng.uniform(8, 60) * (0.6 + k / 40)
            glow = abs(x + length / 2 - cx) < 60 + k
            if rng.random() < (0.85 if glow else 0.4):
                end = min(273, x + length)
                steps = max(2, int((end - x) / 1.5))
                lines.append(path([(x + (end - x) * i / steps, y + 0.35 * math.sin(i * 0.5 + k)) for i in range(steps + 1)]))
            x += length + rng.uniform(3, 14)
    write("moon.svg", 297, 420, '<g fill="none" stroke="#1d1d1f" stroke-width="0.4">\n' + "\n".join(lines) + "\n</g>")


if __name__ == "__main__":
    mountains()
    three_colors()
    moon()
