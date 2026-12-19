# Administrator setup

[Home](../README.md) · [Operations](runbook.md)

## Access model

Use a separate workspace and service principal for each stage when possible. This starter uses one set of GitHub environments for all spaces in a repository. Use separate repositories for different trust boundaries or workspace trios. A shared workspace needs distinct target IDs, titles, state paths and appropriate data isolation.

| Environment | Access needed by the automation |
| --- | --- |
| `dev` | Read the existing space including its serialized configuration. The workflow exports only. |
| `qa` | Manage the designated space, write to its bundle root and create its resource folder. Use the selected Pro or serverless warehouse, inspect UC object metadata, query the relevant data and run Genie evaluations. |
| `prod` | Same deployment and query access as QA. Production runs a smoke question instead of a benchmark suite. |

Give QA and production principals Databricks SQL access and `CAN USE` on the selected warehouse. Grant `USE CATALOG` and `USE SCHEMA` on the required parents, `SELECT` on relevant data objects and `EXECUTE` on required functions. Use narrowly scoped groups. Confirm row filters and masks give the testing identity its intended data. Keep direct editing in QA and production restricted to the release process.

The metadata check reads the warehouse, tables, metric views and functions. It does not prove which data a user can see. Test representative user roles separately. Ensure the authorized operators can list relevant target spaces to make the duplicate-title check effective.

## GitHub and OIDC

1. Create GitHub environments named `dev`, `qa` and `prod`. Restrict each to the protected default branch. Require reviews for changes to `.github/`, `genie/`, `bundle/` and space configurations. Require the offline check on ordinary pull requests.
2. In each environment, add the two **variables** below. Never commit a token or client secret.
3. Configure Databricks workload identity federation for the service principal in each environment. Use the GitHub issuer `https://token.actions.githubusercontent.com`, the Databricks account ID as audience and the exact GitHub subject for the repository and environment.
4. Set required reviewers on `prod`, disallow self-approval where available and test that the job waits. Confirm your GitHub plan supports reviewers for private repositories. If it does not, use an equivalent protected approval process before granting production access. Keep the production identity unconfigured until that is in place.
5. For the optional export workflow, enable GitHub Actions to create pull requests and allow the requested token permissions. It only runs on the private repository's default branch. The workflow grants repository write access only to its export job. The promotion workflow has read-only repository access.

| Variable | Example | Check |
| --- | --- | --- |
| `DATABRICKS_HOST` | `https://<workspace>.cloud.databricks.com` | Actual workspace URL, identical to the corresponding `config.yml` host |
| `DATABRICKS_CLIENT_ID` | Application ID of that stage's service principal | Use the application ID, distinct from the Databricks account ID |

OIDC examples for QA are `repo:ORG/REPO:environment:qa` and `repo:ORG@ORG_ID/REPO@REPO_ID:environment:qa`. GitHub's subject format depends on repository history and organization settings. Match the actual subject, including IDs where present. Change the suffix for each environment.

The workflow pins Python 3.12, PyYAML 6.0.3 and Databricks CLI 1.20.0. When upgrading the CLI, update the setup action, bundle version constraint and CLI check in `genie/workspace.py` together. Recheck the plan format in `genie/release.py` and test on QA.

### Local operator access

Install the same CLI version. Set `DATABRICKS_HOST` to the workspace-specific URL in the selected section and authenticate as an authorized operator. An example using an existing profile follows.

```bash
export DATABRICKS_HOST='https://your-workspace.cloud.databricks.com'
export DATABRICKS_CONFIG_PROFILE='your-dev-profile'
databricks current-user me
python -m genie export finance-pnl
```

Change both values together before another target. Use the same identity that deploys, or an approved operator with access to the same state path, for a one-time bind. Avoid personal production credentials. The pipeline sets `DATABRICKS_AUTH_TYPE=github-oidc` in CI.

## Configuration guide

| Field | Purpose |
| --- | --- |
| `title`, `description`, `qa.suffix`, `prod.suffix` | QA appends its suffix to the title. The demo leaves the production title unchanged. |
| `deployment_root` | Fixed workspace directory. The generated state root is `<deployment_root>/genie-<folder-key>/<target>`. Restrict writes. Changing it or the space key can strand existing state. |
| `dev.space_id` | Existing authoring space ID. Use 32 lowercase hex characters without hyphens. |
| `qa.space_id`, `prod.space_id` | Pin the ID of an existing target. A null ID requires explicit first-create permission. |
| `warehouse_id` | Target SQL warehouse ID in quotes, 16 hex characters. |
| `permissions` | Optional list of direct group grants per target. If enabled, supply the complete intended set including a manager. Bundle deployment can replace existing direct grants. Review the effective ACL after adoption and after changes. |
| `namespaces` | Explicit source `catalog.schema` to target `catalog.schema` maps. Use identity mappings when names match in separate workspaces. |
| `objects` | Optional exact three-part overrides for renamed tables, views or SQL functions. These win over namespace mappings. |
| `quality` | Required benchmark count, minimum fraction correct and a smoke question expected to return rows in both targets. |

Source mapping keys are lowercase with no backticks. Each name part supports letters, numbers, underscores and hyphens. Keep space keys stable. Group permissions are optional and no example group is enabled by default. Review the bundle's effective permissions before taking over a shared space.

### Mapping rules

The renderer rewrites structured identifiers, three-part references in trusted SQL, benchmark answers, SQL snippets, join definitions and known three-part references in text. It recognizes bare and individually backtick-quoted names. SQL literals and ordinary comments are preserved. It sorts the collections required by the Genie API without changing the DEV export on disk.

Use explicit three-part names. This is a lexical mapper with a defined scope. Dynamic SQL, interpolated strings, two-part names, names containing literal dots, complex nested field paths and unusual quoting require manual review or a custom parser. Avoid using object names in string literals for dynamic lookup. A rename changes the qualified object reference. Review unqualified table aliases, columns and measure names after any migration. A missing namespace or collision in mapped data sources stops the run. Volumes, external connections and sub-agents need their own promotion rules.

## References

- [Databricks bundle resources](https://docs.databricks.com/gcp/en/dev-tools/bundles/resources#genie_space) and [bundle commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Genie configuration and validation rules](https://docs.databricks.com/aws/en/genie-agents/conversation-api) and [evaluation API](https://docs.databricks.com/api/genie/v1/genie-create-eval-run)
- [GitHub OIDC for Databricks](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github) and [GitHub deployment environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
- [Pinned CLI plan format](https://github.com/databricks/cli/blob/v1.20.0/bundle/deployplan/plan.go) and [Genie implementation](https://github.com/databricks/cli/blob/v1.20.0/bundle/direct/dresources/genie_space.go)
