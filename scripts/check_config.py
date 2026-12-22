"""Are the settings filled in? Exit 1, naming every one that is not.

    python scripts/check_config.py                                              the shared settings
    DATABRICKS_BUNDLE_ROOT=spaces/<key> python scripts/check_config.py          and one space's
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_data as M                                                       # noqa: E402
import space_lib as S                                                      # noqa: E402

PLACEHOLDER = re.compile(r"<[^<>]+>")


def placeholders(node, path: str = "") -> list[str]:
    """'setting = value' for every setting that still holds a <placeholder>, in a key or a value."""
    if isinstance(node, dict):
        out = []
        for key, value in node.items():
            if key == "description":                 # explains a variable, and may say <this> itself
                continue
            where = f"{path}.{key}" if path else str(key)
            out += [f"{where} (the name is still a placeholder)"] if PLACEHOLDER.search(str(key)) else \
                placeholders(value, where)
        return out
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in placeholders(v, f"{path}[{i}]")]
    return [f"{path} = {node}"] if isinstance(node, str) and PLACEHOLDER.search(node) else []


def shared_names(configs: dict[str, dict]) -> list[str]:
    """Spaces that share a bundle name or a title. With one name they would overwrite each other's deployment."""
    out, seen = [], {}
    for space, cfg in configs.items():
        for what, value in (("bundle.name", (cfg.get("bundle") or {}).get("name")),
                            ("space_title", ((cfg.get("variables") or {}).get("space_title") or {}).get("default"))):
            other = seen.setdefault((what, value), space)
            if other != space:
                out.append(f"spaces/{other} and spaces/{space} have the same {what}, {value!r}: each needs its own")
    return out


def main() -> int:
    space = S.space_dir() if os.environ.get("DATABRICKS_BUNDLE_ROOT") else None
    todo = placeholders(S.config(space))
    if todo:
        print("The settings are not filled in yet (config/project.yml"
              + (f", or {space.name}/space.yml" if space else "") + "):")
        for line in todo:
            print(f"  {line}")
        return 1
    clashes = shared_names({p.parent.name: S.config(p.parent) for p in sorted(S.SPACES.glob("*/space.yml"))})
    if clashes:
        print("\n".join(f"ERROR: {c}" for c in clashes))
        return 1
    if space:
        for target in ("qa", "prod"):
            M.data_map(target)
    print("Settings OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
