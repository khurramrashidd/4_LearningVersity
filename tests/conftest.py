import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PADHAIDOST_AI_OFFLINE", "1")


class FakeSnap:
    def __init__(self, i, d):
        self.id, self._d = i, d
        self.exists = d is not None

    def to_dict(self):
        return dict(self._d) if self._d is not None else None


class FakeDoc:
    def __init__(self, db, path):
        self.db, self.path = db, path

    def collection(self, name):
        return FakeCol(self.db, self.path + (name,))

    def get(self):
        return FakeSnap(self.path[-1], self.db.get(self.path))

    def set(self, data):
        self.db[self.path] = dict(data)

    def delete(self):
        self.db.pop(self.path, None)


class FakeCol:
    def __init__(self, db, path):
        self.db, self.path = db, path

    def document(self, i):
        return FakeDoc(self.db, self.path + (i,))

    def stream(self):
        n = len(self.path)
        return [FakeSnap(p[-1], d) for p, d in list(self.db.items()) if len(p) == n + 1 and p[:n] == self.path]


class FakeFirestore:
    """Just enough of google.cloud.firestore.Client for the store."""

    def __init__(self):
        self.data = {}

    def collection(self, name):
        return FakeCol(self.data, (name,))


@pytest.fixture()
def store(tmp_path):
    from padhaidost.store import SQLiteBackend, Store

    return Store(SQLiteBackend(str(tmp_path / "t.db")))


@pytest.fixture()
def app(store):
    from padhaidost import create_app
    from padhaidost.guard import UsageGuard

    sent = []
    a = create_app({"TESTING": True, "STORE": store, "SAMPLES": True,
                    "GUARD": UsageGuard(limits={"ai": 5, "pdf": 8, "feedback": 5, "login": 8, "post": 80,
                                                "check": 200, "data": 10, "sync": 30},
                                        daily={"cloud_text": 10}),
                    "MAILER": lambda u, k, p, link: sent.append((u["username"], k))})
    a.extensions["sent_mail"] = sent
    return a


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf_of(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


@pytest.fixture()
def login(client):
    def do(username="asha", city="Mumbai", minor=False, **extra):
        token = csrf_of(client, "/signup")
        data = {"csrf": token, "username": username, "password": "secret1", "display_name": username.title(), "city": city, **extra}
        if minor:
            data["minor"] = "1"
        client.post("/signup", data=data)
        client.get("/logout")
        token = csrf_of(client)
        r = client.post("/login", data={"csrf": token, "username": username, "password": "secret1"})
        assert r.status_code == 302, r.get_data(as_text=True)[:300]
        return csrf_of(client, "/profile")
    return do


@pytest.fixture()
def make_user(store):
    """Create a user straight in the store; role teacher/ngo with verified=True mirrors an admin approval."""
    from padhaidost import services as sv

    def do(username, role="member", city="Mumbai", verified=False, minor=False, **extra):
        u = sv.signup(store, username, "secret1", display_name=username.title(), city=city, minor=minor, **extra)
        if role in ("teacher", "ngo"):  # sign-up never grants these; this mirrors an approved request
            store.update("users", u["id"], role=role, verified=verified, verify_status="approved" if verified else "pending",
                         verify={"org_name": username.title() + " Trust", "udise": "27251234567"} if role == "ngo"
                         else {"school": "ZP School", "udise": "27251234567", "subjects": "Maths"})
        return store.get("users", u["id"])
    return do


@pytest.fixture()
def scripted_ai(monkeypatch):
    from padhaidost import config, llm

    monkeypatch.setattr(config, "ai_offline", lambda: False)
    state = {"reply": "", "calls": []}

    def fake(system, user, max_tokens, transport=None):
        state["calls"].append({"system": system, "user": user})
        if isinstance(state["reply"], Exception):
            raise state["reply"]
        return state["reply"]

    monkeypatch.setitem(llm.PROVIDERS, "pollinations", fake)
    for name in ("cloudflare", "groq", "gemini"):
        monkeypatch.setitem(llm.PROVIDERS, name, lambda *a, **k: (_ for _ in ()).throw(llm.Skip("off")))
    return state
