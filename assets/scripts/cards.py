"""cards.py: fill the card templates (templates/cards/) from a scene's fields.

A brand.yaml scene `{ type: html_mockup, card: <name>, fields: {...} }` names a
template instead of a hand-made HTML file. apply-brand.py renders it with the
brand palette and fonts into .build/card-<N>.html. Pure: no writes.
"""
import base64
import html
import os
import re

CARDS = {
    "title": {"required": ("title",), "optional": ("subtitle",)},
    "problem": {"required": ("title",), "optional": ("label", "body", "meta")},
    "metric": {"required": ("before", "after"), "optional": ("label",)},
    "evidence": {"required": ("image",), "optional": ("caption", "zoom")},
    "cta": {"required": ("title",), "optional": ("command", "url")},
}
META_MAX = 4
IMAGE_TYPES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}
ZOOM_RANGES = {"x": (0, 1), "y": (0, 1), "scale": (1, 4)}


def render(text, subs):
    """Replace {{key}} with subs[key] in one pass (inserted values are not rescanned).
    Unknown placeholders are left as-is and returned in the `missing` set."""
    missing = set()

    def repl(m):
        key = m.group(1).strip()
        if key in subs:
            return str(subs[key])
        missing.add(key)
        return m.group(0)

    out = re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", repl, text)
    return out, missing


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _text(value, field):
    if _blank(value):
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"{field} must be text")
    return html.escape(str(value).strip())


def _mapping(value, field, required, optional=()):
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a mapping with {', '.join(required)}")
    unknown = sorted(set(value) - set(required) - set(optional))
    if unknown:
        raise ValueError(f"unknown field {field}.{unknown[0]} (known: {', '.join(required + optional)})")
    for key in required:
        if _blank(value.get(key)):
            raise ValueError(f"missing field {field}.{key}")
    return value


def _meta(value):
    if _blank(value):
        return ""
    if not isinstance(value, list):
        raise ValueError("meta must be a list of short strings")
    if len(value) > META_MAX:
        raise ValueError(f"meta has {len(value)} items, at most {META_MAX}")
    return "".join(f'<li class="fit">{_text(item, "meta item")}</li>' for item in value if not _blank(item))


def _image(path, project_root):
    if not isinstance(path, str):
        raise ValueError("image must be a file path")
    mime = IMAGE_TYPES.get(os.path.splitext(path)[1].lower())
    if mime is None:
        raise ValueError(f"image {path}: use a png, jpg, webp file")
    full = os.path.join(project_root, path)
    if not os.path.isfile(full):
        raise ValueError(f"image not found: {path} (paths are relative to the project root)")
    with open(full, "rb") as f:
        return f"data:image/{mime};base64," + base64.b64encode(f.read()).decode("ascii")


def _zoom(value):
    if value is None:
        return ""
    zoom = _mapping(value, "zoom", tuple(ZOOM_RANGES))
    parts = []
    for key, (lo, hi) in ZOOM_RANGES.items():
        v = zoom[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise ValueError(f"zoom.{key} must be a number from {lo} to {hi}, got {v!r}")
        parts.append(f"{v:g}")
    return " ".join(parts)


def _fill(name, f, project_root):
    if name == "metric":
        before = _mapping(f["before"], "before", ("value", "caption"))
        after = _mapping(f["after"], "after", ("value", "caption"))
        return {"card_label": _text(f.get("label"), "label"),
                "card_before_value": _text(before["value"], "before.value"),
                "card_before_caption": _text(before["caption"], "before.caption"),
                "card_after_value": _text(after["value"], "after.value"),
                "card_after_caption": _text(after["caption"], "after.caption")}
    if name == "evidence":
        return {"card_image": _image(f["image"], project_root),
                "card_caption": _text(f.get("caption"), "caption"),
                "card_zoom": _zoom(f.get("zoom"))}
    keys = {f"card_{k}": _text(f.get(k), k) for k in CARDS[name]["required"] + CARDS[name]["optional"]
            if k != "meta"}
    if name == "problem":
        keys["card_label"] = keys["card_label"] or "Bug report"
        keys["card_meta"] = _meta(f.get("meta"))
    return keys


def render_card(name, fields, subs, project_root, template_dir):
    """The filled HTML of card `name`. Raises ValueError naming what is wrong."""
    spec = CARDS.get(name)
    if spec is None:
        raise ValueError(f"unknown card {name!r}, use one of: {', '.join(CARDS)}")
    fields = {} if fields is None else fields
    if not isinstance(fields, dict):
        raise ValueError(f"card {name}: fields must be a mapping")
    known = spec["required"] + spec["optional"]
    unknown = sorted(set(fields) - set(known))
    if unknown:
        raise ValueError(f"card {name}: unknown field {unknown[0]} (known: {', '.join(known)})")
    for key in spec["required"]:
        if _blank(fields.get(key)):
            raise ValueError(f"card {name}: missing field {key}")
    try:
        keys = _fill(name, fields, project_root)
    except ValueError as e:
        raise ValueError(f"card {name}: {e}") from None
    with open(os.path.join(template_dir, "base.html"), encoding="utf-8") as fh:
        base = fh.read()
    with open(os.path.join(template_dir, name + ".html"), encoding="utf-8") as fh:
        body = fh.read()
    out, _missing = render(base.replace("{{card_content}}", body), {**subs, **keys})
    return out
