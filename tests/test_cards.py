"""cards.render_card fills the five card templates from brand.yaml fields, and
apply-brand compiles a `card:` scene into a rendered .build/card-<N>.html."""
import base64
import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")
TEMPLATES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "templates"))
TEMPLATES = os.path.join(TEMPLATES_ROOT, "cards")
sys.path.insert(0, SCRIPTS)

import cards  # noqa: E402

_spec = importlib.util.spec_from_file_location("apply_brand_cards", os.path.join(SCRIPTS, "apply-brand.py"))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

SUBS, _ = ab.build_substitutions({})
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
REQUIRED = {
    "title": {"title": "One order, one truck"},
    "problem": {"title": "Two trucks for one order"},
    "metric": {"before": {"value": "2", "caption": "trucks"}, "after": {"value": "1", "caption": "truck"}},
    "evidence": {"image": "shot.png"},
    "cta": {"title": "One command"},
}


class CardTestCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        with open(os.path.join(self.root, "shot.png"), "wb") as f:
            f.write(PNG_1X1)

    def render(self, name, fields):
        return cards.render_card(name, fields, SUBS, self.root, TEMPLATES)


class RenderCard(CardTestCase):
    def test_the_five_cards_are_known(self):
        self.assertEqual(list(cards.CARDS), ["title", "problem", "metric", "evidence", "cta"])

    def test_each_card_renders_with_only_its_required_fields(self):
        for name, fields in REQUIRED.items():
            with self.subTest(card=name):
                html = self.render(name, fields)
                self.assertIn('<meta charset="utf-8">', html)
                self.assertNotIn("{{", html)
                self.assertIn(SUBS["palette_bg"], html)
                self.assertIn(SUBS["font_display"], html)

    def test_each_card_renders_with_every_field(self):
        full = {
            "title": {"title": "T", "subtitle": "Sub line"},
            "problem": {"title": "T", "label": "Incident", "body": "Body text", "meta": ["a1", "b2"]},
            "metric": {"label": "Trucks", "before": {"value": "2", "caption": "c1"},
                       "after": {"value": "1", "caption": "c2"}},
            "evidence": {"image": "shot.png", "caption": "Look here", "zoom": {"x": 0.2, "y": 0.8, "scale": 2}},
            "cta": {"title": "T", "command": "npm run film", "url": "example.test"},
        }
        for name, fields in full.items():
            with self.subTest(card=name):
                html = self.render(name, fields)
                self.assertNotIn("{{", html)
                for value in _strings(fields):
                    if value != "shot.png":
                        self.assertIn(value, html)

    def test_problem_label_defaults_to_bug_report(self):
        self.assertIn("Bug report", self.render("problem", {"title": "x"}))
        self.assertNotIn("Bug report", self.render("problem", {"title": "x", "label": "Incident"}))

    def test_optional_blocks_vanish_when_unset(self):
        html = self.render("cta", {"title": "x"})
        self.assertRegex(html, r'class="command[^"]*"></')
        self.assertRegex(html, r'class="url[^"]*"></')
        self.assertIn(".fit:empty", html)

    def test_metric_after_value_is_in_the_accent_colour(self):
        html = self.render("metric", REQUIRED["metric"])
        self.assertIn("--accent: " + SUBS["palette_accent"], html)
        self.assertRegex(html, r'class="value after[^"]*">1<')

    def test_text_is_escaped(self):
        html = self.render("title", {"title": "<script>x</script> & co"})
        self.assertIn("&lt;script&gt;x&lt;/script&gt; &amp; co", html)
        self.assertNotIn("<script>x", html)

    def test_a_field_that_looks_like_a_placeholder_stays_literal(self):
        html = self.render("title", {"title": "{{palette_bg}}"})
        self.assertIn("{{palette_bg}}", html)

    def test_numbers_are_accepted_as_text(self):
        html = self.render("metric", {"before": {"value": 2, "caption": "x"}, "after": {"value": 1.5, "caption": "y"}})
        self.assertIn(">1.5<", html)

    def test_errors_name_the_problem(self):
        for name, fields, word in (
                ("poster", {}, "title, problem, metric, evidence, cta"),
                ("title", {}, "title"),
                ("title", {"title": "  "}, "title"),
                ("title", {"title": "x", "colour": "red"}, "colour"),
                ("title", {"title": ["x"]}, "title"),
                ("problem", {"title": "x", "meta": ["a", "b", "c", "d", "e"]}, "meta"),
                ("problem", {"title": "x", "meta": "a"}, "meta"),
                ("metric", {"before": {"value": "2", "caption": "x"}}, "after"),
                ("metric", {"before": {"value": "2"}, "after": {"value": "1", "caption": "y"}}, "before.caption"),
                ("metric", {"before": {"value": "2", "caption": "x", "unit": "kg"},
                            "after": {"value": "1", "caption": "y"}}, "unit"),
                ("evidence", {"image": "nope.png"}, "nope.png"),
                ("evidence", {"image": "shot.gif"}, "png, jpg, webp"),
                ("evidence", {"image": "shot.png", "zoom": {"x": 0.5, "y": 0.5, "scale": 9}}, "scale"),
                ("evidence", {"image": "shot.png", "zoom": {"x": 1.5, "y": 0.5, "scale": 2}}, "zoom.x"),
                ("evidence", {"image": "shot.png", "zoom": {"x": 0.5, "scale": 2}}, "zoom.y"),
        ):
            with self.subTest(card=name, word=word):
                with self.assertRaises(ValueError) as e:
                    self.render(name, fields)
                self.assertIn(word, str(e.exception))

    def test_fields_must_be_a_mapping(self):
        with self.assertRaises(ValueError) as e:
            self.render("title", ["x"])
        self.assertIn("fields", str(e.exception))

    def test_evidence_image_is_embedded(self):
        html = self.render("evidence", {"image": "shot.png", "caption": "Zażółć"})
        self.assertIn("data:image/png;base64," + base64.b64encode(PNG_1X1).decode(), html)
        self.assertIn("Zażółć", html)
        self.assertNotIn("shot.png", html)

    def test_evidence_image_type_follows_the_extension(self):
        for ext, mime in (("jpg", "jpeg"), ("JPEG", "jpeg"), ("webp", "webp")):
            with self.subTest(ext=ext):
                shutil.copy(os.path.join(self.root, "shot.png"), os.path.join(self.root, "shot." + ext))
                self.assertIn(f"data:image/{mime};base64,", self.render("evidence", {"image": "shot." + ext}))

    def test_evidence_without_zoom_is_not_zoomed(self):
        self.assertIn('data-zoom=""', self.render("evidence", {"image": "shot.png"}))

    def test_evidence_zoom_reaches_the_page(self):
        html = self.render("evidence", {"image": "shot.png", "zoom": {"x": 0.25, "y": 0.75, "scale": 2}})
        self.assertIn('data-zoom="0.25 0.75 2"', html)


