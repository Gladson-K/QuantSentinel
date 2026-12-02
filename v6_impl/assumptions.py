MARKERS = ("assumption:", "we assume", "revisit if", "constraint:", "success criteria:")


def validate_span(statement, start, end):
    if start < 0 or end > len(statement) or start >= end:
        raise ValueError("evidence span outside statement")
    return statement[start:end]


def extract_assumptions(statement):
    lower = statement.lower()
    found = []
    for marker in MARKERS:
        index = lower.find(marker)
        while index != -1:
            end = len(statement)
            for terminator in (".", "\n"):
                position = statement.find(terminator, index)
                if position != -1:
                    end = min(end, position + (1 if terminator == "." else 0))
            text = statement[index:end].strip()
            if text and all(item["text"] != text for item in found):
                found.append({"text": text, "evidence_start": index, "evidence_end": end})
            index = lower.find(marker, end)
    return found


def rationale_card(options, criteria, tradeoffs, objections=None, revisit_if=None):
    return {
        "options": list(options),
        "criteria": list(criteria),
        "tradeoffs": list(tradeoffs),
        "objections": list(objections or []),
        "revisit_if": list(revisit_if or []),
    }
