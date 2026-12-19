# Adopt the multi-space Genie template

[Repository home](../README.md) · [Template](../templates/genie-promotion/README.md) · [Documentation by role](../templates/genie-promotion/docs/README.md)

The repository contains two projects. The root demo manages one Genie space. The [template directory](../templates/genie-promotion/) contains a self-contained project for teams that want independent releases for multiple spaces. The nested workflows are examples in this repository. They become runnable when installed under `.github/workflows/` at the root of a destination repository.

## Choose the right project

| Decision | Root demo | Reusable project |
| --- | --- | --- |
| Deployment unit | One space per repository | One selected folder per run |
| DEV workflow | Adopt the UI space and sync edits hourly | Read the UI space on demand. No DEV deployment |
| Release trigger | Changes to watched files on main, plus manual runs | Manual dispatch or a caller on the protected default branch |
| Data references | Per-target catalog substitution | Explicit catalog and schema mappings with per-object overrides |
| Target identity | Root bundle and its existing state | A state path per key and target, with an ID pin after creation |
| Production recovery | Select a prior release tag | Restore approved files by commit in a reviewed PR and repeat QA |

## Evaluate the template in this checkout

From the repository root with Python 3.12 and Bash, run the following. These commands need no Databricks identity. Installing PyYAML may require package registry access.

```bash
cd templates/genie-promotion
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m genie check
python -m genie render example qa
python -m genie render example prod
```

Open `.build/example/qa/databricks.yml` and the adjacent JSON. Compare them with the production preview. Confirm that QA references `sales_qa.semantic.mv_orders_v2` and production references `sales.semantic.mv_orders`. The tracked sample still references `sales_dev.metrics.mv_orders`.

## Install into a private repository

Run the following from the **root of a checkout containing this guide**. Choose a new destination directory. The archive includes dotfiles and omits the outer demo, its Git history, local build output and workspace configuration.

```bash
set -euo pipefail
destination=../my-genie-spaces
git rev-parse HEAD
mkdir "$destination"
git archive HEAD:templates/genie-promotion | tar -x -C "$destination"
cd "$destination"
test -f .github/workflows/promote.yml
test -f .github/actions/setup/action.yml
python -m unittest discover -s tests
python -m genie check
```

Record the printed source commit in the destination's onboarding notes for future upgrades. Import this directory as the root of a private GitHub repository using your normal Git process. Keep `examples/orders/` as a test fixture. Review the [administrator guide](../templates/genie-promotion/docs/setup.md), then follow the [worked pilot](../templates/genie-promotion/docs/walkthrough.md).

GitHub looks for [workflow files in the repository root's workflow directory](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows). [Manual dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch) requires the workflow on the default branch. Copy the dotfiles even if your file manager hides them.

## If the root demo already owns the space

Start with a separate QA pilot. For a later transfer of an existing target, designate one owner of deployment state and take the following steps.

1. Record each current space ID, URL, workspace, parent folder, warehouse, direct grants, source SHA and most recent successful release. Back up definitions in private storage.
2. Confirm a maintenance window with editors. Stop the old workflow from writing to the specific target. Check for queued jobs and record the original state location. Keep the previous deployment history available for investigation.
3. Recreate the mappings in a new configuration. Export DEV. Compare the proposed QA and production renderings with the existing definitions and review expected differences with the data owner.
4. Have the deployment owner release the previous state association through the approved migration process. Verify the remote space still exists at its original ID. Follow [existing-space binding](../templates/genie-promotion/docs/runbook.md#existing-qa-or-production-space) using the same ID. Leave first creation disabled.
5. Inspect a plan. A planned creation, deletion or replacement calls for investigation. Verify QA first. Confirm the existing ID, access for a representative user, benchmark outcomes and warehouse after the handover. Repeat for production with approval.
6. If the handover must be reversed, stop the new writer first. Reconcile the live version, access and state with the original owner before reactivating the old workflow.

**Do not point two active bundles at the same space.** A matching title cannot establish shared deployment ownership. Never use bundle destruction as a handover step.

## Upgrade a copied project

Compare the recorded template commit with a newer one using `git diff OLD_SHA NEW_SHA -- templates/genie-promotion`. Bring changes into a review branch in the destination. Keep local settings under `spaces/`, environment restrictions, identity bindings and approval policy intact. Review dependency and workflow changes together. Run the full offline suite and a QA pilot before releasing.
