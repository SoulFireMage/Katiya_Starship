# Fractal Panes

Layered fractal glass, metal and pearl for Blender 5, made of ordinary shader nodes.

Picture a pane of glass with a fractal painted on it, laid over another pane with a
different fractal, laid over another. Up to eight panes, each with its own fractal, scale,
colours and finish, on **one** ordinary surface. Works on flat panels and curved hulls, in
EEVEE and in Cycles.

![Eight presets](images/gallery.jpg)
![On curved hulls](images/hulls.jpg)

The depth reads best in motion: [parallax.mp4](images/parallax.mp4).

## Start here

**Just look:** open `fractal_panes_showcase.blend` and switch the viewport to Rendered. It
needs no add-on. Give it a few seconds to start, then orbit, or play the timeline.

**Use it:** in Blender 5.0 or later, *Edit > Preferences > Get Extensions > ⌄ > Install from
Disk*, and choose `dist/fractal_panes-2.1.0.zip`. Then select an object, press **N** in the
viewport, open the **Fractal Panes** tab, and pick a preset. Use Material Preview or
Rendered view; metal and pearl need something around them to reflect.

- **Surprise Me** rolls a whole new stack. **Contrast Colours** spreads the panes' hues apart.
- **+** in the preset row saves your own.
- **Lock** gives every pane the same fractal, each one stepped deeper, smaller, turned and
  re-hued by amounts you set. Change the shared pattern and all of them follow. Unlock, and
  each pane keeps its look but becomes independent.

Every slider is an ordinary node socket, so you can keyframe it.

**On a model that already has materials:** select it, pick the material's slot, and choose
**Lay Over This Material** instead of a new one. The glass goes on a copy and your own shader
shows through; the original is kept. *Beneath the Skin* and *Engraved* are made for this. Tick
*Everywhere It Is Used* in the box at the bottom left to change every object sharing that material.

**On a model that moves:** a rig bends the surface but not the space around it, so the pattern
would slide. **Hold Pattern to Moving Mesh** (under *Glass, Backing and Mapping*) pins it to the
resting shape, using two UV maps of its own. Lay Over does this by itself for rigged meshes.

## What is in it

| | |
|---|---|
| Fractals | Mandelbrot, Julia, Burning Ship, Tricorn, Phoenix, Newton, Apollonian, Hyperbolic tiling, Kaleidoscope, Hull Plating, Nebula |
| Bend any of them | Symmetry folds, spiral Twist, noise Flow, Zoom |
| Paint which part | lines, shapes, bands, veil, cut-out, full sheet |
| Finishes | enamel, stained glass, metal leaf, mother of pearl, beetle wing, light; or mix your own |
| Behind the glass | a solid colour, the scene, or a shader of your own |

Each fractal is also a node group of its own (*FP Julia* and so on: point in; colour value,
line distance and body out), for use in any material.

## How the depth works

There is only one surface. When a view ray reaches it, the material bends the ray as glass
would (Snell's law) and works out where it would cross a pane at depth *d*:

    spot on pane = spot on surface + sideways travel per unit depth x d

Each pane draws its fractal at its own spot. Deeper panes slide further as you move, which
is exactly the cue your eyes use. A test places real geometry at the same depth and checks
that the two pictures line up to within half a pixel.

Panes also darken those below, close to their paint, and the glass tints with depth. There
are no caustics and no real refraction bounces, which is why it stays quick.

## Speed

Measured on an NVIDIA A10G, 960 x 960, 32 samples in EEVEE and 64 in Cycles (CUDA):

| | First time | After that |
|---|---|---|
| EEVEE | 1.5 to 7 s per preset | 0.3 to 0.5 s |
| Cycles | 1 to 5 s | the same |

The two engines agree on overall brightness to within 1%. The showcase, with all eight
presets at once, takes about 20 s to appear the first time in EEVEE.

Dragging a slider is instant. Choosing from a menu, or moving a slider off exactly 0 or 1,
makes EEVEE recompile, which took about 2.5 s for a two-pane stack.

## Limits worth knowing

- **Blender 5.0 or later.** Fractals need loops, and materials only gained those in 5.0.
- **Depth is painted, not modelled.** Edges and silhouettes stay flat, and a pane cannot
  poke out of the surface.
- **Box mapping** has seams where a curved object turns from one side to the next. Use UV
  Map if they show.
- **Zoom has a floor.** Blender's materials work to about seven digits, so every fractal turns to
  steps in the end. Cycles rounds off where each ray lands, and the glass corrects for that: on a
  panel 2 units wide, a view 1/30,000th of its width across is still sharp. EEVEE gives out somewhat sooner.
  *UV Map* and *Moving Mesh* mapping cannot be corrected, so use *Box* or *Flat* for deep zooms.
  A pane's own **Zoom** slider meets the same floor. More samples do not help.
- **Moving the camera in enlarges the top pane most.** Deeper panes really are further away.
- **Iterations** stop at 100. Much past that, Cycles runs out of room and paints the object black.
  Blender 5.0 can also run out with several panes that are both bent (Twist, Flow, Symmetry) and
  etched; 5.3 does not.
- **Iterations and the switches** (Power, Symmetry, Twist, Flow, Pearl) take plain or keyframed
  numbers. Do not plug a texture into them.
- **Edges: Etched** triples the cost of that pane and all panes above it. Best on the top one.
- **Two to four panes** is the sweet spot. Past five the eye stops separating them.
- **Own Shader** is dimmed by the paint and glass above it, but not coloured by them: Blender
  has no node that tints a finished shader.
- **On a CPU** Cycles is several times slower than version 1 was on the heaviest presets,
  because nodes cannot stop a loop early.
- Pearl colour is thin-film interference worked out at three wavelengths, not a full spectrum.

Version 1 was written in Open Shading Language. It is in this repository's history; it looked
the same, but ran only in Cycles, on the CPU or through OptiX after minutes of compiling.
Materials made with it still render, but the panel no longer edits them. Saved presets load.

## For tinkering

    from fractal_panes import core
    stack = core.create("My Glass", {
        "slab": {"Step Depth": 0.2, "Step Scale": 0.7},
        "lock": True,
        "panes": [{"Style": "Hyperbolic", "Power": 7, "Seed": (3, 0, 0), "Finish": "Metal Leaf"}, {}, {}],
    })

| File | |
|---|---|
| `fractal_panes/maths.py` | lets node graphs be written as arithmetic |
| `fractal_panes/fractals.py` | the eleven fractals, a dozen or two lines each; add yours here |
| `fractal_panes/glass.py` | the slab, pane, backing and top surface |
| `fractal_panes/core.py` | builds and edits stacks |
| `build_showcase.py` | regenerates the showcase file |
| `tests/` | `test_fractal_panes.py`, and `check_gpu.py` to time every preset on your own card |

Run the tests with:

    blender -b --factory-startup --python-exit-code 1 --python blender/tests/test_fractal_panes.py

Licence: GPL-3.0-or-later, as Blender add-ons must be.
