# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds and edits fractal pane stacks. No UI in here, so scripts can use it.

A material is a chain of node groups:

    Slab ----(where, which way)----> every pane
    Slab -> Pane 1 -> Pane 2 -> ... -> Pane n -> Base -> Surface -> Material Output

Panes run front to back. Each is told how much light still gets through the panes
above it, adds what its own paint shows, and passes on what is left.

In a locked stack, settings run down a chain of their own:

    Shared Pattern -> Pane 1
          |-> Relay -> Pane 2
                |-> Relay -> Pane 3 ...

Each relay passes the pattern on, moved by one step (deeper, smaller, bluer...).
Animate the Shared Pattern and every pane follows.

Everything is ordinary Blender nodes, so a saved .blend renders, animates and
stays editable on machines without this add-on, on any graphics card.
"""
import json
import math
from pathlib import Path

import bpy
from mathutils import Color

from . import fractals, glass, maths

HERE = Path(__file__).parent
VERSION = 2            # bump when a node group's sockets change; older materials then stop being editable
EDITION = 1            # bump when only the slab's insides change; older files are brought up to date
MAX_PANES = 8
ROLE = "fp_role"       # custom property tagging our nodes

FROM_SLAB = "From the Slab node"      # also marks sockets the user never types into
F, I, V, C, S, B, M = ("NodeSocketFloat", "NodeSocketInt", "NodeSocketVector",
                       "NodeSocketColor", "NodeSocketShader", "NodeSocketBundle",
                       "NodeSocketMenu")
ANGLE, FACTOR = "ANGLE", "FACTOR"

# (panel, socket name, type, default, min, max, subtype, tooltip)
SLAB_IN = [
    ("", "Projection", M, "Box", None, None, None, "Box: from six sides, no UVs needed. UV Map: the active one. Flat: straight down the object's Z. Moving Mesh: sticks to a rigged object, once Hold Pattern has been used on it"),
    ("", "Scale", F, 1.0, 0.001, 1000, None, "Size of the whole stack"),
    ("", "Rotation", F, 0.0, -1000, 1000, ANGLE, "Turn the whole stack"),
    ("", "Shift", V, (0, 0, 0), -1000, 1000, None, "Slide the whole stack across the surface"),
    ("", "IOR", F, 1.45, 1.0, 3.0, None, "Bends the view ray inside the slab. Higher looks shallower; 1 is air"),
    ("", "Glass Tint", C, (0.75, 0.92, 0.95, 1), None, None, None, "Colour the glass gathers with depth"),
    ("", "Density", F, 0.5, 0.0, 20.0, None, "How quickly the glass takes on its tint"),
    ("Lock Steps", "Step Depth", F, 0.12, 0.0, 5.0, None, "In a locked stack, how much deeper each pane is than the last"),
    ("Lock Steps", "Step Scale", F, 0.72, 0.05, 4.0, None, "In a locked stack, size of each pane relative to the last"),
    ("Lock Steps", "Step Rotation", F, 0.0, -1000, 1000, ANGLE, "In a locked stack, turn added per pane"),
    ("Lock Steps", "Step Hue", F, 0.12, -1.0, 1.0, None, "In a locked stack, hue shift added per pane"),
    ("Lock Steps", "Step Phase", F, 0.0, -10, 10, None, "In a locked stack, colour slide added per pane"),
]
SLAB_OUT = [("Light", B), ("Coord", V), ("Ray", V)]

ABOVE = "From the pane above"
CHAIN_IN = [("", "Light", B, None, None, None, None, ABOVE)]
PANE_IN = CHAIN_IN + [
    ("", "Coord", V, (0, 0, 0), None, None, None, FROM_SLAB),
    ("", "Ray", V, (0, 0, 1), None, None, None, FROM_SLAB),
    ("", "Glass Tint", C, (0.75, 0.92, 0.95, 1), None, None, None, FROM_SLAB),
    ("", "Density", F, 0.5, 0.0, 20.0, None, FROM_SLAB),

    ("Pattern", "Style", M, "Julia", None, None, None, "Which fractal"),
    ("Pattern", "Iterations", I, 40, 1, 100, None, "Detail, and the main cost. A plain number only: nothing may be plugged in that varies over the surface"),
    ("Pattern", "Power", F, 2.0, 1.2, 12.0, None, "Exponent, symmetry or growth, depending on the style"),
    ("Pattern", "Seed", V, (-0.8, 0.156, 0), -10, 10, None, "The numbers that give the fractal its character"),
    ("Pattern", "Symmetry", F, 0.0, 0.0, 24.0, None, "Kaleidoscope folds applied before the fractal; 0 is off"),
    ("Pattern", "Twist", F, 0.0, -5.0, 5.0, None, "Wind the pattern into a logarithmic spiral"),
    ("Pattern", "Flow", F, 0.0, 0.0, 5.0, None, "Melt the pattern with noise"),
    ("Pattern", "Zoom", F, 1.0, 0.01, 50000.0, None, "Magnify into the fractal, about Centre"),
    ("Pattern", "Centre", V, (0, 0, 0), -10, 10, None, "The point of the fractal being looked at"),

    ("Placement", "Depth", F, 0.0, 0.0, 20.0, None, "How far below the surface this pane lies"),
    ("Placement", "Scale", F, 1.0, 0.001, 1000.0, None, "Size of the pattern on this pane"),
    ("Placement", "Rotation", F, 0.0, -1000, 1000, ANGLE, "Turn this pane"),
    ("Placement", "Shift", V, (0, 0, 0), -1000, 1000, None, "Slide this pane"),

    ("Colour", "Color A", C, (0.02, 0.10, 0.45, 1), None, None, None, ""),
    ("Colour", "Color B", C, (0.10, 0.75, 0.85, 1), None, None, None, ""),
    ("Colour", "Color C", C, (0.95, 0.85, 0.55, 1), None, None, None, ""),
    ("Colour", "Bands", F, 1.0, 0.0, 50.0, None, "How often the three colours repeat"),
    ("Colour", "Phase", F, 0.0, -1000, 1000, None, "Slide the colours along. Animate it for shimmer"),
    ("Colour", "Hue Shift", F, 0.0, -1.0, 1.0, None, "Rotate all three colours round the wheel"),

    ("Coverage", "Coverage", M, "Lines", None, None, None, "Which part of the fractal is painted"),
    ("Coverage", "Amount", F, 0.3, 0.0, 1.0, FACTOR, "How much is painted"),
    ("Coverage", "Softness", F, 0.2, 0.0, 1.0, FACTOR, "Feather the painted edge"),
    ("Coverage", "Opacity", F, 1.0, 0.0, 1.0, FACTOR, ""),

    ("Finish", "Stain", F, 0.0, 0.0, 1.0, FACTOR, "0 is paint, which hides what is behind. 1 is stained glass, which tints it"),
    ("Finish", "Metallic", F, 0.0, 0.0, 1.0, FACTOR, ""),
    ("Finish", "Pearl", F, 0.0, 0.0, 1.0, FACTOR, "Interference colour that turns with the viewing angle"),
    ("Finish", "Film", F, 420.0, 50.0, 1500.0, None, "Pearl film thickness in nanometres. Thicker gives more, tighter colours"),
    ("Finish", "Glow", F, 0.0, 0.0, 100.0, None, "Light given off"),
    ("Finish", "Roughness", F, 0.25, 0.0, 1.0, FACTOR, ""),
    ("Finish", "Edges", M, "Flat", None, None, None, "Etched gives the pattern raised or cut edges. It triples the cost of this pane and every pane above it, so it is best kept to the top one"),
    ("Finish", "Etch", F, 0.0, -2.0, 2.0, None, "How far Etched edges are raised, or, below zero, cut"),
    ("Finish", "Shadow", F, 0.3, 0.0, 1.0, FACTOR, "Darkens the panes below, close to this one's paint. Costs nothing extra"),
]
PANE_OUT = [("Light", B), ("Color", C), ("Alpha", F), ("Value", F)]

BASE_IN = CHAIN_IN + [
    ("", "Ray", V, (0, 0, 1), None, None, None, FROM_SLAB),
    ("", "Glass Tint", C, (0.75, 0.92, 0.95, 1), None, None, None, FROM_SLAB),
    ("", "Density", F, 0.5, 0.0, 20.0, None, FROM_SLAB),
    ("", "Size", F, 1.0, None, None, None, FROM_SLAB),
    ("", "Color", C, (0.02, 0.03, 0.05, 1), None, None, None, ""),
    ("", "Behind", M, "Solid", None, None, None, "What lies under the glass: a solid colour, the scene behind it, or a shader of your own"),
    ("", "See Through", F, 1.0, 0.0, 1.0, FACTOR, "How clear See-through glass is"),
    ("", "Metallic", F, 0.0, 0.0, 1.0, FACTOR, ""),
    ("", "Roughness", F, 0.3, 0.0, 1.0, FACTOR, ""),
    ("", "Backing", S, None, None, None, None, "Any shader of yours, to lie under the glass"),
    ("", "Use Backing", F, 1.0, 0.0, 1.0, FACTOR, "For Own Shader: 0 is the solid colour, 1 is your shader"),
    ("", "Depth", F, 0.0, 0.0, 20.0, None, "How deep the backing lies. Reset to just under the deepest pane whenever panes are added, moved or locked"),
]
SURFACE_IN = [
    ("", "Stack", S, None, None, None, None, "From the Base node"),
    ("", "Gloss", F, 1.0, 0.0, 1.0, FACTOR, "Reflection off the top of the glass"),
    ("", "Roughness", F, 0.03, 0.0, 1.0, FACTOR, ""),
    ("", "IOR", F, 1.45, 1.0, 3.0, None, ""),
    ("", "Pearl", F, 0.0, 0.0, 1.0, FACTOR, "Interference sheen over everything"),
    ("", "Film", F, 380.0, 50.0, 1500.0, None, "Sheen film thickness in nanometres"),
]

# name, tooltip, labels for (Power, Seed), starting values
STYLES = [
    ("Mandelbrot", "The original; raise Power for more lobes", ("Power", None),
     dict(Power=2, Centre=(-0.6, 0, 0), Scale=0.8, Iterations=40)),
    ("Julia", "Dust, dragons and dendrites, all from two seed numbers", ("Power", "Constant"),
     dict(Power=2, Seed=(-0.8, 0.156, 0), Scale=0.7, Iterations=40)),
    ("Burning Ship", "Masts and rigging. Look near its bow for the fleet", ("Power", None),
     dict(Power=2, Centre=(-1.755, -0.03, 0), Zoom=14, Rotation=math.pi, Iterations=48)),
    ("Tricorn", "Three-cornered cousin of the Mandelbrot", ("Power", None),
     dict(Power=2, Scale=0.6, Iterations=40)),
    ("Phoenix", "Julia with memory: feathered flames", (None, "Constant, Memory"),
     dict(Seed=(0.5667, -0.5, 0), Scale=0.75, Rotation=math.pi / 2, Iterations=40)),
    ("Newton", "Basins of attraction, braided at every border", ("Roots", "Relaxation"),
     dict(Power=3, Seed=(0, 0, 0), Scale=0.6, Iterations=16)),
    ("Apollonian", "Circles packed in circles. Tiles endlessly", (None, "Packing"),
     dict(Seed=(0, 0, 0), Scale=0.6, Iterations=9)),
    ("Hyperbolic", "Regular tiling of the Poincare disc", ("Polygon sides", "Tiles per corner"),
     dict(Power=5, Seed=(4, 0, 0), Scale=0.95, Iterations=14)),
    ("Kaleidoscope", "Fold, turn, enlarge, repeat: snowflakes and lace", ("Growth", "Offset, Offset, Turn"),
     dict(Power=3.0, Seed=(0.4, -0.5, 0.2), Symmetry=6, Scale=1.1, Iterations=5)),
    ("Hull Plating", "Plates split into plates. Tiles endlessly", (None, "Density, Variant"),
     dict(Seed=(0, 0, 0), Scale=0.8, Iterations=5)),
    ("Nebula", "Cloud folded through itself. Tiles endlessly", ("Folding", "Where, Where, Time"),
     dict(Power=1.4, Seed=(0, 0, 0), Scale=0.8, Iterations=6)),
]
STYLE = {row[0]: row for row in STYLES}
COVERAGES = [
    ("Lines", "Only the lines of the design"),
    ("Shapes", "The solid bodies"),
    ("Bands", "Contour stripes; Bands sets how many"),
    ("Veil", "A gradual wash that follows the pattern"),
    ("Cut-out", "Everything except the lines"),
    ("Full Sheet", "The whole pane; use with Stain or low Opacity"),
]
FINISHES = {
    "Enamel": dict(Stain=0, Metallic=0, Pearl=0, Glow=0, Roughness=0.35, Etch=0),
    "Stained Glass": dict(Stain=1, Metallic=0, Pearl=0, Glow=0, Etch=0, Shadow=0),
    "Metal Leaf": dict(Stain=0, Metallic=1, Pearl=0, Glow=0, Roughness=0.22, Etch=0.5),
    "Mother of Pearl": dict(Stain=0, Metallic=0.25, Pearl=1, Glow=0, Roughness=0.28, Etch=0),
    "Beetle Wing": dict(Stain=0, Metallic=1, Pearl=0.9, Film=620, Glow=0, Roughness=0.2, Etch=0),
    "Light": dict(Stain=0, Metallic=0, Pearl=0, Glow=3, Shadow=0, Etch=0),
}

# Locked stacks: each relay copies these unchanged ...
LOCK_COPY = ("Style", "Iterations", "Power", "Seed", "Symmetry", "Twist", "Flow", "Zoom", "Centre", "Shift",
             "Color A", "Color B", "Color C", "Bands", "Coverage", "Amount", "Softness")
# ... and moves these on by one step.
LOCK_STEP = {"Depth": 'ADD', "Scale": 'MULTIPLY', "Rotation": 'ADD', "Hue Shift": 'ADD', "Phase": 'ADD'}
STEP_OF = {"Depth": "Step Depth", "Scale": "Step Scale", "Rotation": "Step Rotation",
           "Hue Shift": "Step Hue", "Phase": "Step Phase"}
_rows = {row[1]: row for row in PANE_IN}
RELAY_IN = [("", *_rows[name][1:]) for name in (*LOCK_COPY, *LOCK_STEP)]
RELAY_IN += [("", step, F, 1.0 if step == "Step Scale" else 0.0, None, None, None, FROM_SLAB)
             for step in STEP_OF.values()]

FRACTAL_IN = [("", "Point", V, (0, 0, 0), None, None, None, ""),
              *(("", *_rows[name][1:]) for name in ("Iterations", "Power", "Seed"))]
FRACTAL_OUT = [("Value", F), ("Line", F), ("Body", F)]
COVER_IN = [*(("", *_rows[name][1:]) for name in ("Coverage", "Amount", "Softness", "Bands", "Phase")),
            *(("", name, F, 0.0, None, None, None, "") for name, _ in FRACTAL_OUT)]


def _relay(i):
    # A menu socket learns its choices from a node it feeds, so show the relay both choosers.
    for role, menu in (("CHOOSER", "Style"), ("COVER", "Coverage")):
        maths.group(ensure_group(role), **{menu: i[menu]})
    sums = {'ADD': lambda a, b: a + b, 'MULTIPLY': lambda a, b: a * b}
    return {name: i[name] for name in LOCK_COPY} | {
        name: sums[how](i[name], i[STEP_OF[name]]) for name, how in LOCK_STEP.items()}


# role -> (group name, builder, inputs, outputs, inputs also passed straight out)
GROUPS = {
    "SLAB": ("FP Slab", glass.slab, SLAB_IN, SLAB_OUT, ("Glass Tint", "Density", "Scale", *STEP_OF.values())),
    "PANE": ("FP Pane", lambda i: glass.pane(i, ensure_group("CHOOSER"), ensure_group("COVER")), PANE_IN, PANE_OUT, ()),
    "BASE": ("FP Base", glass.base, BASE_IN, [("Shader", S)], ()),
    "SURFACE": ("FP Surface", glass.surface, SURFACE_IN, [("Shader", S)], ()),
    "RELAY": ("FP Relay", _relay, RELAY_IN, [(row[1], row[2]) for row in RELAY_IN if not row[1].startswith("Step ")], ()),
    "CHOOSER": ("FP Fractal", lambda i: glass.chooser(i, {row[0]: ensure_group(row[0]) for row in STYLES}),
                [("", *_rows["Style"][1:]), *FRACTAL_IN], FRACTAL_OUT, ()),
    "COVER": ("FP Cover", glass.cover, COVER_IN, [("Paint", F), ("Shade", F)], ()),
}
# Each fractal is a group of its own, usable by itself in any material.
GROUPS |= {name: ("FP " + name, glass.fractal(fractals.DRAW[name]), FRACTAL_IN, FRACTAL_OUT, ())
           for name, *_ in STYLES}


# ------------------------------------------------------------------ groups

def _fill(tree, role):
    """Draw a group's insides, between the sockets it already has."""
    _, build, inputs, _, passed = GROUPS[role]
    tree.nodes.clear()
    with maths.drawing(tree):
        gin = tree.nodes.new("NodeGroupInput")
        given = {row[1]: maths.X(gin.outputs[row[1]]) for row in inputs}
        made = build(given) | {name: given[name] for name in passed}
        gout = tree.nodes.new("NodeGroupOutput")
        for sock, value in made.items():
            maths.plug(gout.inputs[sock], value)
    tree["fp_edition"] = EDITION


