# Manual

**English** · [Deutsch](manual.de.md) · [Back to the overview](../README.md)

On the left you go through five steps from top to bottom: **Drawing, Paper, Layers, Set up, Plot**. On a phone they are at the bottom. The switch **Motors** and the red button **Stop** are always at the top.

- [The first plot](#the-first-plot)
- [Drawing](#drawing) · [Paper](#paper) · [Layers](#layers) · [Set up](#set-up) · [Plot](#plot)
- [Several pens](#several-pens)
- [Pause, cancel, stop, motors](#pause-cancel-stop-motors)
- [If something gets in the way](#if-something-gets-in-the-way)
- [Phone and tablet](#phone-and-tablet)

## The first plot

Use scrap paper and stay next to the plotter. Keep a finger on **Stop**.

1. Clear everything out of the way of the carriage. Plug in the power supply of the AxiDraw.
2. **Settings:** choose your model.
3. **Set up:** switch **Motors** off, push the carriage by hand all the way into the back left corner, then press "Carriage is in the corner".
4. Under "Move by hand" choose 10 mm. The right arrow has to move the pen holder to the right, the down arrow to the front, towards you. **If that is not the case, do not plot.**
5. Do **not** insert a pen yet. Press "Raise pen" and "Lower pen". The holder has to go up and down.
6. Press "Lower pen", insert the pen so that it just touches the paper, then reduce "Down" a little. With "Raise pen" it has to come off the paper clearly.
7. "Trace the outline": the raised pen shows where the picture will be.
8. **Plot.**

The example `three-colors.svg` in the folder `examples` is good for a first try.

## Drawing

![Drawing](images/en/drawing.webp)

Choose an SVG file or drop it onto the page. It stays on the Pi until you delete it.

- Only lines are drawn. Filled areas are drawn as an outline.
- Text has to be converted to paths first, in Inkscape with "Path > Object to Path". Zeichenknecht tells you if a file contains text.
- Pictures (photos) inside the SVG cannot be drawn.

On the right you see every path. With ▶ you play the plot as a simulation, the time next to it is the real duration. Move the slider to a point and press "Plot from here" to start in the middle.

## Paper

![Paper](images/en/paper.webp)

Choose the format. You only see formats that fit into your model. The picture shows how the paper goes into the plotter: the red dot is the corner under the pen while the carriage stands in its corner.

**If the paper only fits sideways, for example A3 portrait in an A3 plotter, the top edge goes to the left.** The picture shows that too, Zeichenknecht rotates the drawing by itself.

**With "Turn paper" you put the paper in the way you like.** Each press turns the paper and the drawing together, the drawing keeps its size. The arrow in the picture shows where its top edge goes. Paper that fits into the plotter in one direction only can just be turned around. The button is also next to the drawing and under "Set up".

Below you set the margin, size, position and rotation. "Sort paths" saves travel, "Join gaps" saves pen lifts.

## Layers

![Layers](images/en/layers.webp)

A layer is what one pen draws. Choose the pen for every layer. Layers with the same pen are drawn in one go.

Layers are made in three ways:

- **From the drawing.** Layers from Inkscape are used, otherwise every line color is a layer. If a name begins with a number ("2-gold"), pen 2 is already chosen.
- **Circled by yourself.** "Circle an area", go around the part with the mouse or finger, then "New layer". That also works if the file has only one layer. A line always moves as a whole. The bin on the layer undoes it.
- **Everything together.** One pen draws everything.

You can tap the name and the color on the screen and change them. The eye hides a layer, it is then not plotted.

**1× to 10×** sets how often the layer is drawn. The pen first draws the whole layer and then starts again from the beginning, exactly on top of the first lines. That way the ink can dry a little in between. It helps with thin pens and rough paper. Start with 2×. While plotting you see which round is running, for example "round 2 of 3". Pausing, ending and continuing work in every round.

## Set up

![Set up](images/en/setup.webp)

- **Home position:** the plotter has no limit switches. Push the carriage into the back left corner while the motors are off, then confirm. This is needed after every start and whenever the motors were off.
- **Load the paper**, then "Trace the outline".
- **Pen:** height up and down. Every pen keeps its own values, under "Name, speed, more pens" also its own speed.
- **Move by hand:** 0.1 to 50 mm, also with the arrow keys.
- **Zero point of the paper:** if the paper does not lie exactly in the corner, put the pen on the back left corner of the paper and press "Paper corner is here".

## Plot

![Plot](images/en/plot.webp)

There is one card per pen, in the order in which you should plot. **Careful, Normal, Fast** change the speed. Most of the time is needed for raising and lowering the pen. Try "Fast" on scrap paper first: if the beginnings of lines are missing, increase the time for lowering under "Fine tuning".

While plotting you see the progress, the time left, and what has already been drawn. The speed can be changed at any time. You may close the browser, the plot continues on the Pi.

## Several pens

1. Insert pen 1 and first draw the **zero point**. It is a small cross at the edge of the paper.
2. Plot pen 1. Afterwards the carriage goes to the corner and the motors stay on. **Do not push the carriage.**
3. For the next pen press **Change pen**. Insert it, press **Go to the zero point**, put it exactly on the cross with the arrows (0.1 mm), press **Set to zero**, plot. That is all.
4. After the last pen the motors switch off by themselves. You can change that under "Afterwards".

![Change pen](images/en/change-pen.webp)

**The cross is zero.** Exactly above it the arrows show 0 / 0. The zero point stays as it is unless you set it again, for all pens of this drawing. A new sheet and another drawing start without a correction. If your pens sit in the holder in exactly the same way, just press "Plot without aligning". More than 4 mm next to the cross is not accepted, so a slip cannot move the drawing.

For the next sheet of the same drawing: "New sheet" or "Start over with a new sheet".

## Pause, cancel, stop, motors

| Button | What happens |
|---|---|
| **Pause / Resume** | The pen lifts. You can move by hand and change the pen, then it continues exactly there |
| **Cancel** | The pen lifts, the carriage goes to the corner. You choose: continue later, or start over |
| **Stop** (also the Esc key) | Everything stops at once. The progress stays saved |
| **Motors off** | Possible at any time, also during a plot. Afterwards the plotter does not know where it is: set the home position again before continuing |

After "Cancel" and "Stop" you can choose: **Continue** at the same spot, **From the start**, or **Cancel plot**, which discards the progress of this pen so that you can start it again. The sheet and the zero point stay. The motors keep holding until you switch them off. If nothing moves for an hour, the motors switch off by themselves. You can change the time under "Settings".

## If something gets in the way

- **Power failure:** set the home position again, then "Continue at … %".
- **Browser closed, Wi-Fi gone:** the plot continues.
- **USB cable pulled out:** the plot stops and the progress is saved. Plug it in, set the home position again, continue.
- **Settings or layers changed:** "Continue" is only offered with the settings the plot was started with.
- **Switch the Pi off:** menu **⋯** at the top right, wait until the green LED is steady, then switch off the power.

![Menu](images/en/menu.webp)

## Phone and tablet

Open the same address. The page detects the screen and arranges itself accordingly: on a phone the drawing is at the top and the steps are at the bottom, on a tablet held sideways it looks like on the computer. Buttons are larger for fingers. You can zoom the drawing with two fingers.

For quick access add the page to the home screen: on the iPhone and iPad with "Share > Add to Home Screen", on Android in the browser menu.

You can open the page on several devices at the same time, all of them show the same state.
