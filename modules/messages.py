
"""Private request-linked messaging for CampusLoop."""

import streamlit as st
from datetime import datetime, timezone
from firebase_admin import firestore as admin_firestore
from config.firebase_config import db
from modules import ui


def _conversation_id(request_type, request_id):
    return f"{request_type}_{request_id}"


def _get_request(request_type, request_id):
    collection = {
        "borrowing": "borrowing_requests",
        "donation": "donation_requests",
        "purchase": "purchase_requests",
    }.get(request_type)

    if not collection:
        raise ValueError("Invalid conversation type.")

    snap = db.collection(collection).document(request_id).get()

    if not snap.exists:
        raise ValueError("The associated request no longer exists.")

    return snap.to_dict()


def _participants_and_status(request_type, request):

    if request_type == "borrowing":
        return (
            request.get("owner_uid"),
            request.get("borrower_uid")
        ), request.get("status")

    elif request_type == "donation":
        return (
            request.get("donor_uid"),
            request.get("claimant_uid")
        ), request.get("status")

    elif request_type == "purchase":
        return (
            request.get("seller_uid"),
            request.get("buyer_uid")
        ), request.get("status")

    raise ValueError("Invalid conversation type.")


def _ensure_access(user, request_type, request_id):
    request = _get_request(request_type, request_id)
    participants, status = _participants_and_status(
        request_type, request
    )

    allowed_statuses = {
        "borrowing": {"Approved", "Return Requested", "Returned"},
        "donation": {"Approved", "Completed"},
        "purchase": {"Approved", "Completed"},
    }

    if user.get("uid") not in participants:
        raise PermissionError(
            "You are not a participant in this request."
        )

    if status not in allowed_statuses[request_type]:
        raise PermissionError(
            "Chat is available only after a request is approved."
        )

    return request, participants


def unread_count(user):
    total = 0
    uid = user.get("uid")

    if not uid:
        return 0

    try:
        for snap in db.collection("chats").where(
            "participants", "array_contains", uid
        ).stream():
            total += int(
                (snap.to_dict().get("unread", {}) or {}).get(uid, 0)
            )
    except Exception:
        pass

    return total


def render_request_chat(
    user, request_type, request_id, request_title=None
):
    try:
        request, participants = _ensure_access(
            user, request_type, request_id
        )
    except Exception as e:
        st.warning(str(e))
        return

    cid = _conversation_id(request_type, request_id)
    chat_ref = db.collection("chats").document(cid)
    chat_doc = chat_ref.get()

    if not chat_doc.exists:
        chat_ref.set({
            "request_type": request_type,
            "request_id": request_id,
            "request_title": request_title or request.get(
                "resource_title", "Resource"
            ),
            "participants": list(participants),
            "unread": {p: 0 for p in participants if p},
            "created_at": admin_firestore.SERVER_TIMESTAMP,
        })

    chat_ref.update({"participants": list(participants)})

    messages_ref = chat_ref.collection("messages")
    messages = list(
        messages_ref.order_by("created_at").stream()
    )

    uid = user["uid"]
    batch = db.batch()
    changed = False

    for doc in messages:
        data = doc.to_dict()

        if (
            data.get("sender_uid") != uid
            and uid not in (data.get("read_by") or [])
        ):
            batch.update(
                doc.reference,
                {"read_by": admin_firestore.ArrayUnion([uid])}
            )
            changed = True

    if changed:
        batch.update(chat_ref, {f"unread.{uid}": 0})
        batch.commit()
        messages = list(
            messages_ref.order_by("created_at").stream()
        )

    st.markdown(
        f"**Chat · {request_title or request.get('resource_title', 'Resource')}**"
    )

    if not messages:
        st.caption(
            "No messages yet. Coordinate pickup, return or handover here."
        )

    for doc in messages:
        m = doc.to_dict()
        timestamp = m.get("created_at")

        if hasattr(timestamp, "strftime"):
            stamp = timestamp.strftime("%d %b, %I:%M %p")
        else:
            stamp = ""

        with st.chat_message(
            "user" if m.get("sender_uid") == uid else "assistant"
        ):
            st.markdown(
                f"**{ui.esc(m.get('sender_name', 'Student'))}** · {stamp}"
            )
            st.markdown(m.get("text", ""))

    text_key = f"chat_input_{cid}"
    message = st.chat_input(
        "Message your fellow student…", key=text_key
    )

    if message and message.strip():

        # Revalidate access immediately before writing.
        request, participants = _ensure_access(
            user, request_type, request_id
        )

        recipient = next(
            (p for p in participants if p and p != uid), None
        )

        if not recipient:
            st.error("Could not identify the other participant.")
            return

        chat_ref.collection("messages").add({
            "sender_uid": uid,
            "sender_name": user.get("name", "Student"),
            "recipient_uid": recipient,
            "text": message.strip(),
            "created_at": admin_firestore.SERVER_TIMESTAMP,
            "read_by": [uid],
        })

        chat_ref.update({
            "last_message": message.strip(),
            "last_sender_uid": uid,
            "last_message_at": admin_firestore.SERVER_TIMESTAMP,
            f"unread.{recipient}": admin_firestore.Increment(1),
        })

        st.rerun()


