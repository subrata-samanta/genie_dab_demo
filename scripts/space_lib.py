"""Shared helpers for the Genie space JSON (Databricks' serialized-space format, as `bundle generate` writes it)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SPACES = ROOT / "spaces"
SPACE_JSON = "genie_space.geniespace.json"


def space_dir() -> Path:
    """The space to work on: DATABRICKS_BUNDLE_ROOT, which tells the Databricks CLI the same thing."""
    root = os.environ.get("DATABRICKS_BUNDLE_ROOT")
    if not root:
        raise SystemExit("Which space? Run: export DATABRICKS_BUNDLE_ROOT=spaces/<key>")
    return ROOT / root


def space_file() -> Path:
    return space_dir() / SPACE_JSON


def space_keys() -> list[str]:
    """The spaces under version control: the folders in spaces/ that hold an exported space."""
    return sorted(p.parent.name for p in SPACES.glob(f"*/{SPACE_JSON}"))


def _merge(base: dict, extra: dict) -> dict:
    """extra over base, the way the bundle merges the files it includes."""
    out = dict(base)
    for key, value in extra.items():
        both = isinstance(value, dict) and isinstance(out.get(key), dict)
        out[key] = _merge(out[key], value) if both else value
    return out


def config(space: Path | None = None) -> dict:
    """The shared settings, config/*.yml, with one space's space.yml over them if given."""
    merged: dict = {}
    for path in sorted((ROOT / "config").glob("*.yml")) + ([space / "space.yml"] if space else []):
        merged = _merge(merged, yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    return merged


def setting(*path: str):
    """One setting of the space being worked on, e.g. setting('variables', 'space_title', 'default')."""
    node = config(space_dir())
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise SystemExit(f"{'.'.join(path)} is not set, in config/project.yml or this space's space.yml")
        node = node[key]
    return node


# id-bearing lists, with the words a reader understands
SECTIONS = {
    ("config", "sample_questions"): "sample question",
    ("instructions", "text_instructions"): "instruction",
    ("instructions", "example_question_sqls"): "trusted example SQL",
    ("instructions", "sql_functions"): "trusted SQL function",
    ("instructions", "join_specs"): "join",
    ("instructions", "sql_snippets", "filters"): "SQL filter",
    ("instructions", "sql_snippets", "expressions"): "SQL expression",
    ("instructions", "sql_snippets", "measures"): "SQL measure",
    ("benchmarks", "questions"): "benchmark question",
}
DATA_SOURCES = {("data_sources", "tables"): "table", ("data_sources", "metric_views"): "metric view"}
HEX32 = re.compile(r"^[0-9a-f]{32}$")
_SORT_KEYS = ("id", "identifier", "column_name", "name")


def load(path: Path | str | None = None) -> dict:
    return json.loads(Path(path or space_file()).read_text(encoding="utf-8"))


def dumps(space: dict) -> str:
    """The exact text `bundle generate genie-space` writes."""
    return json.dumps(space, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def normalise(value):
    """Lists of objects sorted by id / identifier / column_name / name, so two exports compare equal."""
    if isinstance(value, dict):
        return {k: normalise(v) for k, v in value.items()}
    if isinstance(value, list):
        items = [normalise(v) for v in value]
        if items and all(isinstance(v, dict) for v in items):
            for key in _SORT_KEYS:
                if all(key in v for v in items):
                    return sorted(items, key=lambda v: str(v[key]))
        return items
    return value


def order_differences(value, path: str = "") -> list[str]:
    """Paths of lists whose order differs from normalise() (information only: Databricks' export order is fine)."""
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            out += order_differences(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += order_differences(v, f"{path}[{i}]")
        if value and all(isinstance(v, dict) for v in value):
            key = next((k for k in _SORT_KEYS if all(k in v for v in value)), None)
            if key and [str(v[key]) for v in value] != sorted(str(v[key]) for v in value):
                out.append(f"{path} (not in {key} order)")
    return out


def get(space: dict, path: tuple) -> list:
    node = space
    for key in path:
        node = node.get(key, {}) if isinstance(node, dict) else {}
    return node if isinstance(node, list) else []


def text(lines) -> str:
    return "".join(lines) if isinstance(lines, list) else str(lines or "")


def label(item: dict) -> str:
    """A human-readable name for one item of a section."""
    for key in ("question", "display_name", "alias", "identifier", "title"):
        if key in item:
            return " ".join(text(item[key]).split())[:100]
    if "content" in item:
        first = next((l.strip("# \n") for l in item["content"] if l.strip("# \n")), "")
        return f"{first[:80]}…"
    return str(item.get("id", "?"))
