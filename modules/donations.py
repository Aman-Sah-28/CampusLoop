
import streamlit as st
from firebase_admin import firestore as admin_firestore
from google.cloud import firestore as google_firestore

from config.firebase_config import db
from modules import ui

from modules.notifications import create_notification


# --------------------------------------------------
# CREATE A DONATION CLAIM REQUEST
# --------------------------------------------------


def create_donation_request(user, resource_id, message):

    resource_ref = db.collection("resources").document(resource_id)

    request_id = f"{resource_id}_{user['uid']}"
    request_ref = db.collection("donation_requests").document(request_id)

    transaction = db.transaction()

    @google_firestore.transactional
    def create_transaction(transaction):

        resource_doc = resource_ref.get(transaction=transaction)
        request_doc = request_ref.get(transaction=transaction)

        if not resource_doc.exists:
            raise ValueError("Donation resource not found.")

        resource = resource_doc.to_dict()

        if resource.get("listing_type") != "Donate":
            raise ValueError("This resource is not a donation.")

        if resource.get("status") != "Available":
            raise ValueError("This donation is no longer available.")

        if resource.get("owner_uid") == user["uid"]:
            raise ValueError("You cannot claim your own donation.")

        if request_doc.exists:
            previous_status = request_doc.to_dict().get("status")

            if previous_status in ["Pending", "Approved"]:
                raise ValueError(
                    "You already have an active request for this donation."
                )

        request_data = {
            "resource_id": resource_id,
            "resource_title": resource.get("title", ""),
            "donor_uid": resource.get("owner_uid"),
            "donor_name": resource.get("owner_name", ""),
            "donor_email": resource.get("owner_email", ""),
            "claimant_uid": user["uid"],
            "claimant_name": user["name"],
            "claimant_email": user["email"],
            "message": message.strip(),
            "status": "Pending",
            "created_at": admin_firestore.SERVER_TIMESTAMP,
            "updated_at": admin_firestore.SERVER_TIMESTAMP
        }

        transaction.set(request_ref, request_data)

    create_transaction(transaction)

    request = request_ref.get().to_dict()

    create_notification(
        request.get("donor_uid"),
        "New Donation Request",
        f"{user['name']} has requested your donation: {request.get('resource_title')}.",
        "donation_new",
        request_id
    )


# --------------------------------------------------
# DONOR APPROVES OR REJECTS A REQUEST
# --------------------------------------------------


def update_donation_request(request_id, user, action):

    request_ref = (
        db.collection("donation_requests").document(request_id)
    )

    transaction = db.transaction()

    @google_firestore.transactional
    def update_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Donation request not found.")

        request = request_doc.to_dict()

        if request.get("donor_uid") != user["uid"]:
            raise PermissionError(
                "Only the donor can manage this request."
            )

        if request.get("status") != "Pending":
            raise ValueError("This request has already been processed.")

        if action == "approve":

            resource_ref = (
                db.collection("resources")
                .document(request["resource_id"])
            )

            resource_doc = resource_ref.get(transaction=transaction)

            if not resource_doc.exists:
                raise ValueError("Donation resource not found.")

            resource = resource_doc.to_dict()

            if resource.get("status") != "Available":
                raise ValueError(
                    "This donation has already been reserved or claimed."
                )

            transaction.update(resource_ref, {
                "status": "Reserved",
                "current_claimant_uid": request["claimant_uid"],
                "current_donation_request_id": request_id,
                "reserved_at": admin_firestore.SERVER_TIMESTAMP
            })

            transaction.update(request_ref, {
                "status": "Approved",
                "approved_at": admin_firestore.SERVER_TIMESTAMP,
                "updated_at": admin_firestore.SERVER_TIMESTAMP
            })

        elif action == "reject":

            transaction.update(request_ref, {
                "status": "Rejected",
                "updated_at": admin_firestore.SERVER_TIMESTAMP
            })

        else:
            raise ValueError("Invalid action.")

    update_transaction(transaction)

    request = request_ref.get().to_dict()

    if action == "approve":

        create_notification(
            request.get("claimant_uid"),
            "Donation Request Approved",
            f"Your request for {request.get('resource_title')} has been approved.",
            "donation_approved",
            request_id
        )

    elif action == "reject":

        create_notification(
            request.get("claimant_uid"),
            "Donation Request Rejected",
            f"Your request for {request.get('resource_title')} was rejected.",
            "donation_rejected",
            request_id
        )


# --------------------------------------------------
# CLAIMANT CONFIRMS RECEIPT
# --------------------------------------------------


