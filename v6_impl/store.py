import datetime
import json

from v5_impl.store import Store as V5Store
from v5_impl.store import new_id, utc_now

EDGE_KINDS = {
    "depends_on",
    "supersedes",
    "conflicts_with",
    "enables",
    "blocked_by",
    "derived_from",
}

SECRET_KEYS = {
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "credentials",
}


def _contains_secret(config):
    if isinstance(config, dict):
        for key, value in config.items():
            if str(key).lower() in SECRET_KEYS:
                return True
            if _contains_secret(value):
                return True
    elif isinstance(config, list):
        return any(_contains_secret(item) for item in config)
    return False


class Store(V5Store):
    def _migrate(self):
        super()._migrate()
        connection = self._connect()
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS assumptions(
                id TEXT PRIMARY KEY, decision_id TEXT, workspace_id TEXT, text TEXT,
                evidence_start INTEGER, evidence_end INTEGER, monitor_id TEXT,
                state TEXT, created_at TEXT);
            CREATE TABLE IF NOT EXISTS edges(
                id TEXT PRIMARY KEY, workspace_id TEXT, source_id TEXT, target_id TEXT,
                kind TEXT, confidence REAL);
            CREATE TABLE IF NOT EXISTS monitors(
                id TEXT PRIMARY KEY, workspace_id TEXT, assumption_id TEXT, adapter TEXT,
                config_json TEXT, threshold REAL, comparator TEXT, healthy INTEGER,
                last_value REAL, last_checked TEXT);
            CREATE TABLE IF NOT EXISTS signals(
                id INTEGER PRIMARY KEY AUTOINCREMENT, monitor_id TEXT, value REAL, ts TEXT);
            """
        )
        connection.execute("INSERT OR REPLACE INTO meta VALUES('schema_version','6')")
        connection.commit()
        connection.close()

    def add_assumption(self, decision_id, text, evidence_start=None, evidence_end=None):
        decision = self.get_decision(decision_id)
        if not decision:
            raise KeyError(decision_id)
        if (evidence_start is not None and evidence_end is not None
                and (evidence_start < 0 or evidence_end > len(decision["statement"]))):
            raise ValueError("evidence span outside decision statement")
        assumption_id = new_id(decision_id, text)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO assumptions VALUES(?,?,?,?,?,?,NULL,'valid',?)",
            (assumption_id, decision_id, decision["workspace_id"], text,
             evidence_start, evidence_end, utc_now()),
        )
        connection.commit()
        connection.close()
        return assumption_id

    def list_assumptions(self, decision_id=None, workspace_id=None):
        connection = self._connect()
        rows = connection.execute("SELECT * FROM assumptions ORDER BY created_at,id").fetchall()
        connection.close()
        result = [dict(row) for row in rows]
        if decision_id:
            result = [row for row in result if row["decision_id"] == decision_id]
        if workspace_id:
            result = [row for row in result if row["workspace_id"] == workspace_id]
        return result

    def set_assumption_state(self, assumption_id, state):
        connection = self._connect()
        connection.execute("UPDATE assumptions SET state=? WHERE id=?", (state, assumption_id))
        connection.commit()
        connection.close()

    def add_edge(self, workspace_id, source_id, target_id, kind, confidence=1.0):
        if kind not in EDGE_KINDS:
            raise ValueError(f"unknown edge kind {kind}")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if not self.get_decision(source_id) or not self.get_decision(target_id):
            raise KeyError("edge endpoint missing")
        edge_id = new_id(workspace_id, source_id, target_id, kind)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO edges VALUES(?,?,?,?,?,?)",
            (edge_id, workspace_id, source_id, target_id, kind, confidence),
        )
        connection.commit()
        connection.close()
        return edge_id

    def list_edges(self, workspace_id=None):
        connection = self._connect()
        rows = connection.execute("SELECT * FROM edges ORDER BY id").fetchall()
        connection.close()
        result = [dict(row) for row in rows]
        if workspace_id:
            result = [row for row in result if row["workspace_id"] == workspace_id]
        return result

    def add_monitor(self, workspace_id, assumption_id, adapter, config, threshold,
                    comparator=">"):
        if adapter not in {"static", "recorded", "sqlite", "http"}:
            raise ValueError(f"unknown adapter {adapter}")
        if _contains_secret(config):
            raise ValueError("monitor config must not contain plaintext credentials")
        monitor_id = new_id(workspace_id, assumption_id, adapter, json.dumps(config, sort_keys=True))
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO monitors VALUES(?,?,?,?,?,?,?,1,NULL,NULL)",
            (monitor_id, workspace_id, assumption_id, adapter,
             json.dumps(config, sort_keys=True), threshold, comparator),
        )
        connection.execute(
            "UPDATE assumptions SET monitor_id=? WHERE id=?", (monitor_id, assumption_id)
        )
        connection.commit()
        connection.close()
        return monitor_id

    def get_monitor(self, monitor_id):
        connection = self._connect()
        row = connection.execute("SELECT * FROM monitors WHERE id=?", (monitor_id,)).fetchone()
        connection.close()
        if not row:
            return None
        monitor = dict(row)
        monitor["config"] = json.loads(monitor["config_json"])
        monitor["healthy"] = bool(monitor["healthy"])
        return monitor

    def mark_monitor_unhealthy(self, monitor_id, detail=""):
        connection = self._connect()
        row = connection.execute("SELECT assumption_id FROM monitors WHERE id=?", (monitor_id,)).fetchone()
        connection.execute(
            "UPDATE monitors SET healthy=0,last_checked=? WHERE id=?", (utc_now(), monitor_id)
        )
        connection.commit()
        connection.close()
        if row:
            self.set_assumption_state(row[0], "unknown")
        return {"monitor_id": monitor_id, "healthy": False, "detail": detail}

    def record_signal(self, monitor_id, value, ts=None):
        from .monitors import evaluate

        monitor = self.get_monitor(monitor_id)
        if not monitor:
            raise KeyError(monitor_id)
        timestamp = ts or utc_now()
        connection = self._connect()
        connection.execute(
            "INSERT INTO signals(monitor_id,value,ts) VALUES(?,?,?)", (monitor_id, value, timestamp)
        )
        connection.execute(
            "UPDATE monitors SET healthy=1,last_value=?,last_checked=? WHERE id=?",
            (value, timestamp, monitor_id),
        )
        connection.commit()
        connection.close()
        broken = evaluate(monitor, value)
        self.set_assumption_state(monitor["assumption_id"], "broken" if broken else "valid")
        return {"monitor_id": monitor_id, "value": value, "broken": broken, "ts": timestamp}

    def list_signals(self, monitor_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT value,ts FROM signals WHERE monitor_id=? ORDER BY id", (monitor_id,)
        ).fetchall()
        connection.close()
        return [{"value": row[0], "ts": row[1]} for row in rows]

    def staleness_score(self, decision_id, today=None):
        decision = self.get_decision(decision_id)
        if not decision:
            raise KeyError(decision_id)
        current = today or datetime.date.today()
        created = datetime.date.fromisoformat(decision["date"])
        age_days = max(0, (current - created).days)
        overdue_days = 0
        if decision["review_by"]:
            overdue_days = max(0, (current - datetime.date.fromisoformat(decision["review_by"])).days)
        broken = len([item for item in self.list_assumptions(decision_id) if item["state"] == "broken"])
        newer = len([
            item for item in self.list_decisions(decision["workspace_id"])
            if item["id"] != decision_id and item["date"] > decision["date"]
        ])
        score = (
            min(age_days / 365.0, 1.0) * 0.25
            + min(overdue_days / 90.0, 1.0) * 0.35
            + min(broken, 1) * 0.30
            + min(newer / 10.0, 1.0) * 0.10
        )
        return round(min(score, 1.0), 4)
