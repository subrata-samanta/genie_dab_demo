"""Create the folder of a new space, from templates/space. The bootstrap workflow runs it.

    databricks genie get-space <space id> -o json > dev_space.json
    python scripts/new_space.py <key> dev_space.json

The title and description come from the dev space. A folder that already has a space.yml keeps it.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import space_lib as S                                                      # noqa: E402

KEY = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


def create(key: str, dev_space: dict, spaces: Path) -> Path:
    if not KEY.fullmatch(key) or key == "all":
        raise SystemExit(f"{key!r} can't be a space's key: use lower-case letters, digits and single hyphens, "
                         f"for example supply-chain (and not 'all')")
    folder = spaces / key
    if (folder / S.SPACE_JSON).exists():
        raise SystemExit(f"spaces/{key} already exists on main: that space is already bootstrapped. "
                         f"Pick another key for a new space.")
    title = re.sub(r"\s*\[(dev|qa)\]$", "", dev_space.get("title") or key, flags=re.IGNORECASE)
    values = {"<key>": key, "<title>": json.dumps(title, ensure_ascii=False),
              "<description>": json.dumps(dev_space.get("description") or "", ensure_ascii=False)}
    folder.mkdir(parents=True, exist_ok=True)
    for template in sorted((S.ROOT / "templates" / "space").glob("*.yml")):
        if not (folder / template.name).exists():
            (folder / template.name).write_text(
                re.sub("|".join(values), lambda m: values[m.group()], template.read_text(encoding="utf-8")),
                encoding="utf-8")
    return folder


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print("Created", create(sys.argv[1], S.load(sys.argv[2]), S.SPACES).relative_to(S.ROOT))
