"""Static checks of a space's JSON (no workspace needed). Exit 1 on an error.

    export DATABRICKS_BUNDLE_ROOT=spaces/<key>
    python scripts/check_space.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_data as M                                                       # noqa: E402
import space_lib as S                                                      # noqa: E402

V1_FIELDS = {"get_example_values": "enable_format_assistance", "build_value_dictionary": "enable_entity_matching"}


def check(space: dict, text: str, maps: dict[str, dict[str, str]]) -> tuple[list[str], list[str], list[str]]:
    errors, warnings, notes = [], [], []
    if not isinstance(space.get("version"), int):
        errors.append("missing integer 'version'")
    if text != S.dumps(space):
        errors.append("the file is not formatted the way `bundle generate` writes it (2-space indent, sorted keys); "
                      "re-export it from dev instead of editing it by hand")
    order = S.order_differences(space)
    if order:
        notes.append(f"{len(order)} list(s) in Databricks' export order (fine; order is ignored when comparing "
                     f"versions): {', '.join(order)}")
    if not S.get(space, ("data_sources", "tables")) and not S.get(space, ("data_sources", "metric_views")):
        errors.append("the space has no data sources")
    seen = {}
    for path, kind in S.SECTIONS.items():
        for item in S.get(space, path):
            i = item.get("id")
            if not i or not S.HEX32.match(str(i)):
                errors.append(f"{kind} {S.label(item)!r}: id must be 32 lowercase hex characters, got {i!r}")
            elif i in seen:
                errors.append(f"duplicate id {i} ({seen[i]} and {kind})")
            seen[i] = kind
    if space.get("version", 0) >= 2:
        for t in S.get(space, ("data_sources", "tables")):
            for c in t.get("column_configs") or []:
                for old, new in V1_FIELDS.items():
                    if old in c:
                        errors.append(f"{t.get('identifier')}.{c.get('column_name')}: '{old}' is a version 1 field; "
                                      f"version 2 uses '{new}'")
    for target, mapping in maps.items():
        missing = M.uncovered(space, mapping)
        if missing:
            errors.append(f"data_map does not say what these are called in {target}, so {target} would "
                          f"read dev data: {', '.join(missing)}. Add them, or their catalog or schema, to "
                          f"targets.{target}.variables.data_map in config/project.yml, or in space.yml if only this space "
                          f"reads them (if the name is the same there, map it to itself).")
    graded = [b for b in S.get(space, ("benchmarks", "questions"))
              if any(a.get("format") == "SQL" and a.get("content") for a in b.get("answer", []))]
    if not graded:
        warnings.append("no benchmark question has an expected SQL answer: the QA benchmark gate will fail. "
                        "Add benchmarks in the dev space (Benchmarks tab).")
    return errors, warnings, notes


def main() -> int:
    if not S.space_file().exists():
        print(f"{S.space_file()} does not exist yet: run the bootstrap workflow first.")
        return 1
    text = S.space_file().read_text(encoding="utf-8")
    errors, warnings, notes = check(S.load(), text, {t: M.data_map(t) for t in ("qa", "prod")})
    for n in notes:
        print(f"note: {n}")
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    counts = {kind: len(S.get(S.load(), path)) for path, kind in {**S.DATA_SOURCES, **S.SECTIONS}.items()}
    print("space:", ", ".join(f"{n} {k}(s)" for k, n in counts.items() if n))
    print("OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