class CompileCards(CardTestCase):
    SEQ = [{"type": "html_mockup", "card": "title", "fields": {"title": "x"}, "say": "One."},
           {"type": "html_mockup", "source": "b.html", "say": "Two."}]

    def test_runtime_config_points_the_scene_at_its_card_file(self):
        cfg = ab.runtime_config({"scenes": {"sequence": self.SEQ}}, dict(SUBS), {})
        first = cfg["scenes"]["sequence"][0]
        self.assertEqual(first["source"], "card-1.html")
        self.assertEqual(first["card"], "title")
        self.assertEqual(first["fields"], {"title": "x"})
        self.assertEqual(cfg["scenes"]["sequence"][1], self.SEQ[1])
        self.assertEqual(self.SEQ[0]["card"], "title")

    def test_a_film_without_say_compiles_cards_too(self):
        seq = [{"type": "html_mockup", "card": "title", "fields": {"title": "x"}, "duration": 3}, "endcards"]
        cfg = ab.runtime_config({"scenes": {"sequence": seq}}, dict(SUBS), {})
        self.assertEqual(cfg["scenes"]["sequence"][0]["source"], "card-1.html")
        self.assertNotIn("director", cfg)

    def test_custom_scenes_compile_when_the_arc_is_custom(self):
        custom = [{"type": "html_mockup", "source": "a.html"},
                  {"type": "html_mockup", "card": "cta", "fields": {"title": "x"}}]
        cfg = ab.runtime_config({"scenes": {"arc": "custom", "custom_scenes": custom}}, dict(SUBS), {})
        self.assertEqual(cfg["scenes"]["custom_scenes"][1]["source"], "card-2.html")

    def test_card_with_source_names_the_scene(self):
        seq = [{"type": "html_mockup", "source": "a.html"},
               {"type": "html_mockup", "card": "title", "source": "a.html", "fields": {"title": "x"}}]
        with self.assertRaises(SystemExit) as e:
            ab.runtime_config({"scenes": {"sequence": seq}}, dict(SUBS), {})
        self.assertTrue(str(e.exception).startswith("brand.yaml: scene 2"), str(e.exception))

    def test_card_on_another_scene_type_names_the_scene(self):
        seq = [{"type": "terminal", "card": "title", "fields": {"title": "x"}}]
        with self.assertRaises(SystemExit) as e:
            ab.runtime_config({"scenes": {"sequence": seq}}, dict(SUBS), {})
        self.assertIn("scene 1", str(e.exception))
        self.assertIn("html_mockup", str(e.exception))

    def run_main(self, brand_yaml):
        brand = os.path.join(self.root, "brand.yaml")
        with open(brand, "w", encoding="utf-8") as f:
            f.write(brand_yaml)
        out = os.path.join(self.root, ".build")
        argv = ["apply-brand.py", "--brand", brand, "--templates", TEMPLATES_ROOT, "--out", out]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            ab.main()
        return out

    def test_main_writes_the_card_next_to_the_other_templates(self):
        out = self.run_main(
            "scenes:\n  sequence:\n"
            "    - { type: html_mockup, card: evidence, fields: { image: shot.png, caption: Here }, say: One. }\n"
            "    - { type: html_mockup, card: title, fields: { title: Hello }, say: Two. }\n")
        with open(os.path.join(out, "card-2.html"), encoding="utf-8") as f:
            self.assertIn("Hello", f.read())
        with open(os.path.join(out, "card-1.html"), encoding="utf-8") as f:
            self.assertIn("data:image/png;base64,", f.read())

    def test_a_render_error_names_the_scene(self):
        with self.assertRaises(SystemExit) as e:
            self.run_main("scenes:\n  sequence:\n"
                          "    - { type: html_mockup, source: a.html, say: One. }\n"
                          "    - { type: html_mockup, card: evidence, fields: { image: gone.png }, say: Two. }\n")
        self.assertTrue(str(e.exception).startswith("brand.yaml: scene 2: "), str(e.exception))
        self.assertIn("gone.png", str(e.exception))

    def test_a_film_without_cards_gets_no_card_files(self):
        out = self.run_main("scenes:\n  sequence: [hero, endcards]\n")
        built = set(os.listdir(out))
        self.assertIn("endcards.html", built)
        self.assertFalse({"base.html", *(n + ".html" for n in cards.CARDS)} & built - {"endcards.html"})
        self.assertFalse([n for n in built if n.startswith("card-")])


def _strings(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif isinstance(value, str):
        yield value


if __name__ == "__main__":
    unittest.main()
