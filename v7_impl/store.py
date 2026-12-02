import json

from v5_impl.store import new_id, utc_now
from v6_impl.store import Store as V6Store

OUTCOMES = {"worked", "mixed", "failed"}


class Store(V6Store):
    def _migrate(self):
        super()._migrate()
        connection = self._connect()
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS outcomes(
                id TEXT PRIMARY KEY, decision_id TEXT, workspace_id TEXT,
                outcome TEXT, note TEXT, ts TEXT);
            CREATE TABLE IF NOT EXISTS metric_snapshots(
                id TEXT PRIMARY KEY, workspace_id TEXT, day TEXT,
                metrics_json TEXT, created_at TEXT);
            """
        )
        connection.execute("INSERT OR REPLACE INTO meta VALUES('schema_version','7')")
        connection.commit()
        connection.close()

    def record_outcome(self, decision_id, outcome, note=""):
        if outcome not in OUTCOMES:
            raise ValueError(f"unknown outcome {outcome}")
        decision = self.get_decision(decision_id)
        if not decision:
            raise KeyError(decision_id)
        outcome_id = new_id(decision_id, outcome)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO outcomes VALUES(?,?,?,?,?,?)",
            (outcome_id, decision_id, decision["workspace_id"], outcome, note, utc_now()),
        )
        connection.commit()
        connection.close()
        return outcome_id

    def list_outcomes(self, decision_id=None, workspace_id=None):
        connection = self._connect()
        rows = connection.execute(
            "SELECT o.id,o.decision_id,o.workspace_id,o.outcome,o.note,o.ts "
            "FROM outcomes o ORDER BY o.ts,o.id"
        ).fetchall()
        connection.close()
        result = [
            {"id": row[0], "decision_id": row[1], "workspace_id": row[2],
             "outcome": row[3], "note": row[4], "ts": row[5]}
            for row in rows
        ]
        if decision_id:
            result = [row for row in result if row["decision_id"] == decision_id]
        if workspace_id:
            result = [row for row in result if row["workspace_id"] == workspace_id]
        return result

    def outcome_for(self, decision_id):
        for item in self.list_outcomes(decision_id=decision_id):
            return item["outcome"]
        return None

    def save_snapshot(self, workspace_id, day, metrics):
        snapshot_id = new_id(workspace_id, day)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO metric_snapshots VALUES(?,?,?,?,?)",
            (snapshot_id, workspace_id, day, json.dumps(metrics, sort_keys=True), utc_now()),
        )
        connection.commit()
        connection.close()
        return snapshot_id

    def list_snapshots(self, workspace_id=None):
        connection = self._connect()
        rows = connection.execute(
            "SELECT workspace_id,day,metrics_json,created_at FROM metric_snapshots ORDER BY day"
        ).fetchall()
        connection.close()
        result = [
            {"workspace_id": row[0], "day": row[1],
             "metrics": json.loads(row[2]), "created_at": row[3]}
            for row in rows
        ]
        if workspace_id:
            result = [row for row in result if row["workspace_id"] == workspace_id]
        return result
