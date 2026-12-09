import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get("DATABASE_PATH", "/tmp/quiz_bank.db" if os.environ.get("VERCEL") else Path(__file__).with_name("quiz_bank.db")))


def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection



def init_db():
    db = get_db()
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('ta','instructor','student','admin'))
    );
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course TEXT NOT NULL,
        week INTEGER NOT NULL,
        question TEXT NOT NULL,
        a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
        correct TEXT NOT NULL CHECK(correct IN ('a','b','c','d')),
        explanation TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('draft','pending','approved','rejected','published')),
        author_id INTEGER NOT NULL,
        FOREIGN KEY(author_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS quiz_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        course TEXT NOT NULL,
        week INTEGER NOT NULL,
        score INTEGER DEFAULT 0,
        completed INTEGER DEFAULT 0,
        started_at INTEGER,
        FOREIGN KEY(student_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS quiz_attempt_questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        attempt_id INTEGER NOT NULL,
        question_id INTEGER NOT NULL,
        answer TEXT DEFAULT '',
        UNIQUE(attempt_id, question_id),
        FOREIGN KEY(attempt_id) REFERENCES quiz_attempts(id),
        FOREIGN KEY(question_id) REFERENCES questions(id)
    );
    """)

    # Migrate existing databases so the users table also accepts the admin role.
    users_schema = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
    ).fetchone()["sql"]
    if "'admin'" not in users_schema:
        db.commit()
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("BEGIN")
        db.execute("""
            CREATE TABLE users_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('ta','instructor','student','admin'))
            )
        """)
        db.execute(
            "INSERT INTO users_new(id, username, password, role) "
            "SELECT id, username, password, role FROM users"
        )
        db.execute("DROP TABLE users")
        db.execute("ALTER TABLE users_new RENAME TO users")
        db.commit()
        db.execute("PRAGMA foreign_keys = ON")

    # Add timer timestamp to databases created by earlier versions.
    attempt_columns = {row["name"] for row in db.execute("PRAGMA table_info(quiz_attempts)")}
    if "started_at" not in attempt_columns:
        db.execute("ALTER TABLE quiz_attempts ADD COLUMN started_at INTEGER")

    db.commit()
    db.close()

