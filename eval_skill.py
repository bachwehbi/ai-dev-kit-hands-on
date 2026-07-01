"""Evaluate the asset-health-summary skill with MLflow.

Reads the skill body from skills/asset-health-summary/SKILL.md, uses it as the
system prompt against a serving endpoint, and scores the output with an LLM judge.

Run it once, then edit SKILL.md (add the missing requirements) and run again to
watch the score move.

Setup (Python 3.14 has no mlflow wheels yet, so use 3.12):
    uv venv .venv --python 3.12 && source .venv/bin/activate
    uv pip install "mlflow>=3" databricks-sdk
    DATABRICKS_CONFIG_PROFILE=<your-profile> python eval_skill.py
"""
import os, re, mlflow
from mlflow.genai.scorers import Guidelines
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

SKILL_PATH = os.environ.get("SKILL_FILE",
    os.path.join(os.path.dirname(__file__), "skills", "asset-health-summary", "SKILL.md"))
ENDPOINT   = os.environ.get("SERVING_ENDPOINT", "databricks-claude-sonnet-4-6")
# Judge model MUST use this form. "endpoints:/..." needs a deployments client; bare "databricks" needs databricks.agents.
JUDGE      = os.environ.get("JUDGE_MODEL", "databricks:/databricks-claude-sonnet-4-6")


def load_skill(path):
    txt = open(path).read()
    m = re.match(r"^---\n.*?\n---\n", txt, re.DOTALL)  # strip YAML frontmatter
    return (txt[m.end():] if m else txt).strip()


SKILL_PROMPT = load_skill(SKILL_PATH)
mlflow.set_tracking_uri("databricks")
w = WorkspaceClient()  # profile via DATABRICKS_CONFIG_PROFILE
# default the experiment to the current user's home; override with EXPERIMENT env var
EXPERIMENT = os.environ.get("EXPERIMENT") or f"/Users/{w.current_user.me().user_name}/aidevkit-workshop-eval"
mlflow.set_experiment(EXPERIMENT)


def predict_fn(telemetry):  # mlflow calls predict_fn(**inputs) -> arg name must match the "inputs" keys
    resp = w.serving_endpoints.query(
        name=ENDPOINT,
        messages=[ChatMessage(role=ChatMessageRole.SYSTEM, content=SKILL_PROMPT),
                  ChatMessage(role=ChatMessageRole.USER,   content=telemetry)],
        max_tokens=250,
    )
    return resp.choices[0].message.content


eval_data = [
    {"inputs": {"telemetry": "Site S04 asset A033 Compressor. 7-day kWh 210->345 rising; temp 28->39; status OK,WARN,FAULT."}},
    {"inputs": {"telemetry": "Site S02 asset A014 Chiller. 7-day kWh ~90 flat; temp ~18; status all OK."}},
    {"inputs": {"telemetry": "Site S03 asset A027 Pump. 7-day kWh 60->55 falling; temp 20; status OK."}},
    {"inputs": {"telemetry": "Site S01 asset A001 HVAC. 7-day kWh 110 stable, one WARN; temp 24."}},
]

rubric = Guidelines(
    name="health_summary_quality",
    model=JUDGE,
    guidelines=(
        "The response must explicitly state the site id, the asset id, the energy-use trend "
        "(rising/stable/falling), and a risk level of exactly Low, Medium, or High."
    ),
)

results = mlflow.genai.evaluate(data=eval_data, predict_fn=predict_fn, scorers=[rubric])
print("\nSKILL FILE :", SKILL_PATH)
print("ENDPOINT   :", ENDPOINT)
print("METRICS    :", results.metrics)
