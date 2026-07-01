# AI Dev Kit hands-on

A 90-minute, hands-on workshop where you drive Databricks from your AI coding assistant using the **Databricks AI Dev Kit**. You go from a plain-English prompt to a forecasting pipeline and dashboard, then build and evaluate your own reusable skill.

The theme is building/equipment **energy telemetry** (predictive maintenance and energy management), so the use cases stay close to real work.

## What you'll build
- **Act 1 - Consume the kit:** generate synthetic telemetry, transform it, and forecast energy consumption with AI Functions. Optionally package it as a deployable Asset Bundle (take-home).
- **Act 2 - Produce and evaluate a skill:** author a custom `asset-health-summary` skill, evaluate it with MLflow, and improve it while watching the score move.
- **Act 3 - Explore in-product:** create a Genie space and an AI/BI dashboard from inside Databricks with Genie Code.

## Start here
Open [`lab-guide.md`](lab-guide.md) and begin at **Step 0** (prerequisites: Databricks CLI, workspace auth, installing the AI Dev Kit into your assistant, and a smoke test).

You'll need a Databricks workspace where you can run SQL, create a Genie space and dashboard, and create an MLflow experiment. Your facilitator will give you the shared **catalog**; you use your own **schema**.

## Repo contents
| Path | What it is |
|---|---|
| `lab-guide.md` | The full workshop, Steps 0-8 across three acts |
| `skills/asset-health-summary/SKILL.md` | Starting skill (deliberately loose) for Act 2 |
| `skills/asset-health-summary/SKILL.improved.md` | The improved "answer key" skill |
| `eval_skill.py` | Ready-to-run MLflow evaluation of the skill |
| `requirements-eval.txt` | Python deps for the eval (`mlflow>=3`, `databricks-sdk`) |
| `sketch_dashboard.jpg` | Dashboard wireframe for Act 3 |

## The AI Dev Kit
Install and docs: https://github.com/databricks-solutions/ai-dev-kit
