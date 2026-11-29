
import pandas as pd
import streamlit as st

from firebase_admin import firestore as admin_firestore
from config.firebase_config import db

from modules import ui
from modules.analytics import show_analytics

# --------------------------------------------------
# ADMIN ACCESS CONTROL
# --------------------------------------------------

def check_admin(user):

    if user.get("role") != "admin":
        st.error("Access denied. Administrator privileges are required.")
        return False

    return True


# --------------------------------------------------
# FETCH DATABASE RECORDS
# --------------------------------------------------

def get_collection_records(collection_name):

    documents = db.collection(collection_name).stream()

    records = []

    for document in documents:
        record = document.to_dict()
        record["id"] = document.id
        records.append(record)

    return records


# --------------------------------------------------
# ADMIN RESOURCE REMOVAL (SOFT DELETE)
# --------------------------------------------------

def remove_resource(resource_id, admin_user):

    resource_ref = db.collection("resources").document(resource_id)
    resource_doc = resource_ref.get()

    if not resource_doc.exists:
        raise ValueError("Resource not found.")

    resource = resource_doc.to_dict()

    if resource.get("status") in ["Borrowed", "Reserved"]:
        raise ValueError(
            "This resource has an active borrowing or donation transaction. "
            "It cannot be removed right now."
        )

    if resource.get("status") == "Removed":
        raise ValueError("This resource has already been removed.")

    resource_ref.update({
        "status": "Removed",
        "removed_at": admin_firestore.SERVER_TIMESTAMP,
        "removed_by": admin_user["uid"]
    })


# ==================================================
# UI LAYER (presentation only; logic above is unchanged)
# ==================================================

ADMIN_SECTIONS = [
    "Dashboard", "Students", "Resources",
    "Borrowings", "Donations", "Analytics"
]
RESOURCE_PAGE_SIZE = 15


def _spacer(rem=0.8):
    st.markdown(
        f"<div style='height:{rem}rem'></div>", unsafe_allow_html=True
    )


def _table(frame):
    st.dataframe(frame, **ui.stretch(), hide_index=True)


def _newest(records, field="created_at"):
    return sorted(
        records,
        key=lambda r: ui.timestamp_key(r.get(field)),
        reverse=True
    )


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------

def show_admin_dashboard():

    users = get_collection_records("users")
    resources = get_collection_records("resources")
    borrowings = get_collection_records("borrowing_requests")
    donations = get_collection_records("donation_requests")

    st.subheader("Platform Overview")

    ui.stat_row([
        ("🎓", len(users), "Registered students"),
        ("📦", len(resources), "Total resources"),
        ("📚", len(borrowings), "Borrowing requests"),
        ("🎁", len(donations), "Donation requests"),
    ])

    _spacer()
    st.subheader("Resource Status")

    def count(status):
        return sum(1 for r in resources if r.get("status") == status)

    ui.stat_row([
        ("🟢", count("Available"), "Available"),
        ("📤", count("Borrowed"), "Borrowed"),
        ("🔒", count("Reserved"), "Reserved"),
        ("🎉", count("Claimed"), "Claimed"),
        ("⏸️", count("Unavailable"), "Unavailable"),
        ("🗑️", count("Removed"), "Removed"),
    ])

    _spacer()
    st.subheader("Pending Requests")

    pending_borrowings = sum(
        1 for r in borrowings if r.get("status") == "Pending"
    )
    pending_donations = sum(
        1 for r in donations if r.get("status") == "Pending"
    )

    ui.stat_row([
        ("⏳", pending_borrowings, "Pending borrowing requests"),
        ("⏳", pending_donations, "Pending donation requests"),
    ])

    _spacer()
    st.subheader("Campus-wise Statistics")

    campuses = sorted(set(
        [u.get("campus", "Not specified") for u in users]
        + [r.get("campus", "Not specified") for r in resources]
    ))

    if campuses:
        frame = pd.DataFrame({
            "Campus": campuses,
            "Students": [
                sum(1 for u in users
                    if u.get("campus", "Not specified") == c)
                for c in campuses
            ],
            "Resources": [
                sum(1 for r in resources
                    if r.get("campus", "Not specified") == c)
                for c in campuses
            ],
            "Available": [
                sum(1 for r in resources
                    if r.get("campus", "Not specified") == c
                    and r.get("status") == "Available")
                for c in campuses
            ],
        })
        _table(frame)
    else:
        st.info("No campus data yet.")


