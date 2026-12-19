"""All tests run offline. No account, credentials or Databricks installation required."""
import copy
import unittest

import yaml

from genie.project import Loader, build, config, dumps, folder, loads, source
from genie.space import canonical, transform


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.config = config("example")
        self.raw = source("example")

    def render(self, target="qa"):
        return transform(self.raw, self.config, target)

    def test_deterministic_and_source_unchanged(self):
        before = copy.deepcopy(self.raw)
        self.assertEqual(self.render(), self.render())
        self.assertEqual(self.raw, before)
        self.assertNotIn("sales_dev.", dumps(self.render("prod")))

    def test_targets_and_isolated_state(self):
        for env in ("qa", "prod"):
            doc = self.render(env)
            spec = yaml.safe_load(build("retail", self.config, env, doc)["databricks.yml"])
            self.assertEqual(list(spec["targets"]), [env])
            root = spec["targets"][env]["workspace"]["root_path"]
            self.assertTrue(root.endswith("/genie-retail/" + env))
            r = spec["resources"]["genie_spaces"]["genie_space"]
            self.assertEqual(r["warehouse_id"], self.config[env]["warehouse_id"])
            self.assertTrue(r["lifecycle"]["prevent_destroy"])
            self.assertNotIn("permissions", r)

    def test_metric_view_override_in_sql_and_prose(self):
        doc = self.render()
        expected = "sales_qa.semantic.mv_orders_v2"
        self.assertEqual(doc["data_sources"]["metric_views"][0]["identifier"], expected)
        self.assertIn(expected, doc["benchmarks"]["questions"][1]["answer"][0]["content"][0])
        self.assertIn(expected, doc["instructions"]["text_instructions"][0]["content"][0])

    def test_quoted_scope_multiline_and_literals(self):
        self.config["namespaces"]["sales_dev.gold"]["qa"] = "qa-test.new-schema"
        row = self.raw["instructions"]["example_question_sqls"][0]
        row["sql"] = ["SELECT 'sales_dev.gold.orders' FROM `Sales_Dev`.",
                      "`gold`.orders -- sales_dev.gold.orders\n/* sales_dev.gold.orders */"]
        text = "".join(self.render()["instructions"]["example_question_sqls"][0]["sql"])
        self.assertEqual(text, "SELECT 'sales_dev.gold.orders' FROM `qa-test`.`new-schema`.orders "
                               "-- sales_dev.gold.orders\n/* sales_dev.gold.orders */")
        self.assertEqual(self.render()["data_sources"]["tables"][0]["identifier"], "qa-test.new-schema.orders")

    def test_join_function_and_snippet(self):
        ins = self.raw["instructions"]
        ins["sql_functions"] = [{"id": "a"*32, "identifier": "sales_dev.gold.calculate"}]
        ins["sql_snippets"] = {"measures": [{"id": "b"*32, "sql": ["sales_dev.gold.calculate(n)"]}]}
        rel = "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"
        ins["join_specs"] = [{"id": "c"*32, "left": {"identifier": "sales_dev.gold.orders"},
                              "right": {"identifier": "sales_dev.metrics.mv_orders"},
                              "sql": ["`a`.`region` = `b`.`region`", rel]}]
        new = self.render()["instructions"]
        self.assertEqual(new["sql_functions"][0]["identifier"], "sales_qa.curated.calculate")
        self.assertEqual(new["sql_snippets"]["measures"][0]["sql"], ["sales_qa.curated.calculate(n)"])
        self.assertEqual(new["join_specs"][0]["right"]["identifier"], "sales_qa.semantic.mv_orders_v2")
        self.assertEqual(new["join_specs"][0]["sql"], ins["join_specs"][0]["sql"])

    def test_missing_namespace_or_unknown_sql(self):
        self.raw["instructions"]["example_question_sqls"][0]["sql"] = ["SELECT * FROM other.dev.table"]
        with self.assertRaisesRegex(ValueError, "Unmapped"):
            self.render()
        del self.config["namespaces"]["sales_dev.gold"]
        with self.assertRaisesRegex(ValueError, "sales_dev.gold"):
            self.render()

    def test_sorted_export_and_duplicate_ids(self):
        rows = self.raw["benchmarks"]["questions"]
        rows.reverse()
        self.assertEqual(canonical(self.raw)["benchmarks"]["questions"], list(reversed(rows)))
        rows[0]["id"] = rows[1]["id"]
        with self.assertRaisesRegex(ValueError, "duplicate ID"):
            self.render()

    def test_duplicate_data_sources_after_mapping(self):
        self.config["objects"]["sales_dev.metrics.mv_orders"]["prod"] = "sales.gold.orders"
        with self.assertRaisesRegex(ValueError, "Duplicate data"):
            self.render("prod")

    def test_unsupported_source_type(self):
        self.raw["data_sources"]["volumes"] = [{}]
        with self.assertRaisesRegex(ValueError, "Unity Catalog"):
            self.render()

    def test_too_few_or_invalid_benchmarks(self):
        self.raw["benchmarks"]["questions"].pop()
        with self.assertRaisesRegex(ValueError, "more SQL"):
            self.render()
        self.raw["benchmarks"]["questions"][0]["answer"] = []
        with self.assertRaisesRegex(ValueError, "one SQL"):
            self.render()

    def test_duplicate_settings_and_json_keys(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            yaml.load("qa: a\nqa: b", Loader=Loader)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            loads('{"name":"A","name":"B"}')

    def test_path_traversal(self):
        for bad in ("../prod", "/tmp", "a/b", "--help", "foo bar"):
            with self.assertRaises(ValueError):
                folder(bad)
