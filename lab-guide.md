# Lab Guide — AI Dev Kit hands-on (attendee steps)

*Work through this end to end. Where a step says "Prompt", type it into Copilot agent mode in VS Code. The "Reference" blocks show the expected SQL or code, use them if the assistant drifts.*

## 0. Prerequisites and project setup (do this first)

### a. Databricks CLI

Check whether you already have it:

```bash
databricks version
```

If not, install it:

- **macOS / Linux:** `brew tap databricks/tap && brew install databricks`  (or `curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh`)
- **Windows:** `winget install Databricks.DatabricksCLI`



### b. Authenticate to your workspace

```bash
databricks auth login --host https://<your-workspace-url>
```

Follow the browser prompt, then confirm:

```bash
databricks current-user me
```



### c. Install the AI Dev Kit into Copilot / VS Code

From the repo folder you'll use for this workshop:

- **macOS / Linux:** `bash <(curl -sL https://raw.githubusercontent.com/databricks-solutions/ai-dev-kit/main/install.sh)`
- **Windows (PowerShell):** `irm https://raw.githubusercontent.com/databricks-solutions/ai-dev-kit/main/install.ps1 | iex`

Then finish the Copilot step: «VERIFY and fill the exact VS Code MCP/settings step here, e.g. enable the `databricks` MCP server in VS Code settings / `.vscode/mcp.json`, then reload the window.»

### d. Smoke test

Open Copilot agent mode in VS Code and ask these two questions:

1. > Using the Databricks tools, who am I and what workspace am I connected to?
2. > List the Databricks tools and skills you have access to.

The first should return your user and workspace; the second should list the AI Dev Kit tools and skills. If the tools aren't there, the step (c) settings step didn't take, re-check it.

### e. Create your project context file

Give your assistant a context file it reads automatically, so later steps can just say "create the bronze table" without repeating your catalog and schema. Create `.github/copilot-instructions.md` at the repo root with this content, filling the catalog (from your facilitator), your schema, and your email:

```markdown
# Workshop project context

## Default config - use these throughout the project
CATALOG  = <workshop_catalog>                   # shared workshop catalog - your facilitator gives you this (`main` is usually NOT a good choice)
SCHEMA   = aidevkit_workshop_<yourname>         # YOUR OWN schema - use your name so tables don't collide
WAREHOUSE = <your_sql_warehouse>                # the serverless SQL warehouse
SERVING_ENDPOINT  = databricks-claude-sonnet-4-6
MLFLOW_EXPERIMENT = /Users/<your-email>/aidevkit-workshop-eval

## Conventions
- Create every table as CATALOG.SCHEMA.<name> (bronze_energy_telemetry, silver_energy_daily, gold_energy_forecast).
- ALWAYS save the SQL/Python for each step to a numbered file under `pipeline/` (e.g. pipeline/01_generate_bronze.sql) BEFORE running it, so the project keeps a reusable codebase.
- Prefer Databricks AI Functions (ai_forecast, ai_classify) over training a model.
- For ai_forecast, `horizon` is an end-date string (e.g. '2026-07-16'), not a count like '30 days'.
- When unsure of a Databricks pattern, use the relevant AI Dev Kit skill.
```

Reload the window so Copilot picks up the file.

### f. Create your schema

Ask the assistant to create it, or run:

```sql
CREATE SCHEMA IF NOT EXISTS <workshop-catalog>.<your-schema>;
```

> From here on, prompts assume the assistant knows your catalog + `<your-schema>` from the context file. The explicit `<catalog>.<your-schema>.<table>` names in the Reference blocks are the answer key / fallback if the assistant ever guesses wrong.

---



# ACT 1 — Consume the kit: build a pipeline



## Step 1 — Generate synthetic energy telemetry (~13 min)

**Goal:** create a realistic bronze table from a schema + plain-English description.

This first step is split into three prompts so you see how the agent actually runs SQL. (Later steps combine generate + run into one prompt.)

