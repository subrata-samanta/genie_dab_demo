# Walkthrough from a sample to a first release

[Handbook](README.md) · [Configuration](setup.md#configuration-guide) · [Command reference](reference.md)

This exercise uses a synthetic orders space. The metric view changes its name in QA and the catalog name changes again in production. You can inspect every generated reference before supplying credentials.

## Run an offline pilot

From the template project directory, use a fresh checkout and Python 3.12. An installation of PyYAML is the only Python dependency. Use Bash for the shell examples.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python -m genie check
python -m genie render example qa
python -m genie render example prod
```

The two preview directories under `.build/example/` each contain exactly `databricks.yml` and `space.geniespace.json`. The source files remain under `examples/orders/`. No workflow or live workspace is involved.

## Inspect the translated references

The [configuration](../examples/orders/config.yml) defines two namespace rules and one object override.

```yaml
namespaces:
  sales_dev.gold: {qa: sales_qa.curated, prod: sales.gold}
  sales_dev.metrics: {qa: sales_qa.semantic, prod: sales.semantic}
objects:
  sales_dev.metrics.mv_orders: {qa: sales_qa.semantic.mv_orders_v2, prod: sales.semantic.mv_orders}
```

The source has a trusted example referencing an orders table and a benchmark querying the metric view. The table follows the namespace rule. The metric view follows the more specific object mapping.

| Location | QA | Production |
| --- | --- | --- |
| Table identifier | `sales_qa.curated.orders` | `sales.gold.orders` |
| Metric view identifier | `sales_qa.semantic.mv_orders_v2` | `sales.semantic.mv_orders` |
| Second benchmark FROM clause | `FROM sales_qa.semantic.mv_orders_v2` | `FROM sales.semantic.mv_orders` |
| Title | `Order analytics [QA]` | `Order analytics` |

Run this check to compare the structured identifier, SQL and text instruction. The assertions should pass for both targets.

```bash
python - <<'PY'
import json
from pathlib import Path

for target, expected in [
    ("qa", "sales_qa.semantic.mv_orders_v2"),
    ("prod", "sales.semantic.mv_orders"),
]:
    path = Path(".build/example") / target / "space.geniespace.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    metric = doc["data_sources"]["metric_views"][0]["identifier"]
    sql = "".join(doc["benchmarks"]["questions"][1]["answer"][0]["content"])
    text = "".join(doc["instructions"]["text_instructions"][0]["content"])
    assert metric == expected and expected in sql and expected in text
    print(target, metric)
PY
```

## Onboard a real project

Work in a private copy. The following example uses `finance-pnl` as the permanent folder key. Substitute the actual identifiers belonging to your project. The example URLs and warehouse IDs cannot be used for a live release.

1. Run `python -m genie init finance-pnl`. The command creates only `spaces/finance-pnl/config.yml`. It refuses to overwrite an existing folder.
2. Replace the orders settings. Set the DEV space ID, stage-specific host URLs, warehouses, title and group permissions. Confirm the QA and production IDs with their owners. Use `null` only when a space genuinely needs to be created.
3. Replace all sample mapping rules. Use a full object override when a view is renamed, and remove `objects` when every object retains its name. Specify identical source and destination namespaces explicitly when only the workspace changes.
4. Confirm the DEV definition includes enough benchmarks with expected SQL. Choose a stable smoke question that produces rows for the release principal in each stage. Prefer a list of known records over an aggregate that can return one row even when its input is empty.
5. Set up [local DEV access](setup.md#local-operator-access). Export and check the definition on a working branch.

```bash
python -m genie export finance-pnl
python -m genie check finance-pnl
python -m genie render finance-pnl qa
python -m genie render finance-pnl prod
git status --short -- spaces/finance-pnl
```

Inspect both preview files for each environment. Review benchmark SQL and instructions in the actual source before committing the two files under `spaces/finance-pnl/`. The previews stay out of Git. A later export needs `--replace`. Save any valuable local edits first.

## First release choices

Use the [first-deployment procedure](runbook.md#first-deployment) for the exact commands. These examples assume you have installed the workflows on a private repository's default branch.

| Situation | Initial action | Next action |
| --- | --- | --- |
| QA exists outside bundle management | Pin its ID and bind once | Run `plan-qa` and check the same ID before `qa` |
| QA is new | Run `plan-qa` and `qa` with first creation enabled | Record and merge the QA ID pin |
| Production already exists | Verify ownership, pin and bind if needed | Run `plan-prod` then `prod` with creation disabled |
| Production is new | Pin QA first. Run `plan-prod` and `prod` with first creation enabled | QA must update or skip its existing ID. Pin the new production ID after creation |

A production release always tests QA at the chosen commit. A QA-only deployment earlier in the day is useful for business acceptance. Its score cannot authorize a different release.

## Acceptance checks

Suppose the team requires at least ten questions and 80% accuracy. These are examples for interpreting the gate, not results from a live evaluation.

| Observed outcome | Decision | Reason |
| --- | --- | --- |
| 8 correct and 2 incorrect, all 10 complete | Pass | Meets the exact threshold |
| 9 correct and 1 pending manual review | Block | Pending review is an independent stop |
| 9 correct, 1 SQL execution failed | Block | One result failed to finish successfully |
| 9 correct out of 9 returned for 10 expected IDs | Block | Incomplete coverage |
| 10 correct but the production smoke question returns zero rows | Investigate production immediately | QA passed and production has already been updated |

On the first release, verify the target URL, stable space ID, warehouse, grants, one known business result and one role-restricted result. Record the [release evidence](release-record.md). Onboard a second space with its own key and confirm that its state path and target IDs differ from the first.
