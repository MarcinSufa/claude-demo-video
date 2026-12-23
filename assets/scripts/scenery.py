"""scenery.py -- the world: of a film, and the guard against scenery used twice.

Every film gets a place, a hero and props made for its own scenario. This script
flags a 3D film without a full `world:`, and compares the code that models its shots
(as shapes of code, without names and constants) with the skill's old example set
and with the films built earlier by this user (~/.demo-video/scenery.json, or
DEMO_SCENERY_HISTORY, relative to the project; the file stays on this machine).

  python scenery.py check         # exit 1 on a missing world (director film) or reused scenery (3D films)
  python scenery.py check-reuse   # exit 1 on reused scenery
  python scenery.py record        # remember this film
  python scenery.py recent        # the worlds of the last films
"""
import ast
import contextlib
import datetime
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile

CONFIG = os.environ.get("DEMO_CONFIG", "config.json")
PLAN = os.environ.get("DEMO_PLAN", "scene-plan.json")
HERE = os.path.dirname(os.path.abspath(__file__))
KNOWN = os.path.join(HERE, "scenery_known.json")

TEXT_KEYS = ("place", "hero", "palette", "why")
KEYS = ("place", "hero", "props", "palette", "why")
KEEP_FILMS = 50
SHOW_FILMS = 6
# The smallest function of the old set seen in a real copy has 26 nodes. In 1900 other functions
# (tests aside) two with different names never share a shape above 13 nodes.
MIN_NODES = 24
MODULE = "module-level code"
KIT_SHAPES = ("box", "cyl", "cone", "beam")
_BPY_GEOMETRY = re.compile(r"\bops\.(mesh|curve|surface|metaball)\.|\bdata\.(meshes|curves|metaballs)\.|\bbmesh\.|GeometryNode")

DEFAULT_PALETTE = {
    "bg": "#0a0705", "fg": "#dcd7cf", "fg_lo": "#a9a49c", "fg_faint": "#7a736c",
    "accent": "#dbaf71", "rule": "#29231f", "end_card_bg": "#1e1714",
}
EXAMPLE_PALETTES = (DEFAULT_PALETTE, {
    "bg": "#0b0f14", "fg": "#e6e9ee", "fg_lo": "#a3abb6", "fg_faint": "#6b7480",
    "accent": "#4fb3a9", "rule": "#1f2730", "end_card_bg": "#121a22",
})

_NAMES_AND_TYPES = {"ctx", "decorator_list", "returns", "annotation", "type_params"}


def parse_world(raw):
    """The world: map with trimmed text. Raises ValueError on a wrong type; a
    missing key is no error here, film_flags names it."""
    if not isinstance(raw, dict):
        raise ValueError(f"world: must be a map with {', '.join(KEYS)}")
    world = dict(raw)
    for key in TEXT_KEYS:
        if world.get(key) is not None:
            if not isinstance(world[key], str):
                raise ValueError(f"world.{key}: must be text")
            world[key] = world[key].strip()
    props = world.get("props")
    if props is not None:
        if not isinstance(props, list) or not all(isinstance(p, str) for p in props):
            raise ValueError("world.props: must be a list of text")
        world["props"] = [p.strip() for p in props if p.strip()]
    if "reuse" in world:
        if not isinstance(world["reuse"], str) or not world["reuse"].strip():
            raise ValueError("world.reuse: must be the reason the user agreed to reuse scenery")
        world["reuse"] = world["reuse"].strip()
    return world


def _shape(node):
    if isinstance(node, (ast.Constant, ast.JoinedStr)):
        return "C"
    if isinstance(node, ast.UnaryOp) and _shape(node.operand) == "C":
        return "C"
    if isinstance(node, (ast.Tuple, ast.List)) and all(_shape(e) == "C" for e in node.elts):
        return "C"
    parts = []
    for field in node._fields:
        if field in _NAMES_AND_TYPES:
            continue
        value = getattr(node, field, None)
        parts += [_shape(v) for v in (value if isinstance(value, list) else [value]) if isinstance(v, ast.AST)]
    return f"{type(node).__name__}({' '.join(parts)})" if parts else type(node).__name__


def _makes_geometry(code, makers):
    return bool(_BPY_GEOMETRY.search(code) or re.search(rf"\b({'|'.join(makers)})\(", code))


