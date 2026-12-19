"""Command-line entry point. Run from the repository root."""
import argparse
import os
import shutil
import sys
import tempfile

import yaml

from .project import ROOT, SOURCE, TARGETS, build, config, digest, dumps, folder, require, save_files, source
from .release import release
from .space import canonical, transform
from .workspace import Workspace


def check(key, c, raw):
    for env in TARGETS:
        doc = transform(raw, c, env)
        files = build(key, c, env, doc)
        print(f"{key} / {env} OK · {len(doc['benchmarks']['questions'])} benchmarks · {digest(files)[:12]}")


def export(key, c, replace):
    dest = folder(key) / SOURCE
    require(not dest.is_symlink() and (replace or not dest.exists()), "Use --replace for an existing export.")
    _, raw = Workspace(c["dev"]).read(c["dev"]["space_id"])
    doc = canonical(raw)
    check(key, c, doc)
    with tempfile.NamedTemporaryFile(mode="w", dir=dest.parent, delete=False, encoding="utf-8") as temp:
        temp.write(dumps(doc))
    os.replace(temp.name, dest)
    print(f"Exported {dest.relative_to(ROOT)}. Review the diff before committing.")


def main():
    cli = argparse.ArgumentParser(prog="python -m genie", description="Promote Databricks Genie spaces through Git.")
    commands = cli.add_subparsers(dest="action", required=True)
    for name, desc in [
        ("init", "Create a space folder with a starter configuration."),
        ("export", "Read the configured DEV space into the local source file."),
        ("check", "Check one space, or the example and all spaces, offline."),
        ("render", "Write a local bundle preview under .build/."),
        ("bind", "Associate existing remote space and deployment state once."),
        ("plan", "Validate against the target and inspect the plan without deploying."),
        ("deploy", "Apply the checked plan and run live tests. Use the release workflow in CI."),
    ]:
        sub = commands.add_parser(name, help=desc)
        if name == "check":
            sub.add_argument("space", nargs="?")
        else:
            sub.add_argument("space")
        if name in ("render", "plan", "deploy", "bind"):
            sub.add_argument("target", choices=TARGETS)
        if name in ("plan", "deploy"):
            sub.add_argument("--allow-create", action="store_true")
        if name == "bind":
            sub.add_argument("--confirm-id", required=True)
        if name == "export":
            sub.add_argument("--replace", action="store_true")
    args = cli.parse_args()
    key = args.space
    if args.action == "check" and key is None:
        keys = ["example"]
        for path in sorted((ROOT / "spaces").iterdir()):
            if path.is_dir():
                require(path.name != "example", "The key example is reserved.")
                keys.append(path.name)
        for name in keys:
            check(name, config(name), source(name))
        return
    path = folder(key)
    if args.action not in ("render", "check"):
        require(key != "example", "The example is for offline use.")
    if args.action == "init":
        path.mkdir(exist_ok=False)
        shutil.copyfile(folder("example") / "config.yml", path / "config.yml")
        print(f"Edit {path.relative_to(ROOT)}/config.yml, then run python -m genie export {key}")
        return
    c = config(key)
    if args.action == "export":
        export(key, c, args.replace)
        return
    raw = source(key)
    if args.action == "check":
        check(key, c, raw)
    elif args.action == "render":
        dest = ROOT / ".build" / key / args.target
        if dest.exists():
            require(all(f.name in {"databricks.yml", SOURCE} and f.is_file() and not f.is_symlink()
                        for f in dest.iterdir()), f"Unexpected files in preview directory {dest}.")
        save_files(build(key, c, args.target, transform(raw, c, args.target)), dest)
        print(dest)
    else:
        release(key, c, raw, args.target, args.action, getattr(args, "allow_create", False),
                getattr(args, "confirm_id", None))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
        sys.exit(f"Stopped: {exc}")
