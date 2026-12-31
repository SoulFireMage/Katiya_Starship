# Fractal Panes

Layered fractal glass, metal and pearl for Blender, written in Open Shading Language.

Picture a pane of glass with a fractal painted on it, laid over another pane with a
different fractal, laid over another. Up to eight panes, each with its own fractal, scale,
colours and finish, on **one** ordinary surface. Works on flat panels and curved hulls.

![Eight presets](images/gallery.jpg)
![On curved hulls](images/hulls.jpg)

The depth reads best in motion: [parallax.mp4](images/parallax.mp4).

## Start here

**Just look:** open `fractal_panes_showcase.blend` and switch the viewport to Rendered. It
needs no add-on. Play the timeline: the camera slides past, and the depth shows.

**Use it:** in Blender 4.2 or later, *Edit > Preferences > Get Extensions > ⌄ > Install from
Disk*, and choose `dist/fractal_panes-1.0.0.zip`. Then select an object, press **N** in the
viewport, open the **Fractal Panes** tab, and pick a preset.

- **Surprise Me** rolls a whole new stack. **Contrast Colours** spreads the panes' hues apart.
- **+** in the preset row saves your own.
- **Lock** gives every pane the same fractal, each one stepped deeper, smaller, turned and
  re-hued by amounts you set. Change the shared pattern and all of them follow. Unlock, and
  each pane keeps its look but becomes independent.

Every slider is an ordinary node socket, so you can keyframe it or plug a texture into it.
To put the glass over an existing hull material, plug that shader into the Base node's
**Backing** socket and turn up **Use Backing**.

## What is in it

| | |
|---|---|
| Fractals | Mandelbrot, Julia, Burning Ship, Tricorn, Phoenix, Newton, Apollonian, Hyperbolic tiling, Kaleidoscope, Hull Plating, Nebula |
| Bend any of them | Symmetry folds, spiral Twist, noise Flow, Zoom |
| Paint which part | lines, shapes, bands, veil, cut-out, full sheet |
| Finishes | enamel, stained glass, metal leaf, mother of pearl, beetle wing, light; or mix your own |

## How the depth works

There is only one surface. When a view ray reaches it, the shader bends the ray as glass
would (Snell's law) and works out where it would cross a pane at depth *d*:

    spot on pane = spot on surface + sideways travel per unit depth x d

Each pane draws its fractal at its own spot. Deeper panes slide further as you move, which
is exactly the cue your eyes use. A test places real geometry at the same depth and checks
that the two pictures line up to within half a pixel.

Panes also drop shadows on those below, and the glass tints with depth. There are no
caustics and no real refraction bounces, which is why it stays quick.

## Limits worth knowing

- **Cycles only.** EEVEE cannot run OSL. *Bake EEVEE Preview* makes a stand-in with live
  depth but a frozen pattern, no shadows between panes, and only approximate pearl. Bake
  again after edits.
- **GPU:** Cycles runs OSL on NVIDIA cards through OptiX, not CUDA, HIP, Metal or oneAPI. On
  other cards use the CPU.
- **Depth is painted, not modelled.** Edges and silhouettes stay flat, and a pane cannot
  poke out of the surface.
- **Box mapping** has seams where a curved object turns from one side to the next. Use UV
  mapping if they show.
- **Zoom** runs out near 10,000x, where single-precision numbers do.
- **Cost** grows with the number of panes times Iterations, though a pane that is fully
  hidden is skipped. *Shadow* above 0 doubles a pane;
  *Etch* triples it. Two to four panes is the sweet spot, and past five the eye stops
  separating them.
- **First GPU render is slow.** Cycles compiled for about four minutes on the cards tested
  (L4, A10G), once. After that a new or edited stack added no noticeable delay.
- **Eight see-through panes on a GPU:** Cycles gives OSL 1024 bytes per shading point for
  reflections, and drops what does not fit. Four half-transparent enamel-and-pearl panes over
  one spot rendered correctly; eight metal or pearl ones did not. Opaque paint is safe at any
  count, because hidden panes take no room. The CPU has no such limit.
- Pearl colour is thin-film interference worked out at three wavelengths, not a full spectrum.

## For tinkering

    from fractal_panes import core
    stack = core.create("My Glass", {
        "slab": {"Step Depth": 0.2, "Step Scale": 0.7},
        "lock": True,
        "panes": [{"Style": "Hyperbolic", "Power": 7, "Seed": (3, 0, 0), "Finish": "Metal Leaf"}, {}, {}],
    })

| File | |
|---|---|
| `fractal_panes/shaders/` | the OSL: Space (where and which way), Pane, Base, Surface |
| `fractal_panes/core.py` | builds and edits stacks |
| `fractal_panes/preview.py` | the EEVEE stand-in |
| `build_showcase.py` | regenerates the showcase file |
| `tests/` | `test_fractal_panes.py`; for NVIDIA cards, `check_gpu.py` and `diagnose_gpu.py` |

Run the tests with:

    blender -b --factory-startup --python-exit-code 1 --python blender/tests/test_fractal_panes.py

Blender from PyPI (`pip install bpy`) can render saved files, but cannot compile OSL, so make
stacks in ordinary Blender.

Licence: GPL-3.0-or-later, as Blender add-ons must be.
