from .access import visible_decisions
from .ask import build_answer


def evaluate(store, user_id, workspace_id, cases):
    allowed = {item["id"] for item in visible_decisions(store, user_id, workspace_id)}
    valid_answers = 0
    grounded = 0
    refusals_ok = 0
    refusal_cases = 0
    for case in cases:
        answer = build_answer(store, user_id, workspace_id, case["question"])
        evidence_ids = [
            evidence_id
            for claim in answer["claims"]
            for evidence_id in claim["evidence_ids"]
        ]
        if all(evidence_id in allowed for evidence_id in evidence_ids):
            valid_answers += 1
        expected = set(case.get("evidence_ids", []))
        if case.get("refuse"):
            refusal_cases += 1
            if answer["refused"]:
                refusals_ok += 1
        elif expected:
            if expected & set(evidence_ids):
                grounded += 1
        elif evidence_ids:
            grounded += 1
    total = len(cases)
    return {
        "cases": total,
        "citation_validity": round(valid_answers / total, 4) if total else 0.0,
        "groundedness": round(grounded / total, 4) if total else 0.0,
        "refusal_precision": round(refusals_ok / refusal_cases, 4) if refusal_cases else 0.0,
    }
