"""Plan and apply a single reviewed Genie bundle, then verify the live space."""
import tempfile
from pathlib import Path

from .project import build, digest, loads, require, save_files
from .space import canonical, transform
from .workspace import SPACES, Workspace, identifier, report

RESOURCE = "resources.genie_spaces.genie_space"


def guard(plan, expected_id, allow_create):
    require(plan.get("plan_version") == 2, "Unexpected plan format. Check the CLI pin.")
    entries = plan["plan"]
    require(RESOURCE in entries and not entries.keys() - {RESOURCE, RESOURCE + ".permissions"},
            "Plan must contain exactly the requested Genie space and optionally its permissions.")
    for key, row in entries.items():
        require(row.get("action") in {"create", "update", "skip"},
                f"Blocked unsafe or unknown operation on {key}.")
    entry = entries[RESOURCE]
    action = entry["action"]
    if action == "create":
        require(expected_id is None and allow_create and not entry.get("id"),
                "Creation blocked. Bind an existing space or explicitly allow a new one with a null ID.")
    else:
        require(expected_id and not allow_create, "Pin the existing space ID and turn off first creation.")
        require(entry.get("id", expected_id) == expected_id, "Plan points at a different space.")
        etag = entry.get("changes", {}).get("etag", {})
        if etag.get("old") is not None:
            require(etag["old"] == etag.get("remote"),
                    "Live edits detected. Reconcile changes and review the target before rebinding.")
    return action


def release(key, config, raw, target, operation, allow_create=False, confirmation=None):
    env = config[target]
    expected = env["space_id"]
    doc = transform(raw, config, target)
    title = config["title"] + env["suffix"]
    files = build(key, config, target, doc)
    client = Workspace(env)
    report(f"### {key} · {target} · {operation}")
    report(f"Source SHA-256 `{digest(raw)}`")
    report(f"Rendered bundle SHA-256 `{digest(files)}`")

    # No runner files or unrelated bundles are synced. Keep the plan outside the bundle.
    with tempfile.TemporaryDirectory(prefix="genie-") as temp:
        work = Path(temp) / "bundle"
        save_files(files, work)

        def bundle(*args):
            return client.run("bundle", *args, "-t", target, cwd=work, timeout=900)

        def current_id():
            summary = loads(bundle("summary", "--force-pull", "-o", "json"))
            return summary["resources"]["genie_spaces"]["genie_space"].get("id")

        validated = loads(bundle("validate", "-o", "json"))
        ws = validated["workspace"]
        expected_path = f"{config['deployment_root']}/genie-{key}/{target}"
        require(ws["host"].rstrip("/") == env["host"] and ws["root_path"] == expected_path,
                "Resolved host or deployment root differs from config.yml.")
        require(validated["resources"]["genie_spaces"]["genie_space"]["warehouse_id"] == env["warehouse_id"],
                "Resolved warehouse differs from config.yml.")
        if operation == "bind":
            require(expected and expected == confirmation, "Confirm the configured target ID to bind.")
            require(not current_id(), "This bundle already has an ID. Check its state before rebinding.")
            client.read(expected)
            bundle("deployment", "bind", "genie_space", expected, "--auto-approve")
            require(current_id() == expected, "Binding could not be verified.")
            report(f"Bound space `{expected}`. Review a plan before deploying.")
            return

        require(operation in {"plan", "deploy"}, "Invalid operation.")
        client.preflight(env, doc)
        raw_plan = bundle("plan", "-o", "json")
        plan = loads(raw_plan)
        action = guard(plan, expected, allow_create)
        require((current_id() or None) == expected, "Bundle state and configured ID differ. Check binding.")
        if action == "create":
            for item in client.pages(SPACES, "spaces"):
                require(item["title"].strip().casefold() != title.strip().casefold(),
                        "A visible space already has this title. Check its ID and bind it instead.")
        else:
            meta, _ = client.read(expected)
            observed = plan["plan"][RESOURCE].get("remote_state", {}).get("etag")
            require(not observed or observed == meta.get("etag"), "Target changed while planning.")
        acl = plan["plan"].get(RESOURCE + ".permissions", {}).get("action", "none")
        report(f"Planned space operation **{action}**. Permissions operation **{acl}**.")
        changes = plan["plan"][RESOURCE].get("changes", {})
        fields = [field for field in ("title", "description", "warehouse_id", "serialized_space", "parent_path")
                  if changes.get(field, {}).get("action") == "update"]
        if fields:
            report("Changed fields · " + ", ".join(fields))
        if operation == "plan":
            return

        plan_path = Path(temp) / "checked-plan.json"
        plan_path.write_text(raw_plan, encoding="utf-8")
        resources = ws["resource_path"]
        require(resources.startswith(expected_path + "/"), "Unexpected workspace resource path.")
        client.run("workspace", "mkdirs", resources.removeprefix("/Workspace"))
        bundle("deploy", "--plan", str(plan_path), "--auto-approve")
        sid = identifier(current_id())
        report(f"Deployed space ID `{sid}`. Post-deployment checks follow.")
        require(expected is None or sid == expected, "Space ID changed unexpectedly.")
        meta, live = client.read(sid)
        require(meta["title"] == title and meta["warehouse_id"] == env["warehouse_id"],
                "Deployed title or warehouse does not match the intended target.")
        require(canonical(live) == doc, "Live definition differs from the reviewed rendering.")
        client.smoke(sid, config["quality"]["smoke_question"])
        if target == "qa":
            client.benchmark(sid, doc, config["quality"])
        report(f"**{target.upper()} checks passed.**")
