import json

from v5_impl.store import new_id, utc_now
from v7_impl.store import Store as V7Store


class Store(V7Store):
    def _migrate(self):
        super()._migrate()
        connection = self._connect()
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS user_groups(
                user_id TEXT, group_name TEXT, PRIMARY KEY(user_id,group_name));
            CREATE TABLE IF NOT EXISTS decision_acl(
                decision_id TEXT, group_name TEXT, PRIMARY KEY(decision_id,group_name));
            CREATE TABLE IF NOT EXISTS answer_log(
                id TEXT PRIMARY KEY, workspace_id TEXT, user_id TEXT, question TEXT,
                intent TEXT, claims_json TEXT, refused INTEGER, ts TEXT);
            """
        )
        connection.execute("INSERT OR REPLACE INTO meta VALUES('schema_version','8')")
        connection.commit()
        connection.close()

    def add_user_group(self, user_id, group_name):
        connection = self._connect()
        connection.execute("INSERT OR IGNORE INTO user_groups VALUES(?,?)", (user_id, group_name))
        connection.commit()
        connection.close()

    def groups_for(self, user_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT group_name FROM user_groups WHERE user_id=? ORDER BY group_name", (user_id,)
        ).fetchall()
        connection.close()
        return [row[0] for row in rows]

    def set_decision_acl(self, decision_id, groups):
        if not self.get_decision(decision_id):
            raise KeyError(decision_id)
        connection = self._connect()
        connection.execute("DELETE FROM decision_acl WHERE decision_id=?", (decision_id,))
        connection.executemany(
            "INSERT OR IGNORE INTO decision_acl VALUES(?,?)",
            [(decision_id, group) for group in groups],
        )
        connection.commit()
        connection.close()

    def acl_for(self, decision_id):
        connection = self._connect()
        rows = connection.execute(
            "SELECT group_name FROM decision_acl WHERE decision_id=? ORDER BY group_name",
            (decision_id,),
        ).fetchall()
        connection.close()
        return [row[0] for row in rows]

    def log_answer(self, workspace_id, user_id, question, intent, claims, refused):
        answer_id = new_id(workspace_id, user_id, question, utc_now())
        connection = self._connect()
        connection.execute(
            "INSERT INTO answer_log VALUES(?,?,?,?,?,?,?,?)",
            (answer_id, workspace_id, user_id, question, intent,
             json.dumps(claims, sort_keys=True), int(refused), utc_now()),
        )
        connection.commit()
        connection.close()
        return answer_id

    def list_answers(self, workspace_id=None):
        connection = self._connect()
        rows = connection.execute(
            "SELECT workspace_id,user_id,question,intent,claims_json,refused,ts "
            "FROM answer_log ORDER BY ts,id"
        ).fetchall()
        connection.close()
        result = [
            {"workspace_id": row[0], "user_id": row[1], "question": row[2],
             "intent": row[3], "claims": json.loads(row[4]),
             "refused": bool(row[5]), "ts": row[6]}
            for row in rows
        ]
        if workspace_id:
            result = [row for row in result if row["workspace_id"] == workspace_id]
        return result
