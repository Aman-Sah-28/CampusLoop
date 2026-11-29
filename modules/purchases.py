"""Purchase request lifecycle for CampusLoop Sell listings."""

import streamlit as st
from firebase_admin import firestore as admin_firestore
from config.firebase_config import db
from modules.notifications import create_notification


def create_purchase_request(user, resource_id, message):
    resource_ref = db.collection("resources").document(resource_id)
    request_id = f"{resource_id}_{user['uid']}"
    request_ref = db.collection("purchase_requests").document(request_id)

    transaction = db.transaction()

    @admin_firestore.transactional
    def create_transaction(transaction):
        resource_doc = resource_ref.get(transaction=transaction)

        if not resource_doc.exists:
            raise ValueError("Listing not found.")

        resource = resource_doc.to_dict()

        if resource.get("listing_type") != "Sell":
            raise ValueError("This listing is not for sale.")

        if resource.get("status") != "Available":
            raise ValueError("This item is no longer available.")

        if resource.get("owner_uid") == user["uid"]:
            raise ValueError("You cannot purchase your own listing.")

        existing = request_ref.get(transaction=transaction)

        if existing.exists:
            old = existing.to_dict()
            if old.get("status") in ("Pending", "Approved"):
                raise ValueError("You already have an active request.")

        transaction.set(request_ref, {
            "resource_id": resource_id,
            "resource_title": resource.get("title", "Resource"),
            "price": resource.get("price", 0),
            "seller_uid": resource.get("owner_uid"),
            "seller_name": resource.get("owner_name", "Student"),
            "buyer_uid": user["uid"],
            "buyer_name": user.get("name", "Student"),
            "buyer_email": user.get("email", ""),
            "message": message.strip(),
            "status": "Pending",
            "created_at": admin_firestore.SERVER_TIMESTAMP,
            "updated_at": admin_firestore.SERVER_TIMESTAMP,
        })

    create_transaction(transaction)

    resource = resource_ref.get().to_dict()
    create_notification(
        resource.get("owner_uid"),
        "Purchase Request Received",
        f"{user.get('name', 'A student')} wants to buy {resource.get('title', 'your item')}.",
        "purchase_request",
        request_id
    )


def respond_to_purchase(request_id, seller, approve):
    request_ref = db.collection("purchase_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def respond_transaction(transaction):
        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Purchase request not found.")

        request = request_doc.to_dict()

        if request.get("seller_uid") != seller["uid"]:
            raise PermissionError("Only the seller can respond.")

        if request.get("status") != "Pending":
            raise ValueError("This request is no longer pending.")

        resource_ref = db.collection("resources").document(
            request["resource_id"]
        )
        resource_doc = resource_ref.get(transaction=transaction)

        if not resource_doc.exists:
            raise ValueError("Listing no longer exists.")

        resource = resource_doc.to_dict()

        if approve:
            if resource.get("status") != "Available":
                raise ValueError("The listing is no longer available.")

            transaction.update(resource_ref, {
                "status": "Reserved",
                "current_purchase_request_id": request_id,
                "reserved_buyer_uid": request.get("buyer_uid"),
                "reserved_at": admin_firestore.SERVER_TIMESTAMP,
            })

            transaction.update(request_ref, {
                "status": "Approved",
                "approved_at": admin_firestore.SERVER_TIMESTAMP,
                "updated_at": admin_firestore.SERVER_TIMESTAMP,
            })
        else:
            transaction.update(request_ref, {
                "status": "Rejected",
                "rejected_at": admin_firestore.SERVER_TIMESTAMP,
                "updated_at": admin_firestore.SERVER_TIMESTAMP,
            })

    respond_transaction(transaction)

    request = request_ref.get().to_dict()
    create_notification(
        request.get("buyer_uid"),
        "Purchase Request " + ("Approved" if approve else "Rejected"),
        (
            f"Your request to purchase {request.get('resource_title')} "
            + ("was approved." if approve else "was rejected.")
        ),
        "purchase_approved" if approve else "purchase_rejected",
        request_id
    )


def cancel_purchase_request(request_id, buyer):
    request_ref = db.collection("purchase_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def cancel_transaction(transaction):
        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Purchase request not found.")

        request = request_doc.to_dict()

        if request.get("buyer_uid") != buyer["uid"]:
            raise PermissionError("You cannot cancel another student's request.")

        if request.get("status") != "Pending":
            raise ValueError("Only pending requests can be cancelled.")

        transaction.update(request_ref, {
            "status": "Cancelled",
            "updated_at": admin_firestore.SERVER_TIMESTAMP,
        })

    cancel_transaction(transaction)

    request = request_ref.get().to_dict()
    create_notification(
        request.get("seller_uid"),
        "Purchase Request Cancelled",
        f"{request.get('buyer_name')} cancelled the request for {request.get('resource_title')}.",
        "purchase_cancelled",
        request_id
    )


def confirm_purchase_received(request_id, buyer):
    request_ref = db.collection("purchase_requests").document(request_id)
    transaction = db.transaction()

    @admin_firestore.transactional
    def confirm_transaction(transaction):
        request_doc = request_ref.get(transaction=transaction)

        if not request_doc.exists:
            raise ValueError("Purchase request not found.")

        request = request_doc.to_dict()

        if request.get("buyer_uid") != buyer["uid"]:
            raise PermissionError("Only the buyer can confirm receipt.")

        if request.get("status") != "Approved":
            raise ValueError("This purchase is not awaiting confirmation.")

        resource_ref = db.collection("resources").document(
            request["resource_id"]
        )
        resource_doc = resource_ref.get(transaction=transaction)

        if not resource_doc.exists:
            raise ValueError("Resource not found.")

        resource = resource_doc.to_dict()

        if resource.get("current_purchase_request_id") != request_id:
            raise ValueError("This reservation is no longer active.")

        transaction.update(resource_ref, {
            "status": "Sold",
            "sold_at": admin_firestore.SERVER_TIMESTAMP,
            "sold_to_uid": buyer["uid"],
            "sold_to_name": buyer.get("name", ""),
        })

        transaction.update(request_ref, {
            "status": "Completed",
            "completed_at": admin_firestore.SERVER_TIMESTAMP,
            "updated_at": admin_firestore.SERVER_TIMESTAMP,
        })

    confirm_transaction(transaction)

    request = request_ref.get().to_dict()
    create_notification(
        request.get("seller_uid"),
        "Sale Completed",
        f"The buyer confirmed receipt of {request.get('resource_title')}.",
        "purchase_completed",
        request_id
    )


def get_purchase_requests_for_user(uid, field):
    if field not in ("buyer_uid", "seller_uid"):
        raise ValueError("Invalid user field.")

    documents = (
        db.collection("purchase_requests")
        .where(field, "==", uid)
        .stream()
    )

    records = [{**doc.to_dict(), "id": doc.id} for doc in documents]
    records.sort(
        key=lambda r: (
            r.get("created_at").timestamp()
            if r.get("created_at") and hasattr(r.get("created_at"), "timestamp")
            else 0
        ),
        reverse=True
    )
    return records