def ensure_group(role):
    """Return the node group for a role, building it on first use."""
    name, _, inputs, outputs, passed = GROUPS[role]
    for tree in bpy.data.node_groups:
        if tree.get(ROLE) == role and tree.get("fp_version") == VERSION and not tree.library:
            if role == "SLAB" and tree.get("fp_edition", 0) < EDITION:
                _fill(tree, role)       # every material in the file shares it, so all of them gain
            return tree
    tree = bpy.data.node_groups.new(name, "ShaderNodeTree")
    try:
        panels, menus = {}, {}
        for title, sock, kind, default, low, high, subtype, tip in inputs:
            if title and title not in panels:
                panels[title] = tree.interface.new_panel(title, default_closed=title != "Pattern")
            item = tree.interface.new_socket(sock, description=tip, in_out='INPUT', socket_type=kind,
                                             parent=panels.get(title))
            if subtype:
                item.subtype = subtype
            if low is not None:
                item.min_value, item.max_value = low, high
            if kind == M:
                menus[item] = default       # it has no choices yet; the nodes inside will supply them
            elif default is not None:
                item.default_value = default
            if tip in {FROM_SLAB, ABOVE} or kind == S:
                item.hide_value = True
        kinds = {row[1]: row[2] for row in inputs}
        for sock, kind in (*outputs, *((name, kinds[name]) for name in passed)):
            tree.interface.new_socket(sock, in_out='OUTPUT', socket_type=kind)
        _fill(tree, role)
        for item, default in menus.items():
            item.default_value = default
    except Exception:
        bpy.data.node_groups.remove(tree)
        raise
    tree[ROLE] = role
    tree["fp_version"] = VERSION
    return tree


