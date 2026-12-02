import json

from .clusters import heatmap
from .metrics import DEFINITIONS, METRICS_VERSION, compute_metrics
from .outcomes import outcome_breakdown
from .privacy import privacy_manifest, status_summary


def build_dashboard(store, workspace_id, today=None):
    decisions = store.list_decisions(workspace_id)
    snapshots = store.list_snapshots(workspace_id)
    trend = [
        {
            "day": item["day"],
            "reversal_rate": item["metrics"].get("reversal_rate", 0),
            "quality_score": item["metrics"].get("quality_score", 0),
            "decision_debt": item["metrics"].get("decision_debt", 0),
        }
        for item in snapshots
    ]
    return {
        "workspace_id": workspace_id,
        "metrics_version": METRICS_VERSION,
        "definitions": DEFINITIONS,
        "metrics": compute_metrics(store, workspace_id, today=today),
        "outcomes": outcome_breakdown(store, workspace_id),
        "status": status_summary(decisions),
        "heatmap": heatmap(decisions),
        "trend": trend,
        "privacy": privacy_manifest(),
    }


def render_report(store, workspace_id, today=None):
    return json.dumps(build_dashboard(store, workspace_id, today=today), sort_keys=True, indent=2)


def executive_digest(store, workspace_id, today=None):
    dashboard = build_dashboard(store, workspace_id, today=today)
    metrics = dashboard["metrics"]
    return {
        "workspace_id": workspace_id,
        "headline": (
            f"{metrics['decisions']} decisions; reversal rate {metrics['reversal_rate']}; "
            f"decision debt {metrics['decision_debt']}"
        ),
        "metrics": metrics,
        "definitions_version": dashboard["metrics_version"],
    }