def confirm_donation_received(request_id, user):

    request_ref = (
        db.collection("donation_requests").document(request_id)
    )

    transaction = db.transaction()

    @google_firestore.transactional
    def confirm_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Donation request not found.")

        request = request_doc.to_dict()

        if request.get("claimant_uid") != user["uid"]:
            raise PermissionError(
                "Only the student who claimed the donation can confirm receipt."
            )

        if request.get("status") != "Approved":
            raise ValueError(
                "This donation has not been approved yet."
            )

        resource_ref = (
            db.collection("resources")
            .document(request["resource_id"])
        )

        resource_doc = resource_ref.get(transaction=transaction)

        if not resource_doc.exists:
            raise ValueError("Donation resource not found.")

        resource = resource_doc.to_dict()

        if resource.get("current_donation_request_id") != request_id:
            raise ValueError("This donation reservation is no longer active.")

        transaction.update(resource_ref, {
            "status": "Claimed",
            "claimed_at": admin_firestore.SERVER_TIMESTAMP
        })

        transaction.update(request_ref, {
            "status": "Completed",
            "received_at": admin_firestore.SERVER_TIMESTAMP,
            "updated_at": admin_firestore.SERVER_TIMESTAMP
        })

    confirm_transaction(transaction)

    request = request_ref.get().to_dict()

    create_notification(
        request.get("donor_uid"),
        "Donation Completed",
        f"{request.get('claimant_name')} confirmed receiving {request.get('resource_title')}.",
        "donation_completed",
        request_id
    )


# --------------------------------------------------
# CANCEL A PENDING DONATION REQUEST
# --------------------------------------------------


def cancel_donation_request(request_id, user):

    request_ref = (
        db.collection("donation_requests").document(request_id)
    )

    transaction = db.transaction()

    @google_firestore.transactional
    def cancel_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Donation request not found.")

        request = request_doc.to_dict()

        if request.get("claimant_uid") != user["uid"]:
            raise PermissionError(
                "You cannot cancel another student's request."
            )

        if request.get("status") != "Pending":
            raise ValueError("Only pending requests can be cancelled.")

        transaction.update(request_ref, {
            "status": "Cancelled",
            "updated_at": admin_firestore.SERVER_TIMESTAMP
        })

    cancel_transaction(transaction)

    request = request_ref.get().to_dict()

    create_notification(
        request.get("donor_uid"),
        "Donation Request Cancelled",
        f"{request.get('claimant_name')} cancelled the request for {request.get('resource_title')}.",
        "donation_cancelled",
        request_id
    )


# --------------------------------------------------
# FETCH DONATION REQUESTS
# --------------------------------------------------

def get_donation_requests():

    documents = db.collection("donation_requests").stream()

    requests = []

    for document in documents:

        request = document.to_dict()
        request["id"] = document.id

        requests.append(request)

    return requests


# ==================================================
# UI LAYER (presentation only; logic above is unchanged)
# ==================================================

DONATION_SECTIONS = ["Browse", "My Requests", "Requests Received", "History"]
ACTIVE_DONATION_STATUSES = ["Pending", "Approved"]
HISTORY_DONATION_STATUSES = ["Rejected", "Cancelled", "Completed"]


def _donation_requests_where(field, uid):
    documents = (
        db.collection("donation_requests")
        .where(field, "==", uid)
        .stream()
    )
    records = [{**doc.to_dict(), "id": doc.id} for doc in documents]
    records.sort(
        key=lambda r: ui.timestamp_key(r.get("created_at")),
        reverse=True
    )
    return records


def _resource_state_badge(status):
    """Approving reserves the listing; confirming receipt claims it."""
    if status == "Approved":
        return ui.status_badge("Reserved")
    if status == "Completed":
        return ui.status_badge("Claimed")
    return ""


def _act(function, success_message, *args):
    try:
        function(*args)
        ui.flash(success_message)
        st.rerun()
    except Exception as error:
        if type(error).__name__ in ("RerunException", "StopException"):
            raise
        st.error(str(error))


# --------------------------------------------------
# BROWSE
# --------------------------------------------------

def show_available_donations(user):
    from modules.marketplace import render_marketplace

    render_marketplace(
        user,
        prefix="dn",
        forced_type="Donate",
        hide_own=True,
        heading="Available Donations"
    )


# --------------------------------------------------
# STUDENT'S DONATION REQUESTS
# --------------------------------------------------

def show_my_donation_requests(user):

    ui.show_flash()
    st.subheader("My Donation Requests")

    my_requests = [
        r for r in _donation_requests_where("claimant_uid", user["uid"])
        if r.get("status") in ACTIVE_DONATION_STATUSES
    ]

    if not my_requests:
        ui.empty_state(
            "🎁",
            "No active donation requests",
            "Browse available donations to request one. "
            "Finished requests are in History."
        )
        return

    for request in my_requests:

        status = request.get("status", "Pending")

        with ui.card_container():
            st.markdown(
                ui.request_header(
                    request.get("resource_title", "Resource"),
                    status,
                    extra_badges=_resource_state_badge(status)
                )
                + f'<div class="cl-meta">👤 Donor: {ui.esc(request.get("donor_name", ""))}</div>'
                + f'<div class="cl-meta">💬 {ui.esc(request.get("message", ""))}</div>',
                unsafe_allow_html=True
            )

            if status == "Pending":
                if st.button(
                    "Cancel Request",
                    key=f"cancel_donation_{request['id']}"
                ):
                    _act(
                        cancel_donation_request,
                        "Donation request cancelled.",
                        request["id"], user
                    )

            elif status == "Approved":
                st.info(
                    "Your request has been approved. "
                    "Please collect the item from the donor."
                )
                from modules.messages import render_request_chat
                with st.expander("💬 Coordinate collection"):
                    render_request_chat(user, "donation", request["id"], request.get("resource_title"))
                if st.button(
                    "Confirm Receipt",
                    key=f"received_donation_{request['id']}",
                    type="primary"
                ):
                    _act(
                        confirm_donation_received,
                        "Donation receipt confirmed successfully!",
                        request["id"], user
                    )


