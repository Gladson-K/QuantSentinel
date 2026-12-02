from .lifecycle import review_due


class Preferences:
    def __init__(self):
        self.muted = set()

    def mute(self, user_id, decision_id):
        self.muted.add((user_id, decision_id))

    def enabled(self, user_id, decision_id):
        return (user_id, decision_id) not in self.muted


def notify(preferences, user_id, decision, channel="email"):
    if not preferences.enabled(user_id, decision["id"]):
        return None
    return {
        "to": user_id,
        "channel": channel,
        "subject": f"Decision update: {decision['title']}",
        "body": f"{decision['status']}: {decision['statement']}",
    }


def weekly_digest(store, workspace_id, user_id):
    decisions = store.list_decisions(workspace_id)
    due = review_due(store, workspace_id)
    subscriptions = [item["decision_id"] for item in store.subscriptions_for(user_id)
                     if item["workspace_id"] == workspace_id]
    return {
        "workspace_id": workspace_id,
        "user_id": user_id,
        "decisions": len(decisions),
        "accepted": len([item for item in decisions if item["status"] == "accepted"]),
        "review_due": [item["id"] for item in due],
        "subscribed": subscriptions,
        "recent_events": store.list_audit(workspace_id)[-5:],
    }
