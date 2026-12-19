# Command and workflow reference

[Handbook](README.md) · [Architecture](architecture.md) · [Recovery](runbook.md#rollback)

All commands run from the directory containing `genie/` and `requirements.txt`. Use `python -m genie --help` or append `--help` to an operation for its syntax. Online operations use the pinned Databricks CLI and the selected workspace identity.

## Command effects

| Example | Reads | Writes |
| --- | --- | --- |
| `python -m genie init finance-pnl` | Example settings | A new local space folder and configuration |
| `python -m genie export finance-pnl` | DEV and the configuration | Local JSON only after validation for both targets |
| `python -m genie export finance-pnl --replace` | Same source | Replaces the local tracked JSON. Review before committing |
| `python -m genie check` | Example and all registered folders | Console validation results and fingerprints |
| `python -m genie check finance-pnl` | Selected project | Console validation results for QA and production |
| `python -m genie render finance-pnl qa` | Tracked source, configuration and shared bundle base | Local preview in `.build/finance-pnl/qa/` |
| `python -m genie bind finance-pnl qa --confirm-id "$QA_ID"` | Existing remote ID and current state | Workspace bundle state association |
| `python -m genie plan finance-pnl qa` | Workspace metadata, state and proposed operations | Summary only. No deployment |
| `python -m genie deploy finance-pnl qa` | Target, plan, live definition and evaluation results | Workspace resources, conversation and QA evaluation |

The final command is an example of the workflow's internal operation. Use the [release workflow](../.github/workflows/promote.yml) for controlled promotions. A local `deploy` executes only its requested target. Local credentials with production access can bypass GitHub approval and the prior QA job. Limit production writes to the authorized deployment identity.

**Flag behavior**

- `--allow-create` enables a planned first creation only when the corresponding space ID is null, bundle state is empty and no matching visible title exists. Leave it off for updates and no-ops.
- `--confirm-id` must exactly match the configured existing target ID. It authorizes a state association and is independent of first creation.
- `--replace` affects only the local exported definition. It does not overwrite a workspace.

## GitHub workflow inputs

The [check workflow](../.github/workflows/check.yml) runs the unit suite and all-space check on PRs. The [export workflow](../.github/workflows/export.yml) accepts `space` on the private repository's default branch. It reads DEV, checks the result, commits only the selected JSON to a new review branch and opens a PR when there are changes. It does not merge the PR.

The promotion workflow accepts `space`, `mode` and a boolean `allow_create`. The key starts with a lowercase letter and may contain lowercase letters, digits and hyphens up to 50 characters in total. The name `example` is reserved for the offline sample.

| Mode | Required environment jobs | Effect of enabling first creation |
| --- | --- | --- |
| `plan-qa` | QA | Permits a QA create plan |
| `qa` | QA | Permits creation of a new QA space |
| `plan-prod` | Production | Permits a production create plan |
| `prod` | QA then production | Permits creation only in production. QA must have a pinned space ID |

The workflow rejects non-default-branch release requests and unsupported modes. It selects the same commit in every job. The QA check runs against the deployed definition. The [composite setup action](../.github/actions/setup/action.yml) installs Python and the dependency pin. Jobs that interact with the workspace also install the Databricks CLI.

## Workspace calls

| Task | Interface | What constitutes success |
| --- | --- | --- |
| Read definition | `GET /api/2.0/genie/spaces/{space_id}` with `include_serialized_space=true` | Returned ID matches, serialized definition is present and JSON parses |
| Discover existing spaces | Paginated `GET /api/2.0/genie/spaces` | No visible title match for a first creation |
| Check dependencies | `warehouses get`, `tables get`, `functions get` | Supported warehouse and readable metadata for declared dependencies |
| Apply approved scope | `bundle validate`, `bundle summary`, `bundle plan` and `bundle deploy --plan` | Expected workspace, resource and ID. Saved plan passes the guard |
| Verify deployment | New bundle summary and read-back | Expected space ID, title, warehouse and normalized definition |
| Smoke test | Start a conversation, poll its message and read an attachment query result | Completed response and at least one successful SQL attachment with rows |
| Benchmark | Create an evaluation run, poll the run and paginate its results | Full expected ID set, all statuses done, no unresolved reviews and passing score |

The smoke polling budget is five minutes. QA evaluation polling has a thirty-minute budget. A single API call can outlast a polling deadline. The workflow job limits are 10 minutes for release checks, 65 minutes for QA and 40 minutes for production. A timeout does not prove that a remote operation was cancelled.

## Testing and maintenance

```bash
python -m unittest discover -s tests -v
python -m genie check
python -m genie render example qa
python -m genie render example prod
```

| Test module | Coverage |
| --- | --- |
| [Definition tests](../tests/test_space.py) | Quoted and bare references, schemas, exact overrides, sorting, joins, functions, literals, duplicate keys and identifiers |
| [Release tests](../tests/test_release.py) | Wrong hosts, unsafe plans, creates, saved-plan application, live mismatches, paginated evaluations and smoke failures |
| [Workflow tests](../tests/test_workflows.py) | Shell syntax, command construction, commit selection, input checks and first-creation routing |

The suite uses simulated CLI and workspace responses. It cannot verify real OIDC federation, permission inheritance, GitHub branch rules, server-side normalization, benchmark availability or SQL results. Before a tooling upgrade, exercise a real QA pilot covering a new space, a second deployment to the same ID, a rejected change and a release with a known correct answer.

For a new source type, first document its ownership, workspace-specific fields, mapping and access requirements. Add fixtures for both passing and blocked cases. Update the supported-type checks, renderer and metadata preflight together. Keep the production gate closed if the smoke test or evaluation API cannot test the new source.
