
import streamlit as st

from modules.donations import show_donations
from modules.authentication import (
    show_auth_page,
    logout_user
)
from modules.resources import show_resources
from modules.borrowings import show_borrowings
from modules.notifications import (
    show_notifications,
    get_notifications
)
from modules.profile import show_profile
from modules.messages import show_messages, unread_count as get_unread_messages
from modules.admin import show_admin
from modules.dashboard import show_dashboard_home
from modules import session, ui

from modules.purchase_management import show_purchase_management
from modules.messages import show_messages


st.set_page_config(
    page_title="CampusLoop",
    page_icon="🔄",
    layout="wide",
    initial_sidebar_state="expanded"
)

PAGE_ICONS = {
    "Dashboard": "🏠",
    "Resources": "🛍️",
    "Borrowings": "📚",
    "Donations": "🎁",
    "Notifications": "🔔",
    "Messages": "💬",
    "My Profile": "👤",
    "Admin": "🛡️",
}


def _set_page(name):
    st.session_state["nav_page"] = name


def logout_and_reset():
    """Clear every piece of session state, then run the existing logout."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]

    # Clear the "stay signed in" cookie and don't auto-restore this session.
    session.forget_login()

    logout_user()


def show_dashboard():

    user = st.session_state.user

    st.sidebar.markdown(
        '<div class="cl-brand"><span class="cl-brand-mark">🔄</span>CampusLoop</div>'
        f'<div class="cl-user-chip"><div class="n">{ui.esc(user["name"])}</div>'
        f'<div class="c">📍 {ui.esc(user["campus"])}</div></div>',
        unsafe_allow_html=True
    )

    try:
        notifications = get_notifications(user["uid"])

        unread_count = sum(
            1 for notification in notifications
            if not notification.get("read", False)
        )

    except Exception:
        unread_count = 0

    navigation = [
        "Dashboard",
        "Resources",
        "Borrowings",
        "Donations",
        "Notifications",
        "Messages",
        "My Profile",
        "Purchases",
    ]

    # Only authorised administrators see this option.
    if user.get("role") == "admin":
        navigation.append("Admin")

    # A stale selection (e.g. Admin without the role) falls back safely.
    if st.session_state.get("nav_page") not in navigation:
        st.session_state["nav_page"] = "Dashboard"

    page = st.session_state["nav_page"]

    def nav_label(name):
        label = f"{PAGE_ICONS.get(name, '')}  {name}"
        if name == "Notifications" and unread_count:
            label += f"  ({unread_count})"
        if name == "Messages" and unread_messages:
            label += f"  ({unread_messages})"
        return label

    try:
        unread_messages = get_unread_messages(user)
    except Exception:
        unread_messages = 0

    for name in navigation:
        st.sidebar.button(
            nav_label(name),
            key=f"nav_{name}",
            type="primary" if name == page else "secondary",
            **ui.stretch(),
            on_click=_set_page,
            args=(name,)
        )

    st.sidebar.divider()

    st.sidebar.button(
        "Logout",
        use_container_width=True,
        on_click=logout_and_reset
    )

    # Leaving a page closes any open resource detail view.
    last_page = st.session_state.get("_last_page")
    if last_page is not None and last_page != page:
        for key in [k for k in st.session_state if k.endswith("_selected")]:
            del st.session_state[key]
    st.session_state["_last_page"] = page

    if page == "Dashboard":
        show_dashboard_home(user)

    elif page == "Resources":
        show_resources(user)

    elif page == "Borrowings":
        show_borrowings(user)

    elif page == "Donations":
        show_donations(user)

    elif page == "Notifications":
        show_notifications(user)

    elif page == "Messages":
        show_messages(user)

    elif page == "My Profile":
        show_profile(user)

    elif page == "Admin":
        show_admin(user)

    elif page == "Purchases":
        show_purchase_management(user)


def main():

    ui.inject_theme()

    # A browser refresh starts a new Streamlit session; restore the login
    # from the signed cookie if there is one.
    session.restore_session()

    if not st.session_state.get("logged_in", False):
        show_auth_page()

    else:
        show_dashboard()

    # Write or clear the cookie (zero-height element, rendered last).
    session.flush_cookie()


if __name__ == "__main__":
    main()
