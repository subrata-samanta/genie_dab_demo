"""Exercise the real Bash steps using a recorder in place of the release command."""
import os
import shutil
import subprocess
import unittest

import yaml

from genie.project import ROOT


@unittest.skipUnless(shutil.which("bash"), "Bash required for workflow shell tests")
class Workflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.load((ROOT / ".github/workflows/promote.yml").read_text(), Loader=yaml.BaseLoader)
        cls.jobs = cls.workflow["jobs"]

    def execute(self, job, mode, allow=False):
        script = self.jobs[job]["steps"][-1]["run"]
        env = dict(os.environ, SPACE="finance", MODE=mode, ALLOW_CREATE=str(allow).lower())
        result = subprocess.run(["bash", "-c", "python() { printf '%s\\n' \"$@\"; }\n" + script],
                                capture_output=True, check=True, text=True, env=env)
        return result.stdout.splitlines()

    def test_plan_modes_never_deploy(self):
        for job in ("qa", "prod"):
            self.assertEqual(self.execute(job, "plan-" + job),
                             ["-m", "genie", "plan", "finance", job])

    def test_create_permission_only_reaches_final_target(self):
        self.assertEqual(self.execute("qa", "prod", True), ["-m", "genie", "deploy", "finance", "qa"])
        self.assertEqual(self.execute("prod", "prod", True),
                         ["-m", "genie", "deploy", "finance", "prod", "--allow-create"])
        self.assertEqual(self.execute("qa", "qa", True)[-1], "--allow-create")

    def test_release_jobs_use_same_commit(self):
        for job in ["check", "qa", "prod"]:
            checkout = next(s for s in self.jobs[job]["steps"] if "actions/checkout@" in s.get("uses", ""))
            self.assertEqual(checkout["with"]["ref"], "${{ github.sha }}")
        prod = self.jobs["prod"]
        self.assertEqual(prod["environment"], "prod")
        self.assertIn("qa", prod["needs"])
        self.assertIn("inputs.mode == 'prod' && needs.qa.result == 'success'", prod["if"])

    def test_invalid_request_stops_before_workspace_access(self):
        script = self.jobs["check"]["steps"][0]["run"]
        env = dict(os.environ, GITHUB_REF="refs/heads/main", DEFAULT_BRANCH="main", SPACE="finance", MODE="qa")
        self.assertEqual(subprocess.run(["bash", "-c", script], env=env).returncode, 0)
        for key, val in [("GITHUB_REF", "refs/heads/topic"), ("MODE", "unsafe"), ("SPACE", "../qa")]:
            with self.subTest(key=key):
                self.assertNotEqual(subprocess.run(["bash", "-c", script], env={**env, key: val}).returncode, 0)

    def test_all_step_scripts_parse(self):
        for path in (ROOT / ".github").rglob("*.yml"):
            doc = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
            for job in doc.get("jobs", {"action": doc.get("runs")}).values():
                for step in job["steps"]:
                    if "run" in step:
                        subprocess.run(["bash", "-n"], input=step["run"], text=True, check=True)
