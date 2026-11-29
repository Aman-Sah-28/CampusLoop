"""Unit tests for pure helpers and the Streamlit-version fallbacks in ui.py."""

from datetime import datetime, timedelta, timezone

from streamlit.testing.v1 import AppTest

from modules import ui
from tests import helpers


def test_thumbnail_url_only_transforms_cloudinary():
    url = "https://res.cloudinary.com/demo/image/upload/v1/sample.jpg"
    out = ui.thumbnail_url(url, 300, 200)
    assert "/upload/c_fill,w_300,h_200,q_auto,f_auto/v1/sample.jpg" in out
    other = "https://example.com/upload/pic.png"
    assert ui.thumbnail_url(other) == other
    assert ui.thumbnail_url(None) is None
    assert ui.thumbnail_url("") is None


def test_esc_neutralises_markup():
    assert "<script>" not in ui.esc("<script>alert(1)</script>")
    assert ui.esc(None) == ""
    assert "&amp;" in ui.esc("a & b")


def test_status_badge_known_and_unknown():
    assert "Pending" in ui.status_badge("Pending")
    assert "Whatever" in ui.status_badge("Whatever")        # falls back gracefully
    assert "<b>" not in ui.status_badge("<b>x</b>")          # escaped


def test_time_ago_buckets():
    now = datetime.now(timezone.utc)
    assert ui.time_ago(now) == "just now"
    assert ui.time_ago(now - timedelta(minutes=5)) == "5 min ago"
    assert ui.time_ago(now - timedelta(hours=3)) == "3 h ago"
    assert ui.time_ago(now - timedelta(days=2)) == "2 d ago"
    assert ui.time_ago(None) == ""
    # naive datetimes are treated as UTC rather than crashing
    naive = datetime.now(timezone.utc).replace(tzinfo=None)
    assert ui.time_ago(naive) in ("just now", "1 min ago")


def test_timestamp_key_handles_missing():
    assert ui.timestamp_key(None) == 0
    assert ui.timestamp_key(datetime.now(timezone.utc)) > 0


def test_format_timestamp():
    assert ui.format_timestamp(None) == ""
    assert ui.format_timestamp(datetime(2026, 1, 5, 14, 30), "%d %b %Y") == "05 Jan 2026"


def test_pill_select_falls_back_to_radio_on_old_streamlit():
    """Simulates a Streamlit release that has no st.pills/segmented_control."""

    def script():
        import streamlit as st
        for name in ("pills", "segmented_control"):
            if hasattr(st, name):
                delattr(st, name)
        from modules import ui
        value = ui.pill_select("Section", ["A", "B", "C"], key="sec")
        st.write(f"selected={value}")

    at = AppTest.from_function(script, default_timeout=30).run()
    assert not at.exception
    assert at.radio(key="sec").value == "A"
    at.radio(key="sec").set_value("C").run()
    assert "selected=C" in [m.value for m in at.markdown]


def test_pill_select_never_returns_none():
    def script():
        import streamlit as st
        from modules import ui
        st.session_state["sec"] = "bogus"          # invalid stored value
        st.write(f"selected={ui.pill_select('S', ['A', 'B'], key='sec')}")

    at = AppTest.from_function(script, default_timeout=30).run()
    assert not at.exception
    assert "selected=A" in [m.value for m in at.markdown]


def test_card_container_keys_are_unique_within_a_run():
    helpers.make_db()
    at = helpers.app_as(helpers.BOB, "Resources").run()
    assert not at.exception          # a duplicate container key would raise
