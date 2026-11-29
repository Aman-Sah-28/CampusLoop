from datetime import datetime, timedelta, timezone
from pathlib import Path

from streamlit.testing.v1 import AppTest

from tests import fake_firestore

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")

ALICE = {"uid": "alice", "name": "Alice Owner", "email": "alice@christuniversity.in",
         "campus": "Bangalore Central Campus", "role": "student"}
BOB = {"uid": "bob", "name": "Bob Borrower", "email": "bob@christuniversity.in",
       "campus": "Pune Lavasa Campus", "role": "student"}
ADMIN = {"uid": "root", "name": "Root Admin", "email": "root@christuniversity.in",
         "campus": "Bangalore Central Campus", "role": "admin"}


def make_db():
    db = fake_firestore.install()
    now = datetime.now(timezone.utc)
    for i, u in enumerate([ALICE, BOB, ADMIN]):
        db.seed("users", u["uid"], {**u, "created_at": now - timedelta(days=10 - i)})
    db.seed("resources", "r_lend", {
        "title": "Python Textbook", "category": "Books", "listing_type": "Lend",
        "description": "Clean copy", "condition": "Good",
        "campus": "Bangalore Central Campus", "owner_uid": "alice",
        "owner_name": "Alice Owner", "owner_email": ALICE["email"],
        "status": "Available", "image_url": None, "created_at": now - timedelta(hours=3)})
    db.seed("resources", "r_donate", {
        "title": "Graph Paper Pack", "category": "Stationery", "listing_type": "Donate",
        "description": "Unused", "condition": "New",
        "campus": "Bangalore Central Campus", "owner_uid": "alice",
        "owner_name": "Alice Owner", "owner_email": ALICE["email"],
        "status": "Available",
        "image_url": "https://res.cloudinary.com/demo/image/upload/sample.jpg",
        "created_at": now - timedelta(hours=1)})
    db.seed("resources", "r_bob", {
        "title": "Scientific Calculator", "category": "Electronics", "listing_type": "Lend",
        "description": "Casio fx", "condition": "Like New",
        "campus": "Pune Lavasa Campus", "owner_uid": "bob",
        "owner_name": "Bob Borrower", "owner_email": BOB["email"],
        "status": "Available", "image_url": None, "created_at": now - timedelta(hours=2)})
    return db


def app_as(user, page="Dashboard", **state):
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.session_state["logged_in"] = True
    at.session_state["user"] = dict(user)
    at.session_state["nav_page"] = page
    for k, v in state.items():
        at.session_state[k] = v
    return at


def switch_user(at, user, page=None, **state):
    at.session_state["user"] = dict(user)
    if page:
        at.session_state["nav_page"] = page
    for k, v in state.items():
        at.session_state[k] = v
    return at


def btn(at, key):
    matches = [b for b in at.button if b.key == key]
    assert matches, f"button {key!r} not found; have: {[b.key for b in at.button][:40]}"
    return matches[0]


def texts(at):
    """All visible markdown/caption/info text, for loose assertions."""
    parts = [m.value for m in at.markdown]
    parts += [e.value for e in at.error] + [e.value for e in at.success]
    parts += [e.value for e in at.info] + [e.value for e in at.warning]
    parts += [c.value for c in at.caption]
    return "\n".join(parts)
