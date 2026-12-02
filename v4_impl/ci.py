import argparse

from .guards import evaluate_all, parse_guards


def run_ci(guards_path, changes, dry_run=True):
    with open(guards_path, encoding="utf-8") as handle:
        guards = parse_guards(handle.read())
    violations = evaluate_all(guards, changes)
    blocking = [item for item in violations if item[0].severity == "block"]
    if not dry_run and blocking:
        raise SystemExit(1)
    return {"violations": violations, "blocking": len(blocking), "dry_run": dry_run}


def main(argv=None):
    parser = argparse.ArgumentParser(description="DecisionGraph guard CI check")
    parser.add_argument("--guards", default="v4_impl/fixtures/guards.yml")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args(argv)
    changes = []
    for path in args.paths:
        with open(path, encoding="utf-8") as handle:
            changes.append({"path": path, "content": handle.read()})
    result = run_ci(args.guards, changes, dry_run=args.dry_run)
    for guard, violation in result["violations"]:
        print(f"[{guard.severity}] {guard.id}: {violation['reason']} ({violation['path']})")
    return result


if __name__ == "__main__":
    main()
