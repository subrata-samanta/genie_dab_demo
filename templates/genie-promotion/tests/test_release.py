import json
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

from genie.project import SOURCE, config, dumps, source
from genie.release import RESOURCE, guard, release
from genie.space import transform
from genie.workspace import Workspace

def setUpModule():
    # Never publish simulated deployment records in a real workflow summary.
    for module in ("genie.release", "genie.workspace"):
        patcher = patch(module + ".report")
        patcher.start()
        unittest.addModuleCleanup(patcher.stop)


SID = "a" * 32
RUN = "b" * 32


def plan(action="update", **changes):
    entry = {"action": action, "changes": changes}
    if action != "create":
        entry["id"] = SID
    return {"plan_version": 2, "plan": {RESOURCE: entry}}


class SafetyTests(unittest.TestCase):
    def test_guard_allows_expected_updates_and_noops(self):
        for action in ("update", "skip"):
            self.assertEqual(guard(plan(action), SID, False), action)

    def test_refuse_replacement_and_bad_state(self):
        for action in ("delete", "recreate", "update_id", "unknown", ""):
            with self.subTest(action=action), self.assertRaises(ValueError):
                guard(plan(action), SID, False)
        with self.assertRaises(ValueError):
            guard(plan(), RUN, False)
        with self.assertRaises(ValueError):
            guard({"plan_version": 2, "plan": {}}, SID, False)
        with self.assertRaises(ValueError):
            guard(plan(etag={"old": "v1", "remote": "v2"}), SID, False)

    def test_create_requires_opt_in_and_no_id(self):
        for allowed, sid in [(True, SID), (False, SID), (False, None)]:
            with self.assertRaises(ValueError):
                guard(plan("create"), sid, allowed)
        self.assertEqual(guard(plan("create"), None, True), "create")

    def test_extra_resource_and_permission_delete(self):
        for extra in (RESOURCE + ".permissions", "resources.jobs.unexpected"):
            bad = plan()
            bad["plan"][extra] = {"action": "delete"}
            with self.assertRaises(ValueError):
                guard(bad, SID, False)

    def test_reject_wrong_workspace_before_cli(self):
        with patch.dict(os.environ, {"DATABRICKS_HOST": "https://qa.cloud.databricks.com"}):
            with self.assertRaisesRegex(ValueError, "DATABRICKS_HOST"):
                Workspace({"host": "https://prod.cloud.databricks.com"})

    def test_pages_repeat_token(self):
        client = object.__new__(Workspace)
        client.api = Mock(return_value={"spaces": [], "next_page_token": "stuck"})
        with self.assertRaisesRegex(ValueError, "Repeated"):
            list(client.pages("/spaces", "spaces"))


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.client = object.__new__(Workspace)
        self.doc = source("example")
        self.q = config("example")["quality"]
        self.run_state = {"eval_run_id": RUN, "eval_run_status": "DONE", "num_questions": 2,
                          "num_done": 2, "num_correct": 2, "num_needs_review": 0}
        self.results = [{"benchmark_question_id": q["id"], "status": "DONE"}
                        for q in self.doc["benchmarks"]["questions"]]

    def evaluate(self):
        self.client.api = Mock(side_effect=[
            {"eval_run_id": RUN}, self.run_state, {"eval_results": self.results[:1], "next_page_token": "2"},
            {"eval_results": self.results[1:]},
        ])
        self.client.benchmark(SID, self.doc, self.q)

    def test_exact_threshold_and_pagination(self):
        self.run_state["num_correct"] = 1
        self.q["min_accuracy"] = 0.5
        self.evaluate()
        self.assertEqual(self.client.api.call_count, 4)

    def test_threshold_miss(self):
        self.run_state["num_correct"] = 1
        with self.assertRaisesRegex(ValueError, "QA gate failed"):
            self.evaluate()

    def test_review_timeout_failure_missing_or_duplicate(self):
        self.run_state.update(num_needs_review=1, num_correct=1)
        self.q["min_accuracy"] = 0.5
        with self.assertRaises(ValueError):
            self.evaluate()
        self.run_state.update(num_needs_review=0, num_correct=2, eval_run_status="EVALUATION_TIMEOUT")
        with self.assertRaises(ValueError):
            self.evaluate()
        self.run_state.update(eval_run_status="DONE")
        self.results[1]["status"] = "EVALUATION_FAILED"
        with self.assertRaises(ValueError):
            self.evaluate()
        self.results.pop()
        with self.assertRaises(ValueError):
            self.evaluate()
        self.results *= 2
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_smoke_needs_successful_rows(self):
        for rows, state in ((0, "SUCCEEDED"), (2, "FAILED"), (1, "SUCCEEDED")):
            self.client.api = Mock(side_effect=[
                {"conversation_id": RUN, "message_id": RUN},
                {"status": "COMPLETED", "attachments": [{"attachment_id": SID, "query": {"query": "SELECT 1"}}]},
                {"statement_response": {"status": {"state": state}, "manifest": {"total_row_count": rows}}},
            ])
            if rows and state == "SUCCEEDED":
                self.client.smoke(SID, "question")
            else:
                with self.assertRaisesRegex(ValueError, "Smoke test"):
                    self.client.smoke(SID, "question")