# --------------------------------------------------
# USER MANAGEMENT
# --------------------------------------------------

def show_user_management():

    st.subheader("Registered Students")

    users = get_collection_records("users")

    if not users:
        st.info("No registered students found.")
        return

    left, right = st.columns([3, 2])

    with left:
        search = st.text_input(
            "Search students",
            placeholder="🔍  Search by name or email...",
            key="admin_user_search"
        )

    campus_options = sorted(set(
        user.get("campus", "Not specified") for user in users
    ))

    with right:
        campus_filter = st.selectbox(
            "Filter by campus",
            ["All Campuses"] + campus_options,
            key="admin_user_campus"
        )

    filtered = []

    for user in users:

        if campus_filter != "All Campuses":
            if user.get("campus", "Not specified") != campus_filter:
                continue

        if search:
            searchable = (
                user.get("name", "") + " " +
                user.get("email", "")
            ).lower()

            if search.lower() not in searchable:
                continue

        filtered.append(user)

    st.caption(f"{len(filtered)} students found")

    if not filtered:
        ui.empty_state("🎓", "No students match your filters")
        return

    _table(pd.DataFrame([
        {
            "Name": u.get("name", "Student"),
            "Email": u.get("email", ""),
            "Campus": u.get("campus", ""),
            "Role": u.get("role", "student").title(),
            "Joined": ui.format_timestamp(u.get("created_at"), "%d %b %Y"),
        }
        for u in _newest(filtered)
    ]))


# --------------------------------------------------
# RESOURCE MODERATION
# --------------------------------------------------

def show_resource_management(admin_user):

    st.subheader("Resource Moderation")

    resources = get_collection_records("resources")

    if not resources:
        st.info("No resources found.")
        return

    left, right = st.columns([2, 3])

    with left:
        status_filter = st.selectbox(
            "Filter by status",
            [
                "All",
                "Available",
                "Borrowed",
                "Reserved",
                "Claimed",
                "Unavailable",
                "Removed"
            ],
            key="admin_resource_status"
        )

    with right:
        search = st.text_input(
            "Search resources",
            placeholder="🔍  Search by title or owner...",
            key="admin_resource_search"
        )

    filtered = []

    for resource in resources:

        if status_filter != "All":
            if resource.get("status") != status_filter:
                continue

        if search:
            searchable = (
                resource.get("title", "") + " " +
                resource.get("owner_name", "")
            ).lower()

            if search.lower() not in searchable:
                continue

        filtered.append(resource)

    filtered = _newest(filtered)

    st.caption(f"{len(filtered)} resources found")

    limit = st.session_state.setdefault("admin_resource_limit", RESOURCE_PAGE_SIZE)

    for resource in filtered[:limit]:

        status = resource.get("status", "")
        category = resource.get("category", "Other")

        with ui.card_container():
            image_col, info_col, action_col = st.columns([1, 4, 1.6], gap="medium")

            with image_col:
                st.markdown(
                    ui.image_block(
                        resource.get("image_url"), category,
                        width=240, height=180
                    ),
                    unsafe_allow_html=True
                )

            with info_col:
                st.markdown(
                    f'<div class="cl-card-title" style="margin:0;min-height:0">'
                    f'{ui.esc(resource.get("title", "Untitled Resource"))}</div>'
                    '<div class="cl-row">'
                    + ui.type_chip(resource.get("listing_type", "Lend"))
                    + ui.status_badge(status)
                    + "</div>"
                    f'<div class="cl-meta">👤 {ui.esc(resource.get("owner_name", ""))}'
                    f' · ✉️ {ui.esc(resource.get("owner_email", ""))}</div>'
                    f'<div class="cl-meta">📍 {ui.esc(resource.get("campus", ""))}'
                    f' · {ui.esc(category)} · {ui.esc(resource.get("condition", ""))}</div>',
                    unsafe_allow_html=True
                )

                with st.expander("View resource details"):
                    st.write(resource.get("description", ""))

            with action_col:
                if status not in ["Borrowed", "Reserved", "Removed"]:

                    if st.button(
                        "Remove Listing",
                        key=f"admin_remove_{resource['id']}",
                        **ui.stretch()
                    ):

                        try:
                            remove_resource(resource["id"], admin_user)
                            ui.flash("Resource listing removed.")
                            st.rerun()

                        except Exception as error:
                            if type(error).__name__ in ("RerunException", "StopException"):
                                raise
                            st.error(str(error))

    if len(filtered) > limit:
        if st.button(
            f"Show more ({len(filtered) - limit} left)",
            key="admin_resource_more"
        ):
            st.session_state["admin_resource_limit"] = limit + RESOURCE_PAGE_SIZE
            st.rerun()


