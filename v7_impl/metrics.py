import datetime

from .clusters import cluster_decisions

METRICS_VERSION = "7.1.0"

DEFINITIONS = [
    {"name": "velocity_days", "definition": "mean days from proposal to acceptance"},
    {"name": "reversal_rate", "definition": "reversed or superseded decisions / all decisions"},
    {"name": "re_litigation", "definition": "topic clusters containing more than one decision"},
    {"name": "conflict_rate", "definition": "conflicts_with edges / all decisions"},
    {"name": "stale_backlog", "definition": "decisions with staleness score >= 0.5"},
    {"name": "ownership_coverage", "definition": "decisions with an owner / all decisions"},
    {"name": "decision_debt", "definition": "stale decisions plus decisions with broken assumptions"},
    {"name": "quality_score", "definition": "mean completeness and outcome signal, clamped to 0..1"},
]


def _parse(ts):
    try:
        return datetime.datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None


def _velocity(store, workspace_id, decisions):
    creates = {}
    accepts = {}
    for event in store.list_audit(workspace_id):
        if event["action"] == "create":
            creates[event["target"]] = _parse(event["ts"])
        if event["action"] == "transition" and event["detail"] == "accepted":
            accepts[event["target"]] = _parse(event["ts"])
    durations = []
    for decision in decisions:
        created = creates.get(decision["id"])
        accepted = accepts.get(decision["id"])
        if created and accepted and accepted >= created:
            durations.append((accepted - created).total_seconds() / 86400.0)
    return round(sum(durations) / len(durations), 2) if durations else 0.0


def _quality(store, decision):
    score = 0.0
    if decision["owner"]:
        score += 0.2
    if decision["review_by"]:
        score += 0.2
    if store.list_assumptions(decision["id"]):
        score += 0.2
    if len(decision["statement"]) >= 40:
        score += 0.2
    if decision["status"] != "proposed":
        score += 0.2
    outcome = store.outcome_for(decision["id"])
    if outcome == "worked":
        score += 0.05
    elif outcome == "failed":
        score -= 0.1
    return max(0.0, min(score, 1.0))


def compute_metrics(store, workspace_id, today=None):
    decisions = store.list_decisions(workspace_id)
    total = len(decisions)
    reversed_count = len([item for item in decisions
                          if item["status"] in {"reversed", "superseded"}])
    conflicts = len([edge for edge in store.list_edges(workspace_id)
                     if edge["kind"] == "conflicts_with"])
    stale = [item for item in decisions
             if store.staleness_score(item["id"], today=today) >= 0.5]
    broken_decisions = {
        assumption["decision_id"] for assumption in store.list_assumptions(workspace_id=workspace_id)
        if assumption["state"] == "broken"
    }
    clusters = cluster_decisions(decisions)
    re_litigation = len([item for item in clusters if item["size"] > 1])
    quality = round(sum(_quality(store, item) for item in decisions) / total, 4) if total else 0.0
    return {
        "workspace_id": workspace_id,
        "metrics_version": METRICS_VERSION,
        "decisions": total,
        "velocity_days": _velocity(store, workspace_id, decisions),
        "reversal_rate": round(reversed_count / total, 4) if total else 0.0,
        "re_litigation": re_litigation,
        "conflict_rate": round(conflicts / total, 4) if total else 0.0,
        "stale_backlog": len(stale),
        "ownership_coverage": round(
            len([item for item in decisions if item["owner"]]) / total, 4
        ) if total else 0.0,
        "decision_debt": len(stale) + len(broken_decisions),
        "quality_score": quality,
        "clusters": len(clusters),
    }


def run_snapshot(store, workspace_id, day=None, today=None):
    day = day or (today or datetime.date.today()).isoformat()
    metrics = compute_metrics(store, workspace_id, today=today)
    store.save_snapshot(workspace_id, day, metrics)
    return metrics
