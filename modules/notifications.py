
import streamlit as st
from firebase_admin import firestore as admin_firestore
from config.firebase_config import db
from modules import ui


def create_notification(
    recipient_uid,
    title,
    message,
    notification_type,
    related_id
):
    """
    Creates one notification for a student.
    Uses a deterministic document ID to prevent duplicates.
    """

    if not recipient_uid:
        return

    notification_id = (
        f"{notification_type}_{related_id}_{recipient_uid}"
    )

    notification_data = {
        "recipient_uid": recipient_uid,
        "title": title,
        "message": message,
        "type": notification_type,
        "related_id": related_id,
        "read": False,
        "created_at": admin_firestore.SERVER_TIMESTAMP
    }

    db.collection("notifications").document(
        notification_id
    ).set(notification_data)


def get_notifications(user_id):

    documents = (
        db.collection("notifications")
        .where("recipient_uid", "==", user_id)
        .stream()
    )

    notifications = []

    for document in documents:
        notification = document.to_dict()
        notification["id"] = document.id
        notifications.append(notification)

    # Sort newest first.
    notifications.sort(
        key=lambda item: (
            item.get("created_at").timestamp()
            if item.get("created_at")
            and hasattr(item.get("created_at"), "timestamp")
            else 0
        ),
        reverse=True
    )

    return notifications


def mark_notification_read(notification_id, user_id):

    reference = (
        db.collection("notifications")
        .document(notification_id)
    )

    document = reference.get()

    if not document.exists:
        raise ValueError("Notification not found.")

    notification = document.to_dict()

    if notification.get("recipient_uid") != user_id:
        raise PermissionError(
            "You cannot modify another student's notification."
        )

    reference.update({"read": True})


def mark_all_notifications_read(user_id):

    notifications = get_notifications(user_id)

    unread_notifications = [
        item for item in notifications
        if not item.get("read", False)
    ]
    count = len(unread_notifications)

    # Firestore batches are limited to 500 writes.
    for offset in range(0, count, 450):
        chunk = db.batch()
        for notification in unread_notifications[offset:offset + 450]:
            reference = (
                db.collection("notifications")
                .document(notification["id"])
            )
            chunk.update(reference, {"read": True})
        chunk.commit()

    return count


def show_notifications(user):

    ui.page_header(
        "Notifications",
        "Updates on your borrowing and donation activity."
    )
    ui.show_flash()

    try:
        notifications = get_notifications(user["uid"])

        unread = [
            notification
            for notification in notifications
            if not notification.get("read", False)
        ]

        ui.stat_row([
            ("🔔", len(unread), "Unread"),
            ("📨", len(notifications), "Total"),
        ])

        st.markdown("<div style='height:0.8rem'></div>", unsafe_allow_html=True)

        if not notifications:
            ui.empty_state(
                "🔕",
                "You're all caught up",
                "You don't have any notifications yet."
            )
            return

        filter_col, action_col = st.columns([3, 1])

        with filter_col:
            view = ui.pill_select(
                "Show",
                ["All", "Unread"],
                key="notif_filter"
            )

        with action_col:
            if unread and st.button(
                "Mark All as Read",
                **ui.stretch(),
                key="notif_mark_all"
            ):
                try:
                    count = mark_all_notifications_read(user["uid"])
                    ui.flash(f"{count} notifications marked as read.")
                    st.rerun()

                except Exception as error:
                    st.error(f"Unable to update notifications: {error}")

        shown = unread if view == "Unread" else notifications

        if not shown:
            ui.empty_state("✅", "No unread notifications")
            return

        for notification in shown:

            is_read = notification.get("read", False)
            icon = ui.NOTIFICATION_ICONS.get(
                notification.get("type"), "🔔"
            )
            created_at = notification.get("created_at")
            relative = ui.time_ago(created_at)
            absolute = ui.format_timestamp(created_at)
            stamp = (
                f"{relative} · {absolute}" if relative and absolute else absolute
            )

            with ui.card_container():
                text_col, button_col = st.columns([5, 1.3])

                with text_col:
                    dot = "" if is_read else '<span class="cl-dot"></span>'
                    st.markdown(
                        f'<div class="cl-notif {"read" if is_read else "unread"}">'
                        f'<div class="ico">{icon}</div>'
                        f'<div><div class="t">{dot}{ui.esc(notification.get("title", "Notification"))}</div>'
                        f'<div class="m">{ui.esc(notification.get("message", ""))}</div>'
                        f'<div class="ts">{ui.esc(stamp)}</div></div></div>',
                        unsafe_allow_html=True
                    )

                with button_col:
                    if not is_read:
                        if st.button(
                            "Mark as Read",
                            key=f"read_{notification['id']}",
                            **ui.stretch()
                        ):
                            try:
                                mark_notification_read(
                                    notification["id"],
                                    user["uid"]
                                )
                                st.rerun()

                            except Exception as error:
                                st.error(str(error))
                    else:
                        st.caption("Read")

    except Exception as error:
        if type(error).__name__ in ("RerunException", "StopException"):
            raise
        st.error(f"Unable to load notifications: {error}")