# ------------------------------------------------------------------- stack

class Stack:
    """A view of one material's pane stack. Holds no state of its own."""

    def __init__(self, material):
        self.material = material
        self.tree = material.node_tree

    @staticmethod
    def find(material):
        """The material's stack, or None if it has none (or it was broken by hand)."""
        if material and material.node_tree:
            stack = Stack(material)
            parts = (stack.surface, stack.slab, stack.base)
            if all(node and node.node_tree and node.node_tree.get("fp_version") == VERSION for node in parts):
                return stack
        return None

    def _role(self, role):
        return next((n for n in self.tree.nodes if n.get(ROLE) == role), None)

    slab = property(lambda self: self._role("SLAB"))
    base = property(lambda self: self._role("BASE"))
    surface = property(lambda self: self._role("SURFACE"))

    @property
    def lead(self):
        """The Shared Pattern node of a locked stack, else None."""
        return next((n for n in self.tree.nodes if n.get(ROLE) == "RELAY" and n.get("fp_lead")), None)

    @property
    def panes(self):
        """Pane nodes from the top down, read off the links themselves."""
        out, node = [], self.base
        while node and node.inputs["Light"].links:
            node = node.inputs["Light"].links[0].from_node
            if node.get(ROLE) != "PANE" or node in out:
                break
            out.append(node)
        return out[::-1]

    # -- wiring

    def _add(self, role, label):
        node = self.tree.nodes.new("ShaderNodeGroup")
        node.node_tree = ensure_group(role)
        node.name = node.label = label
        node.width = 200
        node[ROLE] = role
        return node

    def rewire(self, panes):
        """Chain the panes in the given order, top first, and tidy up."""
        links, slab, base = self.tree.links, self.slab, self.base
        chain = [slab, *panes, base]
        for above, node in zip(chain, chain[1:]):
            links.new(above.outputs["Light"], node.inputs["Light"])     # replaces any older link
        links.new(base.outputs["Shader"], self.surface.inputs["Stack"])
        for node in chain[1:]:
            for sock in ("Coord", "Ray", "Glass Tint", "Density"):
                if sock in node.inputs and not node.inputs[sock].is_linked:
                    links.new(slab.outputs[sock], node.inputs[sock])
        links.new(slab.outputs["Scale"], base.inputs["Size"])
        count = len(panes)
        for i, node in enumerate(panes):
            node.location = (i * 240, 0)
        base.location, slab.location = (count * 240, 0), (-280, -300)
        self.surface.location = ((count + 1) * 240, 0)
        for node in self.tree.nodes:
            if node.bl_idname == "ShaderNodeOutputMaterial":
                node.location = ((count + 2) * 240, 0)
        self.relock()
        self.fit_base()

    def add_pane(self, values=None, index=None, name=None):
        panes = self.panes
        if len(panes) >= MAX_PANES:
            raise ValueError(f"A stack holds at most {MAX_PANES} panes")
        node = self._add("PANE", name or "Pane")
        set_values(node, values or {})
        panes.insert(len(panes) if index is None else index, node)
        self.rewire(panes)
        return node

    def remove_pane(self, node):
        panes = self.panes
        if len(panes) < 2:
            raise ValueError("A stack needs at least one pane")
        locked = self.locked
        self.set_locked(False)      # bakes followers, so a new leader has real values
        panes.remove(node)
        self.tree.nodes.remove(node)
        self.rewire(panes)
        self.set_locked(locked)

    def move_pane(self, node, step):
        """Swap a pane with its neighbour. The two trade depths, so order and depth agree."""
        panes = self.panes
        i = panes.index(node)
        j = i + step
        if not 0 <= j < len(panes):
            return
        locked = self.locked
        self.set_locked(False)
        a, b = panes[i].inputs["Depth"], panes[j].inputs["Depth"]
        a.default_value, b.default_value = b.default_value, a.default_value
        panes[i], panes[j] = panes[j], panes[i]
        self.rewire(panes)
        self.set_locked(locked)

    def show_colour_through(self):
        """EEVEE's quick transparency is colourless. See-through glass needs the blended kind."""
        clear = self.base.inputs["Behind"].default_value == "See-through"
        self.material.surface_render_method = 'BLENDED' if clear else 'DITHERED'

    # -- locking

    @property
    def locked(self):
        return self.lead is not None

    def set_locked(self, on):
        if on == self.locked:
            return
        if on:
            lead = self._add("RELAY", "Shared Pattern")
            lead["fp_lead"] = True
            shared = get_values(self.panes[0])
            set_values(lead, {k: shared[k] for k in (*LOCK_COPY, *LOCK_STEP)})
            self.relock()
        else:
            # Leave every pane looking just as it did, with values of its own.
            values = [self.effective(i) for i in range(len(self.panes))]
            for node in [n for n in self.tree.nodes if n.get(ROLE) == "RELAY"]:
                self.tree.nodes.remove(node)
            for node, vals in zip(self.panes, values):
                set_values(node, vals, reset=False)
        self.fit_base()

    def effective(self, i):
        """What pane i shows, following the relays down if the stack is locked."""
        vals = get_values(self.panes[i])
        if self.locked:
            shared = get_values(self.lead)
            for sock in LOCK_COPY:
                vals[sock] = shared[sock]
            for sock, how in LOCK_STEP.items():
                step = self.slab.inputs[STEP_OF[sock]].default_value
                vals[sock] = _plain(shared[sock] + i * step if how == 'ADD' else shared[sock] * step ** i)
        return vals

    def relock(self):
        """Number the panes, and make the relay chain match their order."""
        links, panes, lead = self.tree.links, self.panes, self.lead
        for i, node in enumerate(panes):
            node.label = f"Pane {i + 1}"
        for node in [n for n in self.tree.nodes if n.get(ROLE) == "RELAY" and n != lead]:
            self.tree.nodes.remove(node)
        if not lead:
            return
        source = lead
        for i, node in enumerate(panes):
            x = node.location.x
            if i:
                relay = self._add("RELAY", f"Relay {i + 1}")
                for sock in (*LOCK_COPY, *LOCK_STEP):
                    links.new(source.outputs[sock], relay.inputs[sock])
                for step in STEP_OF.values():
                    links.new(self.slab.outputs[step], relay.inputs[step])
                source = relay
            source.location = (x, 800)
            for sock in (*LOCK_COPY, *LOCK_STEP):
                links.new(source.outputs[sock], node.inputs[sock])

    def fit_base(self):
        """Put the backing just under the deepest pane."""
        depths = [self.effective(i)["Depth"] for i in range(len(self.panes))]
        if depths:
            self.base.inputs["Depth"].default_value = max(depths) + 0.1

    # -- whole-stack values

    def to_recipe(self):
        recipe = {"slab": get_values(self.slab), "base": get_values(self.base), "surface": get_values(self.surface),
                  "panes": [self.effective(i) for i in range(len(self.panes))]}
        if self.locked:
            recipe["lock"] = True
        return recipe

    def apply_recipe(self, recipe):
        self.set_locked(False)
        for role, node in (("slab", self.slab), ("base", self.base), ("surface", self.surface)):
            set_values(node, recipe.get(role, {}))
        keep = self.panes
        wanted = recipe["panes"][:MAX_PANES]
        while len(keep) > len(wanted):
            self.remove_pane(keep.pop())
        for i, vals in enumerate(wanted):
            if i < len(keep):
                set_values(keep[i], vals)
                keep[i].mute = False
            else:
                self.add_pane(vals)
        self.set_locked(bool(recipe.get("lock")))
        self.fit_base()
        if self.base.inputs["Backing"].is_linked:       # glass laid over a material stays so, whatever the preset
            self.base.inputs["Behind"].default_value = "Own Shader"
        self.show_colour_through()
        if "Depth" in recipe.get("base", {}):
            self.base.inputs["Depth"].default_value = recipe["base"]["Depth"]


