# Release runbook

[Home](../README.md) · [Administrator setup](setup.md)

## First deployment

Start with a non-production pilot. Merge the reviewed source and configuration. Run **Actions → Promote Genie** from the default branch with the folder key, for example `finance-pnl`. The workflow never runs automatically on merge.

### Existing QA or production space

1. Record its workspace, title, warehouse, ID, folder, access list and current definition in your approved private backup location. Check that no other bundle manages the target. Bind only after coordinating with the current owner.
2. Put its ID in the corresponding `config.yml` section. If this template already manages the space at this root, skip the bind.
3. Authenticate to that target with access to its deployment state. Run the binding once, substituting the actual ID and the target. Binding changes the state association. The next deployment can change content, move the space into the bundle resource folder and update direct grants.

```bash
QA_ID=replace_with_existing_qa_space_id
python -m genie bind finance-pnl qa --confirm-id "$QA_ID"
python -m genie plan finance-pnl qa
```

4. Review the rendered content, group grants and plan. Leave **allow_create** off. Run `qa`. For an existing production target, repeat with its own ID and `prod` target before the first production release.

### New QA or production space

1. Set `space_id: null` under `qa`. Run `plan-qa` with **allow_create** enabled. Check for an existing equivalent space, including any invisible to the service principal.
2. Run `qa` with **allow_create** enabled. Capture the deployed ID in the workflow summary, even if a later test fails. Submit a pull request pinning the QA ID in `config.yml`. Merge this before further deployments.
3. With QA pinned, run `plan-prod` for the production workspace. For a new production space, use a null production ID and enable **allow_create** on this plan and the first `prod` release only. The production release always requires QA to be bound. Approval rules also apply to production plans.
4. Record and pin the production ID the same way. Leave **allow_create** disabled thereafter. Never use it to repair lost state.

The workflow refuses deletion, replacement, unexpected resources, an ID mismatch or a detected change in the live version since the last deployment. A creation checks the titles of visible spaces across all result pages. The CLI's version check cannot prevent an independent writer from racing the final update. Keep QA and production under a single deployment owner.

## Routine promotion

1. An editor updates DEV and maintains representative SQL benchmarks. Export the changes into a PR. Review source and rendered SQL, business instructions, warehouse, mappings and requested permissions.
2. Merge the PR. Select `qa` to run QA alone. For release, select `prod` on the reviewed default-branch commit. GitHub checks out the same immutable SHA in each job. Concurrent release runs for a space share a group.
3. QA validates the bundle, checks metadata, examines the plan and applies that same saved plan. The live definition, title and warehouse are read back. A smoke question must return a successful SQL result with at least one row. The benchmark evaluation runs against the deployed QA space.
4. Approvers should match the run SHA with the reviewed commit, review the QA score and confirm business acceptance. Approve the protected `prod` job. It recalculates target references from that same source, checks the production plan, deploys and runs the read-back and smoke checks.
5. Retain the workflow URL, commit SHA, target space IDs, source and rendered hashes, QA evaluation ID, score and approval per your release process. The hashes differ by environment because the rendered configuration differs. The source hash should match.

### Gate behavior

The sample requires at least two SQL-backed questions and `correct / total >= 0.80`. For two questions both must pass. For ten questions eight correct answers suffice when all results are final. Increase the count and threshold to reflect risk. Any pending manual review, duplicate or missing result, failed execution, timeout or unexpected question blocks promotion. A smoke test only establishes that one SQL answer returned rows. Check business correctness with benchmarks and representative user testing.

### Rollback

Use the last successful production run's Git SHA. Restore the definition on a new branch, keeping the current deployment identity and ID pins. Example commands from an up-to-date default branch follow.

```bash
GOOD_SHA=replace_with_verified_commit_sha
git switch -c restore/finance-pnl
git restore --source="$GOOD_SHA" -- spaces/finance-pnl/space.geniespace.json
git diff "$GOOD_SHA" HEAD -- spaces/finance-pnl/config.yml
python -m genie check finance-pnl
python -m genie render finance-pnl qa
python -m genie render finance-pnl prod
git add spaces/finance-pnl/space.geniespace.json
git commit -m "Restore the approved Finance P&L Genie definition"
```

Review the configuration diff against the known good commit separately, especially if the defect was in mapping or access. Selectively restore the affected settings and review the compatibility of upstream views. Submit the fix through a PR, merge and run `prod` through QA and approval again. Reconcile DEV afterward so the next export does not reintroduce the problem. Rollback does not restore upstream data, grants, warehouse state or conversations.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| A workflow refuses to connect | Check the GitHub environment, exact host, subject and service principal ID. Use the pinned CLI locally. |
| Export failed before writing | Check DEV permissions, unsupported sources, namespace coverage and SQL benchmarks. The previous local file stays in place on validation failure. |
| PR checks did not start for a bot PR | Review repository Actions policies. Trigger an approved check on the PR branch or use the local export route and a human-opened PR. Never bypass required checks. |
| Plan wants to create a second space | Stop. Check root, key, workspace and ID. Bind the original target to unbound state after ownership review. |
| Live edits detected | Pause releases. Back up the current target and compare with Git. Reproduce approved edits in DEV. Have the deployment owner reconcile state and review a fresh plan. No force-overwrite flag is provided. |
| Metadata or SQL access failed | Check target objects, warehouse class and usage, `SELECT`, function access, row filters and masks as the service principal. |
| Live read-back differs | Inspect the deployed space before retrying. Compare the server's export to the rendered JSON. Ordering is normalized for known lists. Server-added fields or other normalization can require an explicit compatibility change. |
| QA evaluation fails | Open the evaluation ID, inspect failures, fix in DEV and export again. A failed QA gate leaves QA changed and blocks production. |
| Production test failed | Treat production as already changed. Check the summary and workspace before retrying. Restore the previous approved definition as needed. |
| CLI details needed | Reproduce the non-deploying `plan` in a private terminal with `GENIE_SHOW_ERRORS=1`. Keep error output private. Never publish plan JSON, full result sets or credentials. |
