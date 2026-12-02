from collections import deque


def blast_radius(store, decision_id, max_depth=4, min_confidence=0.0):
    edges = [item for item in store.list_edges() if item["kind"] == "depends_on"]
    reverse = {}
    for edge in edges:
        reverse.setdefault(edge["target_id"], []).append(edge)

    visited = {decision_id}
    queue = deque([(decision_id, 0, 1.0)])
    affected = []
    while queue:
        node, depth, confidence = queue.popleft()
        if depth >= max_depth:
            continue
        for edge in reverse.get(node, []):
            source = edge["source_id"]
            weighted = confidence * edge["confidence"]
            if weighted < min_confidence or source in visited:
                continue
            visited.add(source)
            affected.append({"id": source, "depth": depth + 1, "confidence": round(weighted, 4)})
            queue.append((source, depth + 1, weighted))
    return sorted(affected, key=lambda item: (item["depth"], -item["confidence"], item["id"]))


def affected_owners(store, decision_id, **kwargs):
    owners = []
    for item in blast_radius(store, decision_id, **kwargs):
        decision = store.get_decision(item["id"])
        if decision and decision["owner"] not in owners:
            owners.append(decision["owner"])
    return owners


def broken_assumptions(store, decision_id):
    return [item for item in store.list_assumptions(decision_id) if item["state"] == "broken"]


def upstream_decisions(store, decision_id, max_depth=4):
    dependencies = {}
    for edge in store.list_edges():
        if edge["kind"] == "depends_on":
            dependencies.setdefault(edge["source_id"], []).append(edge["target_id"])
    seen = {decision_id}
    queue = [(decision_id, 0)]
    result = []
    while queue:
        node, depth = queue.pop(0)
        if depth >= max_depth:
            continue
        for target in dependencies.get(node, []):
            if target in seen:
                continue
            seen.add(target)
            result.append(target)
            queue.append((target, depth + 1))
    return result


def backtest(store, reversed_ids):
    predicted = 0
    for decision_id in reversed_ids:
        decision = store.get_decision(decision_id)
        if not decision:
            continue
        related = [decision_id] + upstream_decisions(store, decision_id)
        if any(broken_assumptions(store, item) for item in related):
            predicted += 1
    total = len(reversed_ids)
    return {
        "cases": total,
        "predicted": predicted,
        "recall": round(predicted / total, 4) if total else 0.0,
    }
