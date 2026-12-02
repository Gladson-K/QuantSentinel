def verify(claims, allowed_ids):
    allowed = set(allowed_ids)
    kept = []
    for claim in claims:
        evidence = []
        for evidence_id in claim.get("evidence_ids", []):
            if evidence_id in allowed and evidence_id not in evidence:
                evidence.append(evidence_id)
        if evidence:
            kept.append({"text": claim["text"], "evidence_ids": evidence})
    return kept


def refusal(reason):
    return {"claims": [], "refused": True, "reason": reason}