class DeploymentTests(unittest.TestCase):
    """Simulated CLI and workspace. The real render/guard/tempfile logic runs."""
    def setUp(self):
        self.config = config("example")
        self.config["qa"]["space_id"] = SID
        self.raw = source("example")
        self.doc = transform(self.raw, self.config, "qa")
        self.client = Mock()
        self.client.run.side_effect = self.command
        self.client.read.return_value = ({"title": "Order analytics [QA]",
                                          "warehouse_id": "2222222222222222"}, self.doc)
        self.applied = False
        self.action = "update"

    def command(self, *args, **kwargs):
        if args[:2] == ("workspace", "mkdirs"):
            return ""
        cwd = kwargs["cwd"]
        self.assertEqual(json.loads((cwd / SOURCE).read_text()), self.doc)
        self.assertEqual(args[-2:], ("-t", "qa"))
        if args[1] == "validate":
            spec = yaml.safe_load((cwd / "databricks.yml").read_text())
            ws = spec["targets"]["qa"]["workspace"]
            return dumps({"workspace": dict(ws, resource_path=ws["root_path"] + "/resources"),
                          "resources": spec["resources"]})
        if args[1] == "summary":
            sid = None if self.action == "create" and not self.applied else SID
            return dumps({"resources": {"genie_spaces": {"genie_space": {"id": sid}}}})
        if args[1] == "plan":
            return dumps(plan(self.action))
        if args[1] == "deploy":
            path = Path(args[args.index("--plan") + 1])
            self.assertEqual(path.read_text(), dumps(plan(self.action)))
            self.assertNotEqual(path.parent, cwd)
            self.applied = True
            return ""
        self.fail(args)

    def invoke(self, operation="deploy"):
        with patch("genie.release.Workspace", return_value=self.client):
            release("orders", self.config, self.raw, "qa", operation, self.action == "create")

    def test_deploy_verified_plan_and_gate(self):
        self.invoke()
        self.assertTrue(self.applied)
        self.client.smoke.assert_called_once()
        self.client.benchmark.assert_called_once()

    def test_plan_is_read_only(self):
        self.invoke("plan")
        self.assertFalse(self.applied)
        self.client.smoke.assert_not_called()
        self.client.benchmark.assert_not_called()

    def test_duplicate_blocks_create(self):
        self.config["qa"]["space_id"] = None
        self.action = "create"
        self.client.pages.return_value = [{"title": "Order analytics [QA]"}]
        with self.assertRaisesRegex(ValueError, "already has this title"):
            self.invoke()
        self.assertFalse(self.applied)

    def test_first_deployment(self):
        self.config["qa"]["space_id"] = None
        self.action = "create"
        self.client.pages.return_value = []
        self.invoke()
        self.assertTrue(self.applied)
        self.client.benchmark.assert_called_once()

    def test_mismatched_live_definition_fails_before_smoke(self):
        self.client.read.return_value = (self.client.read.return_value[0], self.raw)
        with self.assertRaisesRegex(ValueError, "Live definition"):
            self.invoke()
        self.client.smoke.assert_not_called()
