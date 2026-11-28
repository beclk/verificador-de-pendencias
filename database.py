
import os
import sqlite3
from contextlib import closing

from security import decrypt_token, encrypt_token


DEFAULT_SETTINGS = {
    "notify_time": "08:00",
    "timezone": "UTC",
    "timezone_mode": "auto",
    "notify_enabled": "1",
    "lookahead_days": "3",
    "event_reminder_minutes": "10",
}


def get_connection(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    return connection


def init_db(app):
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)

    with closing(get_connection(app)) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                site_url TEXT NOT NULL,
                email TEXT NOT NULL,
                token_encrypted TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        connection.commit()


# ---------------------------------------------------------------- sources

def create_source(app, source_type, site_url, email, token):
    encrypted_token = encrypt_token(token)

    with closing(get_connection(app)) as connection:
        cursor = connection.execute("""
            INSERT INTO sources (source_type, site_url, email, token_encrypted)
            VALUES (?, ?, ?, ?)
        """, (source_type, site_url, email, encrypted_token))

        source_id = cursor.lastrowid
        connection.commit()

    return source_id


def list_sources(app):
    with closing(get_connection(app)) as connection:
        rows = connection.execute("""
            SELECT id, source_type, site_url, email, active, created_at
            FROM sources
            ORDER BY id
        """).fetchall()

    return [dict(row) for row in rows]


def delete_source(app, source_id):
    with closing(get_connection(app)) as connection:
        cursor = connection.execute(
            "DELETE FROM sources WHERE id = ?", (source_id,)
        )
        connection.commit()

    return cursor.rowcount > 0


def set_source_active(app, source_id, active):
    with closing(get_connection(app)) as connection:
        cursor = connection.execute(
            "UPDATE sources SET active = ? WHERE id = ?",
            (1 if active else 0, source_id),
        )
        connection.commit()

    return cursor.rowcount > 0


def get_source_credentials(app, source_id):
    with closing(get_connection(app)) as connection:
        row = connection.execute("""
            SELECT id, source_type, site_url, email, token_encrypted
            FROM sources
            WHERE id = ?
        """, (source_id,)).fetchone()

    if row is None:
        return None

    return {
        "id": row["id"],
        "source_type": row["source_type"],
        "site_url": row["site_url"],
        "email": row["email"],
        "token": decrypt_token(row["token_encrypted"])
    }


# --------------------------------------------------------------- settings

def get_settings(app):
    with closing(get_connection(app)) as connection:
        rows = connection.execute("SELECT key, value FROM settings").fetchall()

    settings = dict(DEFAULT_SETTINGS)
    settings.update({row["key"]: row["value"] for row in rows})
    return settings


def save_settings(app, values):
    with closing(get_connection(app)) as connection:
        connection.executemany("""
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, list(values.items()))
        connection.commit()
