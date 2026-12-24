# Zeichenknecht

**English** · [Deutsch](README.de.md)

Control an AxiDraw pen plotter from any browser in your home network. Zeichenknecht runs on a Raspberry Pi next to the plotter: upload an SVG file, choose paper and pens, press "Plot", close the browser. The plot continues on the Pi.

The name is German: a *Zeichenknecht* is a "drawing servant". It does the drawing while you do something else.

![Zeichenknecht while plotting](docs/images/en/plotting.webp)

## What it does

- **Several pens and layers.** Layers from Inkscape or the colors of the lines become pens. You can also circle a part of the drawing and give it its own pen. A registration mark helps to align the next pen to 0.1 mm.
- **Everything visible beforehand.** Preview of all paths, simulation with the real duration, and a picture showing how the paper goes into the plotter.
- **Stop and continue.** Pause, change the pen, continue. After a stop or a power failure the plot continues at the same line.
- **Draw a layer several times.** For thin pens and rough paper: the whole layer is drawn, then repeated exactly on top, 1 to 10 times.
- **Computer, tablet and phone.** The page detects the size of the screen and touch operation and arranges itself accordingly. Light and dark.
- **English and German.** Further languages are one text file each.
- **Steady movement.** The motor control is a process of its own with high priority. Uploading or calculating does not disturb a plot.
- **No cloud.** Python and numpy, nothing else. No account, no internet connection needed while running.

| Phone | Tablet, dark |
|---|---|
| <img src="docs/images/en/phone.webp" width="230" alt="Zeichenknecht on a phone"> | <img src="docs/images/tablet-dark.webp" width="560" alt="Zeichenknecht on a tablet in dark mode"> |

## Install on the Raspberry Pi

```bash
git clone https://github.com/OE8HSR/zeichenknecht.git
cd zeichenknecht
./install.sh
```

Then open `http://raspberrypi.local` (or the name you gave your Pi). All steps, starting with an empty SD card: **[Installation](docs/install.md)**. How to use it: **[Manual](docs/manual.md)**.

## Try it without a plotter

On any Mac or Linux computer with Python 3.9 or newer:

```bash
python3 -m venv .venv && .venv/bin/pip install numpy
./demo.sh
```

This starts Zeichenknecht with a simulated AxiDraw at <http://localhost:8000> and loads the example drawings. `./demo.sh 8000 20` runs 20 times as fast.

## Please read before you use it

- **There is no login.** Everybody in your network can open the page and move the plotter. Use it only in your home network, and never make it reachable from the internet.
- **Tested hardware:** so far one AxiDraw V3/A3 with the standard pen lift on a Raspberry Pi 3.
- **Not tested on real hardware:** all other models and the brushless pen lift. Their travel comes from the manufacturer's data and is tested with a simulated plotter. Please start with scrap paper and without a pen, as described in the [manual](docs/manual.md#the-first-plot).
- The plotter has no limit switches. It only knows where it is because you push the carriage into the corner first.

## How it is built

![Structure](docs/images/en/architecture.svg)

| File | Task |
|---|---|
| `zeichenknecht/web.py` | Web page, uploads, settings. May restart at any time without disturbing the plot |
| `zeichenknecht/planner.py`, `svgread.py` | Turn an SVG file into a finished plan with speeds for every line |
| `zeichenknecht/motor.py` | Talks to the plotter and runs the plan |
| `zeichenknecht/static/` | The page itself, plain JavaScript without a framework |
| `zeichenknecht/static/locales/` | All texts, one file per language |

### Tests

```bash
.venv/bin/pip install -r tests/requirements.txt
.venv/bin/python tests/run.py
```

The tests plot on a simulated controller board and compare the result with the SVG file: exact to 0.12 mm, also after pauses, crashes and power failures, for every model. On GitHub, Zeichenknecht is also really installed on Ubuntu and Debian.

### Another language

1. Copy `zeichenknecht/static/locales/en.json`, for example to `fr.json`, and translate the texts.
2. Add `fr` to `LANGUAGES` in `zeichenknecht/config.py` and `fr: "fr-FR"` to `LANGUAGE_TAG` in `zeichenknecht/static/core.js`.
3. Add `"language.fr": "Français"` to all language files.
4. `tests/run.py texts` tells you if something is missing.

## Other programs

[saxi](https://github.com/nornagon/saxi) is another good way to run an AxiDraw from the browser. If it is installed, Zeichenknecht can hand the plotter over to it from the menu, see [installation](docs/install.md#saxi-as-a-second-program).

## Notes

- **Written with AI.** The program, the tests and the instructions were written with an AI (Claude by Anthropic). There may be mistakes that nobody has noticed yet.
- **At your own risk.** There is no warranty and no liability, for example for damage to the plotter, pens, paper or other things. The details are in the [license](LICENSE).
- **Stay close by.** Do not leave the plotter running unattended, and keep fingers, hair and cables away from the moving arm. In an emergency, pull the plug of the plotter.
- **Not from the manufacturer.** Zeichenknecht is an independent private project. It is not made, checked or supported by the manufacturer of the AxiDraw. AxiDraw is a trademark of its owner. If you have trouble with Zeichenknecht, please do not contact the manufacturer.
- **No promise of support.** This is a hobby project. Error reports are welcome under Issues, but there may not always be an answer or a fix.

## License

[MIT](LICENSE)
