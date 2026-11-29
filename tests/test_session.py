"""Tests for refresh-proof login (signed cookie) in modules/session.py."""

import pytest
from streamlit.testing.v1 import AppTest

from tests import fake_firestore

fake_firestore.install()          # must precede any import of app modules

from modules import session  # noqa: E402
from tests.helpers import ALICE, APP_PATH, app_as, make_db  # noqa: E402


@pytest.fixture()
def db(monkeypatch):
    database = make_db()
    monkeypatch.setattr(session, "_secret", lambda: b"unit-test-secret")
    return database


def fresh_app():
    """A brand-new browser session (what a page refresh produces)."""
    return AppTest.from_file(APP_PATH, default_timeout=30)


# ------------------------------------------------------------------ tokens

def test_token_roundtrip(db):
    token = session.issue_token("alice")
    assert session.verify_token(token) == "alice"


def test_tampered_token_rejected(db):
    token = session.issue_token("alice")
    payload, sig = token.rsplit(".", 1)
    flipped = ("0" if sig[0] != "0" else "1") + sig[1:]
    assert session.verify_token(f"{payload}.{flipped}") is None
    # swapping the payload for another user's must also fail
    other = session.issue_token("bob").split(".")[0]
    assert session.verify_token(f"{other}.{sig}") is None


def test_expired_token_rejected(db):
    assert session.verify_token(session.issue_token("alice", days=-1)) is None


def test_token_signed_with_other_key_rejected(db, monkeypatch):
    token = session.issue_token("alice")
    monkeypatch.setattr(session, "_secret", lambda: b"a-different-secret")
    assert session.verify_token(token) is None


@pytest.mark.parametrize("junk", [None, "", "abc", "a.b", "....", "x" * 500])
def test_garbage_tokens_rejected(db, junk):
    assert session.verify_token(junk) is None


def test_no_secret_disables_persistence(db, monkeypatch):
    monkeypatch.setattr(session, "_secret", lambda: None)
    assert session.issue_token("alice") is None
    assert session.verify_token("anything.here") is None


# ------------------------------------------------- restore after a refresh

def test_refresh_restores_login_from_cookie(db, monkeypatch):
    token = session.issue_token("alice")
    monkeypatch.setattr(session, "_read_cookie", lambda: token)

    at = fresh_app().run()
    assert not at.exception
    assert at.session_state["logged_in"] is True
    assert at.session_state["user"]["uid"] == "alice"
    assert at.session_state["user"]["name"] == "Alice Owner"
    assert any("Welcome back, Alice" in m.value for m in at.markdown)


def test_cookie_cannot_grant_admin_role(db, monkeypatch):
    """Role always comes from Firestore, never from the cookie."""
    token = session.issue_token("alice")            # alice is a student
    monkeypatch.setattr(session, "_read_cookie", lambda: token)
    at = fresh_app().run()
    assert at.session_state["user"]["role"] == "student"
    assert not any("Admin" in b.label for b in at.sidebar.button
                   if b.key and b.key.startswith("nav_"))


def test_role_change_in_firestore_applies_on_restore(db, monkeypatch):
    db.data["users"]["alice"]["role"] = "admin"
    monkeypatch.setattr(session, "_read_cookie", lambda: session.issue_token("alice"))
    at = fresh_app().run()
    assert at.session_state["user"]["role"] == "admin"


@pytest.mark.parametrize("cookie", [None, "garbage", "a.b"])
def test_bad_or_missing_cookie_shows_login(db, monkeypatch, cookie):
    monkeypatch.setattr(session, "_read_cookie", lambda: cookie)
    at = fresh_app().run()
    assert not at.exception
    assert "logged_in" not in at.session_state
    assert "University / Email Address" in [t.label for t in at.text_input]


def test_valid_token_for_unknown_user_shows_login(db, monkeypatch):
    monkeypatch.setattr(session, "_read_cookie", lambda: session.issue_token("ghost"))
    at = fresh_app().run()
    assert "logged_in" not in at.session_state


# -------------------------------------------------- cookie writing/clearing

def test_login_writes_a_valid_cookie(db, monkeypatch):
    scripts = []
    monkeypatch.setattr(session, "_run_script", scripts.append)

    at = app_as(ALICE, "Dashboard", _remember=True).run()
    assert not at.exception
    assert len(scripts) == 1
    js = scripts[0]
    assert session.COOKIE_NAME in js and "max-age=" in js
    token = js.split(f"{session.COOKIE_NAME}=")[1].split(";")[0]
    assert session.verify_token(token) == "alice"
    assert "_remember" not in at.session_state       # consumed once

    at.run()                                          # no repeat write
    assert len(scripts) == 1


def test_no_cookie_written_without_remember(db, monkeypatch):
    scripts = []
    monkeypatch.setattr(session, "_run_script", scripts.append)
    app_as(ALICE, "Dashboard").run()
    assert scripts == []


def test_logout_clears_cookie_and_is_not_undone_by_stale_cookie(db, monkeypatch):
    scripts = []
    monkeypatch.setattr(session, "_run_script", scripts.append)
    token = session.issue_token("alice")
    # The browser connection still carries the old cookie after logout.
    monkeypatch.setattr(session, "_read_cookie", lambda: token)

    at = fresh_app().run()
    assert at.session_state["logged_in"] is True

    [b for b in at.sidebar.button if b.label == "Logout"][0].click().run()
    assert "logged_in" not in at.session_state       # stays logged out
    assert any("max-age=0" in js for js in scripts)  # cookie cleared
    assert "University / Email Address" in [t.label for t in at.text_input]

    at.run()                                          # another rerun: still out
    assert "logged_in" not in at.session_state


def test_login_form_has_keep_signed_in_option(db):
    at = fresh_app().run()
    assert any("Keep me signed in" in c.label for c in at.checkbox)