# ponytail: one shape per function and one per script body, so an added statement hides a copy; the guard is
# against careless copies, comparing single statements would be the next step.
def fingerprints(source):
    """{fingerprint: function name or MODULE} of the code that models something and is large enough to compare.
    Light, camera and material helpers are alike in every film, so they do not count."""
    tree = ast.parse(source)
    definitions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)
    blocks = [(MODULE, [s for s in tree.body if not isinstance(s, definitions)])]
    blocks += [(n.name, n.body) for n in ast.walk(tree) if isinstance(n, definitions[:2])]
    makers, large, small = set(KIT_SHAPES), [], []
    for name, body in blocks:
        body = [s for s in body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        shape = " ".join(_shape(s) for s in body)
        code = "\n".join(ast.unparse(s) for s in body)
        if shape.count(" ") + 1 >= MIN_NODES:
            large.append((name, shape, code))
        elif name != MODULE:
            small.append((name, code))
    # Geometry behind a small helper counts for its caller. A large helper is compared itself, and a bare
    # list of calls to such helpers is alike in every film.
    while new := {name for name, code in small if name not in makers and _makes_geometry(code, makers)}:
        makers |= new
    return {hashlib.sha256(shape.encode("ascii")).hexdigest()[:16]: name
            for name, shape, code in large if _makes_geometry(code, makers)}


def _imports(source):
    """(level, dotted name) of every import, `from a import b` also as a.b."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {(0, a.name) for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = [node.module] if node.module else []
            found |= {(node.level, ".".join(base + more)) for more in ([], *([a.name] for a in node.names))}
    return found


def _warn(message):
    print(f"WARNING: scenery: {message}", file=sys.stderr)


def _read(path):
    """(fingerprints, imports) of a script."""
    try:
        source = path.read_bytes()
        return fingerprints(source), _imports(source)
    except (OSError, ValueError, SyntaxError, RecursionError) as e:
        _warn(f"cannot read {path}: {e}")
        return {}, set()


def _local_modules(path, imports, root):
    """The files behind the imports: searched beside the script, then in the folders above it up to the project."""
    above = [d for d in path.parents if d.is_relative_to(root)] or [path.parent]
    files = set()
    for level, name in imports:
        for folder in (path.parents[level - 1:level] if level else above):
            parts = name.split(".") if name else []
            tries = [folder.joinpath(*parts[:n], "__init__.py") for n in range(0 if level else 1, len(parts) + 1)]
            tries += [folder.joinpath(*parts[:-1], parts[-1] + ".py")] if parts else []
            found = [p.resolve() for p in tries if p.is_file()]
            if found:
                files.update(found)
                break
    return files


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def shot_functions(root, plan=()):
    """{file: {fingerprint: function}} of timeline/shots/ and of the scripts the plan's blender scenes
    use, with the local modules those import, without the kit's functions."""
    root = pathlib.Path(root).resolve()
    scripts = {(root / s["script"]).resolve() for s in plan if s.get("type") == "blender" and s.get("script")}
    queue = [p for p in scripts if p.is_file()]
    read = {p: _read(p)[0] for p in (root / "timeline" / "shots").rglob("*.py")}
    followed = set()
    while queue:
        path = queue.pop()
        if path not in followed:
            followed.add(path)
            read[path], imports = _read(path)
            queue += _local_modules(path, imports, root)
    kit = set(_load_json(KNOWN)["kit"])
    kit_file = pathlib.Path(os.environ.get("DEMO_BLENDER_KIT") or os.path.join(HERE, "..", "blender"), "dvkit.py")
    if read and kit_file.is_file():
        kit |= set(_read(kit_file)[0])
    found = {}
    for path in sorted(read):
        name = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        found[name] = {k: v for k, v in read[path].items() if k not in kit}
    return found


def _history_path(root):
    path = os.environ.get("DEMO_SCENERY_HISTORY") or os.path.join(os.path.expanduser("~"), ".demo-video", "scenery.json")
    return os.path.join(os.path.abspath(root), path)


def _history(root):
    path = _history_path(root)
    if not os.path.exists(path):
        return []
    try:
        films = _load_json(path)["films"]
        if not isinstance(films, list):
            raise TypeError("films must be a list")
        good = [f for f in films if isinstance(f, dict) and isinstance(f.get("project"), str)
                and isinstance(f.get("functions"), dict) and isinstance(f.get("world"), dict)]
        if len(good) < len(films):
            _warn(f"{len(films) - len(good)} films in the history {path} are not in the expected form and are ignored")
        return good
    except (OSError, ValueError, KeyError, TypeError) as e:
        _warn(f"cannot read the history {path}: {e!r}")
        return []


def _project(root):
    return os.path.normcase(os.path.realpath(root))


def _called(name):
    return name if name == MODULE else f"{name}()"


def reuse_flags(cfg, root, plan=()):
    if (cfg.get("world") or {}).get("reuse"):
        return []
    shots = {name: found for name, found in shot_functions(root, plan).items() if found}
    if not shots:
        return []
    known = _load_json(KNOWN)
    used = {k: (name, known["film"]) for k, name in known["functions"].items()}
    for film in _history(root):
        if film["project"] != _project(root):
            where = f"{film['project']} ({film.get('date', 'no date')})"
            used.update({k: (name, where) for k, name in film["functions"].items() if k not in used})
    preview = " and run --preview" if cfg.get("director") else ""
    return [f"reused scenery: {name}: {_called(function)} is {_called(used[key][0])} from {used[key][1]}. Design scenery "
            f"for this scenario, or, after the user agreed, set world.reuse: \"<reason>\" in brand.yaml{preview}"
            for name, found in shots.items() for key, function in found.items() if key in used]


def world_flags(cfg, plan):
    if not any(scene.get("type") == "blender" for scene in plan):
        return []
    world = cfg.get("world") or {}
    missing = [k for k in KEYS if (world.get(k) is None if k == "props" else not world.get(k))]
    if not missing:
        return []
    return [f"world: in brand.yaml is missing {', '.join(missing)} (a film with 3D shows the user its world)"]


def film_flags(cfg, plan, root):
    """Film-level messages for --plan and --preview."""
    flags = world_flags(cfg, plan) + reuse_flags(cfg, root, plan)
    palette = {k: str(v).lower() for k, v in (cfg.get("palette") or {}).items() if k in DEFAULT_PALETTE}
    if cfg.get("director") and palette in EXAMPLE_PALETTES:
        flags.append("palette: these are the colours of a shipped example, choose them for this film")
    return flags


def record(cfg, plan, root):
    """Remember this film. A project has one entry, with every function its films used."""
    world = cfg.get("world") or {}
    functions = {k: v for found in shot_functions(root, plan).values() for k, v in found.items()}
    if not world and not functions:
        return
    project = _project(root)
    films = _history(root)
    for old in films:
        if old["project"] == project:
            functions = {**old["functions"], **functions}
    films = [f for f in films if f["project"] != project]
    films.append({"project": project, "date": datetime.date.today().isoformat(), "world": world,
                  "functions": functions})
    path = _history_path(root)
    temp = None
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix="scenery-", suffix=".tmp", dir=os.path.dirname(path))
        with open(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"films": films[-KEEP_FILMS:]}, f, indent=1)
        os.replace(temp, path)
    except OSError as e:
        _warn(f"cannot write the history {path}: {e}")
        if temp:
            with contextlib.suppress(OSError):
                os.remove(temp)


