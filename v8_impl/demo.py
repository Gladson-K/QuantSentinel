from v5_impl.lifecycle import transition
from v7_impl.outcomes import tag_outcome


def seed_demo(store):
    workspace = "demo"
    if store.list_decisions(workspace):
        return workspace
    store.add_workspace(workspace, "Demo decisions")
    for user_id in ("alice", "bob"):
        store.add_user(user_id, user_id.title())
    store.set_role(workspace, "alice", "admin")
    store.set_role(workspace, "bob", "editor")
    store.add_user_group("alice", "eng")
    store.add_user_group("bob", "eng")

    database = store.create_decision(
        workspace, "Database strategy",
        "We decided to use PostgreSQL for the primary store because it supports transactions.",
        "alice", "alice", date="2026-01-10", review_by="2026-09-01",
    )
    migration = store.create_decision(
        workspace, "Database migration plan",
        "We decided to migrate the billing service to PostgreSQL first.",
        "bob", "bob", date="2026-02-01", review_by="2026-08-01",
    )
    cache = store.create_decision(
        workspace, "Cache strategy",
        "We decided to use Redis for the cache layer.",
        "alice", "alice", date="2026-03-01", review_by="2026-09-01",
    )
    for decision_id in (database, migration, cache):
        transition(store, decision_id, "accepted", "alice")
        store.set_decision_acl(decision_id, ["eng"])

    assumption = store.add_assumption(database, "Traffic stays under 1k rps")
    monitor = store.add_monitor(workspace, assumption, "static", {"value": 1200}, 1000)
    store.record_signal(monitor, 1200)
    store.add_edge(workspace, migration, database, "depends_on", confidence=0.9)
    store.add_edge(workspace, cache, database, "conflicts_with", confidence=0.6)
    tag_outcome(store, database, "worked")
    tag_outcome(store, cache, "mixed")
    return workspace
