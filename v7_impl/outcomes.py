from .store import OUTCOMES


def tag_outcome(store, decision_id, outcome, note=""):
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {sorted(OUTCOMES)}")
    return store.record_outcome(decision_id, outcome, note)


def outcome_breakdown(store, workspace_id):
    counts = {name: 0 for name in sorted(OUTCOMES)}
    counts["untagged"] = 0
    tagged = 0
    for decision in store.list_decisions(workspace_id):
        outcome = store.outcome_for(decision["id"])
        if outcome:
            counts[outcome] = counts.get(outcome, 0) + 1
            tagged += 1
        else:
            counts["untagged"] += 1
    counts["tagged"] = tagged
    return counts
