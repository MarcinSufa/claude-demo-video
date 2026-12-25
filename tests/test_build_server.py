"""Two films built at the same time must each record their own pages."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

BASH = shutil.which("bash")
SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "assets", "scripts")
sys.path.insert(0, SCRIPTS)
import importlib.util

_spec = importlib.util.spec_from_file_location("plan_scenes_server", os.path.join(SCRIPTS, "plan-scenes.py"))
ps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ps)

READ = "import os,urllib.request as u;print(u.urlopen(os.environ['DEMO_BASE_URL']+'who.html').read().decode())"
TWO_BUILDS = f"""
set -euo pipefail
source ./start_server.sh
build() {{ cd "$1"; start_server; echo up > up; until [ -f "../$2/up" ]; do sleep 0.1; done; "$PY" -c "{READ}" > seen; echo done > done
  until [ -f "../$2/done" ]; do sleep 0.1; done; kill $SERVER_PID; wait $SERVER_PID || true; }}
(build a b) & one=$!
(build b a) & two=$!
wait $one; wait $two
"""


def _read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


class BuildServerTest(unittest.TestCase):
    @unittest.skipUnless(BASH, "needs bash")
    def test_two_builds_at_once_each_see_their_own_page(self):
        function = re.search(r"^start_server\(\) \{.*?^\}", _read(SCRIPTS, "build.sh"), re.M | re.S).group(0)
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "start_server.sh"), "w", encoding="utf-8", newline="\n") as f:
                f.write(function + "\n")
            for film in "ab":
                os.mkdir(os.path.join(tmp, film))
                with open(os.path.join(tmp, film, "who.html"), "w", encoding="utf-8") as f:
                    f.write("film " + film)
            env = {**os.environ, "PY": sys.executable.replace("\\", "/")}
            run = subprocess.run([BASH, "-c", TWO_BUILDS], cwd=tmp, env=env, timeout=20,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual([_read(tmp, film, "seen").strip() for film in "ab"], ["film a", "film b"])

    def test_the_plan_holds_no_port_so_a_new_port_keeps_the_clip_cache(self):
        plan = ps.resolve_sequence([{"type": "html_mockup", "source": "mockups/pricing.html", "duration": 4}], None)
        self.assertEqual(plan[0]["scene_spec"]["url"], "pricing.html")
        self.assertNotIn("localhost", json.dumps(plan))

    def test_no_script_has_a_fixed_server_port(self):
        for name in os.listdir(SCRIPTS):
            if name.endswith((".sh", ".py", ".mjs")):
                with self.subTest(script=name):
                    self.assertFalse("8765" in _read(SCRIPTS, name))


if __name__ == "__main__":
    unittest.main()