def _plain(value):
    if isinstance(value, float):
        return round(value, 6)
    return value if isinstance(value, (int, str)) else tuple(round(x, 6) for x in value)


def get_values(node):
    return {s.name: _plain(s.default_value) for s in node.inputs if not s.hide_value and hasattr(s, "default_value")}


def set_values(node, values, reset=True):
    """Write a dict of socket values. "Finish" may be given to load one of FINISHES."""
    values = dict(values)
    role = node.get(ROLE)
    for sock, table in (("Style", STYLES), ("Coverage", COVERAGES)):
        if isinstance(values.get(sock), int):       # presets saved by version 1 used numbers
            values[sock] = table[values[sock]][0]
    if "Style" in values and reset:
        values = {**STYLE[values["Style"]][3], **values}
    if "Finish" in values:
        values = {**FINISHES[values.pop("Finish")], **values}
    if role == "PANE" and "Etch" in values:
        values.setdefault("Edges", "Etched" if values["Etch"] else "Flat")
    if reset:
        defaults = {row[1]: row[3] for row in GROUPS[role][2] if row[3] is not None}
        values = {**defaults, **values}
    for name, value in values.items():
        sock = node.inputs.get(name)
        if sock is None:
            raise KeyError(f"{GROUPS[role][0]} has no socket called {name!r}")
        if sock.is_linked or sock.hide_value:
            continue
        if sock.type == 'RGBA' and len(value) == 3:
            value = (*value, 1.0)
        sock.default_value = int(value) if sock.type == 'INT' else value


