"""A small document store with two backends.

    SQLite     default; one table of JSON documents (wiped with the disk on Render's free plan)
    Firestore  when FIREBASE_SERVICE_ACCOUNT is set; documents live under
               apps/<app>/<collection>/<id> in the shared "sdg" Firebase project

Every collection is loaded into memory once at start-up and every write goes
to memory and the backend together. PadhaiDost runs as one process (see
gunicorn.conf.py), so reads are free and Firestore's daily read quota is spent
only once per boot. Synced study records are the exception: read on demand."""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

COLLECTIONS = ("users", "doubts", "answers", "slots", "bookings", "messages", "donations", "quizzes", "attempts",
               "circles", "posts", "submissions", "certs", "saved", "feedback", "reports", "notifications", "meta")
# Read on demand only: study records that a person chose to sync (never loaded in bulk).
UNCACHED = ("records",)


def new_id() -> str:
    return secrets.token_hex(5)


class SQLiteBackend:
    name = "sqlite"

    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with closing(self._con()) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS docs (coll TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL, "
                        "PRIMARY KEY (coll, id))")

    def _con(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def load(self, coll: str) -> dict[str, dict]:
        with self._lock, closing(self._con()) as con:
            rows = con.execute("SELECT id, data FROM docs WHERE coll = ?", (coll,)).fetchall()
        return {i: json.loads(d) for i, d in rows}

    def get(self, coll: str, doc_id: str) -> dict | None:
        with self._lock, closing(self._con()) as con:
            row = con.execute("SELECT data FROM docs WHERE coll = ? AND id = ?", (coll, doc_id)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, coll: str, doc_id: str, doc: dict) -> None:
        with self._lock, closing(self._con()) as con, con:
            con.execute("INSERT OR REPLACE INTO docs (coll, id, data) VALUES (?, ?, ?)",
                        (coll, doc_id, json.dumps(doc, ensure_ascii=False)))

    def delete(self, coll: str, doc_id: str) -> None:
        with self._lock, closing(self._con()) as con, con:
            con.execute("DELETE FROM docs WHERE coll = ? AND id = ?", (coll, doc_id))


class FirestoreBackend:
    """Works with google.cloud.firestore.Client or any object with the same
    collection().document().collection() / get / set / delete / stream methods."""

    name = "firestore"

    def __init__(self, client, app: str = "padhaidost"):
        self.client = client
        self.root = client.collection("apps").document(app)

    def _col(self, coll: str):
        return self.root.collection(coll)

    def load(self, coll: str) -> dict[str, dict]:
        return {snap.id: snap.to_dict() or {} for snap in self._col(coll).stream()}

    def get(self, coll: str, doc_id: str) -> dict | None:
        snap = self._col(coll).document(doc_id).get()
        return snap.to_dict() if snap.exists else None

    def put(self, coll: str, doc_id: str, doc: dict) -> None:
        self._col(coll).document(doc_id).set(doc)

    def delete(self, coll: str, doc_id: str) -> None:
        self._col(coll).document(doc_id).delete()


def firestore_from_service_account(info: dict, app: str) -> FirestoreBackend:
    import firebase_admin
    from firebase_admin import credentials, firestore

    try:
        fb_app = firebase_admin.get_app()
    except ValueError:
        fb_app = firebase_admin.initialize_app(credentials.Certificate(info), {"projectId": info.get("project_id")})
    return FirestoreBackend(firestore.client(fb_app), app)


class Store:
    def __init__(self, backend):
        self.backend = backend
        self._lock = threading.RLock()
        self._cache: dict[str, dict[str, dict]] = {c: backend.load(c) for c in COLLECTIONS}

    @property
    def kind(self) -> str:
        return self.backend.name

    # reads
    def get(self, coll: str, doc_id: str | None) -> dict | None:
        if not doc_id:
            return None
        if coll in UNCACHED:
            return self.backend.get(coll, doc_id)
        doc = self._cache[coll].get(doc_id)
        return dict(doc, id=doc_id) if doc is not None else None

    def all(self, coll: str) -> list[dict]:
        with self._lock:
            return [dict(d, id=i) for i, d in self._cache[coll].items()]

    def where(self, coll: str, **eq) -> list[dict]:
        return [d for d in self.all(coll) if all(d.get(k) == v for k, v in eq.items())]

    def count(self, coll: str) -> int:
        return len(self._cache[coll])

    # writes
    def insert(self, coll: str, doc: dict, doc_id: str | None = None) -> str:
        doc_id = doc_id or new_id()
        clean = {k: v for k, v in doc.items() if k != "id"}
        with self._lock:
            self.backend.put(coll, doc_id, clean)
            if coll not in UNCACHED:
                self._cache[coll][doc_id] = clean
        return doc_id

    def update(self, coll: str, doc_id: str, **fields) -> dict | None:
        with self._lock:
            cur = self._cache[coll].get(doc_id)
            if cur is None:
                return None
            new = {**cur, **fields}
            new.pop("id", None)
            self.backend.put(coll, doc_id, new)
            self._cache[coll][doc_id] = new
            return dict(new, id=doc_id)

    def delete(self, coll: str, doc_id: str) -> None:
        with self._lock:
            self.backend.delete(coll, doc_id)
            self._cache.get(coll, {}).pop(doc_id, None)