def show_messages(user):
    st.subheader("Messages")

    uid = user.get("uid")
    conversations = []

    request_sources = [
        (
            "borrowing_requests",
            ["owner_uid", "borrower_uid"],
            "borrowing",
            {"Approved", "Return Requested", "Returned"},
        ),
        (
            "donation_requests",
            ["donor_uid", "claimant_uid"],
            "donation",
            {"Approved", "Completed"},
        ),
        (
            "purchase_requests",
            ["seller_uid", "buyer_uid"],
            "purchase",
            {"Approved", "Completed"},
        ),
    ]

    for collection, fields, typ, statuses in request_sources:

        for field in fields:
            try:
                docs = db.collection(collection).where(
                    field, "==", uid
                ).stream()

                for doc in docs:
                    r = doc.to_dict()
                    r["id"] = doc.id

                    if r.get("status") in statuses:
                        conversations.append((typ, r))

            except Exception:
                pass

    # Deduplicate by request type and request ID.
    unique = {
        (typ, r["id"]): (typ, r)
        for typ, r in conversations
    }

    conversations = list(unique.values())

    conversations.sort(
        key=lambda item: ui.timestamp_key(
            item[1].get("updated_at")
            or item[1].get("created_at")
        ),
        reverse=True,
    )

    if not conversations:
        ui.empty_state(
            "💬",
            "No conversations yet",
            "Chats appear here once a borrowing, donation or purchase request is approved.",
        )
        return

    for typ, r in conversations:

        cid = _conversation_id(typ, r["id"])

        # Identify the other participant based on request type.
        if typ == "borrowing":
            other = (
                r.get("borrower_name")
                if r.get("owner_uid") == uid
                else r.get("owner_name")
            )

        elif typ == "donation":
            other = (
                r.get("claimant_name")
                if r.get("donor_uid") == uid
                else r.get("donor_name")
            )

        else:
            other = (
                r.get("buyer_name")
                if r.get("seller_uid") == uid
                else r.get("seller_name")
            )

        chat_doc = db.collection("chats").document(cid).get()

        unread = (
            int(
                (chat_doc.to_dict().get("unread", {}) or {}).get(
                    uid, 0
                )
            )
            if chat_doc.exists
            else 0
        )

        title = (
            f"{r.get('resource_title', 'Resource')} · "
            f"{other or 'Student'}"
        )

        with st.expander(
            f"{title}{' · ' + str(unread) + ' unread' if unread else ''}",
            expanded=False,
        ):
            render_request_chat(
                user, typ, r["id"], r.get("resource_title")
            )
