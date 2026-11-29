"""Student dashboard: welcome banner, quick stats, shortcuts and recent activity.

Read-only. All queries use a single equality filter, which Firestore serves
without a composite index. Navigation buttons only set session-state keys
(page + section) through callbacks, so they never touch business logic.
"""

import streamlit as st

from config.firebase_config import db
from modules import ui
from modules.notifications import get_notifications

ACTIVE_BORROW = ("Pending", "Approved", "Return Requested")
ACTIVE_DONATION = ("Pending", "Approved")


# --------------------------------------------------
# NAVIGATION CALLBACKS
# --------------------------------------------------

def _go(page, **state):
    """Button callback: switch sidebar page and optional page state."""
    st.session_state["nav_page"] = page
    # Deep links arrive "already on the page" so app.py doesn't clear the
    # section/detail state we are about to set.
    st.session_state["_last_page"] = page
    for key, value in state.items():
        st.session_state[key] = value


def _open_resource(resource_id):
    _go("Resources", res_section="Marketplace", mp_selected=resource_id)


# --------------------------------------------------
# DATA
# --------------------------------------------------

def _where(collection, field, value):
    documents = db.collection(collection).where(field, "==", value).stream()
    return [{**doc.to_dict(), "id": doc.id} for doc in documents]


def _newest(records, field="created_at"):
    return sorted(
        records,
        key=lambda r: ui.timestamp_key(r.get(field)),
        reverse=True
    )


# --------------------------------------------------
# SECTIONS
# --------------------------------------------------

