# Architecture and release decisions

[Handbook](README.md) · [Command reference](reference.md) · [Operations](runbook.md)

## A release follows one reviewed commit

The space owner changes DEV using the Genie UI. An export reads the serialized definition and normalizes supported collections. The reviewer sees the space definition and configuration in Git. A release reads those files at the selected commit. An editor can keep working in DEV without changing the release already being tested.

```mermaid
sequenceDiagram
    participant E as Editor
    participant D as DEV
    participant G as GitHub
    participant Q as QA
    participant P as Production
    E->>D: Edit instructions and benchmarks
    G->>D: Request serialized space
    D-->>G: Return definition
    G->>G: Review and merge source
    G->>Q: Validate, plan and deploy
    Q-->>G: Return live definition and test results
    alt All QA checks passed
        G->>G: Request configured approval
        G->>P: Render same commit and deploy
        P-->>G: Return live definition and smoke result
    else QA failed
        G->>G: Stop before production
    end
```

The diagram shows a production release using the optional export workflow. Local export and deployment are separate commands. A production plan makes no changes and skips QA. The production release always repeats QA, even when a prior QA-only run passed.

## What owns each decision

| Component | Input | Result |
| --- | --- | --- |
| [Command entry point](../genie/__main__.py) | Operation, space key, optional target | Selects a folder, exports DEV, validates source or invokes the release |
| [Project settings](../genie/project.py) | Config, template YAML and target | Checks identity, allowed fields and mappings. Builds a target-only bundle |
| [Definition renderer](../genie/space.py) | Parsed source JSON and mapping rules | Validates data sources, IDs, joins and SQL answers. Returns a sorted copy |
| [Release controller](../genie/release.py) | Selected bundle, target state and plan | Applies only a checked plan, verifies the result and requests tests |
| [Workspace adapter](../genie/workspace.py) | Target host and CLI identity | Reads Genie, runs metadata checks, smoke tests and evaluation calls |
| [Promotion workflow](../.github/workflows/promote.yml) | Reviewed SHA, space key and operation | Coordinates credentials, QA, concurrency and protected production access |

### Isolation and ownership

For a key `finance-pnl`, a deployment root of `/Workspace/Applications/genie` and target `qa`, the generated bundle has these identifiers.

| Identifier | Resolved value |
| --- | --- |
| Bundle name | `genie-finance-pnl` |
| Resource address | `resources.genie_spaces.genie_space` |
| Bind key | `genie_space` |
| Workspace root | `/Workspace/Applications/genie/genie-finance-pnl/qa` |
| Target | `qa` only |
| Remote identity | The QA workspace and its pinned `qa.space_id` |

Reusing the same resource address is safe across independent bundle roots. Changing a key or deployment root creates a different state location. Treat it as a migration. Renaming the visible title alone retains the configured key. Keep a register of owners when several repositories use one workspace. The workflow concurrency group serializes a key within its repository. It cannot coordinate another repository, a local operator or a UI edit.

### What changes during rendering

1. Parse JSON and YAML with duplicate-key detection. Validate the supported version, source types, required sections, ID format and configured quality minimum.
2. Map one complete source object to its target override if present. Otherwise map its source catalog and schema and retain the object name. A mapping is applied once. The result is never used as the input to a second rule.
3. Re-sort the API collections so object renames cannot leave identifiers out of order. Verify that the mapped definition has no duplicate data sources or broken declared joins.
4. Build a new YAML file containing exactly one target, its fixed state path, selected warehouse, title, description and optional grants. The source JSON in Git remains unchanged.
5. Write the bundle into a temporary directory for online use. A separate local preview does not feed the release. The checked plan stays outside the bundle directory so file sync cannot upload it as project content.

[Mapping limits](setup.md#mapping-rules) matter for nested SQL, aliases and dynamic references. The renderer does not perform SQL dependency discovery. A renamed column, changed metric definition or revised join grain requires a data contract review and new benchmarks.

## Plan decisions

The pinned Databricks CLI uses the direct deployment engine. The controller validates the actual workspace host, root path and warehouse before looking at the proposed operations. It expects plan format version 2. Only one Genie space and its optional permissions entry can appear.

| Signal | Decision | Reason |
| --- | --- | --- |
| `create` with null ID, explicit create flag, empty binding and no visible title match | Permit creation | Deliberate first deployment |
| `create` with an ID or a visible space using that title | Stop | Existing target or lost state needs reconciliation |
| `update` or `skip` with matching pinned ID and state | Continue to drift and read-back checks | Target is identified |
| Changed stored and remote etags when recorded, or a changed observed etag during planning | Stop | An operator must review concurrent edits |
| Delete, recreate, ID-changing update, unknown action or unexpected resource | Stop | Operation exceeds the intended scope |
| Permission updates | Inspect the configured grants and effective access | Direct grants can be replaced even when the space ID stays stable |

The deployment applies the exact plan produced in that deployment job. A prior `plan-qa` or `plan-prod` run is a preview and produces no reusable approval token. A release calculates a fresh plan. Coordinate a quiet period for direct changes because a final check cannot eliminate the race with another writer.

## Evidence and failure boundaries

| Last completed step | Possible remote effect | Recovery |
| --- | --- | --- |
| Offline check or render | None | Correct inputs and repeat |
| Live plan | Metadata and state read | Correct the mismatch before deploying |
| Bind | Remote bundle state now points to the existing ID | Check state and ownership before the first write |
| Deployment request sent, response unknown | Target may already have changed | Inspect the remote ID and state before retrying |
| Live verification or smoke test failed | Target may be running the new definition | Compare live metadata and content. Use the rollback process if necessary |
| QA evaluation failed | QA contains the candidate | Fix the cause in DEV, preserve evaluation evidence and repeat |
| Production approval denied | QA may have changed. This run has made no production deployment | Record the reason and leave production unchanged |

The source fingerprint is SHA-256 over the parsed definition serialized with sorted JSON keys, indentation and a trailing newline. The bundle fingerprint covers the generated filename-to-content map. A target-specific warehouse, title or SQL mapping changes the bundle fingerprint. The commit SHA additionally identifies workflow code, settings and policy. Neither fingerprint proves that the upstream data remained unchanged during testing.