def recent(root):
    """One line per earlier film of other projects, newest first."""
    films = [f for f in reversed(_history(root)) if f["project"] != _project(root) and f["world"]]
    return [f"{f.get('date', '')}  {f['world'].get('place') or '?'}; hero: {f['world'].get('hero') or '?'}; "
            f"palette: {f['world'].get('palette') or '?'}" for f in films[:SHOW_FILMS]]


def main(argv):
    if argv[1:] not in (["check"], ["check-reuse"], ["record"], ["recent"]):
        sys.exit("usage: python scenery.py check|check-reuse|record|recent")
    root = os.environ.get("DEMO_ROOT", ".")
    if argv[1] == "recent":
        worlds = recent(root)
        if worlds:
            print("  worlds of your last films, choose a different one:")
            print("\n".join(f"    {w}" for w in worlds))
        return 0
    cfg = _load_json(CONFIG)
    plan = _load_json(PLAN)["scenes"] if os.path.exists(PLAN) else []
    if argv[1] == "record":
        record(cfg, plan, root)
        return 0
    if argv[1] == "check" and not any(scene.get("type") == "blender" for scene in plan):
        return 0
    stops = reuse_flags(cfg, root, plan)
    if argv[1] == "check":
        missing = world_flags(cfg, plan)
        if cfg.get("director"):
            stops = missing + stops
        else:
            for message in missing:
                _warn(message)
    for message in stops:
        print(message, file=sys.stderr)
    return 1 if stops else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