def _hero(user):
    first_name = (user.get("name") or "Student").split()[0]
    st.markdown(
        f"""
        <div class="cl-page-head" style="padding:1.8rem 1.8rem">
            <h1>Welcome back, {ui.esc(first_name)} 👋</h1>
            <p>{ui.esc(user.get("name", ""))} · 📍 {ui.esc(user.get("campus", ""))}</p>
            <p style="margin-top:0.6rem">
                Share what you don't need, find what you do — across every CHRIST campus.
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )


def _quick_actions():
    st.markdown("#### Quick actions")
    columns = st.columns(5)

    actions = [
        ("🔍 Explore Resources", "dash_explore", "Resources",
         {"res_section": "Marketplace"}, "primary"),
        ("🔁 Lend a Resource", "dash_lend", "Resources",
         {"res_section": "Add a Listing", "add_listing_type": "Lend"}, "secondary"),
        ("🎁 Donate a Resource", "dash_donate", "Resources",
         {"res_section": "Add a Listing", "add_listing_type": "Donate"}, "secondary"),
        ("📚 My Borrowings", "dash_borrowings", "Borrowings",
         {"bw_section": "My Requests"}, "secondary"),
        ("🤝 My Donations", "dash_donations", "Donations",
         {"dn_section": "My Requests"}, "secondary"),
    ]

    for column, (label, key, page, state, kind) in zip(columns, actions):
        with column:
            st.button(
                label,
                key=key,
                type=kind,
                **ui.stretch(),
                on_click=_go,
                args=(page,),
                kwargs=state
            )


def _mini_row(resource, button_key=None):
    category = resource.get("category", "Other")
    html = (
        '<div style="display:flex;gap:0.75rem;align-items:center;padding:0.3rem 0">'
        '<div style="width:56px;flex:0 0 56px">'
        + ui.image_block(resource.get("image_url"), category, width=160, height=120)
        + "</div><div style='min-width:0'>"
        f'<div style="font-weight:700;color:{ui.NAVY};overflow:hidden;'
        f'text-overflow:ellipsis;white-space:nowrap">{ui.esc(resource.get("title", "Untitled"))}</div>'
        f'<div class="cl-meta">{ui.esc(category)} · {ui.esc(resource.get("campus", ""))}</div>'
        f'<div class="cl-row" style="margin:0.15rem 0 0 0">'
        f'{ui.type_chip(resource.get("listing_type", "Lend"))}'
        f'{ui.status_badge(resource.get("status", "Available"))}</div>'
        "</div></div>"
    )
    return html


def show_dashboard_home(user):
    """Render the student dashboard."""

    ui.show_flash()
    _hero(user)

    try:
        available = [
            r for r in _where("resources", "status", "Available")
            if r.get("owner_uid") != user["uid"]
        ]
        my_listings = [
            r for r in _where("resources", "owner_uid", user["uid"])
            if r.get("status") != "Removed"
        ]
        my_borrowings = [
            r for r in _where("borrowing_requests", "borrower_uid", user["uid"])
            if r.get("status") in ACTIVE_BORROW
        ]
        my_donations = [
            r for r in _where("donation_requests", "claimant_uid", user["uid"])
            if r.get("status") in ACTIVE_DONATION
        ]
        to_review = (
            sum(1 for r in _where("borrowing_requests", "owner_uid", user["uid"])
                if r.get("status") in ("Pending", "Return Requested"))
            + sum(1 for r in _where("donation_requests", "donor_uid", user["uid"])
                  if r.get("status") == "Pending")
        )
        notifications = get_notifications(user["uid"])
    except Exception as error:
        st.error(f"Unable to load your dashboard: {error}")
        return

    unread = sum(1 for n in notifications if not n.get("read", False))

    ui.stat_row([
        ("🛍️", len(available), "Resources available"),
        ("📦", len(my_listings), "My active listings"),
        ("📚", len(my_borrowings), "My borrowing requests"),
        ("🎁", len(my_donations), "My donation requests"),
        ("⏳", to_review, "Requests awaiting you"),
    ])

    st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
    _quick_actions()
    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    left, right = st.columns(2, gap="large")

    # ---- Fresh on the marketplace ----
    with left:
        st.markdown("#### Fresh on the marketplace")
        latest = _newest(available)[:4]

        if not latest:
            ui.empty_state("🛍️", "Nothing listed yet", "Be the first to share something.")
        else:
            for resource in latest:
                with ui.card_container():
                    info, action = st.columns([4, 1.4])
                    with info:
                        st.markdown(_mini_row(resource), unsafe_allow_html=True)
                    with action:
                        st.button(
                            "View",
                            key=f"dash_view_{resource['id']}",
                            **ui.stretch(),
                            on_click=_open_resource,
                            args=(resource["id"],)
                        )

    # ---- Recent notifications ----
    with right:
        header, link = st.columns([3, 1.4])
        with header:
            label = f"Recent notifications ({unread} unread)" if unread else "Recent notifications"
            st.markdown(f"#### {label}")
        with link:
            st.button(
                "See all",
                key="dash_notifs",
                **ui.stretch(),
                on_click=_go,
                args=("Notifications",)
            )

        if not notifications:
            ui.empty_state("🔕", "No notifications yet")
        else:
            for notification in notifications[:4]:
                icon = ui.NOTIFICATION_ICONS.get(notification.get("type"), "🔔")
                is_unread = not notification.get("read", False)
                dot = '<span class="cl-dot"></span>' if is_unread else ""
                with ui.card_container():
                    st.markdown(
                        f'<div class="cl-notif {"unread" if is_unread else "read"}">'
                        f'<div class="ico">{icon}</div><div>'
                        f'<div class="t">{dot}{ui.esc(notification.get("title", ""))}</div>'
                        f'<div class="m">{ui.esc(notification.get("message", ""))}</div>'
                        f'<div class="ts">{ui.esc(ui.time_ago(notification.get("created_at")))}</div>'
                        "</div></div>",
                        unsafe_allow_html=True
                    )

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    left, right = st.columns(2, gap="large")

    # ---- My active listings ----
    with left:
        st.markdown("#### My active listings")
        mine = _newest(my_listings)[:4]
        if not mine:
            ui.empty_state("📦", "You have no active listings", "Lend or donate something today.")
        else:
            for resource in mine:
                with ui.card_container():
                    st.markdown(_mini_row(resource), unsafe_allow_html=True)
            st.button(
                "Manage my listings",
                key="dash_manage_listings",
                on_click=_go,
                args=("Resources",),
                kwargs={"res_section": "My Listings"}
            )

    # ---- My requests ----
    with right:
        st.markdown("#### My open requests")
        rows = (
            [("Borrow", r) for r in my_borrowings]
            + [("Donation", r) for r in my_donations]
        )
        rows.sort(
            key=lambda item: ui.timestamp_key(item[1].get("created_at")),
            reverse=True
        )

        if not rows:
            ui.empty_state("📭", "No open requests", "Requests you send will show up here.")
        else:
            for kind, request in rows[:4]:
                owner = (
                    request.get("owner_name", "")
                    if kind == "Borrow"
                    else request.get("donor_name", "")
                )
                with ui.card_container():
                    st.markdown(
                        ui.request_header(
                            request.get("resource_title", "Resource"),
                            request.get("status", ""),
                            role_label="Borrow" if kind == "Borrow" else "Donation"
                        )
                        + f'<div class="cl-meta">👤 {ui.esc(owner)}</div>',
                        unsafe_allow_html=True
                    )
            b_col, d_col = st.columns(2)
            with b_col:
                st.button(
                    "My borrowings",
                    key="dash_to_borrowings",
                    **ui.stretch(),
                    on_click=_go,
                    args=("Borrowings",),
                    kwargs={"bw_section": "My Requests"}
                )
            with d_col:
                st.button(
                    "My donations",
                    key="dash_to_donations",
                    **ui.stretch(),
                    on_click=_go,
                    args=("Donations",),
                    kwargs={"dn_section": "My Requests"}
                )
