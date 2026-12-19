"""Small adapter for the pinned Databricks CLI and the Genie APIs."""
import json
import os
import re
import subprocess
import time

from .project import ID, loads, require

SPACES = "/api/2.0/genie/spaces"


def report(message):
    print(message, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(message + "\n\n")


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), "Invalid or missing Databricks ID.")
    return value


class Workspace:
    def __init__(self, settings):
        host = settings["host"]
        require(not host.endswith(".invalid"), "Replace the example host before connecting.")
        require(os.environ.get("DATABRICKS_HOST", "").rstrip("/") == host,
                "DATABRICKS_HOST must match the selected environment in config.yml.")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            require(os.environ.get("DATABRICKS_CLIENT_ID") and
                    os.environ.get("DATABRICKS_AUTH_TYPE") == "github-oidc",
                    "Set up GitHub environment variables and Databricks federation.")
        require(not os.environ.get("DATABRICKS_WORKSPACE_ID"),
                "Use workspace-specific URLs and unset DATABRICKS_WORKSPACE_ID.")
        version = self.run("version")
        require(re.search(r"\bv?1\.20\.0\b", version), "Use Databricks CLI 1.20.0.")

    def run(self, *args, cwd=None, timeout=300):
        try:
            proc = subprocess.run(["databricks", *args], cwd=cwd, text=True, encoding="utf-8",
                                  capture_output=True, timeout=timeout, check=False)
        except FileNotFoundError as exc:
            raise ValueError("Install Databricks CLI 1.20.0 and check PATH.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"CLI timeout on {args[0]}. Check the workspace before retrying.") from exc
        if proc.returncode:
            # Suppress API response bodies, SQL, plans and auth details in shared runner logs.
            label = " ".join(args[:2])
            error = re.search(r"\b(?:[A-Z]+_){1,6}[A-Z]+\b|\b[45][0-9]{2}\b", proc.stderr)
            code = error.group() if error else f"exit {proc.returncode}"
            if not os.environ.get("GITHUB_ACTIONS") and os.environ.get("GENIE_SHOW_ERRORS") == "1":
                print(proc.stderr)
            raise ValueError(f"Databricks {label} failed ({code}). See docs/runbook.md.")
        return proc.stdout

    def api(self, path, *, body=None, query=None):
        args = ["api", "post" if body is not None else "get", path, "-o", "json"]
        payload = query if body is None else body
        if payload is not None:
            args.extend(["--json", json.dumps(payload)])
        return loads(self.run(*args, timeout=120))

    def pages(self, path, field):
        query, tokens = {"page_size": 100}, set()
        while True:
            page = self.api(path, query=query)
            require(isinstance(page, dict) and isinstance(page.get(field, []), list),
                    f"Unexpected {field} response.")
            yield from page.get(field, [])
            token = page.get("next_page_token")
            if not token:
                return
            require(token not in tokens, "Repeated page token.")
            tokens.add(token)
            query["page_token"] = token

    def read(self, space_id):
        obj = self.api(f"{SPACES}/{identifier(space_id)}", query={"include_serialized_space": True})
        require(obj["space_id"] == space_id, "Unexpected space returned.")
        require(obj.get("serialized_space"), "No definition returned. Check Genie permissions.")
        return obj, loads(obj["serialized_space"])

    def preflight(self, env, doc):
        warehouse = loads(self.run("warehouses", "get", env["warehouse_id"], "-o", "json"))
        require(warehouse.get("enable_serverless_compute") or warehouse.get("warehouse_type") == "PRO",
                "Select a Pro or serverless SQL warehouse.")
        for kind in ("tables", "metric_views"):
            for src in doc["data_sources"].get(kind, []):
                self.run("tables", "get", src["identifier"], "-o", "json")
        for fn in doc.get("instructions", {}).get("sql_functions", []):
            self.run("functions", "get", fn["identifier"], "-o", "json")

    def poll(self, path, field, pending, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            obj = self.api(path)
            if obj.get(field) not in pending:
                return obj
            time.sleep(5)
        raise ValueError(f"Timed out after {seconds}s waiting for {field}.")

    def smoke(self, space_id, question):
        base = f"{SPACES}/{identifier(space_id)}"
        begin = self.api(base + "/start-conversation", body={"content": question})
        cid = identifier(begin.get("conversation_id") or begin["conversation"]["id"])
        mid = identifier(begin.get("message_id") or begin["message"]["message_id"])
        path = f"{base}/conversations/{cid}/messages/{mid}"
        msg = self.poll(path, "status", {"SUBMITTED", "FETCHING_METADATA", "FILTERING_CONTEXT",
                                        "ASKING_AI", "PENDING_WAREHOUSE", "EXECUTING_QUERY"}, 300)
        require(msg.get("status") == "COMPLETED", "Smoke question did not complete.")
        for item in msg.get("attachments", []):
            if not (item.get("query") or {}).get("query"):
                continue
            aid = identifier(item["attachment_id"])
            result = self.api(f"{path}/attachments/{aid}/query-result")["statement_response"]
            rows = result.get("manifest", {}).get("total_row_count")
            if rows is None:
                rows = len(result.get("result", {}).get("data_array", []))
            if result.get("status", {}).get("state") == "SUCCEEDED" and int(rows) > 0:
                report("Smoke test passed with a nonempty SQL result.")
                return
        raise ValueError("Smoke test failed. No successful SQL result with rows.")

    def benchmark(self, space_id, doc, quality):
        expected = {q["id"] for q in doc["benchmarks"]["questions"]}
        require(len(expected) >= quality["min_questions"], "Too few benchmark questions.")
        path = f"{SPACES}/{identifier(space_id)}/eval-runs"
        started = self.api(path, body={"benchmark_question_ids": sorted(expected)})
        run_id = identifier(started["eval_run_id"])
        report(f"QA evaluation `{run_id}`")
        path += "/" + run_id
        run = self.poll(path, "eval_run_status", {"NOT_STARTED", "RUNNING"}, 1800)
        require(run.get("eval_run_status") == "DONE" and run.get("eval_run_id") == run_id,
                "QA evaluation did not complete successfully.")
        seen = set()
        for row in self.pages(path + "/results", "eval_results"):
            qid = identifier(row["benchmark_question_id"])
            require(row["status"] == "DONE" and qid in expected and qid not in seen,
                    "Failed, unexpected or repeated benchmark result.")
            seen.add(qid)
        require(seen == expected and int(run["num_questions"]) == int(run["num_done"]) == len(seen),
                "QA evaluation did not cover every expected benchmark.")
        correct = int(run.get("num_correct", 0))
        reviews = int(run.get("num_needs_review", 0))
        threshold = quality["min_accuracy"]
        report(f"QA scored **{correct}/{len(seen)}**. Required {threshold:.1%}. Pending review {reviews}.")
        require(reviews == 0 and correct <= len(seen) and correct / len(seen) >= threshold,
                "QA gate failed. Review the benchmark results before promotion.")
