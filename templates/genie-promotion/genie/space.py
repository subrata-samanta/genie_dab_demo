"""Validate version 2 Genie exports. Transform structured identifiers and qualified SQL names."""
import copy
import re

from .project import ID, require, validate_name

SECTIONS = (
    "config.sample_questions", "benchmarks.questions", "instructions.text_instructions",
    "instructions.example_question_sqls", "instructions.join_specs", "instructions.sql_functions",
    "instructions.sql_snippets.filters", "instructions.sql_snippets.expressions",
    "instructions.sql_snippets.measures",
)
RELATION = re.compile(r"--rt=FROM_RELATIONSHIP_TYPE_(?:ONE_TO_ONE|MANY_TO_ONE|ONE_TO_MANY|MANY_TO_MANY)--")
ATOM = r"(?:`[a-zA-Z0-9_-]+`|[A-Za-z_][A-Za-z_0-9-]*)"
FQN = rf"(?<![\w`-])({ATOM})\s*\.\s*({ATOM})\s*\.\s*({ATOM})(?![\w`-])"
# Protect quoted strings and comments before looking for a 3-part name.
TOKENS = re.compile(r"""(?P<literal>'(?:''|\\.|[^'\\])*'|"(?:""|\\.|[^"\\])*"|--[^\n]*|/\*.*?\*/)|"""
                    + FQN, re.DOTALL)
TEXT_REF = re.compile(FQN)
BARE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def collection(obj, path):
    for field in path.split("."):
        if field not in obj:
            return []
        obj = obj[field]
    require(isinstance(obj, list) and all(isinstance(row, dict) for row in obj),
            f"{path} must be an array of objects.")
    return obj


def multiline(items, name):
    require(isinstance(items, list) and all(isinstance(s, str) for s in items)
            and "".join(items).strip(), f"{name} requires a non-empty string array.")
    return "".join(items)


def canonical(raw):
    """Return a validated copy in API-required order, preserving SQL and prose line order."""
    obj = copy.deepcopy(raw)
    require(obj.get("version") == 2, "Export a version 2 Genie space.")
    sources = obj.get("data_sources", {})
    require(not (sources.keys() - {"tables", "metric_views"}),
            "This template supports Unity Catalog tables, views and metric views only.")
    tables = set()
    for field in ("tables", "metric_views"):
        rows = collection(sources, field)
        for row in rows:
            name = row["identifier"]
            validate_name(name.replace("`", ""), 3)
            key = name.replace("`", "").lower()
            require(key not in tables, f"Duplicate data source {name}.")
            tables.add(key)
            cols = collection(row, "column_configs")
            cols.sort(key=lambda x: x["column_name"])
            require(len({c["column_name"].lower() for c in cols}) == len(cols),
                    f"Repeated column on {name}.")
        rows.sort(key=lambda row: row["identifier"])
    require(tables, "Include at least one table, view or metric view.")
    ids = set()
    for path in SECTIONS:
        rows = collection(obj, path)
        for row in rows:
            uid = row.get("id", "")
            require(ID.fullmatch(uid) and uid not in ids, f"Invalid or duplicate ID in {path}.")
            ids.add(uid)
            if path.endswith(("sample_questions", "questions", "example_question_sqls")):
                multiline(row.get("question"), path)
            if path.endswith("example_question_sqls") or ".sql_snippets." in path:
                multiline(row.get("sql"), path)
            if path.endswith("text_instructions"):
                require(len(rows) <= 1, "Only one text instruction is allowed.")
                multiline(row.get("content"), path)
            if path.endswith("sql_functions"):
                validate_name(row["identifier"].replace("`", ""), 3)
            if path.endswith("join_specs"):
                sql = row.get("sql", [])
                require(len(sql) == 2 and sql[0].strip() and RELATION.fullmatch(sql[1]),
                        "A join needs a condition and a relationship annotation.")
                for side in ("left", "right"):
                    require(row[side]["identifier"].replace("`", "").lower() in tables,
                            "Join refers to an undeclared source.")
            if path == "benchmarks.questions":
                answers = row.get("answer", [])
                require(len(answers) == 1 and answers[0].get("format") == "SQL",
                        "Every benchmark must have exactly one SQL answer.")
                multiline(answers[0].get("content"), "Benchmark SQL")
        rows.sort(key=lambda row: (row["id"], row.get("identifier", "")))
    return obj


def transform(raw, config, target):
    """Use exact object overrides first. All mappings are applied once, never in a chain."""
    obj = canonical(raw)
    rules = config["namespaces"]
    overrides = config.get("objects", {})
    require(len(collection(obj, "benchmarks.questions")) >= config["quality"]["min_questions"],
            "Add more SQL benchmarks in DEV before promoting this space.")

    def resolve(parts):
        key = ".".join(parts).lower()
        ns = ".".join(parts[:2]).lower()
        require(ns in rules, f"Unmapped source namespace {ns}. Add it to config.yml.")
        if key in overrides:
            return overrides[key][target]
        return rules[ns][target] + "." + parts[2]

    def replace(match, sql):
        if sql and match.group("literal") is not None:
            return match.group()
        original = match.groups()[-3:]
        parts = [segment.strip("`") for segment in original]
        if not sql and ".".join(parts[:2]).lower() not in rules:
            return match.group()
        mapped = resolve(parts).split(".")
        if not sql and not any("`" in p for p in original):
            return ".".join(mapped)
        return ".".join(f"`{new}`" if old.startswith("`") or not BARE.fullmatch(new) else new
                        for new, old in zip(mapped, original))

    def visit(node):
        if isinstance(node, dict):
            for field, value in node.items():
                if field == "identifier":
                    node[field] = resolve(value.replace("`", "").split("."))
                elif field == "sql" or (field == "content" and node.get("format") == "SQL"):
                    # Join SQL includes a second, separate relationship marker.
                    join = field == "sql" and "left" in node and "right" in node
                    text = multiline(value[:1] if join else value, field)
                    updated = TOKENS.sub(lambda m: replace(m, True), text)
                    if updated != text:
                        node[field] = [updated, value[1]] if join else updated.splitlines(keepends=True)
                else:
                    node[field] = visit(value)
        elif isinstance(node, list):
            return [visit(item) for item in node]
        elif isinstance(node, str):
            return TEXT_REF.sub(lambda m: replace(m, False), node)
        return node

    return canonical(visit(obj))
