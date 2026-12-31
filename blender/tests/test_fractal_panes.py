"""Run inside Blender:

    blender -b --factory-startup --python-exit-code 1 --python blender/tests/test_fractal_panes.py

Add "-- Wiring", "-- Pictures" or "-- Eevee" to run one group. Eevee needs a graphics
card, or a software one (xvfb-run -a blender ...), so it only runs when asked for.
"""
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fractal_panes  # noqa: E402
from fractal_panes import core  # noqa: E402

fractal_panes.register()
TMP = tempfile.TemporaryDirectory()


def scene(camera=(0, 0, 4), size=48, samples=16, engine=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = engine or 'CYCLES'
    s.eevee.taa_render_samples = samples
    s.cycles.device, s.cycles.samples, s.cycles.use_denoising = 'CPU', samples, False
    s.render.resolution_x = s.render.resolution_y = size
    s.render.image_settings.file_format = 'OPEN_EXR'
    s.world = bpy.data.worlds.new("w")
    if s.world.node_tree is None:
        s.world.use_nodes = True
    back = next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND')
    back.inputs[0].default_value = (0.7, 0.7, 0.7, 1)
    cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    s.collection.objects.link(cam)
    cam.location = camera
    cam.rotation_euler = (-Vector(camera)).to_track_quat('-Z', 'Y').to_euler()
    s.camera = cam
    return s


def tile(stack):
    bpy.ops.mesh.primitive_plane_add(size=4)
    bpy.context.object.data.materials.append(stack.material)
    return bpy.context.object


def shoot():
    s = bpy.context.scene
    s.render.filepath = str(Path(TMP.name) / "shot.exr")
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(s.render.filepath, check_existing=False)
    pixels = np.array(image.pixels, dtype=np.float32).reshape(s.render.resolution_y, -1, 4)[..., :3]
    bpy.data.images.remove(image)
    return pixels


DOT = {"Style": "Mandelbrot", "Coverage": "Shapes", "Softness": 0.02, "Finish": "Light", "Glow": 1, "Shadow": 0,
       "Color A": (1, 1, 1), "Color B": (1, 1, 1), "Color C": (1, 1, 1), "Iterations": 40}
PLAIN = {"surface": {"Gloss": 0}, "base": {"Color": (0, 0, 0)}, "slab": {"IOR": 1.0, "Density": 0}}


class Wiring(unittest.TestCase):
    def setUp(self):
        scene()

    def depths(self, stack):
        return [round(stack.effective(i)["Depth"], 4) for i in range(len(stack.panes))]

    def test_add_move_remove(self):
        stack = core.create("t", {"panes": [{"Style": "Julia"}, {"Style": "Newton", "Depth": 0.2},
                                            {"Style": "Nebula", "Depth": 0.4}]})
        styles = lambda: [stack.effective(i)["Style"] for i in range(len(stack.panes))]
        self.assertEqual(styles(), ["Julia", "Newton", "Nebula"])
        stack.move_pane(stack.panes[2], -1)
        self.assertEqual(styles(), ["Julia", "Nebula", "Newton"])
        self.assertEqual(self.depths(stack), [0, 0.2, 0.4])
        stack.move_pane(stack.panes[0], 1)
        self.assertEqual(styles(), ["Nebula", "Julia", "Newton"])
        stack.move_pane(stack.panes[0], -1)     # already at the top: nothing happens
        self.assertEqual(styles(), ["Nebula", "Julia", "Newton"])
        stack.remove_pane(stack.panes[1])
        self.assertEqual(styles(), ["Nebula", "Newton"])
        stack.remove_pane(stack.panes[1])
        with self.assertRaises(ValueError):
            stack.remove_pane(stack.panes[0])
        for _ in range(core.MAX_PANES - 1):
            stack.add_pane()
        with self.assertRaises(ValueError):
            stack.add_pane()

    def test_lock_round_trip(self):
        stack = core.create("t", {"slab": {"Step Depth": 0.1, "Step Scale": 0.5, "Step Hue": 0.2}, "lock": True,
                                  "panes": [{"Style": "Phoenix", "Scale": 2, "Metallic": 1}, {"Pearl": 1}, {}]})
        self.assertTrue(stack.locked)
        before = [stack.effective(i) for i in range(3)]
        self.assertEqual([v["Scale"] for v in before], [2, 1, 0.5])
        self.assertEqual([v["Style"] for v in before], ["Phoenix"] * 3)
        self.assertEqual([v["Pearl"] for v in before], [0, 1, 0], "finish stays per pane")
        stack.set_locked(False)
        self.assertEqual([stack.effective(i) for i in range(3)], before)
        self.assertFalse([n for n in stack.tree.nodes if n.get(core.ROLE) == "RELAY"])
        stack.set_locked(True)
        stack.remove_pane(stack.panes[0])
        self.assertTrue(stack.locked)
        self.assertEqual(stack.effective(0)["Scale"], 1)

    def test_own_shader_stays_plugged_in(self):
        stack = core.create("t", {"panes": [{}, {}]})
        gold = stack.tree.nodes.new("ShaderNodeBsdfPrincipled")
        stack.tree.links.new(gold.outputs[0], stack.base.inputs["Backing"])
        stack.add_pane()
        stack.move_pane(stack.panes[0], 1)
        stack.remove_pane(stack.panes[-1])
        self.assertEqual(stack.base.inputs["Backing"].links[0].from_node, gold)

    def test_recipes_survive_a_round_trip(self):
        recipes = {**core.presets(), **{f"random {i}": core.random_recipe(random.Random(i)) for i in range(12)}}
        for name, recipe in recipes.items():
            with self.subTest(name):
                stack = core.create(name, recipe)
                saved = stack.to_recipe()
                other = core.create("copy", saved)
                self.assert_same(other.to_recipe(), saved)

    def assert_same(self, a, b):
        if isinstance(a, dict):
            self.assertEqual(a.keys(), b.keys())
            for key in a:
                self.assert_same(a[key], b[key])
        elif isinstance(a, (list, tuple)):
            self.assertEqual(len(a), len(b))
            for pair in zip(a, b):
                self.assert_same(*pair)
        else:
            self.assertEqual(a, b) if isinstance(a, str) else self.assertAlmostEqual(a, b, places=4)

    def test_presets_from_version_1_still_load(self):
        stack = core.create("t", {"panes": [{"Style": 7, "Coverage": 4, "Etch": 0.5}, {"Style": 9, "Etch": 0}]})
        got = [(v["Style"], v["Coverage"], v["Edges"]) for v in map(stack.effective, range(2))]
        self.assertEqual(got, [("Hyperbolic", "Cut-out", "Etched"), ("Hull Plating", "Lines", "Flat")])

    def test_groups_are_shared(self):
        for _ in range(3):
            core.create("t", {"panes": [{}, {}], "lock": True})
        self.assertEqual(len([g for g in bpy.data.node_groups if g.get(core.ROLE)]), len(core.GROUPS))

    def test_older_slab_is_brought_up_to_date(self):
        stack = core.create("a", core.presets()["Gilded Lace"])
        tree, look = stack.slab.node_tree, stack.to_recipe()
        tree.nodes.clear()
        del tree["fp_edition"]
        core.create("b", {"panes": [{}]})
        self.assertEqual(stack.slab.node_tree, tree)
        self.assertTrue(any(n.type == 'GROUP_OUTPUT' and n.inputs["Coord"].is_linked for n in tree.nodes))
        self.assert_same(core.Stack.find(stack.material).to_recipe(), look)

    def test_overlay_leaves_the_original_alone(self):
        mine = bpy.data.materials.new("Mine")
        if mine.node_tree is None:
            mine.use_nodes = True
        before = [(n.name, tuple(n.location)) for n in mine.node_tree.nodes]
        bpy.ops.mesh.primitive_plane_add()
        first = bpy.context.object
        bpy.ops.mesh.primitive_plane_add()
        second = bpy.context.object
        for obj in (first, second):
            obj.data.materials.append(mine)
        self.assertEqual(bpy.ops.fractal_panes.overlay(preset="Engraved"), {'FINISHED'})
        self.assertEqual(before, [(n.name, tuple(n.location)) for n in mine.node_tree.nodes])
        self.assertEqual(first.active_material, mine)
        stack = core.Stack.find(second.active_material)
        self.assertEqual(stack.base.inputs["Backing"].links[0].from_node.type, 'BSDF_PRINCIPLED')
        bpy.ops.fractal_panes.load(preset="Gilded Lace")
        self.assertEqual(stack.base.inputs["Behind"].default_value, "Own Shader")
        bare = bpy.data.materials.new("Bare")
        if bare.node_tree is None:
            bare.use_nodes = True
        bare.node_tree.nodes.clear()
        with self.assertRaises(ValueError):
            core.overlay(bare)

    def test_hold_keeps_other_uv_maps(self):
        bpy.ops.mesh.primitive_uv_sphere_add()
        obj = bpy.context.object
        for _ in range(2):
            core.hold(obj)
        layers = obj.data.uv_layers
        self.assertEqual([u.name for u in layers], ["UVMap", "Fractal Panes", "Fractal Panes Turned"])
        self.assertTrue(layers["UVMap"].active_render)
        self.assertEqual(layers.active.name, "UVMap")

    def test_ordinary_nodes_only(self):
        for name, recipe in core.presets().items():
            core.create(name, recipe)
        kinds = {n.bl_idname for g in bpy.data.node_groups for n in g.nodes}
        self.assertNotIn("ShaderNodeScript", kinds)
        self.assertFalse(bpy.data.texts)

    def test_glass_from_version_1_is_left_alone(self):
        stack = core.create("t")
        stack.slab.node_tree["fp_version"] = 1
        self.assertIsNone(core.Stack.find(stack.material))

    def test_operators(self):
        bpy.ops.mesh.primitive_plane_add()
        ops = bpy.ops.fractal_panes
        ops.new(preset="Gilded Lace")
        ops.add()
        ops.style(choice="Hyperbolic")
        ops.coverage(choice="Bands")
        ops.finish(choice="Beetle Wing")
        ops.lock()
        ops.contrast()
        ops.move(index=1, step=-1)
        ops.remove(index=0)
        ops.lock()
        ops.projection(choice="UV Map")
        ops.edges(choice="Etched")
        ops.behind(choice="See-through")
        ops.random(seed=4)
        ops.load(preset="Frost")
        stack = core.Stack.find(bpy.context.object.active_material)
        self.assertEqual(len(stack.panes), 3)


class Pictures(unittest.TestCase):
    def centre_of_light(self, picture):
        light = picture.sum(axis=2)
        light = light * (light > 0.5 * light.max())
        return (light * np.arange(light.shape[1])).sum() / light.sum(), (light.T * np.arange(light.shape[0])).sum() / light.sum()

    def test_every_style_draws_something(self):
        for name, *_ in core.STYLES:
            with self.subTest(name):
                scene(samples=4)
                tile(core.create(name, {**PLAIN, "panes": [{"Style": name, "Coverage": "Full Sheet", "Finish": "Light",
                                                            "Glow": 1, "Shadow": 0}]}))
                shot = shoot()
                self.assertTrue(np.isfinite(shot).all())
                self.assertGreater(shot.std(), 0.02)

    def test_depth_is_true_parallax(self):
        """Seen at 45 degrees through air, a mark d deep must appear d further off, as real geometry would."""
        def offset(depth):
            scene(camera=(0, -4, 4), size=96, samples=8)
            tile(core.create("t", {**PLAIN, "panes": [{**DOT, "Scale": 0.3, "Centre": (0, 0, 0), "Depth": depth}]}))
            return self.centre_of_light(shoot())

        def real(depth):
            scene(camera=(0, -4, 4), size=96, samples=8)
            obj = tile(core.create("t", {**PLAIN, "panes": [{**DOT, "Scale": 0.3, "Centre": (0, 0, 0)}]}))
            obj.location.z = -depth
            return self.centre_of_light(shoot())

        flat, deep, truth = offset(0), offset(0.5), real(0.5)
        self.assertGreater(abs(deep[1] - flat[1]), 3)
        self.assertAlmostEqual(deep[0], truth[0], delta=0.4)
        self.assertAlmostEqual(deep[1], truth[1], delta=0.4)

    def close_up(self, width=1e-4, size=64):
        """How far pixels stray from an even grid, in object units, on a wall panel seen from very near."""
        s = scene(size=size, samples=1)
        s.cycles.pixel_filter_type, s.cycles.filter_width = 'BOX', 0.01
        s.view_settings.view_transform = 'Raw'
        s.render.image_settings.color_depth = '32'
        stack = core.create("t", {**PLAIN, "panes": [{}]})
        wall = tile(stack)
        wall.location, wall.rotation_euler, wall.scale = (-3.5, 0, 1.2), (math.pi / 2, 0, 0), (0.5, 0.5, 0.5)
        bpy.context.view_layer.update()
        spot, lens = Vector((0.62, 0.84, 0)), s.camera.data
        lens.sensor_width = lens.lens = 36
        lens.clip_start = 1e-6
        s.camera.matrix_world = Matrix.Translation(wall.matrix_world @ spot + Vector((0, -width, 0))) @ \
            wall.matrix_world.to_quaternion().to_matrix().to_4x4()
        nodes, links = stack.tree.nodes, stack.tree.links
        near, grow, glow = (nodes.new(k) for k in ("ShaderNodeVectorMath", "ShaderNodeVectorMath", "ShaderNodeEmission"))
        near.operation, near.inputs[1].default_value = 'SUBTRACT', spot
        grow.operation, grow.inputs[1].default_value, grow.inputs[2].default_value = 'MULTIPLY_ADD', [1 / width] * 3, [2] * 3
        links.new(stack.slab.outputs["Coord"], near.inputs[0])
        links.new(near.outputs[0], grow.inputs[0])
        links.new(grow.outputs[0], glow.inputs[0])
        out = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
        links.new(glow.outputs[0], out.inputs["Surface"])
        y, x = np.mgrid[:size, :size]
        grid = np.c_[x.ravel(), y.ravel(), np.ones(size * size)]
        strays = []
        for channel in (0, 1):
            seen = shoot()[..., channel].ravel()
            fit = np.linalg.lstsq(grid, seen, rcond=None)[0]
            self.assertGreater(abs(fit[:2]).max() * size, 0.5)      # it really is looking at the panel
            strays.append((grid @ fit - seen).std() * width)
        return max(strays)

    def test_stays_sharp_very_close(self):
        self.assertLess(self.close_up(), 5e-8)

    def test_blur_and_flat_views_are_left_alone(self):
        """The close-up correction must not touch views whose rays do not start at the camera's centre."""
        def shot(sharp, **lens):
            scene(camera=(0.3, -1, 4), samples=64)
            tile(core.create("t", core.presets()["Gilded Lace"]))
            data = bpy.context.scene.camera.data
            if lens.get("flat"):
                data.type, data.ortho_scale = 'ORTHO', 3
            else:
                data.dof.use_dof, data.dof.focus_distance, data.dof.aperture_fstop = True, 2.0, 0.2
            if not sharp:
                tree = core.ensure_group("SLAB")
                for node in tree.nodes:
                    if node.type == 'MATH' and node.operation == 'MULTIPLY' and node.inputs[1].default_value < 1e-6:
                        node.inputs[1].default_value = -1.0         # no rounding allowed: correction off
                        return shoot()
                self.fail("correction not found")
            return shoot()
        for lens in ({"flat": True}, {"flat": False}):
            np.testing.assert_allclose(shot(True, **lens), shot(False, **lens), atol=0.02)

    def held(self, projection, shift=0.0, mirror=False):
        """A panel seen at a slant, optionally carried off by a shape key, camera following."""
        s = scene(camera=(1.5, -3, 3), size=64, samples=32)
        s.camera.location.x += shift
        stack = core.create("t", {**PLAIN, "slab": {"IOR": 1.3, "Density": 0, "Projection": projection}, "panes": [
            {**DOT, "Scale": 0.5, "Depth": 0.0, "Centre": (0, 0, 0)}, {**DOT, "Scale": 0.4, "Depth": 0.6, "Centre": (0, 0, 0)}]})
        obj = tile(stack)
        if mirror:          # keep the far half; the modifier supplies the near one, and a Mandelbrot matches itself there
            for vertex in obj.data.vertices:
                vertex.co.y = max(vertex.co.y, 0)
            obj.modifiers.new("m", 'MIRROR').use_axis = (False, True, False)
        core.hold(obj)
        if shift:
            obj.shape_key_add()
            key = obj.shape_key_add()
            for point in key.data:
                point.co.x += shift
            key.value = 1
        return shoot()

    def test_moving_mesh_carries_the_pattern(self):
        still = self.held("Box")
        self.assertGreater(still.std(), 0.1)
        np.testing.assert_allclose(self.held("Moving Mesh"), still, atol=0.25)
        self.assertLess(np.abs(self.held("Moving Mesh", shift=0.7) - still).mean(), 0.01)
        self.assertGreater(np.abs(self.held("Box", shift=0.7) - still).mean(), 0.05)     # which is why it is needed

    def test_moving_mesh_mirrors_truly(self):
        """On a mirrored half, depth must still run away from the eye, not toward it."""
        whole, halved = self.held("Moving Mesh"), self.held("Moving Mesh", mirror=True)
        self.assertLess(np.abs(whole - halved).mean(), 0.002)

    def test_refraction_makes_it_look_shallower(self):
        def shift(ior):
            scene(camera=(0, -4, 4), size=96, samples=8)
            tile(core.create("t", {**PLAIN, "slab": {"IOR": ior, "Density": 0},
                                   "panes": [{**DOT, "Scale": 0.3, "Centre": (0, 0, 0), "Depth": 0.5}]}))
            return self.centre_of_light(shoot())[1]
        self.assertGreater(abs(shift(1.0) - shift(1.5)), 1)

    def test_paint_hides_and_stain_tints(self):
        def through(**finish):
            scene(samples=32)
            tile(core.create("t", {**PLAIN, "panes": [
                {"Coverage": "Full Sheet", "Shadow": 0, "Color A": (1, 0, 0), "Color B": (1, 0, 0),
                 "Color C": (1, 0, 0), **finish},
                {"Coverage": "Full Sheet", "Finish": "Light", "Glow": 1, "Depth": 0.1,
                 "Color A": (1, 1, 1), "Color B": (1, 1, 1), "Color C": (1, 1, 1)}]}))
            return shoot().mean(axis=(0, 1))
        stained, clear = through(Finish="Stained Glass"), through(Opacity=0)
        painted = through(Metallic=0, Roughness=1)
        self.assertGreater(stained[0], 0.95)
        self.assertLess(stained[1], 0.02)
        self.assertTrue((clear > 0.95).all(), clear)
        self.assertLess(painted[1], 0.02)

    def test_no_light_from_nowhere(self):
        """White furnace: in a uniform 0.7 room, nothing without Glow may exceed 0.7."""
        for finish in ("Enamel", "Metal Leaf", "Mother of Pearl", "Beetle Wing", "Stained Glass"):
            with self.subTest(finish):
                scene(camera=(0, -3, 1.5), samples=64, size=32)
                white = {f"Color {k}": (1, 1, 1) for k in "ABC"}
                tile(core.create("t", {"base": {"Color": (1, 1, 1)}, "surface": {"Pearl": 0.5}, "panes": [
                    {"Coverage": "Full Sheet", "Finish": finish, "Etch": 0, **white}]}))
                self.assertLess(shoot().mean(), 0.71)

    def test_most_iterations_still_fit_in_cycles(self):
        """Too many and Cycles gives up, painting the object black."""
        top = next(row[5] for row in core.PANE_IN if row[1] == "Iterations")
        for style in ("Mandelbrot", "Burning Ship", "Phoenix", "Newton"):
            with self.subTest(style):
                scene(samples=4, size=24)
                tile(core.create("t", {**PLAIN, "panes": [
                    {"Style": style, "Iterations": top, "Coverage": "Full Sheet", "Finish": "Light", "Glow": 1}]}))
                self.assertGreater(shoot().max(), 0.05)

    def test_own_shader_shows_and_hidden_pane_steps_aside(self):
        scene(samples=4)
        stack = core.create("t", {**PLAIN, "panes": [
            {"Coverage": "Full Sheet", "Finish": "Light", "Glow": 1, "Shadow": 0, "Color A": (1, 0, 0),
             "Color B": (1, 0, 0), "Color C": (1, 0, 0)}, {"Opacity": 0, "Shadow": 0}]})
        green = stack.tree.nodes.new("ShaderNodeEmission")
        green.inputs[0].default_value = (0, 1, 0, 1)
        stack.tree.links.new(green.outputs[0], stack.base.inputs["Backing"])
        stack.base.inputs["Behind"].default_value = "Own Shader"
        tile(stack)
        red, leak, _ = shoot().mean(axis=(0, 1))
        self.assertGreater(red, 0.99)
        self.assertLess(leak, 0.001)
        stack.panes[0].mute = True
        np.testing.assert_allclose(shoot().mean(axis=(0, 1)), (0, 1, 0), atol=0.01)

    def test_shared_pattern_drives_every_pane(self):
        scene(samples=4)
        stack = core.create("t", {**PLAIN, "lock": True, "panes": [{**DOT, "Opacity": 0}, DOT]})
        tile(stack)
        before = shoot()
        stack.lead.inputs["Shift"].default_value = (0.8, 0, 0)
        self.assertGreater(np.abs(shoot() - before).mean(), 0.02)

    def test_saved_file_renders_without_the_add_on(self):
        scene(samples=4)
        tile(core.create("t", core.presets()["Poincare Engine"]))
        before = shoot()
        path = str(Path(TMP.name) / "saved.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        fractal_panes.unregister()
        try:
            bpy.ops.wm.open_mainfile(filepath=path)
            np.testing.assert_allclose(shoot(), before, atol=0.02)
        finally:
            fractal_panes.register()

    def test_relief_catches_the_light(self):
        def shot(etch):
            scene(samples=16)
            tile(core.create("t", {**PLAIN, "panes": [{"Style": "Hull Plating", "Coverage": "Cut-out", "Amount": 0.1,
                                                       "Softness": 0.2, "Finish": "Metal Leaf", "Etch": etch}]}))
            lamp = bpy.data.lights.new("l", 'SUN')
            obj = bpy.data.objects.new("l", lamp)
            obj.rotation_euler, lamp.energy = (0.9, 0, 0), 3
            bpy.context.scene.collection.objects.link(obj)
            return shoot()
        self.assertGreater(np.abs(shot(1.0) - shot(0.0)).mean(), 0.01)

    def test_shadow_darkens_only_near_paint(self):
        def below(shadow):
            scene(samples=8)
            tile(core.create("t", {**PLAIN, "panes": [
                {**DOT, "Glow": 0, "Color A": (0, 0, 0), "Color B": (0, 0, 0), "Color C": (0, 0, 0), "Scale": 0.3,
                 "Centre": (0, 0, 0), "Shadow": shadow},
                {"Coverage": "Full Sheet", "Finish": "Light", "Glow": 1, "Depth": 0.05,
                 "Color A": (1, 1, 1), "Color B": (1, 1, 1), "Color C": (1, 1, 1)}]}))
            return shoot()[..., 0]
        change = below(0) - below(1)
        self.assertGreater(change.max(), 0.3)
        self.assertLess(change[:4, :4].max(), 0.02)


class Eevee(unittest.TestCase):
    def test_presets_match_cycles(self):
        for name in ("Gilded Lace", "Hull Circuitry", "Poincare Engine"):
            with self.subTest(name):
                shots = []
                for engine in ('CYCLES', 'BLENDER_EEVEE'):
                    scene(camera=(0.5, -1, 4), samples=64, engine=engine)
                    tile(core.create(name, core.presets()[name]))
                    shots.append(shoot())
                self.assertGreater(np.corrcoef(shots[0].ravel(), shots[1].ravel())[0, 1], 0.9)
                self.assertAlmostEqual(shots[1].mean() / shots[0].mean(), 1, delta=0.15)

    def test_stained_glass_keeps_its_colour(self):
        scene(samples=16, engine='BLENDER_EEVEE')
        tile(core.create("t", {**PLAIN, "base": {"Behind": "See-through"}, "panes": [
            {"Coverage": "Full Sheet", "Finish": "Stained Glass", "Color A": (1, 0, 0), "Color B": (1, 0, 0),
             "Color C": (1, 0, 0)}]}))
        red, green, _ = shoot().mean(axis=(0, 1))
        self.assertAlmostEqual(red, 0.7, delta=0.05)
        self.assertLess(green, 0.03)


args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
suite = unittest.defaultTestLoader.loadTestsFromNames(args or ["Wiring", "Pictures"], sys.modules[__name__])
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
sys.stdout.flush()
if not result.wasSuccessful():
    raise SystemExit(1)
