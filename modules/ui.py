"""Shared presentation layer for CampusLoop.

Everything in this module is purely visual: theme CSS, status badges, card
renderers and small formatting helpers. It never reads or writes Firestore,
so business logic stays inside the feature modules.
"""

from datetime import datetime, timezone
from html import escape

import streamlit as st


# --------------------------------------------------
# DESIGN TOKENS
# --------------------------------------------------

NAVY = "#0f1b33"
NAVY_SOFT = "#1b2a4a"
TEAL = "#0e9aa7"
TEAL_DARK = "#0b7c87"
BG = "#f4f6fa"
CARD = "#ffffff"
BORDER = "#e3e8ef"
TEXT = "#18233a"
MUTED = "#6a7690"

STATUS_STYLES = {
    # status: (background, text colour)
    "Pending": ("#fff1dc", "#b45f06"),
    "Approved": ("#dff5e6", "#1b7a3d"),
    "Rejected": ("#fde2e2", "#b42318"),
    "Cancelled": ("#eceff4", "#58627a"),
    "Returned": ("#dcecfd", "#1456a6"),
    "Return Requested": ("#fff1dc", "#b45f06"),
    "Reserved": ("#efe4fb", "#6b3fa0"),
    "Claimed": ("#dcecfd", "#1456a6"),
    "Completed": ("#dff5e6", "#1b7a3d"),
    "Available": ("#dff5e6", "#1b7a3d"),
    "Unavailable": ("#eceff4", "#58627a"),
    "Borrowed": ("#fff1dc", "#b45f06"),
    "Removed": ("#fde2e2", "#b42318"),
}

CATEGORY_ICONS = {
    "Books": "📚",
    "Notes and Study Materials": "📝",
    "Electronics": "🔌",
    "Lab Equipment": "🔬",
    "Stationery": "✏️",
    "Sports Equipment": "🏸",
    "Other": "📦",
}

NOTIFICATION_ICONS = {
    "borrowing_new": "📥",
    "borrowing_approved": "✅",
    "borrowing_rejected": "❌",
    "borrowing_cancelled": "🚫",
    "borrowing_return_requested": "↩️",
    "borrowing_returned": "📦",
    "donation_new": "🎁",
    "donation_approved": "✅",
    "donation_rejected": "❌",
    "donation_cancelled": "🚫",
    "donation_completed": "🎉",
}


# --------------------------------------------------
# THEME
# --------------------------------------------------

_THEME_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {{
    --cl-navy: {NAVY};
    --cl-navy-soft: {NAVY_SOFT};
    --cl-teal: {TEAL};
    --cl-teal-dark: {TEAL_DARK};
    --cl-bg: {BG};
    --cl-card: {CARD};
    --cl-border: {BORDER};
    --cl-text: {TEXT};
    --cl-muted: {MUTED};
}}

html, body, [class*="css"], .stApp {{
    font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif;
    color: var(--cl-text);
}}

.stApp {{ background: var(--cl-bg); }}

/* Hide default Streamlit chrome that makes the app look like a prototype */
#MainMenu, footer {{ visibility: hidden; }}
/* Keep Streamlit's sidebar reopen control accessible when the sidebar is
   collapsed. Hiding the entire toolbar also hides this control on some versions. */
[data-testid="stToolbar"] {{ visibility: visible; height: auto; }}
[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] {{
    visibility: visible !important;
    display: flex !important;
    opacity: 1 !important;
    pointer-events: auto !important;
    z-index: 100000 !important;
}}

.block-container, [data-testid="stMainBlockContainer"] {{
    padding-top: 4.2rem;
    padding-bottom: 3rem;
    max-width: 1240px;
}}

h1, h2, h3, h4 {{
    font-family: 'Plus Jakarta Sans', sans-serif;
    color: var(--cl-navy);
    letter-spacing: -0.01em;
}}
h1 {{ font-weight: 800; }}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, {NAVY} 0%, {NAVY_SOFT} 100%);
}}
[data-testid="stSidebar"] * {{ color: #dfe6f5; }}
[data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,0.12); }}
[data-testid="stSidebar"] .stButton > button {{
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.18);
    color: #fff;
}}
[data-testid="stSidebar"] .stButton > button:hover {{
    background: rgba(255,255,255,0.16);
    border-color: rgba(255,255,255,0.3);
}}