def set_style(node, style):
    """Switch fractal and load numbers that suit it, leaving colour, finish and depth alone."""
    start = {"Seed": (0, 0, 0), "Centre": (0, 0, 0), "Zoom": 1.0, "Symmetry": 0.0, "Rotation": 0.0, **STYLE[style][3]}
    set_values(node, {**start, "Style": style}, reset=False)


def create(name="Fractal Panes", recipe=None):
    """Make a new material holding a pane stack."""
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    try:
        stack = Stack(material)
        for role, label in (("SLAB", "Slab"), ("BASE", "Base"), ("SURFACE", "Surface")):
            stack._add(role, label)
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(stack.surface.outputs["Shader"], out.inputs["Surface"])
        stack.apply_recipe(recipe or {"panes": [{}]})
    except Exception:
        bpy.data.materials.remove(material)
        raise
    return stack


def overlay(material, recipe=None):
    """Copy a material and lay a pane stack over the copy. The original is left as it was."""
    copy = material.copy()
    copy.name = material.name + " + Glass"
    tree = copy.node_tree
    out = tree and tree.get_output_node('ALL')
    if not out or not out.inputs["Surface"].is_linked:
        bpy.data.materials.remove(copy)
        raise ValueError(f"{material.name} has no surface shader to lay glass over")
    try:
        under = out.inputs["Surface"].links[0].from_socket
        loose = [node for node in tree.nodes if not node.parent and node != out]
        right = max(node.location.x + node.width for node in loose)
        for node in loose:
            node.location.x -= right + 700
        stack = Stack(copy)
        for role, label in (("SLAB", "Slab"), ("BASE", "Base"), ("SURFACE", "Surface")):
            stack._add(role, label)
        tree.links.new(under, stack.base.inputs["Backing"])
        tree.links.new(stack.surface.outputs["Shader"], out.inputs["Surface"])
        stack.apply_recipe(recipe or {"panes": [{}]})
    except Exception:
        bpy.data.materials.remove(copy)
        raise
    return stack


