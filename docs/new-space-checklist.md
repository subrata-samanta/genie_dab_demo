# Setting up Genie spaces

## The short answer

**Once per repository**: fill in `config/project.yml`, and set up Databricks and GitHub. That is sections 1 to 4,
and the setup outside the repository takes most of the time.

**Once per space**: run the bootstrap workflow with a key and the id of the dev space, and merge its pull request.
For the second space onwards, start at [section 4a](#4a-make-sure-the-space-has-something-to-test-with).

---

## 1. Copy the repository

Follow the [quick start](../README.md#quick-start). The template has no spaces. If you copy from a repository that
already manages some, delete the folders in `spaces/`: a deploy could push the old spaces' content into yours.

---

## 2. Edit `config/project.yml`

Every field, and what to put in it. `python scripts/check_config.py` lists the placeholders that are left, and
bootstrap refuses to run until there are none.

### The warehouse, one per environment

```yaml
targets:
  dev:
    variables:
      warehouse_id: "<dev warehouse id>"
  qa:
    variables:
      warehouse_id: "<qa warehouse id>"
  prod:
    variables:
      warehouse_id: "<prod warehouse id>"
```

Warehouse ids are **workspace-scoped**, so every environment has its own — the same warehouse name in
two workspaces is still two different ids. Find each in the warehouse's URL (`/sql/warehouses/<id>`) or
with `databricks warehouses list` against that workspace.

Keep the quotes: an id that happens to be all digits would otherwise be read as a number. Use a
**serverless** warehouse — Databricks recommends never Classic or Pro for Genie.

A wrong id fails at `check_access.py` before any deploy, naming the exact setting.

### The workspace per environment

```yaml
targets:
  dev:
    workspace:
      host: https://<dev workspace>.cloud.databricks.com
  qa:
    workspace:
      host: https://<qa workspace>.cloud.databricks.com
  prod:
    workspace:
      host: https://<prod workspace>.cloud.databricks.com
```

This is where each environment actually deploys, and it wins over `DATABRICKS_HOST` in CI — so a
mis-set GitHub variable cannot send a deploy to the wrong workspace. Set `DATABRICKS_HOST` per GitHub
environment too: it is what the CLI authenticates with, and those credentials must be valid in the
pinned workspace.

If all three environments share one workspace, repeat the same host. Delete the `workspace:` blocks to
take the host only from `DATABRICKS_HOST`.

### The data

```yaml
targets:
  qa:
    variables:
      data_map:
        <dev catalog>: <qa catalog>
  prod:
    variables:
      data_map:
        <dev catalog>: <prod catalog>
```

Bootstrap exports the dev space, so the JSON names the dev tables. `data_map` says what each of them is called
in QA and in prod. An entry can be as broad or as narrow as your naming needs:

| Your environments differ in | Entry |
|---|---|
| the catalog | `sales_dev: sales_qa` |
| the schema, in one shared catalog | `main.dev_sales: main.qa_sales` |
| the name of one table | `sales_dev.gold.orders: sales_qa.gold.orders_v2` |
| nothing (each workspace uses the same names) | `sales: sales` |

Both sides have the same number of parts, and the most specific entry wins. The names are rewritten in the
data sources, the SQL (examples, benchmarks, snippets, joins) and the instructions.

Everything the space reads must be covered. If something is missing, the checks stop and list it, because an
unmapped name would leave QA or prod reading dev data. You will usually not know the full list until bootstrap
has exported the space, and that is fine: see step 5.

### Who can use the space

```yaml
  deployers_group:
    default: "<release managers group>"     # can manage the space, every environment
  editors_group:
    default: "<editors group>"              # can edit, dev only
  readers_group:
    default: "<readers group>"              # can ask questions, every environment
```

Three groups to replace. **They must already exist in the workspace** or the deployment fails.

Levels: `CAN_READ`, `CAN_RUN`, `CAN_EDIT`, `CAN_MANAGE`.

> Deploying sets **exactly** this list and removes anything granted by hand in the Genie UI. That is the
> point — access is reviewed in git. Nobody gets locked out: workspace admins and the deploying service
> principal keep access through inheritance, and `mode: production` adds the deploying identity as
> `CAN_MANAGE`.

### Leave these alone

```yaml
  deployment_root:
    default: /Workspace/Applications   # change only if your workspace has a convention
  title_suffix:                        # set per target, never by hand
```

If you do change `deployment_root`, restrict write access on it to the deploying service principal. Changing it
once spaces are deployed makes the bundles forget them, so **pick it once**.

### When one space needs something different

Put the same setting in that space's `spaces/<key>/space.yml`. It wins over `config/project.yml` for that space
only. Maps such as `data_map` are combined, so list just the extra entries. The exception is `space_permissions`,
where lists are added together: to change who has access, set `readers_group`, `editors_group` or `deployers_group`.

A space whose data only it reads can have those entries in its own file from the start. Copy
`templates/space/space.yml` to `spaces/<key>/space.yml`, fill it in and merge it before bootstrapping; bootstrap
keeps a `space.yml` that is already there.

---

## 3. Do **not** edit these

| File | Why |
|---|---|
| `config/bundle.yml` | the promotion path; the same for every space |
| `spaces/<key>/databricks.yml` | ties a space to the shared settings; the same in every space |
| `scripts/`, `tests/`, `.github/workflows/` | the pipeline, identical in every space |
| `spaces/<key>/genie_space.geniespace.json` | written by the workflows. A hand edit is rejected by the format check and would be overwritten by the next export anyway |

Three names are shared conventions — renaming any of them breaks bootstrap, the deploy guard and the
tests:

- the resource key `genie_space`
- the file name `genie_space.geniespace.json`
- the environment names `dev`, `qa`, `prod`, which must match the GitHub environment names

---

## 4. Outside the repository

This is the part that takes the time. Full detail in
[access-and-identity.md](access-and-identity.md); the checklist:

**Databricks, per environment:**

- [ ] the data exists in that environment's catalog (a space cannot deploy before its tables exist)
- [ ] a SQL warehouse, and its **id** from that workspace in `targets.<env>.variables.warehouse_id`
- [ ] a service principal, with `CAN USE` on the warehouse and these grants on the catalog:

  ```sql
  GRANT `USE CATALOG`, `USE SCHEMA`, SELECT, EXECUTE
    ON CATALOG <catalog>
    TO `<application-id>`;
  ```

- [ ] that principal added to any **row-filter group** — the silent failure: filtered rows produce a
      working pipeline and an empty answer
- [ ] `CAN MANAGE` on each dev space it will adopt
- [ ] the three permission groups exist

**GitHub:**

- [ ] environments `dev`, `qa`, `prod`, lower case, each with `DATABRICKS_HOST` and
      `DATABRICKS_CLIENT_ID` — **pasted with no trailing newline**
- [ ] `prod`: required reviewers; deployment branches and tags `main` and `genie-*-prod-v*`
- [ ] `dev` / `qa`: if you restrict deployment branches, allow `genie-*-dev-v*` / `genie-*-qa-v*` too, or
      resetting dev to an earlier version is blocked
- [ ] a federation policy per environment with subject `repo:<owner>/<repo>:environment:<env>` — it names
      the **repository**, so a new clone needs its own, or set `DATABRICKS_CLIENT_SECRET` instead
- [ ] branch protection on `main` requiring **format** and **validate**
- [ ] *Allow GitHub Actions to create and approve pull requests*
- [ ] `GENIE_BOT_TOKEN` (recommended — without it the sync's pull requests do not trigger their checks)

---

## 4a. Make sure the space has something to test with

**Nothing in this repository defines the test questions.** Both tests read the space itself, so a sparse
space produces a pipeline that passes without proving anything.

| Test | Where its questions come from |
|---|---|
| **Smoke test** | the space's **trusted example SQL** (first 3, skipping any with parameters); failing that, benchmark questions that have a SQL answer. Override with the `SMOKE_QUESTIONS` environment variable |
| **Benchmark gate** | the space's own **Benchmarks** tab, run by Databricks. Not read from this repository at all |

So before bootstrapping, the dev space should already have:

- [ ] **trusted example SQL** for the questions users really ask — these are both the smoke test's
      questions and, per Databricks, the strongest lever on answer quality
- [ ] **10–15 benchmark questions with a SQL answer**. Databricks suggests that many, and 80% accuracy
      before user acceptance testing — which is what `ACCURACY_THRESHOLD` defaults to

Without benchmarks the QA gate fails with *no benchmark could be graded automatically*, and the format
check warns about it. Without either, the smoke test fails with *there is nothing to ask* rather than
passing on an empty list.

Both are authored by the editors in the Genie UI. Bootstrap exports them; the scheduled sync keeps them
current. Nothing to configure here.

## 5. Bootstrap, then validate — in that order

**Actions → 1 · Bootstrap**, with:

- **a key** for the space, in lower-case letters, digits and hyphens, such as `supply-chain`. It names the folder,
  the pull requests and the version tags, so pick it once.
- **the id** of the dev space to adopt (the last part of its URL, `.../genie/rooms/<id>`).

The title and description come from the dev space, without a trailing `[DEV]`. To change them, edit `space.yml` in
the pull request it opens. Then merge it.

> `databricks bundle validate` **fails before bootstrap**, with
> *failed to read serialized genie space from file_path*. That is expected, not a misconfiguration: the
> resource points at a file only bootstrap creates. Validate afterwards.

If bootstrap stops with

```
data_map does not say what these are called in prod, so prod would read dev data: sales_dev.ref.fx ...
```

then `data_map` does not cover something the space reads. Add it and re-run. This is the normal way to find
the full list, and nothing in Databricks has changed yet.

Then:

```bash
export DATABRICKS_BUNDLE_ROOT=spaces/<key>
databricks bundle validate -t dev     # then -t qa and -t prod
```

---

## 6. Verify before trusting it

As the **service principal**, not as yourself — Genie answers as the identity that asks, so your own
access proves nothing:

```bash
export DATABRICKS_HOST=https://<workspace>.cloud.databricks.com
export DATABRICKS_CLIENT_ID=<application-id>
export DATABRICKS_CLIENT_SECRET=<a short-lived secret>
export DATABRICKS_AUTH_TYPE=oauth-m2m

export DATABRICKS_BUNDLE_ROOT=spaces/<key>
python scripts/check_access.py --target dev
```

Expect every data source `[ok]`. An `[EMPTY]` means a row filter is hiding every row from the service
principal — fix that before going further, or the space will deploy and answer nothing.

Delete the secret when you are done.

---

## First-clone problems

| What you see | What it means |
|---|---|
| `failed to read serialized genie space from file_path` | you ran `bundle validate` before bootstrapping that space — expected |
| `The settings are not filled in yet` | the placeholders listed below the message are still there |
| `does not say what these are called in …` | that environment's `data_map` misses something the space reads |
| `already exists on main: that space is already bootstrapped` | bootstrap runs once per space; for a new space, pick another key |
| `is already managed by spaces/…` | that dev space is under version control already, under another key |
| `403 PERMISSION_DENIED … Failed to fetch tables for the agent` | no catalog grants for the principal in that environment |
| `net/url: invalid control character in URL` | a GitHub variable was saved with a trailing newline |
| Smoke test `COMPLETED, 0 row(s)` | a row filter excludes every row for the service principal |
| `SMOKE TEST FAILED: there is nothing to ask` | the space has no trusted example SQL and no benchmark with a SQL answer — add them in the Genie UI |
| `GATE FAILED: no benchmark could be graded automatically` | same cause: the space has no benchmark questions with an expected SQL answer |
| A group in `space_permissions` does not exist | create it, or remove it from the list |
