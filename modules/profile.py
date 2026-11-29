import streamlit as st

from config.firebase_config import db
from modules import ui
from modules.authentication import CAMPUSES


def _count(collection, field, value, exclude_status=None, only_statuses=None):
    """Count documents matching one equality filter (no composite index)."""
    total = 0
    for document in db.collection(collection).where(field, "==", value).stream():
        status = document.to_dict().get("status")
        if exclude_status and status == exclude_status:
            continue
        if only_statuses and status not in only_statuses:
            continue
        total += 1
    return total


def _activity_summary(uid):
    """Activity numbers derived from existing collections; never raises."""
    try:
        return [
            ("📦", _count("resources", "owner_uid", uid, exclude_status="Removed"),
             "Listings"),
            ("📚", _count("borrowing_requests", "borrower_uid", uid),
             "Borrowing requests"),
            ("🎁", _count("donation_requests", "claimant_uid", uid),
             "Donation requests"),
            ("✅", _count("borrowing_requests", "owner_uid", uid,
                          only_statuses=["Returned"]),
             "Items lent & returned"),
        ]
    except Exception:
        return None


def show_profile(user):

    ui.page_header(
        "My Profile",
        "View and manage your CampusLoop account information."
    )
    ui.show_flash()

    user_ref = db.collection("users").document(user["uid"])
    user_doc = user_ref.get()

    if not user_doc.exists:
        st.error("Student profile not found.")
        return

    profile = user_doc.to_dict()

    current_name = profile.get("name", user.get("name", ""))
    current_campus = profile.get("campus", user.get("campus", ""))
    role = profile.get("role", "student")
    initial = (current_name.strip()[:1] or "S").upper()
    member_since = ui.format_timestamp(profile.get("created_at"), "%d %b %Y")

    # ---- Identity card ----
    with ui.card_container():
        avatar_col, info_col = st.columns([1, 6], gap="medium")

        with avatar_col:
            st.markdown(
                f'<div class="cl-avatar">{ui.esc(initial)}</div>',
                unsafe_allow_html=True
            )

        with info_col:
            role_chip = (
                '<span class="cl-badge" style="background:#efe4fb;color:#6b3fa0">Admin</span>'
                if role == "admin"
                else '<span class="cl-badge" style="background:#dcecfd;color:#1456a6">Student</span>'
            )
            st.markdown(
                f'<div style="font-size:1.35rem;font-weight:800;color:{ui.NAVY}">'
                f'{ui.esc(current_name)} {role_chip}</div>'
                f'<div class="cl-meta">✉️ {ui.esc(profile.get("email", user.get("email", "")))}</div>'
                f'<div class="cl-meta">📍 {ui.esc(current_campus)}</div>'
                + (f'<div class="cl-meta">🗓 Member since {ui.esc(member_since)}</div>'
                   if member_since else ""),
                unsafe_allow_html=True
            )

    # ---- Activity summary ----
    summary = _activity_summary(user["uid"])
    if summary:
        st.markdown("#### Activity summary")
        ui.stat_row(summary)

    st.markdown("<div style='height:0.8rem'></div>", unsafe_allow_html=True)

    details_col, edit_col = st.columns(2, gap="large")

    # ---- Account details (read-only) ----
    with details_col:
        st.markdown("#### Account details")

        st.text_input(
            "Student UID",
            value=profile.get("uid", user["uid"]),
            disabled=True
        )

        st.text_input(
            "Email Address",
            value=profile.get("email", user.get("email", "")),
            disabled=True
        )

        st.text_input(
            "Account Role",
            value=role.title(),
            disabled=True
        )

    # ---- Edit profile ----
    with edit_col:
        st.markdown("#### Edit profile")

        if current_campus not in CAMPUSES:
            current_campus = CAMPUSES[0]

        with st.form("update_profile_form"):

            name = st.text_input(
                "Full Name",
                value=current_name,
                max_chars=80
            )

            campus = st.selectbox(
                "Campus",
                CAMPUSES,
                index=CAMPUSES.index(current_campus)
            )

            submitted = st.form_submit_button(
                "Save Changes",
                type="primary",
                **ui.stretch()
            )

            if submitted:

                if not name.strip():
                    st.error("Please enter your full name.")

                else:
                    try:
                        updated_name = name.strip()

                        # Update only the permitted fields.
                        user_ref.update({
                            "name": updated_name,
                            "campus": campus
                        })

                        # Update the current session.
                        st.session_state.user["name"] = updated_name
                        st.session_state.user["campus"] = campus

                        ui.flash("Your profile has been updated!")
                        st.rerun()

                    except Exception as error:
                        if type(error).__name__ in ("RerunException", "StopException"):
                            raise
                        st.error(f"Unable to update profile: {error}")
