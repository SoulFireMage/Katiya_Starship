# SPDX-License-Identifier: GPL-3.0-or-later
"""EEVEE preview.

EEVEE cannot run OSL. So Cycles draws each pane's paint flat into an image,
once, and ordinary shader nodes slide those images about with the view angle.
The depth is live; the pattern is a snapshot, so bake again after changing it.
"""
import tempfile
from pathlib import Path

import bpy

from . import core

TAG = "fp_preview"


def clear(stack):
    tree = stack.tree
    for node in [n for n in tree.nodes if n.get(TAG)]:
        image = getattr(node, "image", None)
        tree.nodes.remove(node)
        if image and not image.users:
            bpy.data.images.remove(image)
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeOutputMaterial" and node.target == 'CYCLES':
            node.target = 'ALL'


def reach(stack, obj):
    """Half-width of the area to bake: the object, plus what depth can slide into view."""
    slab = stack.slab.inputs
    size = 1.0
    if obj and obj.type == 'MESH':
        if slab["Projection"].default_value == 0:
            size = 1.0
        else:
            size = max(max(abs(x) for x in corner) for corner in obj.bound_box)
    size = (size + max(abs(x) for x in slab["Shift"].default_value)) / slab["Scale"].default_value
    deepest = max(stack.effective(i)["Depth"] for i in range(len(stack.panes)))
    return min(1.42 * size + deepest, 50.0)


def bake(stack, obj=None, size=1024, samples=8):
    """Snapshot every pane, then build the native-node version beside the real one."""
    clear(stack)
    half = reach(stack, obj)
    images = [_snapshot(stack, i, half, size, samples) for i in range(len(stack.panes))]
    _build(stack, images, half)


def _snapshot(stack, index, half, size, samples):
    data = bpy.data
    before = {kind: set(getattr(data, kind)) for kind in ("materials", "meshes", "objects", "cameras", "scenes")}
    try:
        material = stack.material.copy()
        flat = core.Stack(material)
        tree, slab = flat.tree, flat.slab.inputs
        for name, value in (("Projection", 2), ("Scale", 1.0), ("Rotation", 0.0), ("Shift", (0, 0, 0))):
            for link in list(slab[name].links):
                tree.links.remove(link)
            slab[name].default_value = value
        pane = flat.panes[index]
        for link in list(pane.inputs["Through"].links):
            tree.links.remove(link)     # bake it whole, even where panes above would hide it
        out = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
        clear_, glow, mix = (tree.nodes.new(k) for k in ("ShaderNodeBsdfTransparent", "ShaderNodeEmission",
                                                         "ShaderNodeMixShader"))
        tree.links.new(pane.outputs["Color"], glow.inputs[0])
        tree.links.new(pane.outputs["Alpha"], mix.inputs[0])
        tree.links.new(clear_.outputs[0], mix.inputs[1])
        tree.links.new(glow.outputs[0], mix.inputs[2])
        tree.links.new(mix.outputs[0], out.inputs["Surface"])

        mesh = data.meshes.new("fp_bake")
        mesh.from_pydata([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)], [], [(0, 1, 2, 3)])
        mesh.materials.append(material)
        scene = data.scenes.new("fp_bake")
        scene.collection.objects.link(data.objects.new("fp_bake", mesh))
        lens = data.cameras.new("fp_bake")
        lens.type, lens.ortho_scale = 'ORTHO', 2 * half
        camera = data.objects.new("fp_bake_cam", lens)
        camera.location.z = 1
        scene.collection.objects.link(camera)
        scene.camera = camera
        core.enable_osl(scene)
        scene.cycles.device, scene.cycles.samples = 'CPU', samples
        scene.cycles.use_denoising = False
        render = scene.render
        render.resolution_x = render.resolution_y = size
        render.resolution_percentage = 100
        render.film_transparent = True
        render.image_settings.file_format, render.image_settings.color_mode = 'PNG', 'RGBA'
        scene.view_settings.view_transform = 'Standard'
        with tempfile.TemporaryDirectory() as folder:
            render.filepath = str(Path(folder) / "pane.png")
            bpy.ops.render.render(scene=scene.name, write_still=True)
            image = data.images.load(render.filepath, check_existing=False)
            image.pack()
        image.name = f"{stack.material.name} pane {index + 1}"
        image.filepath_raw = ""
        return image
    finally:
        for kind in ("scenes", "objects", "cameras", "meshes", "materials"):
            for item in set(getattr(data, kind)) - before[kind]:
                getattr(data, kind).remove(item)


