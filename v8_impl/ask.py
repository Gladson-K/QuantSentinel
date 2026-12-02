from v6_impl.impact import blast_radius, broken_assumptions

from .access import visible_decisions
from .intent import classify
from .retrieval import Retriever
from .verifier import refusal, verify

AI_DISCLOSURE = "AI-assisted answer: verify each claim against the cited decision."


def _finalize(store, user_id, workspace_id, question, intent, payload, allowed_ids):
    claims = verify(payload.get("claims", []), allowed_ids)
    refused = not claims
    answer = {
        "question": question,
        "intent": intent,
        "claims": claims,
        "refused": refused,
        "ai_disclosure": AI_DISCLOSURE,
    }
    if refused:
        answer["reason"] = payload.get("reason", "not enough evidence")
    for key in ("draft", "suggested_reviewers", "affected_owners",
                "broken_assumptions", "target", "timeline", "conflicts"):
        if key in payload:
            answer[key] = payload[key]
    store.log_answer(workspace_id, user_id, question, intent, claims, refused)
    return answer


def _lookup(store, user_id, workspace_id, question):
    visible = visible_decisions(store, user_id, workspace_id)
    allowed = [item["id"] for item in visible]
    results = Retriever(store, user_id, workspace_id).search(question, k=4)
    claims = [
        {"text": f"{item['title']}: {item['statement'][:240]}", "evidence_ids": [item["id"]]}
        for item in results
    ]
    return _finalize(store, user_id, workspace_id, question, "lookup",
                     {"claims": claims}, allowed)


def build_timeline(store, user_id, workspace_id):
    question = "timeline"
    visible = visible_decisions(store, user_id, workspace_id)
    allowed = [item["id"] for item in visible]
    ordered = sorted(visible, key=lambda item: (item["date"], item["id"]))
    claims = [
        {"text": f"{item['date']}: {item['title']} was {item['status']}.",
         "evidence_ids": [item["id"]]}
        for item in ordered
    ]
    visible_ids = set(allowed)
    for edge in store.list_edges(workspace_id):
        if edge["kind"] == "supersedes" and {edge["source_id"], edge["target_id"]} <= visible_ids:
            claims.append({
                "text": f"{edge['source_id']} supersedes {edge['target_id']}.",
                "evidence_ids": [edge["source_id"], edge["target_id"]],
            })
    payload = {"claims": claims, "timeline": [item["id"] for item in ordered]}
    return _finalize(store, user_id, workspace_id, question, "timeline", payload, allowed)


def impact_report(store, user_id, workspace_id, target_id):
    question = f"impact of {target_id}"
    visible = visible_decisions(store, user_id, workspace_id)
    allowed = [item["id"] for item in visible]
    if target_id not in allowed:
        return _finalize(store, user_id, workspace_id, question, "impact",
                         refusal("target missing or not visible"), allowed)
    target = store.get_decision(target_id)
    affected = [item for item in blast_radius(store, target_id) if item["id"] in allowed]
    affected_ids = [item["id"] for item in affected]
    broken = []
    for decision_id in [target_id] + affected_ids:
        for assumption in broken_assumptions(store, decision_id):
            broken.append({"decision_id": decision_id, "text": assumption["text"]})
    claims = [{"text": f"Target: {target['title']} ({target['status']}).",
               "evidence_ids": [target_id]}]
    for item in affected:
        claims.append({
            "text": (f"{item['id']} depends on the target at depth {item['depth']} "
                     f"with confidence {item['confidence']}."),
            "evidence_ids": [target_id, item["id"]],
        })
    for item in broken:
        claims.append({
            "text": f"Broken assumption: {item['text']}",
            "evidence_ids": [item["decision_id"]],
        })
    owners = []
    for decision_id in affected_ids:
        owner = store.get_decision(decision_id)["owner"]
        if owner not in owners:
            owners.append(owner)
    payload = {
        "claims": claims,
        "target": target_id,
        "affected_owners": owners,
        "broken_assumptions": broken,
    }
    return _finalize(store, user_id, workspace_id, question, "impact", payload, allowed)


def build_draft(store, user_id, workspace_id, question):
    visible = visible_decisions(store, user_id, workspace_id)
    allowed = [item["id"] for item in visible]
    results = Retriever(store, user_id, workspace_id).search(question, k=4)
    if not results:
        return _finalize(store, user_id, workspace_id, question, "draft",
                         refusal("not enough prior art"), allowed)
    related = [item["id"] for item in results]
    claims = [
        {"text": f"Prior art: {item['title']} — {item['statement'][:200]}",
         "evidence_ids": [item["id"]]}
        for item in results
    ]
    reviewers = []
    for item in results:
        if item["owner"] not in reviewers:
            reviewers.append(item["owner"])
    visible_ids = set(allowed)
    conflicts = [
        {"from": edge["source_id"], "to": edge["target_id"]}
        for edge in store.list_edges(workspace_id)
        if edge["kind"] == "conflicts_with"
        and (edge["source_id"] in related or edge["target_id"] in related)
        and {edge["source_id"], edge["target_id"]} <= visible_ids
    ]
    prior = "\n".join(f"- {item['title']} ({item['date']}): {item['statement'][:160]}"
                      for item in results)
    draft = (
        "# Decision draft\n\n"
        f"## Topic\n{question}\n\n"
        f"## Prior art\n{prior}\n\n"
        "## Assumptions\n- [ ] replace with measurable assumptions\n\n"
        "## Revisit if\n- [ ] replace with trigger conditions\n\n"
        f"## Suggested reviewers\n{', '.join(reviewers)}\n"
    )
    payload = {
        "claims": claims,
        "draft": draft,
        "suggested_reviewers": reviewers,
        "conflicts": conflicts,
    }
    return _finalize(store, user_id, workspace_id, question, "draft", payload, allowed)


def build_answer(store, user_id, workspace_id, question):
    intent = classify(question)
    if intent == "timeline":
        return build_timeline(store, user_id, workspace_id)
    if intent == "impact":
        visible = visible_decisions(store, user_id, workspace_id)
        allowed = [item["id"] for item in visible]
        results = Retriever(store, user_id, workspace_id).search(question, k=1)
        if not results:
            return _finalize(store, user_id, workspace_id, question, "impact",
                             refusal("target not found in visible evidence"), allowed)
        return impact_report(store, user_id, workspace_id, results[0]["id"])
    if intent == "draft":
        return build_draft(store, user_id, workspace_id, question)
    return _lookup(store, user_id, workspace_id, question)
