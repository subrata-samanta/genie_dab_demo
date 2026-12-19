# Genie promotion handbook

[Template home](../README.md) · [Example configuration](../examples/orders/config.yml) · [Example space](../examples/orders/space.geniespace.json)

## Find the next step

| Who | Task | Guide |
| --- | --- | --- |
| Space owner | Create the first project and check a renamed metric view | [Worked example](walkthrough.md) |
| Platform admin | Configure workload identity, workspace access, reviewers and target folders | [Administrator setup](setup.md) |
| Data engineer | Review the promotion scope, mapping rules and dependencies | [Configuration guide](setup.md#configuration-guide) and [mapping exercise](walkthrough.md#inspect-the-translated-references) |
| Release engineer | Trace a request, understand state and assess what can change | [Architecture](architecture.md) and [command reference](reference.md) |
| QA lead | Decide what qualifies as a passing release | [Gate behavior](runbook.md#gate-behavior) and [acceptance checks](walkthrough.md#acceptance-checks) |
| Release approver | Review evidence and recover a failed release | [Operations](runbook.md) and [release record](release-record.md) |
| Maintainer | Change the renderer, workflow or CLI safely | [Testing and maintenance](reference.md#testing-and-maintenance) |

## Key distinctions

- **Source and target IDs** serve different purposes. The DEV ID identifies the export source. Each target ID identifies a managed space in its own workspace. A source ID should never be copied into another target as a shortcut.
- **A preview** writes files under `.build/` locally. **A plan** reads the target and evaluates proposed changes. **A deployment** can change a live space before any quality result is known.
- **Quality and authorization** are separate controls. Benchmarks test expected answers. GitHub environment rules determine who can approve production access.
- **A successful Git commit** establishes what was reviewed. The Actions summary establishes which target was updated and how the verification went. Keep both in the [release record](release-record.md).

To publish the reusable project, place the contents of the template directory at the destination repository root, including `.github/`. Only use synthetic examples in a public repository. Keep real exports, SQL, business terminology, direct grants and release records private.