class _Maths:
    """Just enough sugar to write node arithmetic as arithmetic."""

    def __init__(self, tree):
        self.tree, self.count = tree, 0

    def node(self, kind, **settings):
        node = self.tree.nodes.new(kind)
        node[TAG] = True
        node.hide = True
        node.location = (-1200 + 170 * (self.count % 16), -900 - 60 * (self.count // 16))
        self.count += 1
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def plug(self, sock, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, sock)
        elif sock.type == 'RGBA' and len(value) == 3:
            sock.default_value = (*value, 1.0)
        else:
            sock.default_value = value

    def f(self, op, *args):
        node = self.node("ShaderNodeMath", operation=op)
        for sock, value in zip(node.inputs, args):
            self.plug(sock, value)
        return node.outputs[0]

    def v(self, op, *args):
        node = self.node("ShaderNodeVectorMath", operation=op)
        for i, value in enumerate(args):
            self.plug(node.inputs["Scale"] if op == 'SCALE' and i == 1 else node.inputs[i], value)
        return node.outputs["Value"] if op in {'DOT_PRODUCT', 'LENGTH'} else node.outputs[0]

    def mix(self, fac, a, b, blend='MIX'):
        node = self.node("ShaderNodeMix", data_type='RGBA', blend_type=blend)
        colour = [s for s in node.inputs if s.type == 'RGBA']
        self.plug(node.inputs[0], fac)
        self.plug(colour[0], a)
        self.plug(colour[1], b)
        return next(s for s in node.outputs if s.type == 'RGBA')

    def blend(self, fac, a, b):
        return self.f('ADD', self.f('MULTIPLY', a, self.f('SUBTRACT', 1.0, fac)), self.f('MULTIPLY', b, fac))

    def xyz(self, x, y, z):
        node = self.node("ShaderNodeCombineXYZ")
        for sock, value in zip(node.inputs, (x, y, z)):
            self.plug(sock, value)
        return node.outputs[0]

    def split(self, vector):
        node = self.node("ShaderNodeSeparateXYZ")
        self.plug(node.inputs[0], vector)
        return node.outputs


def _space(m, slab):
    """fp_space.osl again, in nodes: returns (coord, ray, path length)."""
    geometry, coords = m.node("ShaderNodeNewGeometry"), m.node("ShaderNodeTexCoord")
    normal, view = geometry.outputs["Normal"], geometry.outputs["Incoming"]
    outward = m.v('SCALE', normal, m.f('SUBTRACT', 1.0, m.f('MULTIPLY', 2.0, geometry.outputs["Backfacing"])))
    if slab["Projection"].default_value == 0:
        tangent = m.node("ShaderNodeTangent", direction_type='UV_MAP').outputs[0]
        place, u = coords.outputs["UV"], tangent
        v = m.v('CROSS_PRODUCT', outward, tangent)
    else:
        to_object = m.node("ShaderNodeVectorTransform", vector_type='NORMAL', convert_from='WORLD', convert_to='OBJECT')
        m.plug(to_object.inputs[0], outward)
        n = m.split(to_object.outputs[0])
        a = [m.f('ABSOLUTE', s) for s in n]
        sign = [m.f('SUBTRACT', m.f('MULTIPLY', 2.0, m.f('GREATER_THAN', s, 0.0)), 1.0) for s in n]
        if slab["Projection"].default_value == 2:
            is_x, is_y, is_z, sign[2] = 0.0, 0.0, 1.0, 1.0
        else:
            is_z = m.f('GREATER_THAN', a[2], m.f('MAXIMUM', a[0], a[1]))
            side = m.f('SUBTRACT', 1.0, is_z)
            x_wins = m.f('GREATER_THAN', a[0], a[1])
            is_x = m.f('MULTIPLY', side, x_wins)
            is_y = m.f('MULTIPLY', side, m.f('SUBTRACT', 1.0, x_wins))
        uo = m.xyz(m.f('SUBTRACT', m.f('MULTIPLY', is_z, sign[2]), m.f('MULTIPLY', is_y, sign[1])),
                   m.f('MULTIPLY', is_x, sign[0]), 0.0)
        vo = m.xyz(0.0, is_z, m.f('ADD', is_x, is_y))
        obj = coords.outputs["Object"]
        place = m.xyz(m.v('DOT_PRODUCT', obj, uo), m.v('DOT_PRODUCT', obj, vo), 0.0)
        axes = []
        for axis in (uo, vo):
            turn = m.node("ShaderNodeVectorTransform", vector_type='VECTOR', convert_from='OBJECT', convert_to='WORLD')
            m.plug(turn.inputs[0], axis)
            flat = m.v('SUBTRACT', turn.outputs[0], m.v('SCALE', outward, m.v('DOT_PRODUCT', outward, turn.outputs[0])))
            axes.append(m.v('NORMALIZE', flat))
        u, v = axes
    eta = 1.0 / max(slab["IOR"].default_value, 1.0)
    ci = m.f('MAXIMUM', m.v('DOT_PRODUCT', view, normal), 0.0)
    under = m.f('SUBTRACT', 1.0, m.f('MULTIPLY', eta * eta, m.f('SUBTRACT', 1.0, m.f('MULTIPLY', ci, ci))))
    ct = m.f('MAXIMUM', m.f('SQRT', m.f('MAXIMUM', under, 0.0)), 0.15)
    # Only the sideways part matters, and the normal is square to U and V.
    slide = m.f('DIVIDE', -eta, ct)
    ray = m.xyz(m.f('MULTIPLY', m.v('DOT_PRODUCT', view, u), slide),
                m.f('MULTIPLY', m.v('DOT_PRODUCT', view, v), slide), 0.0)

    def turn(vector):
        node = m.node("ShaderNodeVectorRotate", rotation_type='Z_AXIS')
        m.plug(node.inputs["Vector"], vector)
        node.inputs["Angle"].default_value = -slab["Rotation"].default_value
        return node.outputs[0]

    place = m.v('SUBTRACT', place, tuple(slab["Shift"].default_value))
    return m.v('SCALE', turn(place), 1.0 / slab["Scale"].default_value), turn(ray), m.f('DIVIDE', 1.0, ct)


def _build(stack, images, half):
    tree = stack.tree
    m = _Maths(tree)
    slab, base, top = stack.slab.inputs, stack.base.inputs, stack.surface.inputs
    coord, ray, path = _space(m, slab)
    tint = tuple(max(x, 1e-3) for x in slab["Glass Tint"].default_value[:3])

    def faded(colour, depth):
        amount = m.f('MULTIPLY', slab["Density"].default_value * depth, m.f('ADD', 1.0, path))
        fade = m.v('POWER', tint, m.xyz(amount, amount, amount)) if 'POWER' in _VECTOR_OPS else m.xyz(
            *(m.f('POWER', x, amount) for x in tint))
        return m.v('MULTIPLY', colour, fade)

    colour = faded(tuple(base["Color"].default_value[:3]), base["Depth"].default_value)
    metal, rough = base["Metallic"].default_value, base["Roughness"].default_value
    solid, film, light = 1.0 - base["See Through"].default_value, 0.0, (0.0, 0.0, 0.0)
    panes = stack.panes
    for i in reversed(range(len(panes))):
        if panes[i].mute:
            continue
        vals = stack.effective(i)
        texture = m.node("ShaderNodeTexImage", image=images[i], extension='EXTEND')
        spot = m.v('ADD', coord, m.v('SCALE', ray, vals["Depth"]))
        m.plug(texture.inputs[0], m.v('ADD', m.v('SCALE', spot, 0.5 / half), (0.5, 0.5, 0.0)))
        paint, alpha = texture.outputs["Color"], texture.outputs["Alpha"]
        stain = vals["Stain"]
        if stain > 0:
            colour = m.mix(m.f('MULTIPLY', alpha, stain), colour, paint, 'MULTIPLY')
            light = m.mix(m.f('MULTIPLY', alpha, stain), light, paint, 'MULTIPLY')
        cover = m.f('MULTIPLY', alpha, 1.0 - stain)
        shown = faded(paint, vals["Depth"])
        colour = m.mix(cover, colour, shown)
        light = m.mix(cover, light, m.v('SCALE', shown, vals["Glow"]))
        metal = m.blend(cover, metal, max(vals["Metallic"], 0.8 * vals["Pearl"]))
        rough = m.blend(cover, rough, vals["Roughness"])
        film = m.blend(cover, film, vals["Film"] if vals["Pearl"] > 0 else 0.0)
        solid = m.blend(cover, solid, 1.0)

    shader = m.node("ShaderNodeBsdfPrincipled")
    for name, value in (("Base Color", colour), ("Metallic", metal), ("Roughness", rough), ("Alpha", solid),
                        ("Emission Color", light), ("Emission Strength", 1.0), ("Thin Film Thickness", film),
                        ("Thin Film IOR", 1.5), ("Coat Weight", top["Gloss"].default_value),
                        ("Coat Roughness", top["Roughness"].default_value), ("Coat IOR", top["IOR"].default_value)):
        if name in shader.inputs:
            m.plug(shader.inputs[name], value)
    out = m.node("ShaderNodeOutputMaterial", target='EEVEE')
    tree.links.new(shader.outputs[0], out.inputs["Surface"])
    for node in tree.nodes:
        if node.bl_idname == "ShaderNodeOutputMaterial" and not node.get(TAG):
            node.target = 'CYCLES'


_VECTOR_OPS = {item.identifier for item in
               bpy.types.ShaderNodeVectorMath.bl_rna.properties["operation"].enum_items}
