MIN_GROUP_SIZE = 3


def check_group_size(count, minimum=MIN_GROUP_SIZE):
    return count >= minimum


def suppress_small_groups(groups, minimum=MIN_GROUP_SIZE):
    return {name: value for name, value in groups.items() if value >= minimum}


def status_summary(decisions):
    counts = {}
    for decision in decisions:
        counts[decision["status"]] = counts.get(decision["status"], 0) + 1
    return counts


def privacy_manifest():
    return {
        "mode": "aggregate_only",
        "minimum_group_size": MIN_GROUP_SIZE,
        "individual_rankings": False,
        "purpose": "org health, not performance review",
    }
