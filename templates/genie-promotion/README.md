# Databricks Genie promotion template

Promote a reviewed Genie space from DEV to QA and production with GitHub Actions and Databricks Declarative Automation Bundles. Keep one folder per space. Add a new space by changing its configuration and exporting its definition. All spaces share the same release code.

**[Documentation by role](docs/README.md)** · [Try the example](#try-the-example) · [Onboard a space](#onboard-a-space) · [Set up GitHub and Databricks](docs/setup.md) · [Release and rollback](docs/runbook.md)

> **Reading this inside a larger repository?** Run the offline commands from this directory.
> To enable the workflows, copy its entire contents including hidden files to the root of a private repository.
> Follow the [worked onboarding example](docs/walkthrough.md) before connecting a workspace.

## How it works

```mermaid
flowchart TD
    D["Author in DEV"] --> E["Export JSON"]
    E --> R["Review Git pull request"]
    R --> C["Merge to default branch"]
    C --> Q["Deploy selected space to QA"]
    Q --> S["Read back and smoke test"]
    S --> B{"Benchmarks pass?"}
    B -- No --> F["Stop and investigate"]
    B -- Yes --> A["Production environment approval"]
    A --> P["Deploy same commit to production"]
    P --> V["Read back and smoke test"]
```

See the [architecture and decision rules](docs/architecture.md) for the exact checks that run before and after a write.

A merge makes a version eligible for release. The release manager starts each deployment from **Actions → Promote Genie**. The production job uses the GitHub `prod` environment. **Configure required reviewers there before enabling production.** A workflow environment name alone provides no approval requirement.

| What varies by space | Where to change it |
| --- | --- |
| Workspace URLs, target IDs, warehouses, title, data mapping, optional group access, quality thresholds | `spaces/<key>/config.yml` |
| Data sources, SQL functions, instructions, sample questions, joins, benchmarks | Edit the DEV UI and export `spaces/<key>/space.geniespace.json` |
| Shared deployment settings and CLI version | `bundle/databricks.yml` and `.github/actions/setup/action.yml` |
| Shared release logic | `genie/` and `.github/workflows/promote.yml` |

DEV stays under editor control. The pipeline reads its configuration and never deploys to DEV. QA and production each have a stable bundle state path and space ID. Only the selected space is deployed. Use distinct deployment roots if separate repositories share a workspace and reuse space keys.

## Try the example

Use Python 3.12 from the extracted repository root. This exercise runs offline after installing PyYAML.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m genie check
python -m genie render example qa
python -m genie render example prod
```

Compare the two bundles in `.build/example/`. Each contains a `databricks.yml` and a rendered space definition. The synthetic [orders configuration](examples/orders/config.yml) demonstrates these mappings.

| DEV reference | QA reference | Production reference |
| --- | --- | --- |
| `sales_dev.gold.orders` | `sales_qa.curated.orders` | `sales.gold.orders` |
| `sales_dev.metrics.mv_orders` | `sales_qa.semantic.mv_orders_v2` | `sales.semantic.mv_orders` |

The sample hosts end in `.invalid` and online commands reject the reserved key `example`. The tests simulate workspace operations. A release against your actual workspace still needs a pilot.

## Onboard a space

1. Copy the extracted contents, including `.github/`, into a **private** repository. Keep the example for tests. Set up the [three environments and workload identities](docs/setup.md).
2. Run `python -m genie init finance-pnl`. Pick a stable lowercase key. The command creates the starter settings without copying any sample definition.
3. Edit `spaces/finance-pnl/config.yml`. Replace the sample title, description, URLs, IDs, data mappings, smoke question and benchmark settings. Remove unused object overrides. Use a real ID for an existing QA or production space and `null` for a new one.
4. Add SQL-backed benchmarks in DEV. With the Databricks CLI authenticated to DEV and `DATABRICKS_HOST` matching the configuration, run the commands below.
5. Review the export for sensitive material and commit the two files through a pull request. Bind any existing targets once. Start with `plan-qa`, then release to QA. See [first deployment and binding](docs/runbook.md#first-deployment).

```bash
python -m genie export finance-pnl
python -m genie check finance-pnl
python -m genie render finance-pnl qa
python -m genie render finance-pnl prod
```

For subsequent changes, use **Actions → Export DEV to a pull request** in a private repository or run `python -m genie export finance-pnl --replace` locally. Review the diff before merging. To onboard another space, repeat steps 2–5 under a different key.

## Release modes

| Mode | QA workspace | Production workspace |
| --- | --- | --- |
| `plan-qa` | Check metadata and plan | Untouched |
| `qa` | Deploy, verify, smoke test and benchmark | Untouched |
| `plan-prod` | Untouched | Check metadata and plan |
| `prod` | Re-deploy and test the same commit | After QA passes and configured approval, deploy, verify and smoke test |

Every run records the commit, source and rendered fingerprints, planned operation, and the target ID after deploy. The QA summary includes the evaluation ID and score. A failed test after deployment leaves that version live in the affected environment. Follow [rollback](docs/runbook.md#rollback) to restore a known good definition.

## Reuse from another workflow

A workflow in the **same repository** can call the release workflow. Use a trusted default-branch trigger. For example, save this as a separate workflow to deploy one designated space to QA on demand.

```yaml
name: Finance QA
on: workflow_dispatch
permissions:
  contents: read
  id-token: write
jobs:
  finance:
    uses: ./.github/workflows/promote.yml
    with:
      space: finance-pnl
      mode: qa
```

## Scope

Version 2 Unity Catalog spaces with tables, views, metric views and SQL functions. The template promotes Genie configuration. Data, grants on underlying objects, metric view definitions, warehouse creation, conversation history and end-user permissions on data remain with their owners. The QA benchmark gate uses the Databricks beta evaluation API. Confirm availability in your workspace before onboarding.
