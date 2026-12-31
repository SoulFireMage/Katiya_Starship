# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds and edits fractal pane stacks. No UI in here, so scripts can use it.

A material is a chain of node groups:

    Slab ----(where, which way)----> every pane
    Pane 1 -> Pane 2 -> ... -> Pane n -> Base -> Surface -> Material Output

Panes run front to back. Each is told how much light still gets through the panes
above it, adds what its own paint shows, and passes on what is left.

In a locked stack, settings run down a chain of their own:

    Shared Pattern -> Pane 1
          |-> Relay -> Pane 2
                |-> Relay -> Pane 3 ...

Each relay passes the pattern on, moved by one step (deeper, smaller, bluer...).
Animate the Shared Pattern and every pane follows.

Everything lives in ordinary node sockets and links, so a saved .blend renders,
animates and stays editable on machines without this add-on.
"""
import json
import math
from pathlib import Path

import bpy
from mathutils import Color

HERE = Path(__file__).parent
VERSION = 1            # bump when a node group's sockets or shader change
MAX_PANES = 8
ROLE = "fp_role"       # custom property tagging our nodes

FROM_SLAB = "From the Slab node"      # also marks sockets the user never types into
F, I, V, C, S = ("NodeSocketFloat", "NodeSocketInt", "NodeSocketVector",
                 "NodeSocketColor", "NodeSocketShader")
ANGLE, FACTOR = "ANGLE", "FACTOR"

# (panel, socket name, OSL parameter, type, default, min, max, subtype, tooltip)
SLAB_IN = [
    ("", "Projection", "Projection", I, 1, 0, 2, None, "0: UV map. 1: box, from object space. 2: flat, object XY"),
    ("", "Scale", "Scale", F, 1.0, 0.001, 1000, None, "Size of the whole stack"),
    ("", "Rotation", "Rotation", F, 0.0, -1000, 1000, ANGLE, "Turn the whole stack"),
    ("", "Shift", "Shift", V, (0, 0, 0), -1000, 1000, None, "Slide the whole stack across the surface"),
    ("", "IOR", "IOR", F, 1.45, 1.0, 3.0, None, "Bends the view ray inside the slab. Higher looks shallower; 1 is air"),
    ("", "Glass Tint", None, C, (0.75, 0.92, 0.95, 1), None, None, None, "Colour the glass gathers with depth"),
    ("", "Density", None, F, 0.5, 0.0, 20.0, None, "How quickly the glass takes on its tint"),
    ("", "Through", None, C, (1, 1, 1, 1), None, None, None, "From the pane above"),
    ("Lock Steps", "Step Depth", None, F, 0.12, 0.0, 5.0, None, "In a locked stack, how much deeper each pane is than the last"),
    ("Lock Steps", "Step Scale", None, F, 0.72, 0.05, 4.0, None, "In a locked stack, size of each pane relative to the last"),
    ("Lock Steps", "Step Rotation", None, F, 0.0, -1000, 1000, ANGLE, "In a locked stack, turn added per pane"),
    ("Lock Steps", "Step Hue", None, F, 0.12, -1.0, 1.0, None, "In a locked stack, hue shift added per pane"),
    ("Lock Steps", "Step Phase", None, F, 0.0, -10, 10, None, "In a locked stack, colour slide added per pane"),
]
SLAB_OUT = [(name, V, name) for name in ("Coord", "Ray", "AxisU", "AxisV")]

ABOVE = "From the pane above"
CHAIN_IN = [
    ("", "Through", "Through", C, (1, 1, 1, 1), None, None, None, ABOVE),
    ("", "Above", "Above", S, None, None, None, None, ABOVE),
]
PANE_IN = CHAIN_IN + [
    ("", "Coord", "Coord", V, (0, 0, 0), None, None, None, FROM_SLAB),
    ("", "Ray", "Ray", V, (0, 0, 1), None, None, None, FROM_SLAB),
    ("", "AxisU", "AxisU", V, (1, 0, 0), None, None, None, FROM_SLAB),
    ("", "AxisV", "AxisV", V, (0, 1, 0), None, None, None, FROM_SLAB),
    ("", "Glass Tint", "GlassTint", C, (0.75, 0.92, 0.95, 1), None, None, None, FROM_SLAB),
    ("", "Density", "Density", F, 0.5, 0.0, 20.0, None, FROM_SLAB),

    ("Pattern", "Style", "Style", I, 1, 0, 10, None, "Which fractal. The sidebar panel shows them by name"),
    ("Pattern", "Iterations", "Iterations", I, 60, 1, 500, None, "Detail, and the main cost"),
    ("Pattern", "Power", "Power", F, 2.0, 1.2, 12.0, None, "Exponent, symmetry or growth, depending on the style"),
    ("Pattern", "Seed", "Seed", V, (-0.8, 0.156, 0), -10, 10, None, "The numbers that give the fractal its character"),
    ("Pattern", "Symmetry", "Symmetry", F, 0.0, 0.0, 24.0, None, "Kaleidoscope folds applied before the fractal; 0 is off"),
    ("Pattern", "Twist", "Twist", F, 0.0, -5.0, 5.0, None, "Wind the pattern into a logarithmic spiral"),
    ("Pattern", "Flow", "Flow", F, 0.0, 0.0, 5.0, None, "Melt the pattern with noise"),
    ("Pattern", "Zoom", "Zoom", F, 1.0, 0.01, 50000.0, None, "Magnify into the fractal, about Centre"),
    ("Pattern", "Centre", "Centre", V, (0, 0, 0), -10, 10, None, "The point of the fractal being looked at"),

    ("Placement", "Depth", "Depth", F, 0.0, 0.0, 20.0, None, "How far below the surface this pane lies"),
    ("Placement", "Scale", "Scale", F, 1.0, 0.001, 1000.0, None, "Size of the pattern on this pane"),
    ("Placement", "Rotation", "Rotation", F, 0.0, -1000, 1000, ANGLE, "Turn this pane"),
    ("Placement", "Shift", "Shift", V, (0, 0, 0), -1000, 1000, None, "Slide this pane"),

    ("Colour", "Color A", "ColorA", C, (0.02, 0.10, 0.45, 1), None, None, None, ""),
    ("Colour", "Color B", "ColorB", C, (0.10, 0.75, 0.85, 1), None, None, None, ""),
    ("Colour", "Color C", "ColorC", C, (0.95, 0.85, 0.55, 1), None, None, None, ""),
    ("Colour", "Bands", "Bands", F, 1.0, 0.0, 50.0, None, "How often the three colours repeat"),
    ("Colour", "Phase", "Phase", F, 0.0, -1000, 1000, None, "Slide the colours along. Animate it for shimmer"),
    ("Colour", "Hue Shift", "HueShift", F, 0.0, -1.0, 1.0, None, "Rotate all three colours round the wheel"),

    ("Coverage", "Coverage", "Coverage", I, 0, 0, 5, None, "Which part is painted: 0 lines, 1 shapes, 2 bands, 3 veil, 4 all but lines, 5 full sheet"),
    ("Coverage", "Amount", "Amount", F, 0.3, 0.0, 1.0, FACTOR, "How much is painted"),
    ("Coverage", "Softness", "Softness", F, 0.2, 0.0, 1.0, FACTOR, "Feather the painted edge"),
    ("Coverage", "Opacity", "Opacity", F, 1.0, 0.0, 1.0, FACTOR, ""),

    ("Finish", "Stain", "Stain", F, 0.0, 0.0, 1.0, FACTOR, "0 is paint, which hides what is behind. 1 is stained glass, which tints it"),
    ("Finish", "Metallic", "Metallic", F, 0.0, 0.0, 1.0, FACTOR, ""),
    ("Finish", "Pearl", "Pearl", F, 0.0, 0.0, 1.0, FACTOR, "Interference colour that turns with the viewing angle"),
    ("Finish", "Film", "Film", F, 420.0, 50.0, 1500.0, None, "Pearl film thickness in nanometres. Thicker gives more, tighter colours"),
    ("Finish", "Glow", "Glow", F, 0.0, 0.0, 100.0, None, "Light given off"),
    ("Finish", "Roughness", "Roughness", F, 0.25, 0.0, 1.0, FACTOR, ""),
    ("Finish", "Etch", "Etch", F, 0.0, -2.0, 2.0, None, "Raise (or, below zero, cut) the pattern's edges. Triples this pane's cost"),
    ("Finish", "Shadow", "Shadow", F, 0.3, 0.0, 1.0, FACTOR, "Shadow dropped on the panes below. Above 0 doubles this pane's cost"),
]
PANE_OUT = [("Through", C, "ThroughOut"), ("Shader", S, "Shader"), ("Color", C, "Color"),
            ("Alpha", F, "Alpha"), ("Value", F, "Value")]

BASE_IN = CHAIN_IN + [
    ("", "Ray", "Ray", V, (0, 0, 1), None, None, None, FROM_SLAB),
    ("", "Glass Tint", "GlassTint", C, (0.75, 0.92, 0.95, 1), None, None, None, FROM_SLAB),
    ("", "Density", "Density", F, 0.5, 0.0, 20.0, None, FROM_SLAB),
    ("", "Color", "Color", C, (0.02, 0.03, 0.05, 1), None, None, None, ""),
    ("", "See Through", "SeeThrough", F, 0.0, 0.0, 1.0, FACTOR, "0 is a solid backing. 1 is open glass with the scene behind it"),
    ("", "Metallic", "Metallic", F, 0.0, 0.0, 1.0, FACTOR, ""),
    ("", "Roughness", "Roughness", F, 0.3, 0.0, 1.0, FACTOR, ""),
    ("", "Backing", "Backing", S, None, None, None, None, "Any shader of yours, to lie under the glass"),
    ("", "Use Backing", "UseBacking", F, 0.0, 0.0, 1.0, FACTOR, "0 uses the settings here. 1 uses the shader plugged into Backing"),
    ("", "Depth", "Depth", F, 0.0, 0.0, 20.0, None, "How deep the backing lies. Reset to just under the deepest pane whenever panes are added, moved or locked"),
]
SURFACE_IN = [
    ("", "Stack", "Stack", S, None, None, None, None, "From the Base node"),
    ("", "Gloss", "Gloss", F, 1.0, 0.0, 1.0, FACTOR, "Reflection off the top of the glass"),
    ("", "Roughness", "Roughness", F, 0.03, 0.0, 1.0, FACTOR, ""),
    ("", "IOR", "IOR", F, 1.45, 1.0, 3.0, None, ""),
    ("", "Pearl", "Pearl", F, 0.0, 0.0, 1.0, FACTOR, "Interference sheen over everything"),
    ("", "Film", "Film", F, 380.0, 50.0, 1500.0, None, "Sheen film thickness in nanometres"),
]

# id, name, tooltip, labels for (Power, Seed), starting values
STYLES = [
    (0, "Mandelbrot", "The original; raise Power for more lobes", ("Power", None),
     dict(Power=2, Centre=(-0.6, 0, 0), Scale=0.8, Iterations=80)),
    (1, "Julia", "Dust, dragons and dendrites, all from two seed numbers", ("Power", "Constant"),
     dict(Power=2, Seed=(-0.8, 0.156, 0), Scale=0.7, Iterations=80)),
    (2, "Burning Ship", "Masts and rigging. Look near its bow for the fleet", ("Power", None),
     dict(Power=2, Centre=(-1.755, -0.03, 0), Zoom=14, Rotation=math.pi, Iterations=90)),
    (3, "Tricorn", "Three-cornered cousin of the Mandelbrot", ("Power", None),
     dict(Power=2, Scale=0.6, Iterations=80)),
    (4, "Phoenix", "Julia with memory: feathered flames", (None, "Constant, Memory"),
     dict(Seed=(0.5667, -0.5, 0), Scale=0.75, Rotation=math.pi / 2, Iterations=90)),
    (5, "Newton", "Basins of attraction, braided at every border", ("Roots", "Relaxation"),
     dict(Power=3, Seed=(0, 0, 0), Scale=0.6, Iterations=40)),
    (6, "Apollonian", "Circles packed in circles. Tiles endlessly", (None, "Packing"),
     dict(Seed=(0, 0, 0), Scale=0.6, Iterations=9)),
    (7, "Hyperbolic", "Regular tiling of the Poincare disc", ("Polygon sides", "Tiles per corner"),
     dict(Power=5, Seed=(4, 0, 0), Scale=0.95, Iterations=24)),
    (8, "Kaleidoscope", "Fold, turn, enlarge, repeat: snowflakes and lace", ("Growth", "Offset, Offset, Turn"),
     dict(Power=3.0, Seed=(0.4, -0.5, 0.2), Symmetry=6, Scale=1.1, Iterations=5)),
    (9, "Hull Plating", "Plates split into plates. Tiles endlessly", (None, "Density, Variant"),
     dict(Seed=(0, 0, 0), Scale=0.8, Iterations=5)),
    (10, "Nebula", "Cloud folded through itself. Tiles endlessly", ("Folding", "Where, Where, Time"),
     dict(Power=1.4, Seed=(0, 0, 0), Scale=0.8, Iterations=6)),
]
STYLE_ID = {name: i for i, name, *_ in STYLES}
COVERAGES = [
    (0, "Lines", "Only the lines of the design"),
    (1, "Shapes", "The solid bodies"),
    (2, "Bands", "Contour stripes; Bands sets how many"),
    (3, "Veil", "A gradual wash that follows the pattern"),
    (4, "Cut-out", "Everything except the lines"),
    (5, "Full Sheet", "The whole pane; use with Stain or low Opacity"),
]
COVERAGE_ID = {name: i for i, name, _ in COVERAGES}
FINISHES = {
    "Enamel": dict(Stain=0, Metallic=0, Pearl=0, Glow=0, Roughness=0.35, Etch=0),
    "Stained Glass": dict(Stain=1, Metallic=0, Pearl=0, Glow=0, Etch=0, Shadow=0),
    "Metal Leaf": dict(Stain=0, Metallic=1, Pearl=0, Glow=0, Roughness=0.22, Etch=0.5),
    "Mother of Pearl": dict(Stain=0, Metallic=0.25, Pearl=1, Glow=0, Roughness=0.28, Etch=0.25),
    "Beetle Wing": dict(Stain=0, Metallic=1, Pearl=0.9, Film=620, Glow=0, Roughness=0.2, Etch=0.3),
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
RELAY_IN = [("", *_rows[name][1:2], None, *_rows[name][3:]) for name in (*LOCK_COPY, *LOCK_STEP)]
RELAY_IN += [("", step, None, F, 1.0 if step == "Step Scale" else 0.0, None, None, None, FROM_SLAB)
             for step in STEP_OF.values()]

# role -> (group name, shader file or None, inputs, outputs, inputs also passed straight out)
GROUPS = {
    "SLAB": ("FP Slab", "fp_space", SLAB_IN, SLAB_OUT, ("Through", "Glass Tint", "Density", *STEP_OF.values())),
    "PANE": ("FP Pane", "fp_pane", PANE_IN, PANE_OUT, ()),
    "BASE": ("FP Base", "fp_base", BASE_IN, [("Shader", S, "Shader")], ()),
    "SURFACE": ("FP Surface", "fp_surface", SURFACE_IN, [("Shader", S, "Shader")], ()),
    "RELAY": ("FP Relay", None, RELAY_IN, [], (*LOCK_COPY, *LOCK_STEP)),
}


# ------------------------------------------------------------------ groups

class OSLError(RuntimeError):
    pass


def _compile(node):
    try:
        from cycles import osl
    except ImportError as err:
        raise OSLError("Cycles is switched off. Enable 'Cycles Render Engine' in Preferences > Add-ons") from err
    log = []
    ok = osl.update_script_node(node, lambda _level, text: log.append(text))
    if ok is False or not node.outputs:
        raise OSLError("; ".join(log) or "OSL shader did not compile")


def ensure_group(role):
    """Return the node group for a role, building it on first use."""
    name, source, inputs, outputs, relayed = GROUPS[role]
    for tree in bpy.data.node_groups:
        if tree.get(ROLE) == role and tree.get("fp_version") == VERSION and not tree.library:
            return tree
    tree = bpy.data.node_groups.new(name, "ShaderNodeTree")
    try:
        panels = {}
        for title, sock, _, kind, default, low, high, subtype, tip in inputs:
            if title and title not in panels:
                panels[title] = tree.interface.new_panel(title, default_closed=title != "Pattern")
            item = tree.interface.new_socket(sock, description=tip, in_out='INPUT', socket_type=kind,
                                             parent=panels.get(title))
            if subtype:
                item.subtype = subtype
            if low is not None:
                item.min_value, item.max_value = low, high
            if default is not None:
                item.default_value = default
            if tip in {FROM_SLAB, ABOVE} or kind == S:
                item.hide_value = True
        kinds = {row[1]: row[3] for row in inputs}
        for sock, kind in (*(row[:2] for row in outputs), *((name, kinds[name]) for name in relayed)):
            tree.interface.new_socket(sock, in_out='OUTPUT', socket_type=kind)

        gin, gout = tree.nodes.new("NodeGroupInput"), tree.nodes.new("NodeGroupOutput")
        gin.location, gout.location = (-300, 0), (300, 0)
        links = tree.links
        if source:
            text = bpy.data.texts.new(source + ".osl")
            text.write((HERE / "shaders" / (source + ".osl")).read_text(encoding="utf-8"))
            script = tree.nodes.new("ShaderNodeScript")
            script.script = text
            _compile(script)
            for _, sock, param, *_ in inputs:
                if param:
                    links.new(gin.outputs[sock], script.inputs[param])
            for sock, _, param in outputs:
                links.new(script.outputs[param], gout.inputs[sock])
        for row, sock in enumerate(relayed):
            origin = gin.outputs[sock]
            if role == "RELAY" and sock in LOCK_STEP:
                step = tree.nodes.new("ShaderNodeMath")
                step.operation, step.location = LOCK_STEP[sock], (0, 200 + 160 * row)
                step.label = "Next " + sock
                links.new(origin, step.inputs[0])
                links.new(gin.outputs[STEP_OF[sock]], step.inputs[1])
                origin = step.outputs[0]
            links.new(origin, gout.inputs[sock])
        if role == "SLAB":
            coords, tangent = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeTangent")
            tangent.direction_type = 'UV_MAP'
            coords.location, tangent.location = (-300, -400), (-300, -700)
            links.new(coords.outputs["UV"], script.inputs["UV"])
            links.new(tangent.outputs[0], script.inputs["Tangent"])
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
            if stack.surface and stack.slab and stack.base:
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
        while node and node.inputs["Above"].links:
            node = node.inputs["Above"].links[0].from_node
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
        chain = [*panes, base]
        for link in [k for k in links if k.to_socket.name in ("Above", "Through") and k.to_node.get(ROLE)]:
            links.remove(link)
        # The first pane's light comes from the slab, not a bare default: a muted node
        # passes on whichever colour input is linked, and that must be this one.
        links.new(slab.outputs["Through"], chain[0].inputs["Through"])
        for above, node in zip(chain, chain[1:]):
            links.new(above.outputs["Through"], node.inputs["Through"])
            links.new(above.outputs["Shader"], node.inputs["Above"])
        links.new(base.outputs["Shader"], self.surface.inputs["Stack"])
        for node in chain:
            for sock in ("Coord", "Ray", "AxisU", "AxisV", "Glass Tint", "Density"):
                if sock in node.inputs and not node.inputs[sock].is_linked:
                    links.new(slab.outputs[sock], node.inputs[sock])
        count = len(panes)
        for i, node in enumerate(panes):
            node.location = (i * 240, 0)
        base.location, slab.location = (count * 240, 0), (-280, -300)
        self.surface.location = ((count + 1) * 240, 0)
        for node in self.tree.nodes:
            if node.bl_idname == "ShaderNodeOutputMaterial" and node.target != 'EEVEE':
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
        if "Depth" in recipe.get("base", {}):
            self.base.inputs["Depth"].default_value = recipe["base"]["Depth"]


def _plain(value):
    return tuple(round(x, 6) for x in value) if hasattr(value, "__len__") else (
        round(value, 6) if isinstance(value, float) else value)


def get_values(node):
    return {s.name: _plain(s.default_value) for s in node.inputs if not s.hide_value and hasattr(s, "default_value")}


def set_values(node, values, reset=True):
    """Write a dict of socket values. Names (styles, coverages, finishes) are accepted for numbers."""
    values = dict(values)
    role = node.get(ROLE)
    if isinstance(values.get("Style"), str):
        style = STYLES[STYLE_ID[values["Style"]]]
        values = {**style[4], **values, "Style": style[0]}
    if isinstance(values.get("Coverage"), str):
        values["Coverage"] = COVERAGE_ID[values["Coverage"]]
    if "Finish" in values:
        values = {**FINISHES[values.pop("Finish")], **values}
    if reset:
        defaults = {row[1]: row[4] for row in GROUPS[role][2] if row[4] is not None}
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


def set_style(node, style_id):
    """Switch fractal and load numbers that suit it, leaving colour, finish and depth alone."""
    start = {"Seed": (0, 0, 0), "Centre": (0, 0, 0), "Zoom": 1.0, "Symmetry": 0.0, "Rotation": 0.0, **STYLES[style_id][4]}
    set_values(node, {**start, "Style": style_id}, reset=False)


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


def presets():
    """Name -> recipe, for the ones that ship with the add-on."""
    return json.loads((HERE / "presets.json").read_text(encoding="utf-8"))


def enable_osl(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.shading_system = True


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
    style = rng.choice([s for s in STYLES if s[1] not in {"Tricorn", "Burning Ship"}])
    start = dict(style[4])
    name = style[1]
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
        **start, "Style": style[0], "Coverage": cover, "Depth": depth,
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
