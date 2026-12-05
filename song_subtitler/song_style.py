"""Load and validate the approved visual profile plus optional per-song overrides."""
from functools import lru_cache
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_object(path):
    def no_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path.name}: duplicate style field {key!r}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=no_duplicates)


@lru_cache(maxsize=1)
def validated_schema():
    from jsonschema import Draft202012Validator
    return Draft202012Validator(read_object(HERE / "song_style.schema.json"))


def load_style(override=None):
    if isinstance(override, Path):
        override = read_object(override)
    if override is None:
        override = {}
    defaults = read_object(HERE / "song_style.json")
    validator = validated_schema()
    for part in (defaults, override):
        error = next(validator.iter_errors(part), None)
        if error is not None:
            location = ".".join(str(key) for key in error.absolute_path) or "(root)"
            raise ValueError(f"style {location}: {error.message}")
    style = {k: (v | override.get(k, {}) if isinstance(v, dict) else override.get(k, v))
             for k, v in defaults.items()}
    for value in (style["panel"]["blur_radius"], style["panel"]["edge_feather"], style["panel"]["tint_opacity"]):
        if not math.isfinite(value):
            raise ValueError("style panel values must be finite")
    p = style["panel"]
    if p["right"] <= p["left"] or p["bottom"] <= p["top"]:
        raise ValueError("style panel must have a positive width and height")
    gap = style["hebrew"]["center_y"] - style["source"]["center_y"]
    if gap < (style["source"]["size"] + style["hebrew"]["size"]) / 2:
        raise ValueError("style text rows must have space for both nominal font sizes")
    return style
