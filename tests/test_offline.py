"""Tests of the scripts that need no workspace. The pull request checks run them:

    python -m unittest discover -s tests
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_config                                                        # noqa: E402
import check_space                                                         # noqa: E402
import deploy_guard                                                        # noqa: E402
import map_data as M                                                       # noqa: E402
import space_lib as S                                                      # noqa: E402


def space(sql="SELECT 1", prose="", tables=("sales_dev.gold.orders",)):
    return {"version": 2,
            "data_sources": {"tables": [{"identifier": t} for t in tables]},
            "instructions": {"text_instructions": [{"id": "a" * 32, "content": [prose]}],
                             "example_question_sqls": [{"id": "b" * 32, "question": ["q"], "sql": [sql]}]}}


def mapped_sql(sql, mapping):
    return M.apply(space(sql), mapping)["instructions"]["example_question_sqls"][0]["sql"][0]


class DataMap(unittest.TestCase):
    def test_catalog_schema_and_object_with_the_most_specific_winning(self):
        rules = {"sales_dev": "sales", "sales_dev.gold": "sales.curated", "sales_dev.gold.orders": "corp.x.orders_v2"}
        self.assertEqual(mapped_sql("sales_dev.raw.a sales_dev.gold.b sales_dev.gold.orders", rules),
                         "sales.raw.a sales.curated.b corp.x.orders_v2")

    def test_names_are_rewritten_once_not_in_a_chain(self):
        self.assertEqual(mapped_sql("FROM a.s.t JOIN b.s.t", {"a": "b", "b": "a"}), "FROM b.s.t JOIN a.s.t")

    def test_quotes_are_kept_and_added_when_the_new_name_needs_them(self):
        self.assertEqual(mapped_sql("`sales_dev`.gold.t", {"sales_dev": "sales_qa"}), "`sales_qa`.gold.t")
        self.assertEqual(mapped_sql("sales_dev.gold.t", {"sales_dev": "sales-qa"}), "`sales-qa`.gold.t")

    def test_an_alias_named_like_the_catalog_is_left_alone(self):
        self.assertEqual(mapped_sql("SELECT sales.amount FROM sales.gold.t sales", {"sales": "sales_qa"}),
                         "SELECT sales.amount FROM sales_qa.gold.t sales")

    def test_similar_names_are_left_alone(self):
        self.assertEqual(mapped_sql("my_sales_dev.g.t sales_dev2.g.t", {"sales_dev": "x"}), "my_sales_dev.g.t sales_dev2.g.t")

    def test_identifiers_and_prose_are_rewritten(self):
        out = M.apply(space(prose="Use sales_dev.gold, never sales_dev.raw.a."), {"sales_dev": "sales"})
        self.assertEqual(out["data_sources"]["tables"][0]["identifier"], "sales.gold.orders")
        self.assertEqual(out["instructions"]["text_instructions"][0]["content"], ["Use sales.gold, never sales.raw.a."])

    def test_uncovered_names_are_found_in_data_sources_and_sql(self):
        s = space("SELECT o.address.city FROM sales_dev.gold.orders o\nJOIN ref_dev.g.fx f", tables=("sales_dev.gold.orders", "hr_dev.g.p"))
        self.assertEqual(M.uncovered(s, {"sales_dev": "sales"}), ["hr_dev.g.p", "ref_dev.g.fx"])

    def test_the_two_sides_must_have_the_same_number_of_parts(self):
        with mock.patch.object(S, "setting", return_value={"main.dev": "main"}), self.assertRaises(SystemExit):
            M.data_map("qa")


class Guard(unittest.TestCase):
    """The space was edited in the UI since the last deployment; what each environment does about it."""

    def run_guard(self, policy):
        live = space(prose="edited in the UI")
        plan = {"plan": {deploy_guard.KEY: {"action": "update", "changes": {"etag": {"old": "1", "remote": "2"}},
                                            "remote_state": {"serialized_space": json.dumps(live)}}}}
        with tempfile.TemporaryDirectory() as d:
            files = {n: Path(d, n) for n in ("plan", "space", "output", "summary")}
            files["plan"].write_text(json.dumps(plan))
            files["space"].write_text(json.dumps(space()))
            env = {"GITHUB_OUTPUT": str(files["output"]), "GITHUB_STEP_SUMMARY": str(files["summary"])}
            with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
                code = deploy_guard.main([str(files["plan"]), "--on-ui-edits", policy, "--space-file", str(files["space"])])
            return code, files["output"].read_text().strip(), files["summary"].read_text()

    def test_dev_keeps_the_edits_and_the_job_continues(self):
        code, output, summary = self.run_guard("keep")
        self.assertEqual((code, output), (0, "deploy=false"))
        self.assertIn("SKIPPED", summary)

    def test_qa_overwrites_them(self):
        self.assertEqual(self.run_guard("overwrite")[:2], (0, "deploy=true"))

    def test_prod_refuses(self):
        self.assertEqual(self.run_guard("refuse")[:2], (2, "deploy=false"))


class Checks(unittest.TestCase):
    def test_placeholders_are_named(self):
        cfg = {"bundle": {"name": "<name>"}, "variables": {"w": {"description": "see /warehouses/<id>"}},
               "targets": {"qa": {"variables": {"data_map": {"<dev>": "x"}, "ok": "y"}}}}
        self.assertEqual(check_config.placeholders(cfg), ["bundle.name = <name>",
                         "targets.qa.variables.data_map.<dev> (the name is still a placeholder)"])

    def test_a_space_reading_unmapped_data_fails_and_names_the_target(self):
        s = space()
        errors, _, _ = check_space.check(s, S.dumps(s), {"qa": {"sales_dev": "sales_qa"}, "prod": {"other": "x"}})
        self.assertEqual(len(errors), 1)
        self.assertIn("targets.prod.variables.data_map", errors[0])


if __name__ == "__main__":
    unittest.main()