.cl-brand {{
    display: flex; align-items: center; gap: 0.6rem;
    font-size: 1.45rem; font-weight: 800; color: #fff;
    padding: 0.2rem 0 0.6rem 0;
}}
.cl-brand-mark {{
    width: 36px; height: 36px; border-radius: 11px;
    background: linear-gradient(135deg, {TEAL}, #38bdf8);
    display: inline-flex; align-items: center; justify-content: center;
    font-size: 1.15rem;
}}
.cl-user-chip {{
    background: rgba(255,255,255,0.07);
    border-radius: 12px; padding: 0.7rem 0.85rem; margin-bottom: 0.4rem;
}}
.cl-user-chip .n {{ font-weight: 700; color: #fff; }}
.cl-user-chip .c {{ font-size: 0.78rem; color: #9fb0d1; }}

/* ---------- Buttons ---------- */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {{
    border-radius: 10px;
    font-weight: 600;
    border: 1px solid var(--cl-border);
    transition: all 0.15s ease;
}}
.stButton > button:hover, .stFormSubmitButton > button:hover {{
    border-color: var(--cl-teal);
    color: var(--cl-teal-dark);
}}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
.stButton > button[data-testid="stBaseButton-primary"],
.stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"] {{
    background: var(--cl-teal);
    border-color: var(--cl-teal);
    color: #fff;
}}
.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover,
.stButton > button[data-testid="stBaseButton-primary"]:hover,
.stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
    background: var(--cl-teal-dark);
    border-color: var(--cl-teal-dark);
    color: #fff;
}}

/* ---------- Inputs ---------- */
.stTextInput input, .stTextArea textarea, .stNumberInput input {{
    border-radius: 10px;
}}

/* ---------- Tabs (ARIA roles survive Streamlit upgrades) ---------- */
[role="tablist"] {{
    gap: 0.25rem;
    border-bottom: 1px solid var(--cl-border);
}}
button[role="tab"] {{
    font-weight: 600;
}}
button[role="tab"][aria-selected="true"] {{ color: var(--cl-teal-dark); }}

/* ---------- Cards: st.container(key="clcard-N") -> .st-key-clcard-N ---------- */
[class*="st-key-clcard-"] {{
    background: var(--cl-card);
    border: 1px solid var(--cl-border);
    border-radius: 16px;
    padding: 1rem 1.1rem;
    gap: 0.6rem;
    box-shadow: 0 1px 2px rgba(15,27,51,0.04), 0 6px 16px rgba(15,27,51,0.05);
}}

/* ---------- Sidebar navigation buttons ---------- */
[data-testid="stSidebar"] .stButton > button {{
    justify-content: flex-start;
    text-align: left;
}}
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"],
[data-testid="stSidebar"] button[kind="primary"] {{
    background: rgba(14,154,167,0.35);
    border-color: rgba(14,154,167,0.6);
    color: #fff;
}}
[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"],
[data-testid="stSidebar"] button[kind="secondary"] {{
    background: transparent;
    border-color: transparent;
}}

/* ---------- Page header ---------- */
.cl-page-head {{
    background: linear-gradient(120deg, {NAVY} 0%, {NAVY_SOFT} 55%, #134e63 100%);
    color: #fff;
    border-radius: 18px;
    padding: 1.7rem 1.8rem;
    margin-bottom: 1.2rem;
}}
.stApp .cl-page-head h1, .stApp .cl-hero h1 {{
    color: #fff !important;
    margin: 0 !important;
    padding: 0 !important;
    line-height: 1.25 !important;
}}
.stApp .cl-page-head h1 {{ font-size: 1.7rem; }}
.cl-page-head p {{ color: #b9c6e2; margin: 0.3rem 0 0 0; }}

/* ---------- Stat cards ---------- */
.cl-stat {{
    background: var(--cl-card);
    border: 1px solid var(--cl-border);
    border-radius: 16px;
    padding: 1rem 1.1rem;
    box-shadow: 0 1px 2px rgba(15,27,51,0.04);
    height: 100%;
}}
.cl-stat .icon {{ font-size: 1.3rem; }}
.cl-stat .value {{
    font-size: 1.85rem; font-weight: 800; color: var(--cl-navy);
    line-height: 1.1; margin-top: 0.25rem;
}}
.cl-stat .label {{ color: var(--cl-muted); font-size: 0.84rem; font-weight: 500; }}

/* ---------- Badges ---------- */
.cl-badge {{
    display: inline-block;
    padding: 0.18rem 0.65rem;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 700;
    white-space: nowrap;
}}
.cl-chip {{
    display: inline-block;
    padding: 0.16rem 0.6rem;
    border-radius: 8px;
    font-size: 0.74rem;
    font-weight: 600;
    background: #eef2f8;
    color: #3c4a68;
    margin-right: 0.25rem;
}}
.cl-chip.lend {{ background: #dcecfd; color: #1456a6; }}
.cl-chip.donate {{ background: #fde7f1; color: #a8235f; }}

/* ---------- Product card ---------- */
.cl-thumb {{
    width: 100%;
    aspect-ratio: 4 / 3;
    border-radius: 12px;
    overflow: hidden;
    background: linear-gradient(135deg, #e9eef7, #dbe5f3);
    display: flex; align-items: center; justify-content: center;
}}
.cl-thumb img {{
    width: 100%; height: 100%; object-fit: contain; display: block;
}}
.cl-thumb .ph {{ font-size: 2.6rem; opacity: 0.8; }}
.cl-card-title {{
    font-size: 1.02rem; font-weight: 700; color: var(--cl-navy);
    margin: 0.55rem 0 0.15rem 0;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
    overflow: hidden; min-height: 2.6em; line-height: 1.3;
}}
.cl-meta {{ color: var(--cl-muted); font-size: 0.82rem; margin: 0.1rem 0; }}
.cl-row {{ display: flex; gap: 0.35rem; flex-wrap: wrap; align-items: center; margin: 0.35rem 0; }}

/* ---------- Detail view ---------- */
.cl-detail-img {{
    width: 100%; aspect-ratio: 4 / 3; border-radius: 16px; overflow: hidden;
    background: linear-gradient(135deg, #e9eef7, #dbe5f3);
    display: flex; align-items: center; justify-content: center;
}}
.cl-detail-img img {{ width: 100%; height: 100%; object-fit: contain; }}
.cl-detail-img .ph {{ font-size: 4rem; }}
.cl-kv {{
    display: grid; grid-template-columns: 120px 1fr; gap: 0.35rem 0.8rem;
    font-size: 0.92rem; margin: 0.6rem 0;
}}
.cl-kv .k {{ color: var(--cl-muted); font-weight: 600; }}

/* ---------- Notifications ---------- */
.cl-notif {{
    display: flex; gap: 0.9rem; align-items: flex-start;
    padding: 0.2rem 0;
}}
.cl-notif .ico {{
    width: 40px; height: 40px; border-radius: 12px; flex: 0 0 40px;
    display: flex; align-items: center; justify-content: center;
    background: #eef2f8; font-size: 1.2rem;
}}
.cl-notif.unread .ico {{ background: #d9f2f4; }}
.cl-notif .t {{ font-weight: 700; color: var(--cl-navy); }}
.cl-notif .m {{ color: #3c4a68; font-size: 0.92rem; }}
.cl-notif .ts {{ color: var(--cl-muted); font-size: 0.78rem; margin-top: 0.15rem; }}
.cl-dot {{
    display: inline-block; width: 8px; height: 8px; border-radius: 50%;
    background: var(--cl-teal); margin-right: 0.4rem;
}}

/* ---------- Profile ---------- */
.cl-avatar {{
    width: 78px; height: 78px; border-radius: 50%;
    background: linear-gradient(135deg, {TEAL}, #38bdf8);
    color: #fff; font-size: 2rem; font-weight: 800;
    display: flex; align-items: center; justify-content: center;
}}

/* ---------- Auth hero ---------- */
.cl-hero {{
    background: linear-gradient(135deg, {NAVY} 0%, {NAVY_SOFT} 50%, #134e63 100%);
    color: #fff; border-radius: 22px; padding: 2.2rem 2rem; height: 100%;
}}
.stApp .cl-hero h1 {{ font-size: 2.3rem; margin: 0.4rem 0 0.6rem 0 !important; }}
.cl-hero p {{ color: #c3cfe8; font-size: 1rem; }}
.cl-hero ul {{ list-style: none; padding: 0; margin: 1.2rem 0 0 0; }}
.cl-hero li {{ padding: 0.35rem 0; color: #e4ebf8; }}

/* ---------- Responsive ---------- */
@media (max-width: 900px) {{
    .block-container {{ padding-left: 1rem; padding-right: 1rem; }}
    .stApp .cl-page-head h1 {{ font-size: 1.35rem; }}
    .cl-stat .value {{ font-size: 1.45rem; }}
    .cl-kv {{ grid-template-columns: 100px 1fr; }}
}}
@media (max-width: 640px) {{
    .stApp .cl-hero h1 {{ font-size: 1.7rem; }}
    .cl-hero {{ padding: 1.4rem 1.2rem; }}
}}
</style>
"""


def inject_theme():
    """Inject the global CampusLoop stylesheet. Safe to call every run."""
    st.session_state["_card_seq"] = 0   # keep card keys stable across reruns
    st.markdown(_THEME_CSS, unsafe_allow_html=True)



def _streamlit_version():
    parts = []
    for piece in st.__version__.split(".")[:2]:
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


_USE_WIDTH_STRETCH = _streamlit_version() >= (1, 52)


def stretch():
    """Full-width kwargs that work on old and new Streamlit versions.

    Newer releases deprecate ``use_container_width`` in favour of
    ``width="stretch"``; older ones only know ``use_container_width``.
    """
    if _USE_WIDTH_STRETCH:
        return {"width": "stretch"}
    return {"use_container_width": True}

# --------------------------------------------------
# SMALL HELPERS
# --------------------------------------------------

def esc(value):
    """HTML-escape any value for safe inclusion in unsafe_allow_html output."""
    return escape(str(value if value is not None else ""))


def thumbnail_url(image_url, width=720, height=540):
    """Cloudinary resize that fits inside width x height without cropping.

    Non-Cloudinary URLs pass through untouched.
    """
    if not image_url:
        return None
    if "/upload/" in image_url and "res.cloudinary.com" in image_url:
        return image_url.replace(
            "/upload/",
            f"/upload/c_limit,w_{width},h_{height},q_auto,f_auto/",
            1
        )
    return image_url


def format_timestamp(value, fmt="%d %b %Y, %I:%M %p"):
    if value is not None and hasattr(value, "strftime"):
        return value.strftime(fmt)
    return ""


def time_ago(value):
    """Friendly relative time for Firestore timestamps; '' if unknown."""
    if value is None or not hasattr(value, "timestamp"):
        return ""
    moment = value
    if getattr(moment, "tzinfo", None) is None:
        moment = moment.replace(tzinfo=timezone.utc)
    seconds = int((datetime.now(timezone.utc) - moment).total_seconds())
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        return f"{seconds // 3600} h ago"
    if seconds < 7 * 86400:
        return f"{seconds // 86400} d ago"
    return moment.strftime("%d %b %Y")


def timestamp_key(value):
    """Sort key for Firestore timestamps (missing values sort last)."""
    if value is not None and hasattr(value, "timestamp"):
        try:
            return value.timestamp()
        except Exception:
            return 0
    return 0


# --------------------------------------------------
# COMPONENTS
# --------------------------------------------------

def status_badge(status):
    background, colour = STATUS_STYLES.get(status, ("#eceff4", "#58627a"))
    return (
        f'<span class="cl-badge" style="background:{background};'
        f'color:{colour}">{esc(status)}</span>'
    )


def type_chip(listing_type):
    css = "donate" if listing_type == "Donate" else "lend"
    label = "🎁 Donate" if listing_type == "Donate" else "🔁 Lend"
    return f'<span class="cl-chip {css}">{label}</span>'


def page_header(title, subtitle=""):
    sub = f"<p>{esc(subtitle)}</p>" if subtitle else ""
    st.markdown(
        f'<div class="cl-page-head"><h1>{esc(title)}</h1>{sub}</div>',
        unsafe_allow_html=True
    )


def stat_card(icon, value, label):
    return (
        f'<div class="cl-stat"><div class="icon">{icon}</div>'
        f'<div class="value">{esc(value)}</div>'
        f'<div class="label">{esc(label)}</div></div>'
    )


def stat_row(items):
    """Render a responsive row of stat cards: items = [(icon, value, label)]."""
    columns = st.columns(len(items))
    for column, (icon, value, label) in zip(columns, items):
        column.markdown(stat_card(icon, value, label), unsafe_allow_html=True)


def card_container():
    """A container styled as a card.

    Uses a keyed container so the stylesheet can target ``.st-key-clcard-N``
    (stable across Streamlit versions). Falls back to a plain bordered
    container on releases without ``st.container(key=...)``.
    """
    number = st.session_state.get("_card_seq", 0) + 1
    st.session_state["_card_seq"] = number
    try:
        return st.container(key=f"clcard-{number}")
    except TypeError:
        return st.container(border=True)


def pill_select(label, options, key, format_func=None):
    """Single-select pill navigation that always has a value.

    Uses native ``st.pills`` / ``st.segmented_control`` when available and a
    horizontal radio otherwise. Clicking the active pill (which would
    deselect it) is undone so a section is always shown.
    """
    prev_key = f"_prev_{key}"

    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]

    def _keep_selection():
        if st.session_state.get(key) is None:
            st.session_state[key] = st.session_state.get(prev_key, options[0])

    native = getattr(st, "pills", None) or getattr(st, "segmented_control", None)

    if native is not None:
        kwargs = dict(
            key=key,
            label_visibility="collapsed",
            on_change=_keep_selection,
        )
        if format_func:
            kwargs["format_func"] = format_func
        try:
            value = native(label, options, required=True, **kwargs)
        except TypeError:               # older Streamlit: no `required`
            value = native(label, options, **kwargs)
    else:
        value = st.radio(
            label, options, key=key, horizontal=True,
            label_visibility="collapsed", format_func=format_func or str,
        )

    if value is None:
        value = st.session_state.get(prev_key, options[0])

    st.session_state[prev_key] = value
    return value


def image_block(image_url, category="Other", css_class="cl-thumb",
                width=720, height=540):
    """Fixed-ratio image area; falls back to a category icon placeholder."""
    url = thumbnail_url(image_url, width, height)
    if url:
        inner = f'<img src="{esc(url)}" alt="resource image" loading="lazy"/>'
    else:
        icon = CATEGORY_ICONS.get(category, "📦")
        inner = f'<span class="ph">{icon}</span>'
    return f'<div class="{css_class}">{inner}</div>'


def empty_state(icon, title, message=""):
    st.markdown(
        f"""
        <div style="text-align:center;padding:2.2rem 1rem;color:{MUTED};
                    background:#fff;border:1px dashed {BORDER};
                    border-radius:16px;">
            <div style="font-size:2.4rem">{icon}</div>
            <div style="font-weight:700;color:{NAVY};margin-top:0.3rem">
                {esc(title)}</div>
            <div style="font-size:0.9rem">{esc(message)}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


def go_to(page_name):
    """Request navigation to a sidebar page on the next run."""
    st.session_state["nav_target"] = page_name


# --------------------------------------------------
# FLASH MESSAGES (survive st.rerun)
# --------------------------------------------------

def flash(message, kind="success"):
    """Queue a message to display after the next rerun."""
    st.session_state.setdefault("_flash", []).append((kind, message))


def show_flash():
    """Display and clear any queued flash messages."""
    for kind, message in st.session_state.pop("_flash", []):
        if kind == "error":
            st.error(message)
        elif kind == "warning":
            st.warning(message)
        elif kind == "info":
            st.info(message)
        else:
            st.success(message)


def request_header(title, status, role_label="", extra_badges=""):
    """Title row for a borrowing/donation request card."""
    role = (
        f'<span class="cl-chip">{esc(role_label)}</span>' if role_label else ""
    )
    return (
        '<div style="display:flex;justify-content:space-between;'
        'align-items:flex-start;gap:0.6rem;flex-wrap:wrap">'
        f'<div class="cl-card-title" style="margin:0;min-height:0">{esc(title)}</div>'
        f'<div class="cl-row" style="margin:0">{role}{extra_badges}'
        f'{status_badge(status)}</div></div>'
    )
