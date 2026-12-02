import datetime
import hashlib
import json
import os
import sqlite3

SCHEMA_VERSION = "5"


def new_id(*parts):
    return hashlib.sha1("|".join(str(part) for part in parts).encode("utf-8")).hexdigest()[:12]


def utc_now():
    return datetime.datetime.now(datetime.UTC).isoformat()


class Store:
    def __init__(self, path=None):
        self.path = path or os.environ.get("DG_V5_DB", "decisions_v5.db")
        self._migrate()

    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _migrate(self):
        connection = self._connect()
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS workspaces(id TEXT PRIMARY KEY, name TEXT);
            CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, name TEXT);
            CREATE TABLE IF NOT EXISTS memberships(
                workspace_id TEXT, user_id TEXT, role TEXT, PRIMARY KEY(workspace_id,user_id));
            CREATE TABLE IF NOT EXISTS audit_events(
                id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT, actor TEXT,
                action TEXT, target TEXT, ts TEXT, detail TEXT);
            CREATE TABLE IF NOT EXISTS decisions_v5(
                id TEXT PRIMARY KEY, workspace_id TEXT, title TEXT, statement TEXT, owner TEXT,
                status TEXT, review_by TEXT, source TEXT, date TEXT, created_by TEXT,
                supersedes TEXT);
            CREATE TABLE IF NOT EXISTS comments(
                id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT, decision_id TEXT,
                author TEXT, text TEXT, ts TEXT);
            CREATE TABLE IF NOT EXISTS saved_views(
                id TEXT PRIMARY KEY, workspace_id TEXT, name TEXT, query_json TEXT);
            CREATE TABLE IF NOT EXISTS subscriptions(
                workspace_id TEXT, user_id TEXT, decision_id TEXT, PRIMARY KEY(workspace_id,user_id,decision_id));
            CREATE TABLE IF NOT EXISTS templates(
                id TEXT PRIMARY KEY, workspace_id TEXT, name TEXT, body TEXT);
            """
        )
        connection.execute("INSERT OR IGNORE INTO meta VALUES('schema_version',?)", (SCHEMA_VERSION,))
        connection.commit()
        connection.close()

    def version(self):
        connection = self._connect()
        value = connection.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        connection.close()
        return value

    def add_workspace(self, workspace_id, name):
        connection = self._connect()
        connection.execute("INSERT OR REPLACE INTO workspaces VALUES(?,?)", (workspace_id, name))
        connection.commit()
        connection.close()

    def add_user(self, user_id, name):
        connection = self._connect()
        connection.execute("INSERT OR REPLACE INTO users VALUES(?,?)", (user_id, name))
        connection.commit()
        connection.close()

    def set_role(self, workspace_id, user_id, role):
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO memberships VALUES(?,?,?)", (workspace_id, user_id, role)
        )
        connection.commit()
        connection.close()

    def role(self, workspace_id, user_id):
        connection = self._connect()
        row = connection.execute(
            "SELECT role FROM memberships WHERE workspace_id=? AND user_id=?", (workspace_id, user_id)
        ).fetchone()
        connection.close()
        return row[0] if row else None

    def add_audit(self, workspace_id, actor, action, target, detail=""):
        connection = self._connect()
        connection.execute(
            "INSERT INTO audit_events(workspace_id,actor,action,target,ts,detail) VALUES(?,?,?,?,?,?)",
            (workspace_id, actor, action, target, utc_now(), detail),
        )
        connection.commit()
        connection.close()

    def list_audit(self, workspace_id=None):
        connection = self._connect()
        if workspace_id:
            rows = connection.execute(
                "SELECT actor,action,target,ts,detail FROM audit_events WHERE workspace_id=? ORDER BY id",
                (workspace_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT actor,action,target,ts,detail FROM audit_events ORDER BY id"
            ).fetchall()
        connection.close()
        return [{"actor": row[0], "action": row[1], "target": row[2], "ts": row[3], "detail": row[4]} for row in rows]

    def create_decision(self, workspace_id, title, statement, owner, created_by,
                        source="manual", date=None, review_by=None, status="proposed"):
        decision_id = new_id(workspace_id, title, statement)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO decisions_v5 VALUES(?,?,?,?,?,?,?,?,?,?,NULL)",
            (decision_id, workspace_id, title, statement, owner, status, review_by,
             source, date or utc_now()[:10], created_by),
        )
        connection.commit()
        connection.close()
        self.add_audit(workspace_id, created_by, "create", decision_id, status)
        return decision_id

    def get_decision(self, decision_id):
        connection = self._connect()
        row = connection.execute("SELECT * FROM decisions_v5 WHERE id=?", (decision_id,)).fetchone()
        connection.close()
        return dict(row) if row else None

    def list_decisions(self, workspace_id=None, status=None, query=None):
        connection = self._connect()
        rows = connection.execute("SELECT * FROM decisions_v5 ORDER BY date,id").fetchall()
        connection.close()
        result = [dict(row) for row in rows]
        if workspace_id:
            result = [row for row in result if row["workspace_id"] == workspace_id]
        if status:
            result = [row for row in result if row["status"] == status]
        if query:
            needle = query.lower()
            result = [row for row in result if needle in row["statement"].lower()
                      or needle in row["title"].lower()]
        return result

    def set_status(self, decision_id, status, actor, detail=""):
        decision = self.get_decision(decision_id)
        connection = self._connect()
        connection.execute("UPDATE decisions_v5 SET status=? WHERE id=?", (status, decision_id))
        connection.commit()
        connection.close()
        self.add_audit(decision["workspace_id"], actor, "transition", decision_id, detail or status)

    def set_supersedes(self, decision_id, previous_id):
        connection = self._connect()
        connection.execute("UPDATE decisions_v5 SET supersedes=? WHERE id=?", (previous_id, decision_id))
        connection.commit()
        connection.close()
        decision = self.get_decision(decision_id)
        self.add_audit(decision["workspace_id"], decision["owner"], "supersede", previous_id, decision_id)

    def add_comment(self, workspace_id, decision_id, author, text):
        connection = self._connect()
        connection.execute(
            "INSERT INTO comments(workspace_id,decision_id,author,text,ts) VALUES(?,?,?,?,?)",
            (workspace_id, decision_id, author, text, utc_now()),
        )
        connection.commit()
        connection.close()
        self.add_audit(workspace_id, author, "comment", decision_id, text[:80])

    def list_comments(self, decision_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT author,text,ts FROM comments WHERE decision_id=? ORDER BY id", (decision_id,)
        ).fetchall()
        connection.close()
        return [{"author": row[0], "text": row[1], "ts": row[2]} for row in rows]

    def save_view(self, workspace_id, name, query):
        view_id = new_id(workspace_id, name)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO saved_views VALUES(?,?,?,?)",
            (view_id, workspace_id, name, json.dumps(query)),
        )
        connection.commit()
        connection.close()
        return view_id

    def list_views(self, workspace_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT id,name,query_json FROM saved_views WHERE workspace_id=? ORDER BY name", (workspace_id,)
        ).fetchall()
        connection.close()
        return [{"id": row[0], "name": row[1], "query": json.loads(row[2])} for row in rows]

    def subscribe(self, workspace_id, user_id, decision_id):
        connection = self._connect()
        connection.execute(
            "INSERT OR IGNORE INTO subscriptions VALUES(?,?,?)", (workspace_id, user_id, decision_id)
        )
        connection.commit()
        connection.close()

    def subscriptions_for(self, user_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT workspace_id,decision_id FROM subscriptions WHERE user_id=?", (user_id,)
        ).fetchall()
        connection.close()
        return [{"workspace_id": row[0], "decision_id": row[1]} for row in rows]

    def add_template(self, workspace_id, name, body):
        template_id = new_id(workspace_id, name)
        connection = self._connect()
        connection.execute(
            "INSERT OR REPLACE INTO templates VALUES(?,?,?,?)", (template_id, workspace_id, name, body)
        )
        connection.commit()
        connection.close()
        return template_id

    def list_templates(self, workspace_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT id,name,body FROM templates WHERE workspace_id=? ORDER BY name", (workspace_id,)
        ).fetchall()
        connection.close()
        return [{"id": row[0], "name": row[1], "body": row[2]} for row in rows]
