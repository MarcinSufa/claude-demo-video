"""Lightweight consistency checks for the ElevenLabs docs/scaffold deliverables:
plugin version, gitignore example, and the cost-gate protocol being
documented where the agent (and the user) will actually read it.
Run: python -m unittest discover -s tests
"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "assets" / "scripts"))
import cards  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "apply_brand_docs", ROOT / "assets" / "scripts" / "apply-brand.py")
_apply_brand = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_apply_brand)
SUBS, _ = _apply_brand.build_substitutions({})


class PluginMetadata(unittest.TestCase):
    def test_plugin_version_is_0_12_0(self):
        data = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], "0.12.0")

    def test_marketplace_description_mentions_optional_paid_elevenlabs(self):
        data = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        text = data["plugins"][0]["description"]
        self.assertIn("paid", text.lower())
        self.assertIn("cost-gate", text.lower())


class GitignoreExample(unittest.TestCase):
    def test_covers_all_required_entries(self):
        text = (ROOT / "assets" / "gitignore.example").read_text(encoding="utf-8")
        for entry in (".build/", ".env", ".tts-cache/", ".music-cache/",
                      ".spend-ledger.jsonl"):
            self.assertIn(entry, text)


class SkillDocsMentionCostGate(unittest.TestCase):
    def test_skill_md_documents_the_cost_gate_protocol(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Cost-gate protocol", text)
        self.assertIn("--approve-spend", text)
        self.assertIn("APPROVAL CODE", text)
        self.assertIn("never generate", text.lower())

    def test_the_approval_step_names_commands_that_build(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        steps = text.split("## Cost-gate protocol")[1].split("\n## ")[0]
        self.assertIn("`bash scripts/build.sh --approve-spend <code>`", steps)
        self.assertIn("`bash scripts/build.sh --preview --approve-spend <code>`", steps)
        self.assertNotIn("re-run the same command", steps)


class SceneConfigExamples(unittest.TestCase):
    def test_the_card_example_renders(self):
        text = (ROOT / "references" / "scene-config.md").read_text(encoding="utf-8")
        section = text.split("### `card:` on `html_mockup`")[1]
        (scene,) = yaml.safe_load(re.search(r"```yaml\n(.*?)```", section, re.S).group(1))
        with tempfile.TemporaryDirectory() as d:
            html = cards.render_card(scene["card"], scene.get("fields") or {}, SUBS, d,
                                     str(ROOT / "assets" / "templates" / "cards"))
        self.assertIn("Orders arrive by phone", html)
        self.assertIn("Dispatch types each one in by hand.", html)


if __name__ == "__main__":
    unittest.main()
