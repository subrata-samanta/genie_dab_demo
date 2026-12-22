"""Point the space JSON at a target's data before deploying to that target.

The JSON is exported from the dev space, so it names the dev tables. Bundles do not substitute variables
inside a file_path file, so this rewrites the names, in the pipeline's throw-away checkout, using that
target's data_map (config/project.yml, plus the space's space.yml). Never commit the result.

    export DATABRICKS_BUNDLE_ROOT=spaces/<key>
    python scripts/map_data.py qa

A data_map key is a catalog, a catalog.schema or a catalog.schema.object as dev names it, and its value is
the same thing in the target. The most specific key wins, and names are rewritten once, never in a chain.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import space_lib as S                                                      # noqa: E402

PART = r"(?:`[^`]+`|[A-Za-z_]\w*)"
OBJECT = re.compile(rf"(?<![\w`.])({PART})\.({PART})\.({PART})(?![\w`])")
NAME = re.compile(rf"(?<![\w`.])({PART})\.({PART})(?:\.({PART}))?(?![\w`])")      # also catalog.schema, for prose
AFTER_FROM = re.compile(r"\b(?:from|join)\s+$", re.IGNORECASE)


def data_map(target: str) -> dict[str, str]:
    """The target's data_map, checked, with lower-case keys (Unity Catalog names are case-insensitive)."""
    where = f"targets.{target}.variables.data_map"
    raw = S.setting("targets", target, "variables", "data_map")
    if not isinstance(raw, dict) or not raw:
        raise SystemExit(f"{where} must list the dev names and what they are called in {target}")
    out = {}
    for source, dest in raw.items():
        size = len(str(source).split("."))
        if not isinstance(dest, str) or size > 3 or len(dest.split(".")) != size:
            raise SystemExit(f"{where}: {source!r}: {dest!r} - both sides must be a catalog, a catalog.schema or "
                             f"a catalog.schema.object")
        out[str(source).lower()] = dest
    return out


def resolve(parts: list[str], mapping: dict[str, str]) -> list[str] | None:
    """The target's name for a dev name, or None when no key covers it."""
    for size in range(len(parts), 0, -1):
        dest = mapping.get(".".join(parts[:size]).lower())
        if dest is not None:
            return dest.split(".") + parts[size:]
    return None


def _split(identifier: str) -> list[str]:
    return [p.strip("`") for p in re.findall(r"`[^`]+`|[^.`]+", identifier)]


def _rewrite(pattern: re.Pattern, text: str, mapping: dict[str, str]) -> str:
    def swap(match):
        old = [p for p in match.groups() if p]
        new = resolve([p.strip("`") for p in old], mapping)
        if new is None:
            return match.group()
        return ".".join(f"`{n}`" if o.startswith("`") or not re.fullmatch(r"[A-Za-z_]\w*", n) else n
                        for o, n in zip(old, new))
    return pattern.sub(swap, text)


def _is_sql(node: dict, key: str) -> bool:
    return key == "sql" or (key == "content" and node.get("format") == "SQL")


def apply(node, mapping: dict[str, str], sql: bool = False):
    """The space with every mapped name rewritten: identifiers, SQL and prose."""
    if isinstance(node, dict):
        return {k: ".".join(resolve(_split(v), mapping) or _split(v)) if k == "identifier" and isinstance(v, str)
                else apply(v, mapping, _is_sql(node, k)) for k, v in node.items()}
    if isinstance(node, list):
        return [apply(v, mapping, sql) for v in node]
    if isinstance(node, str):
        # In SQL only three-part names: "sales.amount" there is alias.column, not catalog.schema.
        return _rewrite(OBJECT if sql else NAME, node, mapping)
    return node


def references(space: dict) -> set[str]:
    """Every Unity Catalog object the space names: data sources, functions, and tables in its SQL."""
    found = {".".join(_split(item["identifier"])) for path in [*S.DATA_SOURCES, ("instructions", "sql_functions")]
             for item in S.get(space, path) if item.get("identifier")}
    catalogs = {name.split(".")[0].lower() for name in found}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if _is_sql(node, key):
                    sql = S.text(value)
                    for m in OBJECT.finditer(sql):
                        parts = [p.strip("`") for p in m.groups()]
                        # alias.struct.field looks the same, so take a known catalog or a FROM / JOIN target
                        if parts[0].lower() in catalogs or AFTER_FROM.search(sql[:m.start()]):
                            found.add(".".join(parts))
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(space)
    return found


def uncovered(space: dict, mapping: dict[str, str]) -> list[str]:
    return sorted(n for n in references(space) if resolve(n.split("."), mapping) is None)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    target = sys.argv[1]
    mapping, space = data_map(target), S.load()
    missing = uncovered(space, mapping)
    if missing:
        print(f"ERROR: no data_map entry for {target} covers: {', '.join(missing)}")
        return 1
    S.space_file().write_text(S.dumps(apply(space, mapping)), encoding="utf-8")
    print(f"The space for {target} now reads:")
    for name in sorted(references(space)):
        print(f"  {name} -> {'.'.join(resolve(name.split('.'), mapping))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
