"""Project settings, validation and isolated bundle rendering. No network calls."""
import hashlib
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "space.geniespace.json"
TARGETS = ("qa", "prod")
KEY = re.compile(r"[a-z][a-z0-9-]{0,49}")
ID = re.compile(r"[0-9a-f]{32}")
PART = re.compile(r"[A-Za-z0-9_-]+")
HOST = re.compile(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+")
WAREHOUSE = re.compile(r"[a-f0-9]{16}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate key: {key}")
        result[key] = value
    return result


class Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        return unique(self.construct_pairs(node, deep=deep))


def loads(text):
    return json.loads(text, object_pairs_hook=unique)


def dumps(value):
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def digest(value):
    return hashlib.sha256(dumps(value).encode()).hexdigest()


def folder(key):
    require(KEY.fullmatch(key), "Use a lowercase space key with letters, digits and hyphens.")
    if key == "example":
        return ROOT / "examples" / "orders"
    path = ROOT / "spaces" / key
    require(not path.is_symlink(), "Space directories cannot be symlinks.")
    return path


def validate_keys(node, required, optional=()):
    require(isinstance(node, dict), f"Expected a mapping with {required}")
    missing = set(required) - node.keys()
    extra = node.keys() - set(required) - set(optional)
    require(not missing, f"Missing settings: {missing}")
    require(not extra, f"Unknown settings: {extra}")


def validate_name(name, size):
    parts = name.split(".")
    require(len(parts) == size and all(PART.fullmatch(p) for p in parts),
            f"Expected a plain {size}-part Unity Catalog name, got {name!r}")


def clean(text):
    return (isinstance(text, str) and bool(text.strip()) and "${" not in text
            and "\r" not in text and "\n" not in text)


def config(key):
    path = folder(key) / "config.yml"
    require(path.is_file() and not path.is_symlink(), f"Missing regular file {path}")
    c = yaml.load(path.read_text(encoding="utf-8"), Loader=Loader)
    validate_keys(c, ["title", "description", "deployment_root", "dev", "qa", "prod",
                      "namespaces", "quality"], ["objects"])
    require(clean(c["title"]) and clean(c["description"]), "Supply a title and description.")
    require(re.fullmatch(r"/Workspace/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+", c["deployment_root"]),
            "deployment_root must be a fixed directory below /Workspace.")
    for env in ("dev", *TARGETS):
        e = c[env]
        if env == "dev":
            validate_keys(e, ["host", "space_id"])
        else:
            validate_keys(e, ["host", "space_id", "warehouse_id", "suffix"], ["permissions"])
            require(WAREHOUSE.fullmatch(e["warehouse_id"]), f"{env}: quote the 16-digit hex warehouse ID.")
            require(e["suffix"] == "" or clean(e["suffix"]), f"{env}: invalid suffix.")
            if "permissions" in e:
                acl = e["permissions"]
                require(isinstance(acl, list) and acl, f"{env}: omit permissions or supply grants.")
                names = set()
                for grant in acl:
                    validate_keys(grant, ["group_name", "level"])
                    group = grant["group_name"]
                    require(clean(group) and group.lower() not in names, f"{env}: invalid or repeated group.")
                    names.add(group.lower())
                    require(grant["level"] in ("CAN_RUN", "CAN_EDIT", "CAN_MANAGE"), "Invalid group level.")
                require(any(g["level"] == "CAN_MANAGE" for g in acl), "Include a CAN_MANAGE group.")
        require(HOST.fullmatch(e["host"]), f"{env}: use a lowercase HTTPS workspace URL without path.")
        if e["space_id"] is not None or env == "dev":
            require(isinstance(e["space_id"], str) and ID.fullmatch(e["space_id"]),
                    f"{env}: space_id must be a quoted 32-character lowercase hex ID.")
    pairs = [(c[t]["host"], c[t]["space_id"]) for t in ("dev", *TARGETS) if c[t]["space_id"]]
    require(len(set(pairs)) == len(pairs), "DEV, QA and PROD cannot refer to the same space.")
    require(c["qa"]["host"] != c["prod"]["host"] or c["qa"]["suffix"] != c["prod"]["suffix"],
            "Use distinct suffixes when QA and PROD share a workspace.")
    q = c["quality"]
    validate_keys(q, ["min_accuracy", "min_questions", "smoke_question"])
    require(type(q["min_accuracy"]) in (float, int) and 0 < q["min_accuracy"] <= 1,
            "min_accuracy must be in (0, 1].")
    require(type(q["min_questions"]) is int and q["min_questions"] >= 1, "min_questions must be positive.")
    require(clean(q["smoke_question"]), "Choose a non-empty smoke question.")
    require(c["namespaces"], "List the source catalog.schema pairs, including identity mappings.")
    for field, size in (("namespaces", 2), ("objects", 3)):
        rules = c.get(field, {})
        require(isinstance(rules, dict), f"{field} must be a mapping.")
        for src, targets in rules.items():
            validate_name(src, size)
            require(src == src.lower(), f"Use lowercase source keys for {src}.")
            if size == 3:
                require(src.rsplit(".", 1)[0] in c["namespaces"], f"Missing namespace for {src}.")
            validate_keys(targets, TARGETS)
            for dest in targets.values():
                validate_name(dest, size)
    return c


def source(key):
    path = folder(key) / SOURCE
    require(path.is_file() and not path.is_symlink(), f"Export the DEV space to {path} first.")
    return loads(path.read_text(encoding="utf-8"))


def build(key, c, target, content):
    """Create a target-only bundle so an accidentally omitted -t cannot select another workspace."""
    require(target in TARGETS, "Only QA and PROD can be deployment targets.")
    e = c[target]
    name = "genie-" + key
    path = f"{c['deployment_root']}/{name}/{target}"
    spec = yaml.safe_load((ROOT / "bundle" / "databricks.yml").read_text(encoding="utf-8"))
    spec["bundle"]["name"] = name
    spec["targets"] = {target: {"mode": "production",
                               "workspace": {"host": e["host"], "root_path": path}}}
    resource = spec["resources"]["genie_spaces"]["genie_space"]
    resource.update(title=c["title"] + e["suffix"], description=c["description"],
                    warehouse_id=e["warehouse_id"])
    if "permissions" in e:
        resource["permissions"] = e["permissions"]
    return {"databricks.yml": yaml.safe_dump(spec, sort_keys=False, allow_unicode=True),
            SOURCE: dumps(content)}


def save_files(files, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, value in files.items():
        (directory / name).write_text(value, encoding="utf-8")
