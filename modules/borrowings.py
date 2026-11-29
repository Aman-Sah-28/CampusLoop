
import streamlit as st
from datetime import datetime, timedelta, timezone

from firebase_admin import firestore as admin_firestore
from config.firebase_config import db

from modules import ui
from modules.notifications import create_notification


# --------------------------------------------------
# BORROWING REQUEST OPERATIONS
# --------------------------------------------------


def create_borrow_request(user, resource_id, message, requested_days):

    resource_ref = db.collection("resources").document(resource_id)
    resource_doc = resource_ref.get()

    if not resource_doc.exists:
        raise ValueError("This resource no longer exists.")

    resource = resource_doc.to_dict()

    if resource.get("listing_type") != "Lend":
        raise ValueError("This resource is not available for borrowing.")

    if resource.get("status") != "Available":
        raise ValueError("This resource is currently unavailable.")

    if resource.get("owner_uid") == user["uid"]:
        raise ValueError("You cannot borrow your own resource.")

    request_id = f"{resource_id}_{user['uid']}"
    request_ref = db.collection("borrowing_requests").document(request_id)

    existing = request_ref.get()

    if existing.exists:
        old_status = existing.to_dict().get("status")

        if old_status in ["Pending", "Approved", "Return Requested"]:
            raise ValueError("You already have an active request for this resource.")

    request_data = {
        "resource_id": resource_id,
        "resource_title": resource.get("title", ""),
        "owner_uid": resource.get("owner_uid"),
        "owner_name": resource.get("owner_name", ""),
        "borrower_uid": user["uid"],
        "borrower_name": user["name"],
        "borrower_email": user["email"],
        "message": message.strip(),
        "requested_days": requested_days,
        "status": "Pending",
        "created_at": admin_firestore.SERVER_TIMESTAMP,
        "updated_at": admin_firestore.SERVER_TIMESTAMP
    }

    request_ref.set(request_data)

    # Notify the resource owner.
    create_notification(
        resource.get("owner_uid"),
        "New Borrowing Request",
        f"{user['name']} has requested to borrow {resource.get('title', 'your resource')}.",
        "borrowing_new",
        request_id
    )


# --------------------------------------------------
# APPROVE OR REJECT REQUEST
# --------------------------------------------------