**Prompt 1 - generate the SQL (don't run it yet):**

> Using the Databricks synthetic data generation skill, generate building energy telemetry for a Delta table `<catalog>.<your-schema>.bronze_energy_telemetry`.
> Schema: `site_id` (5 sites S01-S05), `asset_id` (~50 assets, e.g. A001), `asset_type` (HVAC, Chiller, Compressor, Pump), `reading_ts` (hourly readings over the last 90 days), `energy_kwh` (double), `temperature_c` (double), `status` (OK / WARN / FAULT).
> Make `energy_kwh` show daily and weekly seasonality, and make FAULT statuses rare and correlated with temperature spikes.
> Save the SQL to `pipeline/01_generate_bronze.sql` but do NOT run it yet.

**Prompt 2 - understand how it runs:**

> How will you execute this SQL against Databricks?

The agent should explain it uses the Databricks `execute_sql` tool to send the statement to a SQL warehouse, which creates the table in Unity Catalog. This is the mechanism behind every SQL step in this lab.

**Prompt 3 - run it:**

> Go ahead and run it.

**Verify:**

```sql
SELECT count(*) AS rows, count(DISTINCT asset_id) AS assets, min(reading_ts), max(reading_ts)
FROM <catalog>.<your-schema>.bronze_energy_telemetry;
SELECT status, count(*) FROM <catalog>.<your-schema>.bronze_energy_telemetry GROUP BY status;
```

Expect ~50 assets, ~90 days hourly, mostly OK with some WARN/FAULT.

**Gotchas:** if the assistant generates locally and uploads, that's fine for this size; if it stalls, ask it to use Spark + Faker on serverless. Note the actual time it took for your facilitator notes.

## Step 2 — Transform to a silver table (~8 min)

**Goal:** aggregate hourly readings to a daily per-asset table for forecasting.

**Prompt:**

> Create `<catalog>.<your-schema>.silver_energy_daily` aggregating the bronze table to daily grain per site and asset: total daily kWh, average temperature, and the end-of-day status. Save the SQL to `pipeline/02_silver_daily.sql`, then run it.

**Reference:**

```sql
CREATE OR REPLACE TABLE <catalog>.<your-schema>.silver_energy_daily AS
SELECT
  site_id,
  asset_id,
  asset_type,
  date_trunc('DAY', reading_ts) AS reading_date,
  sum(energy_kwh)              AS daily_kwh,
  avg(temperature_c)           AS avg_temp_c,
  max_by(status, reading_ts)   AS end_of_day_status
FROM <catalog>.<your-schema>.bronze_energy_telemetry
GROUP BY site_id, asset_id, asset_type, date_trunc('DAY', reading_ts);
```

**Verify:**

```sql
SELECT * FROM <catalog>.<your-schema>.silver_energy_daily ORDER BY asset_id, reading_date LIMIT 20;
```



## Step 3 — Forecast consumption with AI Functions (~9 min)

**Goal:** forecast daily kWh per asset using `ai_forecast`, no model training.

**Prompt:**

> Using the Databricks AI Functions skill, use `ai_forecast` to forecast `daily_kwh` for the next 30 days per `asset_id` from `silver_energy_daily`, and write the result to `<catalog>.<your-schema>.gold_energy_forecast`. Give me the exact current `ai_forecast` syntax. Save the SQL to `pipeline/03_forecast_gold.sql`, then run it.

**Reference (**`horizon` **is an END-DATE STRING, not a count like '30 days'):**

```sql
CREATE OR REPLACE TABLE <catalog>.<your-schema>.gold_energy_forecast AS
SELECT * FROM ai_forecast(
  TABLE(
    SELECT reading_date AS ds, asset_id, daily_kwh AS y
    FROM <catalog>.<your-schema>.silver_energy_daily
  ),
  horizon   => '2026-07-16',   -- the forecast END date (here: last date + ~30 days)
  time_col  => 'ds',
  value_col => 'y',
  group_col => 'asset_id'
);
```

Output columns are `ds, y_forecast, y_upper, y_lower` (one set per value_col). With `group_col`, you also get the group column back.

**Verify:**

```sql
SELECT asset_id, count(*) fdays, round(min(y_forecast),1) lo, round(max(y_forecast),1) hi
FROM <catalog>.<your-schema>.gold_energy_forecast GROUP BY asset_id ORDER BY asset_id LIMIT 6;
```

Expect ~29 future days per asset with forecast values and upper/lower bounds.

**Gotchas:** `ai_forecast` needs enough history per group and a regular frequency — that's why we aggregate to daily first. If it errors on sparse groups, filter to assets with full history.

## Step 3b — Bonus: package the pipeline as a Databricks Asset Bundle (~8-10 min)

**Goal:** turn the three `pipeline/*.sql` files into a deployable job you can ship with `databricks bundle deploy`. This is how you'd operationalize the pipeline in a real project, and it's how SE teams already work with Databricks.

> **Take-home step** (not run live). The artifacts (`pipeline/*.sql`) already exist, so this is purely packaging. Do it after the session, or as a guided demo if Act 1 finishes early.

**Prompt 1 - create the bundle (don't deploy yet):**

> Using the Databricks bundles skill, create a Databricks Asset Bundle in this repo that packages `pipeline/01_generate_bronze.sql`, `pipeline/02_silver_daily.sql`, and `pipeline/03_forecast_gold.sql` as one job with three sequential SQL tasks (bronze -> silver -> gold) on my serverless SQL warehouse. Add a `dev` target. Do NOT deploy yet, let me review the `databricks.yml` first.

**Prompt 2 - deploy and run:**

> Validate the bundle, then deploy it to the `dev` target and run the job.

**Reference (deploys and runs bronze -> silver -> gold):**

```yaml
# databricks.yml
bundle:
  name: energy-pipeline

resources:
  jobs:
    energy_telemetry_pipeline:
      name: energy-telemetry-pipeline
      tasks:
        - task_key: bronze
          sql_task:
            warehouse_id: <your-warehouse-id>
            file: { path: pipeline/01_generate_bronze.sql }
        - task_key: silver
          depends_on: [{ task_key: bronze }]
          sql_task:
            warehouse_id: <your-warehouse-id>
            file: { path: pipeline/02_silver_daily.sql }
        - task_key: gold
          depends_on: [{ task_key: silver }]
          sql_task:
            warehouse_id: <your-warehouse-id>
            file: { path: pipeline/03_forecast_gold.sql }

targets:
  dev:
    mode: development
    default: true
```

Set `warehouse_id` to your SQL warehouse id (`databricks warehouses list`, or ask the assistant).

**Deploy & run:**

```bash
databricks bundle validate
databricks bundle deploy -t dev
databricks bundle run energy_telemetry_pipeline -t dev
```

**Expected output (what you should see):**

- `bundle validate` -> `Validation OK!`
- `bundle deploy` -> `Uploading bundle files...` then `Deployment complete!`
- `bundle run` -> a Run URL, then the job goes `RUNNING` -> `TERMINATED SUCCESS` (~50s), with three task blocks `bronze`, `silver`, `gold` (empty `SQL Task Output: {}` is normal for CREATE TABLE tasks).
- The job appears in **Workflows** as `[dev <you>] energy-telemetry-pipeline`.
- Row counts rebuild to roughly: bronze ~108,000 (50 assets x 90 days hourly), silver ~4,550 (50 x ~91 days), gold_forecast ~1,450 (50 x ~29 forecast days). Exact numbers shift with the run date.

You now have a `databricks.yml` in the repo, so the whole pipeline is version-controlled and redeployable with one command. To remove it later: `databricks bundle destroy -t dev`.

# ACT 2 — Produce and evaluate your own skill



## Step 4 — Author a custom skill from a skeleton (~10 min)

**Goal:** create an `asset-health-summary` skill that turns an asset's recent telemetry into a standardized health summary.

Provided in this repo:

- `skills/asset-health-summary/SKILL.md` — the **starting** version (deliberately loose; it scores 0.0 in Step 5).
- `skills/asset-health-summary/SKILL.improved.md` — the **answer key** (scores 1.0). Don't open this until after the first eval.

Start from `SKILL.md` as-is. You'll improve it in Step 5 once the eval shows where it falls short.

**Prompt (to exercise the skill):**

> Using the asset-health-summary skill, summarize this asset: «paste 7 days of rows for one asset from silver_energy_daily».

**Verify:** the output names the site + asset, states a trend, and gives a risk level in 3 sentences.

## Step 5 — Evaluate the skill with MLflow, then improve it (~13 min)

**Goal:** score the skill's output against a rubric, edit the skill, and watch the score move.

**Fastest path (provided):** a ready-to-run `eval_skill.py` is in the repo. It reads `SKILL.md` as the system prompt, scores against the rubric, and logs to MLflow.

```bash
uv venv .venv --python 3.12 && source .venv/bin/activate   # Python 3.14 has no mlflow wheels
uv pip install -r requirements-eval.txt
DATABRICKS_CONFIG_PROFILE=«your-profile» python eval_skill.py   # -> 0.0 with the starting skill
```

Then improve the skill and re-run:

```bash
cp skills/asset-health-summary/SKILL.improved.md skills/asset-health-summary/SKILL.md
python eval_skill.py   # -> 1.0
```

(Tip: `SKILL_FILE=… EXPERIMENT=… SERVING_ENDPOINT=…` env vars override the defaults.)

**Or drive it through your assistant:**

> Using the Databricks MLflow evaluation skill, evaluate the asset-health-summary skill. Build a small eval dataset of 5 telemetry inputs, score outputs with a Guidelines scorer requiring site id, asset id, trend, and a risk level of Low/Medium/High, log to experiment `«EXPERIMENT»`, and show me the pass rate.

**Reference (exact working form, including the judge-model gotchas):**

```python
import sys, mlflow
from mlflow.genai.scorers import Guidelines
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

mlflow.set_tracking_uri("databricks")          # uses your CLI profile
mlflow.set_experiment("«EXPERIMENT»")
w = WorkspaceClient()                          # profile via DATABRICKS_CONFIG_PROFILE

SKILL_PROMPT = open("skills/asset-health-summary/SKILL.md").read()  # the skill body = system prompt

def predict_fn(telemetry):                     # mlflow calls predict_fn(**inputs) -> arg name == "telemetry"
    resp = w.serving_endpoints.query(
        name="«SERVING_ENDPOINT»",
        messages=[ChatMessage(role=ChatMessageRole.SYSTEM, content=SKILL_PROMPT),
                  ChatMessage(role=ChatMessageRole.USER,   content=telemetry)],
        max_tokens=250)
    return resp.choices[0].message.content

eval_data = [
    {"inputs": {"telemetry": "Site S04 asset A033 Compressor. 7-day kWh 210->345 rising; temp 28->39; status OK,WARN,FAULT."}},
    {"inputs": {"telemetry": "Site S02 asset A014 Chiller. 7-day kWh ~90 flat; temp ~18; status all OK."}},
    {"inputs": {"telemetry": "Site S03 asset A027 Pump. 7-day kWh 60->55 falling; temp 20; status OK."}},
    {"inputs": {"telemetry": "Site S01 asset A001 HVAC. 7-day kWh 110 stable, one WARN; temp 24."}},
]

rubric = Guidelines(
    name="health_summary_quality",
    model="databricks:/databricks-claude-sonnet-4-6",   # ⚠️ this exact form. NOT "endpoints:/..." (needs deployments client), NOT bare "databricks" (needs databricks.agents)
    guidelines="The response must explicitly state the site id, the asset id, the energy-use trend, and a risk level of exactly Low, Medium, or High.",
)

results = mlflow.genai.evaluate(data=eval_data, predict_fn=predict_fn, scorers=[rubric])
print(results.metrics)   # -> {'health_summary_quality/mean': 0.0} weak  ...  1.0 strong
```

**Environment gotchas:** needs `mlflow>=3` and `databricks-sdk`; **Python 3.14 has no mlflow wheels yet** — use a 3.12 venv (`uv venv --python 3.12`). Inside a Databricks notebook these are preinstalled, so this runs as-is.

**The payoff:** a weak skill prompt ("briefly describe this telemetry") scored **0.0**; the strong prompt (forces site, asset, trend, and a `Risk: <Low|Medium|High>` line) scored **1.0**. Run weak first, edit `SKILL.md` to the strong form, re-run, and show the jump. That before/after is the moment to land in the room.

**Verify:** open the experiment in MLflow, show the two runs and the metric delta.

## Step 6 — Manage: version and share the skill (~7 min)

**Goal:** make the skill reusable for the team.

**Prompt / actions:**

> Commit the `skills/asset-health-summary/` folder to the repo so teammates get it on install. Add a one-line CHANGELOG entry and bump the version in the frontmatter. Then show how a teammate would pull it.

Optionally add a **custom scorer** (e.g., a Python `@scorer` checking the summary is ≤ 3 sentences) and re-run the eval to show extensibility.

**Verify:** the skill folder is committed; a second checkout (or `git pull`) surfaces it; the eval still runs.

---



# ACT 3 — Explore in-product with Genie Code

Switch into Databricks and use **Genie Code** (the in-product agent) over the tables you built. Nothing to install here, everything runs inside the workspace.

## Step 7 — Create a Genie space (~6 min)

**Goal:** a natural-language Q&A space over your silver and forecast tables, tuned for business users.

**a. Create the space in Genie.** Open **Genie** in the workspace, create a new Genie space, and add your two tables: `<catalog>.<your-schema>.silver_energy_daily` and `<catalog>.<your-schema>.gold_energy_forecast`.

**b. Tune it with Genie Code.** Genie Code has a strong flow for setting up a space. Prompt it something like:

> Help me create and tune this Genie space so operations and business users can easily query and explore building energy consumption and equipment health across our sites and assets, including recent kWh trends, which assets are in WARN or FAULT, and the forecast for the coming days. Suggest good sample questions, useful instructions, and any synonyms or metric definitions that will make answers more reliable.

Let it propose sample questions, instructions, and metric definitions, then keep the ones that fit.

**Verify:** ask one business question (e.g. "Which site consumed the most energy last month?") and confirm the answer and the generated SQL look right.

**Alternative, and a take-home:** you can do this same task two ways. In-product with Genie Code (above), or from your assistant with the `databricks-genie` **skill**. After the session, try recreating this space from your assistant:

> Using the databricks-genie skill, create and tune a Genie space over my `silver_energy_daily` and `gold_energy_forecast` tables so business users can explore energy consumption and asset health, with good sample questions and instructions.

Doing it both ways is the point: the same outcome from inside Databricks or from your own assistant.

## Step 8 — Create an AI/BI dashboard (~8 min)

**Goal:** build a dashboard over the same tables, following the design below.

**In Genie Code, prompt:**

> Create an AI/BI dashboard named "Energy Fleet Health" over `<catalog>.<your-schema>.silver_energy_daily` and `<catalog>.<your-schema>.gold_energy_forecast`, laid out as described below, with filters for site and date range.

**Dashboard design (describe this to Genie Code):**

- **Title:** Energy Fleet Health
- **Global filters (top):** Site (multi-select), Date range, Asset (single-select, drives the forecast chart)
- **Row 1 — four KPI tiles:** Total energy (kWh) in period · Active assets (distinct count) · Assets currently in FAULT · Avg daily kWh per asset
- **Row 2 — two charts:** (left) line chart of daily kWh over time, one line per site · (right) horizontal bar of the top 10 assets by total kWh
- **Row 3 — two panels:** (left, wider) Actual vs Forecast for the selected asset: actual `daily_kwh` from silver plus `y_forecast` from gold, with a shaded band between `y_lower` and `y_upper` · (right) Watchlist table of assets with any WARN/FAULT in the period (site, asset, type, days in WARN, days in FAULT, latest status)

Wireframe:

![Energy Fleet Health dashboard wireframe](sketch_dashboard.jpg)

**Verify:** the dashboard opens, the site and date filters work, and the Actual vs Forecast chart updates when you change the selected asset.

---



## Common gotchas

- Your catalog: `main` is often not writable on managed workspaces. Use the workshop catalog from your facilitator (`SHOW CATALOGS` lists what you can access).
- `ai_forecast`: `horizon` is an end-date string (e.g. '2026-07-31'), not a count. Output columns are `ds, y_forecast, y_upper, y_lower`.
- MLflow judge model must be `databricks:/<endpoint>` (e.g. `databricks:/databricks-claude-sonnet-4-6`).
- Python 3.14 has no mlflow wheels yet. Use a 3.12 venv for the eval (`uv venv .venv --python 3.12`).

