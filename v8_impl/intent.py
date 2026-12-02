TIMELINE = ("timeline", "evolve", "evolution", "history", "how did", "over time")
IMPACT = ("what happens if", "what if", "impact", "blast radius", "reverse", "reversal")
DRAFT = ("draft", "write a decision", "help me write", "create a decision", "pre-fill")


def classify(question):
    lower = question.lower()
    if any(marker in lower for marker in IMPACT):
        return "impact"
    if any(marker in lower for marker in TIMELINE):
        return "timeline"
    if any(marker in lower for marker in DRAFT):
        return "draft"
    return "lookup"
