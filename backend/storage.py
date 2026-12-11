"""Local, single-user demo persistence. Production uses tenant-scoped Postgres."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .models import Submission


@contextmanager
def database():
    path = Path(os.getenv('DATABASE_PATH', 'data/submissions.sqlite3'))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.executescript('''
            CREATE TABLE IF NOT EXISTS extractions (
                request_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, result TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS submissions (
                id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL, payload TEXT NOT NULL, original_result TEXT NOT NULL
            );
        ''')
        yield connection
        connection.commit()
    finally:
        connection.close()


def cleanup():
    now = datetime.now(timezone.utc)
    with database() as db:
        db.execute('DELETE FROM extractions WHERE created_at < ?', ((now-timedelta(hours=24)).isoformat(),))
        db.execute('DELETE FROM submissions WHERE created_at < ?', ((now-timedelta(days=30)).isoformat(),))


def save_extraction(result: dict):
    cleanup()
    with database() as db:
        db.execute('INSERT INTO extractions VALUES (?, ?, ?)',
                   (result['request_id'], result['created_at'], json.dumps(result, ensure_ascii=False)))


class StorageError(ValueError):
    def __init__(self, message, status):
        self.message, self.status = message, status


def submit(value: Submission):
    cleanup()
    payload = json.dumps(value.model_dump(), ensure_ascii=False, sort_keys=True)
    with database() as db:
        # Serializes the check+insert across concurrent retries.
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('SELECT * FROM submissions WHERE request_id=?', (value.request_id,)).fetchone()
        if existing:
            if existing['payload'] != payload:
                raise StorageError('Αυτή η φόρμα έχει ήδη υποβληθεί με διαφορετικά στοιχεία.', 409)
            return {'submission_id': existing['id'], 'created_at': existing['created_at'], 'duplicate': True}
        source = db.execute('SELECT result FROM extractions WHERE request_id=?', (value.request_id,)).fetchone()
        if source is None:
            raise StorageError('Η φόρμα έληξε ή δεν βρέθηκε. Φορτώστε ξανά τον λογαριασμό.', 404)
        identifier, timestamp = uuid4().hex, datetime.now(timezone.utc).isoformat()
        db.execute('INSERT INTO submissions VALUES (?, ?, ?, ?, ?)',
                   (identifier, value.request_id, timestamp, payload, source['result']))
    return {'submission_id': identifier, 'created_at': timestamp, 'duplicate': False}
