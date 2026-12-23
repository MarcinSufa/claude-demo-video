"""The world: map of a film, and the guard that stops a build whose shots reuse scenery."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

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


def film(root, name, source, folder="shots"):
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
        self.assertIn("missing hero, props", self.flags({"world": dict(WORLD, hero="", props=[])}, "blender")[0])

    def test_a_full_world_or_a_film_without_3d_has_no_flag(self):
        self.assertEqual(self.flags({"world": WORLD}, "blender"), [])
        self.assertEqual(self.flags({}, "html_mockup"), [])

    def test_a_director_film_on_an_example_palette_is_flagged(self):
        for palette in scenery.EXAMPLE_PALETTES:
            cfg = {"director": True, "palette": {k: v.upper() for k, v in palette.items()}}
            self.assertIn("palette", self.flags(cfg, "html_mockup")[0])
            self.assertEqual(self.flags({"palette": palette}, "html_mockup"), [])
            self.assertEqual(self.flags({"director": True, "palette": dict(palette, accent="#123456")}, "x"), [])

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
        for word in ("shots/yard.py", "_slab", "building-site", "world.reuse", "this scenario"):
            self.assertIn(word, text)

    def test_a_renamed_and_recoloured_copy_is_still_found(self):
        film(self.root, "mine.py", OLD_SET_RESTYLED, folder="timeline/shots")
        self.assertIn("timeline/shots/mine.py: disc()", self.found()[0])

    def test_original_scenery_and_no_shots_folder_pass(self):
        self.assertEqual(self.found(), [])
        film(self.root, "a.py", ORIGINAL)
        self.assertEqual(self.found(), [])

    def test_a_shot_outside_the_shots_folder_is_read_too(self):
        film(self.root, "a.py", OLD_SET, folder="blender")
        plan = [{"type": "blender", "script": "blender/a.py"}]
        self.assertIn("blender/a.py", scenery.film_flags({"world": WORLD}, plan, self.root)[0])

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
        for text in ("{", "[]", '{"films": [3, {"functions": 4}]}'):
            with open(self.history, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self.found(), [])
            self.assertEqual(scenery.recent(self.root), [])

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
        os.remove(os.path.join(self.root, "shots", "a.py"))
        film(self.root, "b.py", OLD_SET)
        scenery.record({"world": dict(WORLD, place="a yard")}, [], self.root)
        self.assertEqual(len(self.films()), 1)
        self.assertEqual(self.films()[0]["world"]["place"], "a yard")
        self.assertEqual(set(self.films()[0]["functions"].values()), {"lighthouse", "_edge", "_slab"})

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
        r = self.run_script("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing place", r.stderr)
        film(self.root, "a.py", OLD_SET)
        self.assertEqual(self.run_script("check", cfg={"world": WORLD}).returncode, 1)
        self.assertEqual(self.run_script("check", cfg={"world": dict(WORLD, reuse="series")}).returncode, 0)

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
