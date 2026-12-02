import operator
import sqlite3

COMPARATORS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
}


def evaluate(monitor, value):
    comparator = COMPARATORS.get(monitor.get("comparator", ">"))
    if comparator is None:
        raise ValueError(f"unknown comparator {monitor.get('comparator')}")
    return comparator(value, monitor["threshold"])


def read_adapter(adapter, config):
    if adapter in {"static", "recorded"}:
        if "value" not in config:
            raise KeyError("static monitor requires a value")
        return config["value"]
    if adapter == "sqlite":
        connection = sqlite3.connect(f"file:{config['path']}?mode=ro", uri=True)
        try:
            row = connection.execute(config["query"]).fetchone()
        finally:
            connection.close()
        if row is None:
            raise ValueError("monitor query returned no rows")
        return row[0]
    if adapter == "http":
        raise PermissionError("HTTP monitors are disabled; use a recorded adapter")
    raise ValueError(f"unknown adapter {adapter}")


def run_monitor(store, monitor_id, value=None):
    monitor = store.get_monitor(monitor_id)
    if not monitor:
        raise KeyError(monitor_id)
    try:
        if value is None:
            value = read_adapter(monitor["adapter"], monitor["config"])
        return store.record_signal(monitor_id, float(value))
    except (OSError, KeyError, ValueError, PermissionError) as error:
        return store.mark_monitor_unhealthy(monitor_id, str(error))
