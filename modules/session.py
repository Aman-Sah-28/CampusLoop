"""Keep students signed in across browser refreshes.

Streamlit starts a brand-new session on every page refresh, so
``st.session_state`` (and therefore the login) is lost. This module stores a
signed, expiring token in a browser cookie and uses it to restore the login.

How it works
------------
* After a successful login/registration, ``flush_cookie`` writes the cookie
  (``campusloop_session``) from a tiny zero-height script.
* On a fresh session, ``restore_session`` reads the cookie (``st.context.cookies``),
  verifies the HMAC signature and expiry, then reloads the student's profile
  from Firestore. The cookie never contains the role, so role changes and
  admin gating always come from Firestore.
* Logout clears the cookie.

The signing key comes from ``[app] session_secret`` in ``.streamlit/secrets.toml``
(recommended). If that is missing, a key is derived from your Firebase service
account private key. If neither exists, persistence is quietly disabled and the
app behaves as before.

Security note: the token is a bearer token, like any "remember me" cookie. Anyone
who copies it can act as that student until it expires, so keep the lifetime
short, always use Logout on shared computers, and use HTTPS when deployed.
Changing ``session_secret`` signs everyone out.
"""

import base64
import hashlib
import hmac
import inspect
import json
import os
import time

import streamlit as st

from config.firebase_config import db

COOKIE_NAME = "campusloop_session"
DEFAULT_DAYS = 7


# --------------------------------------------------
# SIGNING KEY
# --------------------------------------------------

def _secret():
    """Return the signing key as bytes, or None if persistence is unavailable."""
    try:
        configured = st.secrets["app"]["session_secret"]
        if configured:
            return str(configured).encode("utf-8")
    except Exception:
        pass

    private_key = None
    path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "serviceAccountKey.json")

    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                private_key = json.load(handle).get("private_key")
        else:
            firebase = st.secrets["firebase"]
            account = firebase.get("service_account", firebase)
            private_key = account.get("private_key")
    except Exception:
        private_key = None

    if private_key:
        return hashlib.sha256(
            ("campusloop-session:" + private_key).encode("utf-8")
        ).digest()

    return None


# --------------------------------------------------
# TOKENS
# --------------------------------------------------

def _b64(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_token(uid, days=DEFAULT_DAYS):
    """Create a signed token for ``uid`` valid for ``days`` days."""
    key = _secret()
    if key is None:
        return None

    payload = _b64(json.dumps(
        {"u": uid, "e": int(time.time()) + int(days * 86400)},
        separators=(",", ":")
    ).encode("utf-8"))
    signature = hmac.new(key, payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def verify_token(token):
    """Return the uid for a valid, unexpired token; otherwise None."""
    key = _secret()
    if key is None or not token or "." not in token:
        return None

    try:
        payload, signature = token.rsplit(".", 1)
        expected = hmac.new(
            key, payload.encode("ascii"), hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(signature, expected):
            return None

        data = json.loads(_unb64(payload).decode("utf-8"))

        if int(data["e"]) < time.time():
            return None

        uid = data["u"]
        return uid if isinstance(uid, str) and uid else None

    except Exception:
        return None


# --------------------------------------------------
# COOKIE I/O
# --------------------------------------------------

def _read_cookie():
    """The cookie sent with this browser connection (None if unavailable)."""
    try:
        return st.context.cookies.get(COOKIE_NAME)
    except Exception:
        return None


def _run_script(javascript):
    """Run a tiny script in the browser.

    ``__SCOPE__`` in the script is replaced by the window that owns the app's
    cookies: the page itself when ``st.html`` can run JavaScript (current
    Streamlit), or the parent of a zero-height iframe on older versions.
    """
    try:
        supports_js = (
            "unsafe_allow_javascript" in inspect.signature(st.html).parameters
        )
    except (AttributeError, TypeError, ValueError):
        supports_js = False

    if supports_js:
        st.html(
            "<script>" + javascript.replace("__SCOPE__", "window") + "</script>",
            unsafe_allow_javascript=True
        )
    else:
        import streamlit.components.v1 as components

        components.html(
            "<script>"
            + javascript.replace("__SCOPE__", "window.parent")
            + "</script>",
            height=0
        )


def _set_cookie_script(token, days):
    return (
        "try{var w=__SCOPE__;"
        f"var c='{COOKIE_NAME}={token}; path=/; max-age={int(days * 86400)}; SameSite=Lax';"
        "if(w.location.protocol==='https:'){c+='; Secure';}"
        "w.document.cookie=c;}catch(e){}"
    )


def _clear_cookie_script():
    return (
        "try{var w=__SCOPE__;"
        f"w.document.cookie='{COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax';"
        "}catch(e){}"
    )


# --------------------------------------------------
# PUBLIC API
# --------------------------------------------------

def remember_login():
    """Ask for the cookie to be written on the next render."""
    st.session_state["_remember"] = True


def forget_login():
    """Ask for the cookie to be cleared, and stop auto-restoring this session."""
    st.session_state["_clear_cookie"] = True
    st.session_state["_skip_restore"] = True


def restore_session():
    """Log the student back in from a valid cookie. Call before routing."""
    if st.session_state.get("logged_in") or st.session_state.get("_skip_restore"):
        return

    uid = verify_token(_read_cookie())
    if not uid:
        return

    try:
        document = db.collection("users").document(uid).get()
    except Exception:
        return

    if not document.exists:
        return

    profile = document.to_dict()

    st.session_state.logged_in = True
    st.session_state.user = {
        "uid": uid,
        "name": profile.get("name", "Student"),
        "email": profile.get("email", ""),
        "campus": profile.get("campus", ""),
        "role": profile.get("role", "student")
    }


def flush_cookie():
    """Apply any pending cookie change. Call once, at the end of each run."""
    if st.session_state.pop("_clear_cookie", False):
        _run_script(_clear_cookie_script())
        return

    if st.session_state.get("_remember") and st.session_state.get("logged_in"):
        st.session_state.pop("_remember", None)
        user = st.session_state.get("user") or {}
        token = issue_token(user.get("uid"))
        if token:
            _run_script(_set_cookie_script(token, DEFAULT_DAYS))
