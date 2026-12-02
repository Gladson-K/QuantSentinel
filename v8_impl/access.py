from v5_impl.rbac import can


def visible_decisions(store, user_id, workspace_id):
    if not can(store, user_id, workspace_id, "view"):
        return []
    is_admin = store.role(workspace_id, user_id) == "admin"
    groups = set(store.groups_for(user_id))
    visible = []
    for decision in store.list_decisions(workspace_id):
        acl = set(store.acl_for(decision["id"]))
        if is_admin or not acl or (acl & groups):
            visible.append(decision)
    return visible


def can_view_decision(store, user_id, workspace_id, decision_id):
    return any(item["id"] == decision_id
               for item in visible_decisions(store, user_id, workspace_id))