# --------------------------------------------------
# BORROWING REQUEST MONITORING
# --------------------------------------------------

def show_borrowing_management():

    st.subheader("Borrowing Records")

    requests = get_collection_records("borrowing_requests")

    if not requests:
        st.info("No borrowing records found.")
        return

    status_options = sorted(set(
        request.get("status", "Unknown") for request in requests
    ))

    status_filter = st.selectbox(
        "Filter by status",
        ["All"] + status_options,
        key="admin_borrowing_status"
    )

    rows = [
        r for r in _newest(requests)
        if status_filter == "All" or r.get("status") == status_filter
    ]

    st.caption(f"{len(rows)} records found")

    _table(pd.DataFrame([
        {
            "Resource": r.get("resource_title", ""),
            "Borrower": r.get("borrower_name", ""),
            "Borrower email": r.get("borrower_email", ""),
            "Owner": r.get("owner_name", ""),
            "Days": r.get("requested_days", ""),
            "Status": r.get("status", ""),
            "Requested": ui.format_timestamp(r.get("created_at")),
            "Request ID": r.get("id", ""),
        }
        for r in rows
    ]))


# --------------------------------------------------
# DONATION REQUEST MONITORING
# --------------------------------------------------

def show_donation_management():

    st.subheader("Donation Records")

    requests = get_collection_records("donation_requests")

    if not requests:
        st.info("No donation records found.")
        return

    status_options = sorted(set(
        request.get("status", "Unknown") for request in requests
    ))

    status_filter = st.selectbox(
        "Filter by status",
        ["All"] + status_options,
        key="admin_donation_status"
    )

    rows = [
        r for r in _newest(requests)
        if status_filter == "All" or r.get("status") == status_filter
    ]

    st.caption(f"{len(rows)} records found")

    _table(pd.DataFrame([
        {
            "Resource": r.get("resource_title", ""),
            "Claimant": r.get("claimant_name", ""),
            "Claimant email": r.get("claimant_email", ""),
            "Donor": r.get("donor_name", ""),
            "Status": r.get("status", ""),
            "Requested": ui.format_timestamp(r.get("created_at")),
            "Request ID": r.get("id", ""),
        }
        for r in rows
    ]))


# --------------------------------------------------
# MAIN ADMIN PAGE
# --------------------------------------------------

def show_admin(user):

    if not check_admin(user):
        return

    ui.page_header(
        "Administration",
        "Manage and monitor the CampusLoop platform."
    )
    ui.show_flash()

    section = ui.pill_select(
        "Admin section",
        ADMIN_SECTIONS,
        key="admin_section"
    )

    try:

        if section == "Dashboard":
            show_admin_dashboard()

        elif section == "Students":
            show_user_management()

        elif section == "Resources":
            show_resource_management(user)

        elif section == "Borrowings":
            show_borrowing_management()

        elif section == "Donations":
            show_donation_management()

        else:
            show_analytics(user)

    except Exception as error:
        if type(error).__name__ in ("RerunException", "StopException"):
            raise
        st.error(f"Unable to load admin data: {error}")
