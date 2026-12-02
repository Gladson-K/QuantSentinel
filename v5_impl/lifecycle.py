from .rbac import can
from .store import Store

TRANSITIONS = {
    "proposed": {"accepted", "reversed", "archived"},
    "accepted": {"superseded", "reversed", "expired", "archived"},
    "superseded": {"archived"},
    "reversed": {"archived"},
    "expired": {"archived"},
    "archived": set(),
}

OWNER_ONLY = {"accepted", "superseded"}


def transition(store, decision_id, new_status, actor):
    decision = store.get_decision(decision_id)
    if not decision:
        raise KeyError(decision_id)
    if new_status not in TRANSITIONS.get(decision["status"], set()):
        raise ValueError(f"illegal transition {decision['status']} -> {new_status}")
    workspace_id = decision["workspace_id"]
    if not can(store, actor, workspace_id, "transition"):
        raise PermissionError(f"user {actor} cannot transition in {workspace_id}")
    if new_status in OWNER_ONLY:
        is_admin = store.role(workspace_id, actor) == "admin"
        if actor != decision["owner"] and not is_admin:
            raise PermissionError("only the owner or an admin may accept or supersede")
    store.set_status(decision_id, new_status, actor)
    return store.get_decision(decision_id)


def supersede(store, old_id, new_id, actor):
    old = store.get_decision(old_id)
    new = store.get_decision(new_id)
    if not old or not new:
        raise KeyError("decision not found")
    result = transition(store, old_id, "superseded", actor)
    store.set_supersedes(new_id, old_id)
    store.add_audit(old["workspace_id"], actor, "resolve", old_id, f"superseded by {new_id}")
    return result


def review_due(store, workspace_id=None):
    due = []
    for decision in store.list_decisions(workspace_id):
        if decision["review_by"] and decision["status"] == "accepted":
            due.append(decision)
    return sorted(due, key=lambda item: item["review_by"])


def default_store(path=None):
    return Store(path)
