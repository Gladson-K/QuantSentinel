PERMISSIONS = {
    "admin": {"view", "create", "transition", "comment", "resolve", "admin"},
    "editor": {"view", "create", "transition", "comment", "resolve"},
    "viewer": {"view"},
}


def can(store, user_id, workspace_id, action):
    role = store.role(workspace_id, user_id)
    return bool(role and action in PERMISSIONS.get(role, set()))


def require(store, user_id, workspace_id, action):
    if not can(store, user_id, workspace_id, action):
        raise PermissionError(f"user {user_id} cannot {action} in {workspace_id}")