def hold(obj):
    """Pin the pattern to a mesh's resting shape, so it rides along with rigs and shape keys.

    Lays the unposed mesh out from six sides, in object units, as two UV maps of its own.
    Maps already on the mesh, and which of them is active, stay as they were.
    """
    mesh = obj.data
    active = mesh.uv_layers.active_index
    render = next((i for i, layer in enumerate(mesh.uv_layers) if layer.active_render), 0)
    missing = [name for name in glass.HELD if name not in mesh.uv_layers]
    if len(mesh.uv_layers) + len(missing) > 8:
        raise ValueError(f"{obj.name} has no room for two more UV maps (Blender allows 8)")
    for name in missing:
        mesh.uv_layers.new(name=name, do_init=False)
    straight, turned = (mesh.uv_layers[name].uv for name in glass.HELD)
    for face in mesh.polygons:
        n = face.normal
        axis = max(range(3), key=lambda k: abs(n[k]))
        for corner in face.loop_indices:
            x, y, z = mesh.vertices[mesh.loops[corner].vertex_index].co
            u, w = ((y if n.x > 0 else -y, z), (-x if n.y > 0 else x, z), (x if n.z > 0 else -x, y))[axis]
            straight[corner].vector, turned[corner].vector = (u, w), (w, u)
    if active >= 0:
        mesh.uv_layers.active_index = active
        mesh.uv_layers[render].active_render = True