def update_request_status(request_id, user, action):

    request_ref = db.collection("borrowing_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def update_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Borrowing request not found.")

        request = request_doc.to_dict()

        if request.get("owner_uid") != user["uid"]:
            raise PermissionError("You are not authorised to manage this request.")

        if request.get("status") != "Pending":
            raise ValueError("This request has already been processed.")

        if action == "approve":

            resource_ref = db.collection("resources").document(
                request["resource_id"]
            )

            resource_doc = resource_ref.get(transaction=transaction)

            if not resource_doc.exists:
                raise ValueError("Resource not found.")

            resource = resource_doc.to_dict()

            if resource.get("status") != "Available":
                raise ValueError("This resource is no longer available.")

            due_date = (
                datetime.now(timezone.utc)
                + timedelta(days=request["requested_days"])
            )

            transaction.update(resource_ref, {
                "status": "Borrowed",
                "current_borrower_uid": request["borrower_uid"],
                "current_request_id": request_id,
                "borrowed_at": admin_firestore.SERVER_TIMESTAMP,
                "due_date": due_date
            })

            transaction.update(request_ref, {
                "status": "Approved",
                "approved_at": admin_firestore.SERVER_TIMESTAMP,
                "due_date": due_date,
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

    # Fetch the updated request and notify the borrower.
    request = request_ref.get().to_dict()

    if action == "approve":

        create_notification(
            request.get("borrower_uid"),
            "Borrowing Request Approved",
            f"Your request for {request.get('resource_title')} has been approved.",
            "borrowing_approved",
            request_id
        )

    elif action == "reject":

        create_notification(
            request.get("borrower_uid"),
            "Borrowing Request Rejected",
            f"Your request for {request.get('resource_title')} was rejected.",
            "borrowing_rejected",
            request_id
        )


# --------------------------------------------------
# CANCEL A PENDING REQUEST
# --------------------------------------------------


def cancel_request(request_id, user):

    request_ref = db.collection("borrowing_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def cancel_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Request not found.")

        request = request_doc.to_dict()

        if request.get("borrower_uid") != user["uid"]:
            raise PermissionError("You cannot cancel another student's request.")

        if request.get("status") != "Pending":
            raise ValueError("Only pending requests can be cancelled.")

        transaction.update(request_ref, {
            "status": "Cancelled",
            "updated_at": admin_firestore.SERVER_TIMESTAMP
        })

    cancel_transaction(transaction)

    request = request_ref.get().to_dict()

    create_notification(
        request.get("owner_uid"),
        "Borrowing Request Cancelled",
        f"{request.get('borrower_name')} cancelled the request for {request.get('resource_title')}.",
        "borrowing_cancelled",
        request_id
    )


# --------------------------------------------------
# REQUEST TO RETURN A RESOURCE
# --------------------------------------------------


def request_return(request_id, user):

    request_ref = db.collection("borrowing_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def return_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Borrowing record not found.")

        request = request_doc.to_dict()

        if request.get("borrower_uid") != user["uid"]:
            raise PermissionError("You cannot return another student's item.")

        if request.get("status") != "Approved":
            raise ValueError("This item cannot be returned at this stage.")

        transaction.update(request_ref, {
            "status": "Return Requested",
            "return_requested_at": admin_firestore.SERVER_TIMESTAMP,
            "updated_at": admin_firestore.SERVER_TIMESTAMP
        })

    return_transaction(transaction)

    request = request_ref.get().to_dict()

    create_notification(
        request.get("owner_uid"),
        "Return Requested",
        f"{request.get('borrower_name')} has requested to return {request.get('resource_title')}.",
        "borrowing_return_requested",
        request_id
    )


# --------------------------------------------------
# OWNER CONFIRMS RETURN
# --------------------------------------------------


def confirm_return(request_id, user):

    request_ref = db.collection("borrowing_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def confirm_transaction(transaction):

        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Borrowing record not found.")

        request = request_doc.to_dict()

        if request.get("owner_uid") != user["uid"]:
            raise PermissionError("Only the resource owner can confirm the return.")

        if request.get("status") != "Return Requested":
            raise ValueError("The borrower has not requested a return.")

        resource_ref = db.collection("resources").document(
            request["resource_id"]
        )

        resource_doc = resource_ref.get(transaction=transaction)

        if not resource_doc.exists:
            raise ValueError("Resource not found.")

        resource = resource_doc.to_dict()

        if resource.get("current_request_id") != request_id:
            raise ValueError("This borrowing record is no longer active.")

        transaction.update(resource_ref, {
            "status": "Available",
            "current_borrower_uid": admin_firestore.DELETE_FIELD,
            "current_request_id": admin_firestore.DELETE_FIELD,
            "borrowed_at": admin_firestore.DELETE_FIELD,
            "due_date": admin_firestore.DELETE_FIELD
        })

        transaction.update(request_ref, {
            "status": "Returned",
            "returned_at": admin_firestore.SERVER_TIMESTAMP,
            "updated_at": admin_firestore.SERVER_TIMESTAMP
        })

    confirm_transaction(transaction)

    request = request_ref.get().to_dict()

    create_notification(
        request.get("borrower_uid"),
        "Item Returned Successfully",
        f"The owner confirmed the return of {request.get('resource_title')}.",
        "borrowing_returned",
        request_id
    )


# --------------------------------------------------
# FETCH BORROWING RECORDS
# --------------------------------------------------

def get_borrowing_requests():

    documents = db.collection("borrowing_requests").stream()

    requests = []

    for document in documents:
        record = document.to_dict()
        record["id"] = document.id
        requests.append(record)

    return requests


# ==================================================
# UI LAYER (presentation only; logic above is unchanged)
# ==================================================

BORROW_SECTIONS = ["Browse", "My Requests", "Requests Received", "History"]
ACTIVE_STATUSES = ["Pending", "Approved", "Return Requested"]
HISTORY_STATUSES = ["Rejected", "Cancelled", "Returned"]


def _requests_where(field, uid):
    documents = (
        db.collection("borrowing_requests")
        .where(field, "==", uid)
        .stream()
    )
    records = [{**doc.to_dict(), "id": doc.id} for doc in documents]
    records.sort(
        key=lambda r: ui.timestamp_key(r.get("created_at")),
        reverse=True
    )
    return records


def _act(function, success_message, *args):
    """Run an existing business-logic function and report the outcome."""
    try:
        function(*args)
        ui.flash(success_message)
        st.rerun()
    except Exception as error:
        # st.rerun() raises a control-flow exception that must propagate.
        if type(error).__name__ in ("RerunException", "StopException"):
            raise
        st.error(str(error))


def _due_info(request, status):
    due = request.get("due_date")

    if not due or not hasattr(due, "strftime"):
        return

    st.markdown(
        f'<div class="cl-meta">📅 Due date: <b>{due.strftime("%d %b %Y")}</b></div>',
        unsafe_allow_html=True
    )

    due_utc = due
    if due_utc.tzinfo is None:
        due_utc = due_utc.replace(tzinfo=timezone.utc)

    if status == "Approved" and due_utc < datetime.now(timezone.utc):
        st.warning("This borrowing is overdue. Please arrange the return.")
    elif status == "Approved":
        remaining = (
            due_utc.date() - datetime.now(timezone.utc).date()
        ).days
        if remaining == 0:
            st.info("Due today.")
        elif remaining > 0:
            st.caption(f"{remaining} day(s) remaining.")


# --------------------------------------------------
# BROWSE
# --------------------------------------------------

def show_available_items(user):
    from modules.marketplace import render_marketplace

    render_marketplace(
        user,
        prefix="bw",
        forced_type="Lend",
        hide_own=True,
        heading="Find Items to Borrow"
    )


# --------------------------------------------------
# STUDENT'S BORROWING REQUESTS
# --------------------------------------------------

def show_my_requests(user):

    ui.show_flash()
    st.subheader("My Borrowing Requests")

    my_requests = [
        r for r in _requests_where("borrower_uid", user["uid"])
        if r.get("status") in ACTIVE_STATUSES
    ]

    if not my_requests:
        ui.empty_state(
            "📚",
            "No active borrowing requests",
            "Browse the marketplace to find something to borrow. "
            "Finished requests are in History."
        )
        return

    for request in my_requests:

        status = request.get("status", "Pending")

        with ui.card_container():
            st.markdown(
                ui.request_header(
                    request.get("resource_title", "Resource"), status
                )
                + f'<div class="cl-meta">👤 Owner: {ui.esc(request.get("owner_name", ""))}</div>'
                + f'<div class="cl-meta">⏱ Requested for {ui.esc(request.get("requested_days"))} days</div>'
                + f'<div class="cl-meta">💬 {ui.esc(request.get("message", ""))}</div>',
                unsafe_allow_html=True
            )

            _due_info(request, status)

            if status in ["Approved", "Return Requested"]:
                from modules.messages import render_request_chat
                with st.expander("💬 Coordinate handover / return"):
                    render_request_chat(user, "borrowing", request["id"], request.get("resource_title"))

            if status == "Pending":
                if st.button(
                    "Cancel Request",
                    key=f"cancel_{request['id']}"
                ):
                    _act(
                        cancel_request,
                        "Request cancelled.",
                        request["id"], user
                    )

            elif status == "Approved":
                if st.button(
                    "Request Return",
                    key=f"return_{request['id']}",
                    type="primary"
                ):
                    _act(
                        request_return,
                        "Return request sent to the owner.",
                        request["id"], user
                    )

            elif status == "Return Requested":
                st.info("Waiting for the owner to confirm the return.")


# --------------------------------------------------
# REQUESTS RECEIVED BY RESOURCE OWNER
# --------------------------------------------------

def show_received_requests(user):

    ui.show_flash()
    st.subheader("Requests Received")

    received = [
        r for r in _requests_where("owner_uid", user["uid"])
        if r.get("status") in ACTIVE_STATUSES
    ]

    if not received:
        ui.empty_state(
            "📥",
            "No active requests to handle",
            "New requests for your lent items will appear here."
        )
        return

    for request in received:

        status = request.get("status", "Pending")

        with ui.card_container():
            st.markdown(
                ui.request_header(
                    request.get("resource_title", "Resource"), status
                )
                + f'<div class="cl-meta">👤 {ui.esc(request.get("borrower_name", ""))}'
                  f' · ✉️ {ui.esc(request.get("borrower_email", ""))}</div>'
                + f'<div class="cl-meta">⏱ {ui.esc(request.get("requested_days"))} days requested</div>'
                + f'<div class="cl-meta">💬 {ui.esc(request.get("message", ""))}</div>',
                unsafe_allow_html=True
            )

            _due_info(request, status)

            if status in ["Approved", "Return Requested"]:
                from modules.messages import render_request_chat
                with st.expander("💬 Coordinate handover / return"):
                    render_request_chat(user, "borrowing", request["id"], request.get("resource_title"))

            if status == "Pending":

                col1, col2 = st.columns(2)

                with col1:
                    if st.button(
                        "Approve",
                        key=f"approve_{request['id']}",
                        type="primary",
                        **ui.stretch()
                    ):
                        _act(
                            update_request_status,
                            "Borrowing request approved.",
                            request["id"], user, "approve"
                        )

                with col2:
                    if st.button(
                        "Reject",
                        key=f"reject_{request['id']}",
                        **ui.stretch()
                    ):
                        _act(
                            update_request_status,
                            "Request rejected.",
                            request["id"], user, "reject"
                        )

            elif status == "Return Requested":

                st.info("The borrower says the item is ready to return.")

                if st.button(
                    "Confirm Return",
                    key=f"confirm_{request['id']}",
                    type="primary"
                ):
                    _act(
                        confirm_return,
                        "Item returned and made available again.",
                        request["id"], user
                    )


# --------------------------------------------------
# HISTORY
# --------------------------------------------------

def show_borrowing_history(user):

    st.subheader("Borrowing History")

    entries = []
    for request in _requests_where("borrower_uid", user["uid"]):
        if request.get("status") in HISTORY_STATUSES:
            entries.append(("You borrowed", request))
    for request in _requests_where("owner_uid", user["uid"]):
        if request.get("status") in HISTORY_STATUSES:
            entries.append(("You lent", request))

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
            "Returned, rejected and cancelled requests are listed here."
        )
        return

    for role, request in entries:
        other = (
            request.get("owner_name", "")
            if role == "You borrowed"
            else request.get("borrower_name", "")
        )
        label = "Owner" if role == "You borrowed" else "Borrower"
        when = ui.format_timestamp(
            request.get("updated_at") or request.get("created_at")
        )

        with ui.card_container():
            st.markdown(
                ui.request_header(
                    request.get("resource_title", "Resource"),
                    request.get("status", ""),
                    role_label=role
                )
                + f'<div class="cl-meta">👤 {label}: {ui.esc(other)}</div>'
                + (f'<div class="cl-meta">🕒 {ui.esc(when)}</div>' if when else ""),
                unsafe_allow_html=True
            )


# --------------------------------------------------
# MAIN BORROWING PAGE
# --------------------------------------------------

def show_borrowings(user):

    ui.page_header(
        "Borrowing & Lending",
        "Request resources, manage borrowing activity and handle "
        "requests from other students."
    )

    section = ui.pill_select(
        "Section",
        BORROW_SECTIONS,
        key="bw_section"
    )

    if section == "Browse":
        show_available_items(user)
    elif section == "My Requests":
        show_my_requests(user)
    elif section == "Requests Received":
        show_received_requests(user)
    else:
        show_borrowing_history(user)
