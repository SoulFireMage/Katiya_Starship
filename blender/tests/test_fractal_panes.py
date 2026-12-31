"""Run inside Blender:

    blender -b --factory-startup --python-exit-code 1 --python blender/tests/test_fractal_panes.py
"""
import random
import sys
import tempfile
import unittest
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fractal_panes  # noqa: E402
from fractal_panes import core, preview  # noqa: E402

fractal_panes.register()
TMP = tempfile.TemporaryDirectory()


def scene(camera=(0, 0, 4), size=48, samples=16, engine=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    core.enable_osl(s)
    if engine:
        s.render.engine = engine
    s.cycles.device, s.cycles.samples, s.cycles.use_denoising = 'CPU', samples, False
    s.render.resolution_x = s.render.resolution_y = size
    s.render.image_settings.file_format = 'OPEN_EXR'
    s.world = bpy.data.worlds.new("w")
    s.world.use_nodes = True
    back = next(n for n in s.world.node_tree.nodes if n.type == 'BACKGROUND')
    back.inputs[0].default_value = (0.7, 0.7, 0.7, 1)
    from mathutils import Vector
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
        self.assertEqual(styles(), [1, 5, 10])
        stack.move_pane(stack.panes[2], -1)
        self.assertEqual(styles(), [1, 10, 5])
        self.assertEqual(self.depths(stack), [0, 0.2, 0.4])
        stack.move_pane(stack.panes[0], 1)
        self.assertEqual(styles(), [10, 1, 5])
        stack.move_pane(stack.panes[0], -1)     # already at the top: nothing happens
        self.assertEqual(styles(), [10, 1, 5])
        stack.remove_pane(stack.panes[1])
        self.assertEqual(styles(), [10, 5])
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
        self.assertEqual([v["Style"] for v in before], [4, 4, 4])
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
            self.assertAlmostEqual(a, b, places=4)

    def test_groups_are_shared(self):
        for _ in range(3):
            core.create("t", {"panes": [{}, {}], "lock": True})
        self.assertEqual(len([g for g in bpy.data.node_groups if g.get(core.ROLE)]), len(core.GROUPS))

    def test_operators(self):
        bpy.ops.mesh.primitive_plane_add()
        ops = bpy.ops.fractal_panes
        ops.new(preset="Gilded Lace")
        ops.add()
        ops.style(choice="7")
        ops.coverage(choice="2")
        ops.finish(choice="Beetle Wing")
        ops.lock()
        ops.contrast()
        ops.move(index=1, step=-1)
        ops.remove(index=0)
        ops.lock()
        ops.projection(choice="0")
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
        for _, name, *_ in core.STYLES:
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

    def test_own_shader_shows_and_hidden_pane_steps_aside(self):
        scene(samples=4)
        stack = core.create("t", {**PLAIN, "panes": [
            {"Coverage": "Full Sheet", "Finish": "Light", "Glow": 1, "Shadow": 0, "Color A": (1, 0, 0),
             "Color B": (1, 0, 0), "Color C": (1, 0, 0)}, {"Opacity": 0, "Shadow": 0}]})
        green = stack.tree.nodes.new("ShaderNodeEmission")
        green.inputs[0].default_value = (0, 1, 0, 1)
        stack.tree.links.new(green.outputs[0], stack.base.inputs["Backing"])
        stack.base.inputs["Use Backing"].default_value = 1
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

    def test_preview_bake_leaves_no_litter(self):
        scene(samples=4)
        stack = core.create("t", core.presets()["Hull Circuitry"])
        obj = tile(stack)
        kinds = ("materials", "meshes", "objects", "cameras", "scenes")
        count = lambda: [len(getattr(bpy.data, k)) for k in kinds]
        before, shot = count(), shoot()
        preview.bake(stack, obj, size=64, samples=1)
        self.assertEqual(count(), before)
        np.testing.assert_allclose(shoot(), shot, atol=0.02, err_msg="Cycles must still use the real shader")
        preview.clear(stack)
        self.assertFalse([n for n in stack.tree.nodes if n.get(preview.TAG)])
        self.assertFalse([i for i in bpy.data.images if " pane " in i.name])


args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
suite = unittest.defaultTestLoader.loadTestsFromNames(args or ["Wiring", "Pictures"], sys.modules[__name__])
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
sys.stdout.flush()
if not result.wasSuccessful():
    raise SystemExit(1)
