"""The world: map of a film, and the guard that stops a build whose shots reuse scenery."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "scripts")
sys.path.insert(0, SCRIPTS)
import scenery  # noqa: E402

_spec = importlib.util.spec_from_file_location("apply_brand_world", os.path.join(SCRIPTS, "apply-brand.py"))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

WORLD = {"place": "a harbour at dawn", "hero": "a lighthouse", "props": ["buoy", "rope"],
         "palette": "cold blue, one warm lamp", "why": "the story is about finding the way in"}

OLD_SET = '''
def _edge(a):
    return 1 + 0.045 * math.sin(3 * a + 1.1) + 0.03 * math.sin(5 * a + 2.3) + 0.02 * math.sin(9 * a + 0.4)


def _slab(r, depth, z, m, bottom=1.0, verts=36):
    ob = cyl(r, depth, (0, 0, z), m, verts=verts, bevel=0)
    for v in ob.data.vertices:
        k = _edge(math.atan2(v.co.y, v.co.x)) * (bottom if v.co.z < 0 else 1)
        v.co.x, v.co.y = v.co.x * k, v.co.y * k
    ob.scale = (1, 0.62, 1)
    ob.data.shade_flat()
    return ob
'''
OLD_SET_RESTYLED = '''
def tube(radius, height, at, paint, **more):
    return cyl(radius, height, at, paint, **more)


def disc(radius, height, at, paint, taper=0.7, sides=48):
    """My own base."""
    thing = tube(radius, height, (0, 1, at), paint, sides=sides, soft=0.2)
    for p in thing.data.vertices:
        f = wobble(math.atan2(p.co.y, p.co.x)) * (taper if p.co.z < 2 else 1)
        p.co.x, p.co.y = p.co.x * f, p.co.y * f
    thing.scale = (1, 0.9, -1)
    thing.data.shade_flat()
    return thing
'''
ORIGINAL = '''
def lighthouse(m):
    base = cone(2, 1.4, 9, (0, 0, 4.5), m["wall"])
    for i in range(4):
        ring = cyl(1.9 - i * 0.1, 0.3, (0, 0, 1 + 2 * i), m["red"])
        ring.parent = base
    lamp = light("SPOT", (0, 0, 10), (90, 0, 0), 4000, "#ffdd99", 0.4)
    return base, lamp
'''
LIGHTS_AND_MATERIALS = '''
def studio():
    world("#101010")
    light("AREA", (4, 0, 9), (30, 0, 0), 900, "#ffffff", math.radians(5))
    light("AREA", (-4, 0, 9), (30, 0, 90), 300, "#88aaff", math.radians(9))
    light("SPOT", (0, 8, 9), (70, 0, 180), 600, "#ffeedd", 2)


def paints():
    M.update(wall=mat("wall", "#ffffff", 0.5), red=mat("red", "#ff0000", 0.5), sea=mat("sea", "#001133", 0.1),
             rope=mat("rope", "#aa8855", 0.9), lamp=mat("lamp", "#ffeeaa", 0.2, emit=4.0))
    return M


def follow(ob, end):
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.scene.collection.objects.link(cam)
    for f in range(1, end, 10):
        cam.location = (ob.location.x, -20 + f * 0.1, 4)
        cam.keyframe_insert("location", frame=f)
'''
FLAT_SCRIPT = '''
import bpy

for i in range(5):
    bpy.ops.mesh.primitive_cylinder_add(radius=1.9 - i * 0.1, depth=0.3, location=(0, 0, 1 + 2 * i))
    ring = bpy.context.object
    ring.scale = (1, 0.8, 1)
    ring.data.materials.append(bpy.data.materials["red"])
bpy.ops.mesh.primitive_cone_add(radius1=2, depth=9)
'''
FLAT_SCRIPT_RESTYLED = '''
"""My own tower."""
import bpy
import math

for step in range(9):
    bpy.ops.mesh.primitive_cylinder_add(radius=4 - step * 0.3, depth=0.1, location=(1, 0, 3 + 4 * step))
    hoop = bpy.context.object
    hoop.scale = (1, 0.5, 2)
    hoop.data.materials.append(bpy.data.materials["blue"])
bpy.ops.mesh.primitive_cone_add(radius1=3, depth=5)
'''
SMALL_HELPER = '''
def wall(size, loc):
    return box(size, loc, "plaster")


def house():
    wall((4, 0.2, 3), (0, 2, 1.5))
    wall((4, 0.2, 3), (0, -2, 1.5))
    wall((0.2, 4, 3), (2, 0, 1.5))
    wall((0.2, 4, 3), (-2, 0, 1.5))
    for x in (-1, 1):
        wall((0.5, 0.1, 0.5), (x * 1.2, 2.1, 1.8))
        wall((0.5, 0.1, 0.5), (x * 1.2, -2.1, 1.8))
'''
CALL_LIST = '''
args = parse_args()
reset(30, args.frames)
paints()
studio()
house()
light("SUN", (0, 0, 10), (10, 0, 0), 3, "#ffffff", 1)
orbit_camera((0, 0, 1), (0, -9, 3), 40, -5, 5, args.frames)
render(args, args.frames)
'''


def blender_plan(*scripts):
    return [{"type": "blender", "script": s} for s in scripts]


def film(root, name, source, folder="timeline/shots"):
    os.makedirs(os.path.join(root, folder), exist_ok=True)
    with open(os.path.join(root, folder, name), "w", encoding="utf-8") as f:
        f.write(source)


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.root, self.other = (os.path.join(tmp.name, n) for n in ("film", "earlier"))
        os.makedirs(self.root)
        self.history = os.path.join(tmp.name, "history", "scenery.json")
        before = os.environ.get("DEMO_SCENERY_HISTORY")
        os.environ["DEMO_SCENERY_HISTORY"] = self.history
        self.addCleanup(lambda: os.environ.pop("DEMO_SCENERY_HISTORY") if before is None
                        else os.environ.update(DEMO_SCENERY_HISTORY=before))


class WorldConfig(unittest.TestCase):
    def cfg(self, **brand):
        return ab.runtime_config(brand, {"speedup": "1.2", "crossfade": "0.6"}, {})

    def test_the_world_reaches_the_config_and_a_film_without_one_has_no_key(self):
        self.assertEqual(self.cfg(world=dict(WORLD))["world"], WORLD)
        self.assertNotIn("world", self.cfg())

    def test_wrong_types_stop_with_the_key_named(self):
        for world, word in (("a harbour", "world"), (["x"], "world"), ({"place": 3}, "world.place"),
                            ({"props": "buoy"}, "world.props"), ({"props": ["a", 2]}, "world.props"),
                            ({"reuse": True}, "world.reuse"), ({"reuse": " "}, "world.reuse")):
            with self.subTest(world=world), self.assertRaises(SystemExit) as e:
                self.cfg(world=world)
            self.assertIn("brand.yaml: " + word, str(e.exception))


class WorldFlags(Case):
    def flags(self, cfg, *types):
        return scenery.film_flags(cfg, [{"type": t} for t in types], self.root)

    def test_a_blender_film_without_a_full_world_names_the_missing_keys(self):
        self.assertIn("place, hero, props, palette, why", self.flags({}, "blender")[0])
        world = {k: v for k, v in WORLD.items() if k != "props"}
        self.assertIn("missing hero, props", self.flags({"world": dict(world, hero="")}, "blender")[0])

    def test_a_world_with_an_empty_props_list_is_complete(self):
        self.assertEqual(self.flags({"world": scenery.parse_world(dict(WORLD, props=[]))}, "blender"), [])

    def test_a_full_world_or_a_film_without_3d_has_no_flag(self):
        self.assertEqual(self.flags({"world": WORLD}, "blender"), [])
        self.assertEqual(self.flags({}, "html_mockup"), [])

    def test_a_director_film_on_an_example_palette_is_flagged(self):
        for palette in scenery.EXAMPLE_PALETTES:
            cfg = {"director": True, "palette": {k: v.upper() for k, v in palette.items()}}
            self.assertIn("palette", self.flags(cfg, "html_mockup")[0])
            self.assertEqual(self.flags({"palette": palette}, "html_mockup"), [])
            self.assertEqual(self.flags({"director": True, "palette": dict(palette, accent="#123456")}, "x"), [])

    def test_a_director_film_without_a_palette_gets_the_example_one_and_is_flagged(self):
        for brand in ({}, {"palette": None}, {"palette": {"accent": "#dbaf71"}}):
            with self.subTest(brand=brand):
                brand["scenes"] = {"sequence": [{"type": "html_mockup", "say": "One line."}]}
                cfg = ab.runtime_config(brand, *ab.build_substitutions(brand))
                self.assertIn("palette", self.flags(cfg, "html_mockup")[0])

    def test_every_shipped_example_palette_is_known(self):
        import yaml
        for name in ("brand", "director", "director.60s"):
            with open(os.path.join(SCRIPTS, "..", f"{name}.example.yaml"), encoding="utf-8") as f:
                palette = yaml.safe_load(f)["palette"]
            self.assertIn({k: palette[k] for k in scenery.DEFAULT_PALETTE}, scenery.EXAMPLE_PALETTES, name)


class Reuse(Case):
    def found(self, cfg=None):
        return scenery.reuse_flags(cfg or {}, self.root)

    def test_an_exact_copy_of_the_old_example_set_is_named(self):
        film(self.root, "yard.py", OLD_SET)
        text = "\n".join(self.found())
        for word in ("timeline/shots/yard.py", "_slab", "building-site", "world.reuse", "this scenario"):
            self.assertIn(word, text)

    def test_a_renamed_and_recoloured_copy_is_still_found(self):
        film(self.root, "mine.py", OLD_SET_RESTYLED)
        self.assertIn("timeline/shots/mine.py: disc()", self.found()[0])

    def test_original_scenery_and_no_shots_folder_pass(self):
        self.assertEqual(self.found(), [])
        film(self.root, "a.py", ORIGINAL)
        self.assertEqual(self.found(), [])

    def earlier_film(self, source):
        film(self.other, "a.py", source)
        scenery.record({"world": WORLD}, [], self.other)

    def test_light_camera_and_material_helpers_are_not_scenery(self):
        self.earlier_film(LIGHTS_AND_MATERIALS + ORIGINAL)
        film(self.root, "a.py", LIGHTS_AND_MATERIALS)
        self.assertEqual(self.found(), [])
        shipped = scenery._load_json(scenery.KNOWN)["functions"].values()
        self.assertEqual({"stage", "palette"} & set(shipped), set())

    def test_scenery_made_through_a_small_helper_counts(self):
        self.earlier_film(SMALL_HELPER)
        film(self.root, "a.py", SMALL_HELPER.replace("wall", "side").replace("house", "shed"))
        self.assertIn("shed() is house()", self.found()[0])

    def test_a_copied_script_without_functions_is_found(self):
        self.earlier_film(FLAT_SCRIPT)
        film(self.root, "b.py", FLAT_SCRIPT_RESTYLED)
        self.assertEqual(len(self.found()), 1)
        self.assertIn("timeline/shots/b.py: module-level code is module-level code from", self.found()[0])

    def test_the_same_list_of_calls_is_not_reuse(self):
        self.earlier_film(LIGHTS_AND_MATERIALS + SMALL_HELPER + CALL_LIST)
        film(self.root, "b.py", LIGHTS_AND_MATERIALS + ORIGINAL.replace("lighthouse", "house") + CALL_LIST)
        self.assertEqual(self.found(), [])

    def test_a_blender_scene_is_read_with_the_local_modules_it_imports(self):
        film(self.root, "a.py", "import math\nimport parts.yard as y\n", folder="blender")
        film(self.root, "yard.py", "from . import base\nfrom .base import x\n", folder="blender/parts")
        film(self.root, "base.py", "import a\n" + OLD_SET, folder="blender/parts")
        flags = scenery.film_flags({"world": WORLD}, blender_plan("blender/a.py"), self.root)
        self.assertEqual(len(flags), 1)
        self.assertIn("blender/parts/base.py", flags[0])

    def test_an_import_from_a_folder_above_the_script_is_read(self):
        film(self.root, "a.py", "from yard import _slab\n", folder="shots/opening")
        film(self.root, "yard.py", OLD_SET, folder="shots")
        self.assertIn("shots/yard.py", scenery.reuse_flags({}, self.root, blender_plan("shots/opening/a.py"))[0])

    def test_a_script_no_scene_uses_neither_stops_nor_is_recorded(self):
        film(self.root, "new.py", ORIGINAL, folder="shots")
        film(self.root, "old.py", OLD_SET, folder="shots")
        plan = blender_plan("shots/new.py", "shots/missing.py")
        self.assertEqual(scenery.reuse_flags({}, self.root, plan), [])
        scenery.record({"world": WORLD}, plan, self.root)
        self.assertEqual(set(scenery._history(self.root)[0]["functions"].values()), {"lighthouse"})

    def test_a_file_with_a_byte_order_mark_is_read(self):
        film(self.root, "a.py", "\ufeff" + OLD_SET)
        self.assertEqual(len(self.found()), 1)

    def test_the_message_names_preview_only_where_a_preview_exists(self):
        film(self.root, "a.py", OLD_SET)
        self.assertIn("--preview", self.found({"director": True})[0])
        self.assertNotIn("--preview", self.found()[0])

    def test_scenery_of_another_project_is_reuse_and_of_this_one_is_not(self):
        film(self.other, "a.py", ORIGINAL)
        scenery.record({"world": WORLD}, [], self.other)
        film(self.root, "b.py", ORIGINAL.replace("lighthouse", "tower").replace("4000", "10"))
        self.assertIn("earlier", self.found()[0])
        self.assertEqual(scenery.reuse_flags({}, self.other), [])

    def test_consent_passes(self):
        film(self.root, "a.py", OLD_SET)
        self.assertEqual(self.found({"world": {"reuse": "part two of a series"}}), [])

    def test_functions_of_the_kit_never_count(self):
        with open(os.path.join(SCRIPTS, "..", "blender", "dvkit.py"), encoding="utf-8") as f:
            kit = f.read()
        film(self.other, "dvkit.py", kit)
        scenery.record({"world": WORLD}, [], self.other)
        film(self.root, "dvkit.py", kit)
        self.assertEqual(self.found(), [])

    def test_a_file_that_does_not_parse_is_a_warning(self):
        film(self.root, "broken.py", "def x(:\n")
        film(self.root, "yard.py", OLD_SET)
        self.assertIn("yard.py", self.found()[0])

    def test_a_corrupt_history_is_a_warning(self):
        os.makedirs(os.path.dirname(self.history))
        film(self.root, "a.py", ORIGINAL)
        for text in ("{", "[]", "{}", '{"films": {}}', '{"films": [3, {"functions": 4}]}'):
            with self.subTest(text=text), contextlib.redirect_stderr(io.StringIO()) as err:
                with open(self.history, "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertEqual(self.found(), [])
                self.assertIn("WARNING: scenery", err.getvalue())
                self.assertEqual(scenery.recent(self.root), [])

    def test_no_history_yet_is_no_warning(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(scenery.recent(self.root), [])
        self.assertEqual(err.getvalue(), "")

    def test_an_unwritable_history_is_a_warning(self):
        os.environ["DEMO_SCENERY_HISTORY"] = self.tmp
        film(self.root, "a.py", ORIGINAL)
        scenery.record({"world": WORLD}, [], self.root)


class History(Case):
    def films(self):
        with open(self.history, encoding="utf-8") as f:
            return json.load(f)["films"]

    def test_one_entry_per_project_keeps_what_an_earlier_film_there_used(self):
        film(self.root, "a.py", ORIGINAL)
        scenery.record({"world": WORLD}, [], self.root)
        os.remove(os.path.join(self.root, "timeline", "shots", "a.py"))
        film(self.root, "b.py", OLD_SET)
        scenery.record({"world": dict(WORLD, place="a yard")}, [], self.root)
        self.assertEqual(len(self.films()), 1)
        self.assertEqual(self.films()[0]["world"]["place"], "a yard")
        self.assertEqual(set(self.films()[0]["functions"].values()), {"lighthouse", "_slab"})

    def test_two_builds_never_share_a_temp_file(self):
        used = []
        replace = os.replace
        with mock.patch.object(scenery.os, "replace", lambda a, b: (used.append(a), replace(a, b))):
            for root in (self.root, self.other):
                scenery.record({"world": WORLD}, [], root)
        self.assertEqual(len(set(used)), 2)

    def test_a_failed_write_keeps_the_history_and_leaves_no_temp_file(self):
        scenery.record({"world": WORLD}, [], self.other)
        with mock.patch.object(scenery.os, "replace", side_effect=PermissionError("in use")):
            scenery.record({"world": WORLD}, [], self.root)
        self.assertEqual(len(self.films()), 1)
        self.assertEqual(os.listdir(os.path.dirname(self.history)), ["scenery.json"])

    def test_the_number_of_films_is_capped_and_the_newest_stay(self):
        for i in range(scenery.KEEP_FILMS + 2):
            scenery.record({"world": dict(WORLD, place=f"place {i}")}, [], os.path.join(self.tmp, str(i)))
        self.assertEqual(len(self.films()), scenery.KEEP_FILMS)
        self.assertIn(f"place {scenery.KEEP_FILMS + 1}", scenery.recent(self.root)[0])

    def test_a_film_without_world_and_shots_is_not_recorded(self):
        scenery.record({}, [], self.root)
        self.assertFalse(os.path.exists(self.history))


class Command(Case):
    def run_script(self, *args, cfg=None, plan=("blender",)):
        for name, data in (("config.json", cfg or {}), ("scene-plan.json", {"scenes": [{"type": t} for t in plan]})):
            with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as f:
                json.dump(data, f)
        env = dict(os.environ, DEMO_ROOT=self.root)
        return subprocess.run([sys.executable, os.path.abspath(os.path.join(SCRIPTS, "scenery.py")), *args],
                              cwd=self.tmp, env=env, capture_output=True, text=True)

    def test_check_stops_on_a_missing_world_and_on_reuse(self):
        r = self.run_script("check", cfg={"director": True})
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing place", r.stderr)
        film(self.root, "a.py", OLD_SET)
        self.assertEqual(self.run_script("check", cfg={"world": WORLD}).returncode, 1)
        self.assertEqual(self.run_script("check", cfg={"world": dict(WORLD, reuse="series")}).returncode, 0)

    def test_a_film_that_cannot_make_a_storyboard_is_warned_about_the_world_and_still_stopped_on_reuse(self):
        r = self.run_script("check", cfg={"director": False})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING", r.stderr)
        self.assertIn("missing place", r.stderr)
        film(self.root, "a.py", OLD_SET)
        self.assertEqual(self.run_script("check").returncode, 1)

    def test_a_relative_history_path_is_the_same_file_for_every_command(self):
        os.environ["DEMO_SCENERY_HISTORY"] = "history.json"
        self.run_script("record", cfg={"world": WORLD})
        self.assertTrue(os.path.isfile(os.path.join(self.root, "history.json")))
        with open(os.path.join(self.root, "history.json"), encoding="utf-8") as f:
            data = f.read().replace(json.dumps(scenery._project(self.root)), '"elsewhere"')
        with open(os.path.join(self.root, "history.json"), "w", encoding="utf-8") as f:
            f.write(data)
        env = {k: v for k, v in os.environ.items() if k != "DEMO_ROOT"}
        script = os.path.abspath(os.path.join(SCRIPTS, "scenery.py"))
        from_root = subprocess.run([sys.executable, script, "recent"], cwd=self.root, env=env, capture_output=True, text=True)
        self.assertIn("a harbour at dawn", from_root.stdout)
        self.assertEqual(self.run_script("recent").stdout, from_root.stdout)

    def test_check_leaves_a_film_without_3d_alone_and_check_reuse_does_not(self):
        film(self.root, "a.py", OLD_SET)
        self.assertEqual(self.run_script("check", plan=("html_mockup",)).returncode, 0)
        self.assertEqual(self.run_script("check-reuse", plan=("html_mockup",)).returncode, 1)

    def test_the_example_palette_does_not_stop_a_build(self):
        cfg = {"director": True, "palette": scenery.DEFAULT_PALETTE, "world": WORLD}
        self.assertEqual(self.run_script("check", cfg=cfg).returncode, 0)

    def test_recent_prints_the_worlds_of_other_films(self):
        scenery.record({"world": WORLD}, [], self.other)
        r = self.run_script("recent")
        self.assertIn("a harbour at dawn", r.stdout)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