def presets():
    """Name -> recipe, for the ones that ship with the add-on."""
    return json.loads((HERE / "presets.json").read_text(encoding="utf-8"))


# ----------------------------------------------------------------- helpers

def contrast(stack):
    """Rotate each pane's palette so neighbours sit well apart on the colour wheel."""
    panes = stack.panes
    if stack.locked:
        stack.slab.inputs["Step Hue"].default_value = 0.5 if len(panes) == 2 else 0.382
        return
    hue = lambda node: Color(node.inputs["Color B"].default_value[:3]).h
    first = hue(panes[0]) + panes[0].inputs["Hue Shift"].default_value
    gap = 0.5 if len(panes) == 2 else 0.382     # golden angle: no two panes ever line up
    for i, node in enumerate(panes[1:], 1):
        node.inputs["Hue Shift"].default_value = (first + i * gap - hue(node) + 0.5) % 1.0 - 0.5


def random_pane(rng, depth=0.0, deepest=False):
    """A pane with taste: the ranges are narrow enough that most results are usable."""
    style = rng.choice([s for s in STYLES if s[0] not in {"Tricorn", "Burning Ship"}])
    name, start = style[0], dict(style[3])
    if name == "Julia":
        start["Seed"] = rng.choice([(-0.8, 0.156, 0), (-0.4, 0.6, 0), (0.285, 0.01, 0), (-0.7269, 0.1889, 0),
                                    (-0.835, -0.2321, 0), (0, -0.8, 0), (-0.1, 0.651, 0)])
    elif name == "Hyperbolic":
        start.update(Power=rng.choice([3, 4, 5, 6, 7]), Seed=(rng.choice([4, 5, 7]), 0, 0))
    elif name == "Newton":
        start["Power"] = rng.choice([3, 4, 5, 6])
    elif name == "Kaleidoscope":
        start.update(Power=rng.uniform(2.6, 3.2), Seed=(rng.uniform(-0.3, 0.5), rng.uniform(-0.7, 0.4), rng.uniform(0, 0.6)),
                     Symmetry=rng.choice([5, 6, 8]))
    elif name in {"Hull Plating", "Nebula"}:
        start["Seed"] = (rng.uniform(-0.4, 0.4), rng.randrange(20), 0)
    linear = name in {"Apollonian", "Hyperbolic", "Kaleidoscope", "Hull Plating"}
    cover = "Full Sheet" if deepest and rng.random() < 0.4 else ("Lines" if linear else "Bands")
    base = rng.random()
    colours = [Color() for _ in range(3)]
    for colour, turn in zip(colours, (0, rng.uniform(0.05, 0.15), rng.uniform(-0.15, -0.05))):
        colour.hsv = ((base + turn) % 1.0, rng.uniform(0.35, 0.9), rng.uniform(0.4, 1.0))
    return {
        **start, "Style": name, "Coverage": cover, "Depth": depth,
        "Amount": rng.uniform(0.01, 0.06) if linear else rng.uniform(0.35, 0.55),
        "Softness": 0.03 if linear else 0.2, "Bands": 1.5 if linear else rng.uniform(2, 5),
        "Rotation": start.get("Rotation", 0.0) + rng.uniform(-0.5, 0.5),
        "Twist": rng.choice([0, 0, 0, rng.uniform(-0.6, 0.6)]),
        "Finish": rng.choice(["Metal Leaf", "Mother of Pearl", "Beetle Wing", "Enamel", "Light"]),
        "Film": rng.uniform(300, 900), "Shadow": 0.5,
        **{f"Color {k}": tuple(c) for k, c in zip("ABC", colours)},
    }


def random_recipe(rng, locked=None):
    count = rng.choice([2, 3, 3, 4])
    locked = rng.random() < 0.5 if locked is None else locked
    gap = rng.uniform(0.12, 0.3)
    dark = Color()
    dark.hsv = (rng.random(), 0.6, 0.02)
    return {
        "slab": {"IOR": rng.uniform(1.15, 1.45), "Step Depth": gap, "Step Scale": rng.uniform(0.55, 0.85),
                 "Step Hue": rng.uniform(-0.3, 0.3), "Step Rotation": rng.uniform(-0.6, 0.6)},
        "base": {"Color": tuple(dark), "Metallic": rng.random()},
        "surface": {"Pearl": rng.choice([0, 0, 0.12])},
        "lock": locked,
        "panes": [random_pane(rng, i * gap, i == count - 1) for i in range(count)],
    }
