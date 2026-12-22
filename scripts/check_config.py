"""Is config/project.yml filled in? Exit 1, naming every setting that is not.

    python scripts/check_config.py
"""
from __future__ import annotations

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


def main() -> int:
    todo = placeholders(S.config())
    if todo:
        print("config/project.yml is not filled in yet:")
        for line in todo:
            print(f"  {line}")
        return 1
    for target in ("qa", "prod"):
        M.data_map(target)
    print("config/project.yml OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