# --------------------------------------------------
# DONATION REQUESTS RECEIVED BY DONOR
# --------------------------------------------------

def show_received_donation_requests(user):

    ui.show_flash()
    st.subheader("Requests Received")

    received = [
        r for r in _donation_requests_where("donor_uid", user["uid"])
        if r.get("status") in ACTIVE_DONATION_STATUSES
    ]

    if not received:
        ui.empty_state(
            "📥",
            "No active requests to handle",
            "Requests for your donated items will appear here."
        )
        return

    for request in received:

        status = request.get("status", "Pending")

        with ui.card_container():
            st.markdown(
                ui.request_header(
                    request.get("resource_title", "Resource"),
                    status,
                    extra_badges=_resource_state_badge(status)
                )
                + f'<div class="cl-meta">👤 {ui.esc(request.get("claimant_name", ""))}'
                  f' · ✉️ {ui.esc(request.get("claimant_email", ""))}</div>'
                + f'<div class="cl-meta">💬 {ui.esc(request.get("message", ""))}</div>',
                unsafe_allow_html=True
            )

            if status == "Pending":

                col1, col2 = st.columns(2)

                with col1:
                    if st.button(
                        "Approve",
                        key=f"approve_donation_{request['id']}",
                        type="primary",
                        **ui.stretch()
                    ):
                        _act(
                            update_donation_request,
                            "Donation request approved.",
                            request["id"], user, "approve"
                        )

                with col2:
                    if st.button(
                        "Reject",
                        key=f"reject_donation_{request['id']}",
                        **ui.stretch()
                    ):
                        _act(
                            update_donation_request,
                            "Donation request rejected.",
                            request["id"], user, "reject"
                        )

            elif status == "Approved":
                st.info(
                    "The item is reserved. Waiting for the student "
                    "to confirm receipt."
                )
                from modules.messages import render_request_chat
                with st.expander("💬 Coordinate collection"):
                    render_request_chat(user, "donation", request["id"], request.get("resource_title"))


# --------------------------------------------------
# HISTORY
# --------------------------------------------------

def show_donation_history(user):

    st.subheader("Donation History")

    entries = []
    for request in _donation_requests_where("claimant_uid", user["uid"]):
        if request.get("status") in HISTORY_DONATION_STATUSES:
            entries.append(("You requested", request))
    for request in _donation_requests_where("donor_uid", user["uid"]):
        if request.get("status") in HISTORY_DONATION_STATUSES:
            entries.append(("You donated", request))

    entries.sort(
        key=lambda e: ui.timestamp_key(
            e[1].get("updated_at") or e[1].get("created_at")
        ),
        reverse=True
    )

    if not entries:
        ui.empty_state(
            "🕘",
            "No history yet",
            "Completed, rejected and cancelled requests are listed here."
        )
        return

    for role, request in entries:
        if role == "You requested":
            label, other = "Donor", request.get("donor_name", "")
        else:
            label, other = "Requested by", request.get("claimant_name", "")
        status = request.get("status", "")
        when = ui.format_timestamp(
            request.get("updated_at") or request.get("created_at")
        )

        with ui.card_container():
            st.markdown(
                ui.request_header(
                    request.get("resource_title", "Resource"),
                    status,
                    role_label=role,
                    extra_badges=_resource_state_badge(status)
                )
                + f'<div class="cl-meta">👤 {label}: {ui.esc(other)}</div>'
                + (f'<div class="cl-meta">🕒 {ui.esc(when)}</div>' if when else ""),
                unsafe_allow_html=True
            )


# --------------------------------------------------
# MAIN DONATION PAGE
# --------------------------------------------------

def show_donations(user):

    ui.page_header(
        "Donations",
        "Discover donated resources, request items and manage "
        "your donation activity."
    )

    section = ui.pill_select(
        "Section",
        DONATION_SECTIONS,
        key="dn_section"
    )

    if section == "Browse":
        show_available_donations(user)
    elif section == "My Requests":
        show_my_donation_requests(user)
    elif section == "Requests Received":
        show_received_donation_requests(user)
    else:
        show_donation_history(user)
