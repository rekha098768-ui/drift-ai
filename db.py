import sqlite3
from contextlib import closing
from pathlib import Path
from .config import settings

def connect():
    path = Path(settings.database_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with closing(connect()) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, id)")
        conn.commit()

def create_conversation(conversation_id: str, title: str):
    with closing(connect()) as conn:
        conn.execute(
            "INSERT INTO conversations(id,title) VALUES(?,?)",
            (conversation_id, title[:80] or "New conversation")
        )
        conn.commit()

def add_message(conversation_id: str, role: str, content: str):
    with closing(connect()) as conn:
        conn.execute(
            "INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)",
            (conversation_id, role, content)
        )
        conn.execute(
            "UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (conversation_id,)
        )
        conn.commit()

def list_conversations():
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT id,title,created_at,updated_at FROM conversations ORDER BY updated_at DESC LIMIT 50"
        ).fetchall()
        return [dict(row) for row in rows]

def get_conversation(conversation_id: str):
    with closing(connect()) as conn:
        conv = conn.execute(
            "SELECT id,title,created_at,updated_at FROM conversations WHERE id=?",
            (conversation_id,)
        ).fetchone()
        if not conv:
            return None
        msgs = conn.execute(
            "SELECT role,content,created_at FROM messages WHERE conversation_id=? ORDER BY id",
            (conversation_id,)
        ).fetchall()
        result = dict(conv)
        result["messages"] = [dict(row) for row in msgs]
        return result
