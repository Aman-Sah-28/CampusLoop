"""Marketplace UI: searchable/filterable resource grid and detail view.

This module is presentation only. Borrow and donation requests are created by
the existing ``create_borrow_request`` / ``create_donation_request`` functions,
which keep enforcing every business rule (own-resource check, availability,
duplicate-request check). Those two functions are imported lazily because the
borrowings and donations modules import this module for their Browse tabs.
"""

import streamlit as st

from config.firebase_config import db
from modules import ui
from modules.resources import CAMPUSES, CATEGORIES, get_resources

PAGE_SIZE = 12
BORROW_DAYS = [1, 3, 7, 14, 30]

AVAILABILITY_OPTIONS = ["Available now", "Not available right now", "All"]
SORT_OPTIONS = ["Newest", "Oldest", "A-Z", "Z-A"]
ALL_CATEGORIES = "All"
ALL_CAMPUSES = "All Campuses"
ALL_TYPES = "All Types"

# Statuses that may ever appear in the public marketplace.
PUBLIC_STATUSES = ["Available", "Borrowed", "Reserved", "Claimed"]
ACTIVE_BORROW_STATUSES = ["Pending", "Approved", "Return Requested"]
ACTIVE_DONATION_STATUSES = ["Pending", "Approved"]


# --------------------------------------------------
# STATE HELPERS
# --------------------------------------------------

def _k(prefix, name):
    return f"{prefix}_{name}"


def _defaults(prefix):
    return {
        _k(prefix, "search"): "",
        _k(prefix, "category"): ALL_CATEGORIES,
        _k(prefix, "campus"): ALL_CAMPUSES,
        _k(prefix, "type"): ALL_TYPES,
        _k(prefix, "avail"): AVAILABILITY_OPTIONS[0],
        _k(prefix, "sort"): SORT_OPTIONS[0],
        _k(prefix, "limit"): PAGE_SIZE,
    }


def _ensure_defaults(prefix):
    for key, value in _defaults(prefix).items():
        st.session_state.setdefault(key, value)


def _clear_filters(prefix):
    # Runs as a button callback, i.e. before widgets are re-instantiated.
    for key, value in _defaults(prefix).items():
        st.session_state[key] = value


def _load_more(prefix):
    st.session_state[_k(prefix, "limit")] += PAGE_SIZE


def _open_detail(prefix, resource_id):
    st.session_state[_k(prefix, "selected")] = resource_id


def _close_detail(prefix):
    st.session_state.pop(_k(prefix, "selected"), None)


def _listing_chip(listing_type):
    """Render a listing-type badge without relying on ui.type_chip mappings."""
    listing_type = listing_type or "Lend"
    styles = {
        "Lend": "background:#dbeafe;color:#1d4ed8;",
        "Donate": "background:#fce7f3;color:#be185d;",
        "Sell": "background:#fef3c7;color:#92400e;",
    }
    style = styles.get(listing_type, "background:#e5e7eb;color:#374151;")
    return (
        f'<span class="cl-chip" style="{style}font-weight:700;">'
        f'{ui.esc(listing_type)}</span>'
    )


# --------------------------------------------------
# PURCHASE REQUEST FORM
# --------------------------------------------------
def _purchase_form(user, resource, form_key):
    with st.form(form_key, clear_on_submit=False):
        st.write(f"**Price: ₹{resource.get('price', 0):,.2f}**")

        message = st.text_area(
            "Message to the seller",
            placeholder="Hi, I am interested in purchasing this item...",
            max_chars=500,
            key=f"{form_key}_message"
        )

        submitted = st.form_submit_button(
            "Request to Buy",
            type="primary",
            **ui.stretch()
        )

    if submitted:
        if not message.strip():
            st.error("Please enter a message.")
            return

        from modules.purchases import create_purchase_request

        try:
            create_purchase_request(user, resource["id"], message)
            ui.flash(
                f"Purchase request for {resource.get('title', 'item')} sent."
            )
            st.rerun()
        except Exception as error:
            st.error(str(error))


# --------------------------------------------------
# FILTERING
# --------------------------------------------------

def _filter_and_sort(resources, user, prefix, forced_type, hide_own):
    search = st.session_state[_k(prefix, "search")].strip().lower()
    category = st.session_state[_k(prefix, "category")]
    campus = st.session_state[_k(prefix, "campus")]
    listing_type = forced_type or st.session_state[_k(prefix, "type")]
    availability = st.session_state[_k(prefix, "avail")]
    sort_by = st.session_state[_k(prefix, "sort")]

    results = []
    for resource in resources:
        status = resource.get("status")

        if status not in PUBLIC_STATUSES:
            continue

        if availability == "Available now" and status != "Available":
            continue
        if availability == "Not available right now" and status == "Available":
            continue

        if hide_own and resource.get("owner_uid") == user["uid"]:
            continue

        if campus != ALL_CAMPUSES and resource.get("campus") != campus:
            continue

        if category != ALL_CATEGORIES and resource.get("category") != category:
            continue

        if listing_type != ALL_TYPES and resource.get("listing_type") != listing_type:
            continue

        if search:
            searchable = " ".join([
                resource.get("title", ""),
                resource.get("description", ""),
                resource.get("category", ""),
                resource.get("owner_name", ""),
                resource.get("listing_type", ""),
            ]).lower()
            if search not in searchable:
                continue

        results.append(resource)

    if sort_by == "Oldest":
        results.sort(key=lambda r: ui.timestamp_key(r.get("created_at")))
    elif sort_by == "A-Z":
        results.sort(key=lambda r: r.get("title", "").casefold())
    elif sort_by == "Z-A":
        results.sort(key=lambda r: r.get("title", "").casefold(), reverse=True)
    else:
        results.sort(
            key=lambda r: ui.timestamp_key(r.get("created_at")),
            reverse=True
        )

    return results


# --------------------------------------------------
# REQUEST FORMS (call the existing business-logic functions)
# --------------------------------------------------

def _borrow_form(user, resource, form_key):
    with st.form(form_key, clear_on_submit=False):
        message = st.text_area(
            "Message to the owner",
            placeholder="Hi, I would like to borrow this item...",
            max_chars=500,
            key=f"{form_key}_message"
        )
        days = st.selectbox(
            "Borrowing duration",
            BORROW_DAYS,
            index=BORROW_DAYS.index(7),
            format_func=lambda d: f"{d} day" + ("" if d == 1 else "s"),
            key=f"{form_key}_days"
        )
        submitted = st.form_submit_button(
            "Send Borrowing Request",
            type="primary",
            **ui.stretch()
        )

    if submitted:
        if not message.strip():
            st.error("Please enter a message.")
            return

        from modules.borrowings import create_borrow_request

        try:
            create_borrow_request(user, resource["id"], message, days)
            ui.flash(
                f"Borrowing request for “{resource.get('title', 'resource')}” "
                "was sent to the owner."
            )
            st.rerun()
        except Exception as error:
            st.error(str(error))


def _donation_form(user, resource, form_key):
    with st.form(form_key, clear_on_submit=False):
        message = st.text_area(
            "Message to the donor",
            placeholder="Hi, I would like to receive this item...",
            max_chars=500,
            key=f"{form_key}_message"
        )
        submitted = st.form_submit_button(
            "Request Donation",
            type="primary",
            **ui.stretch()
        )

    if submitted:
        if not message.strip():
            st.error("Please enter a message.")
            return

        from modules.donations import create_donation_request

        try:
            create_donation_request(user, resource["id"], message)
            ui.flash(
                f"Your request for “{resource.get('title', 'resource')}” "
                "was sent to the donor."
            )
            st.rerun()
        except Exception as error:
            st.error(str(error))


def _request_form(user, resource, form_key):
    listing_type = resource.get("listing_type")

    if listing_type == "Donate":
        _donation_form(user, resource, form_key)
    elif listing_type == "Sell":
        _purchase_form(user, resource, form_key)
    else:
        _borrow_form(user, resource, form_key)



def _action_label(resource):
    listing_type = resource.get("listing_type")

    if listing_type == "Donate":
        return "Request Donation"
    elif listing_type == "Sell":
        return "Request to Buy"

    return "Borrow"



# --------------------------------------------------
# PRODUCT CARD
# --------------------------------------------------

def resource_card(resource, user, prefix):
    """One product card: fixed-ratio image, key facts, and two actions."""

    resource_id = resource["id"]
    status = resource.get("status", "Available")
    is_owner = resource.get("owner_uid") == user["uid"]
    category = resource.get("category", "Other")

    with ui.card_container():
        st.markdown(
            ui.image_block(resource.get("image_url"), category)
            + f'<div class="cl-card-title">{ui.esc(resource.get("title", "Untitled Resource"))}</div>'
            + (
            f'<div class="cl-meta" style="font-weight:700">'
            f'₹{resource.get("price", 0):,.2f}</div>'
            if resource.get("listing_type") == "Sell"
            else "")
            + '<div class="cl-row">'
            + _listing_chip(resource.get("listing_type", "Lend"))
            + f'<span class="cl-chip">{ui.CATEGORY_ICONS.get(category, "📦")} {ui.esc(category)}</span>'
            + f'<span class="cl-chip">{ui.esc(resource.get("condition", "Not specified"))}</span>'
            + "</div>"
            + f'<div class="cl-meta">📍 {ui.esc(resource.get("campus", "Not specified"))}</div>'
            + f'<div class="cl-meta">👤 {ui.esc(resource.get("owner_name", "Student"))}'
            + (" (you)" if is_owner else "")
            + "</div>"
            + f'<div class="cl-row">{ui.status_badge(status)}</div>',
            unsafe_allow_html=True
        )

        details_col, action_col = st.columns(2)

        with details_col:
            st.button(
                "View Details",
                key=_k(prefix, f"view_{resource_id}"),
                **ui.stretch(),
                on_click=_open_detail,
                args=(prefix, resource_id)
            )

        with action_col:
            if is_owner:
                st.button(
                    "Your listing",
                    key=_k(prefix, f"own_{resource_id}"),
                    **ui.stretch(),
                    disabled=True
                )
            elif status != "Available":
                st.button(
                    status,
                    key=_k(prefix, f"na_{resource_id}"),
                    **ui.stretch(),
                    disabled=True
                )
            else:
                with st.popover(
                    _action_label(resource),
                    **ui.stretch()
                ):
                    st.markdown(f"**{ui.esc(resource.get('title', ''))}**")
                    _request_form(
                        user,
                        resource,
                        _k(prefix, f"cardform_{resource_id}")
                    )


# --------------------------------------------------
# DETAIL VIEW
# --------------------------------------------------

def _existing_request(resource, user):
    listing_type = resource.get("listing_type")

    collection = {
        "Donate": "donation_requests",
        "Sell": "purchase_requests",
        "Lend": "borrowing_requests",
    }.get(listing_type, "borrowing_requests")

    document = (
        db.collection(collection)
        .document(f"{resource['id']}_{user['uid']}")
        .get()
    )

    return document.to_dict() if document.exists else None



def render_detail(user, prefix, resource_id):
    st.button(
        "← Back to results",
        key=_k(prefix, "back"),
        on_click=_close_detail,
        args=(prefix,)
    )

    document = db.collection("resources").document(resource_id).get()

    if not document.exists:
        ui.empty_state("🔍", "Resource not found", "It may have been removed.")
        return

    resource = document.to_dict()
    resource["id"] = document.id
    status = resource.get("status", "Available")

    if status == "Removed":
        ui.empty_state(
            "🗑️",
            "This listing has been removed",
            "Go back to browse other resources."
        )
        return

    is_owner = resource.get("owner_uid") == user["uid"]
    category = resource.get("category", "Other")

    image_col, info_col = st.columns([5, 6], gap="large")

    with image_col:
        st.markdown(
            ui.image_block(
                resource.get("image_url"),
                category,
                css_class="cl-detail-img",
                width=1200,
                height=900
            ),
            unsafe_allow_html=True
        )

    with info_col:
        listed = ui.format_timestamp(resource.get("created_at"), "%d %b %Y")
        due = ""
        if status == "Borrowed":
            due = ui.format_timestamp(resource.get("due_date"), "%d %b %Y")

        rows = [
            ("Category", f"{ui.CATEGORY_ICONS.get(category, '📦')} {category}"),
            ("Condition", resource.get("condition", "Not specified")),
            ("Campus", resource.get("campus", "Not specified")),
            ("Listed by", resource.get("owner_name", "Student")),
        ]
        if listed:
            rows.append(("Listed on", listed))
        if due:
            rows.append(("Expected back", due))

        kv = "".join(
            f'<div class="k">{ui.esc(k)}</div><div>{ui.esc(v)}</div>'
            for k, v in rows
        )

        st.markdown(
            f'<h2 style="margin:0 0 0.4rem 0">{ui.esc(resource.get("title", "Untitled Resource"))}</h2>'
            f'<div class="cl-row">{_listing_chip(resource.get("listing_type", "Lend"))}'
            f'{ui.status_badge(status)}</div>'
            f'<div class="cl-kv">{kv}</div>',
            unsafe_allow_html=True
        )

        st.markdown("**Description**")
        st.write(resource.get("description", "No description provided."))

        if resource.get("listing_type") == "Sell":
            st.markdown(
            f"### Price: ₹{resource.get('price', 0):,.2f}"
        )

    st.divider()

    # ---- Action area ----
    if is_owner:
        st.info(
            "This is your own listing, so it can't be requested. "
            "Manage it from the **My Listings** section."
        )
        return

    if status != "Available":
        st.warning(
            f"This resource is currently **{status}** and can't be requested."
        )
        return

    existing = _existing_request(resource, user)
    
    listing_type = resource.get("listing_type")
    active = {
        "Donate": ACTIVE_DONATION_STATUSES,
        "Sell": ["Pending", "Approved"],
        "Lend": ACTIVE_BORROW_STATUSES,
    }.get(listing_type, ACTIVE_BORROW_STATUSES)

    if existing and existing.get("status") in active:
        st.markdown(
            "You already have an active request for this resource: "
            + ui.status_badge(existing.get("status")),
            unsafe_allow_html=True
        )
        st.caption("Track it from your requests section.")
        return

    listing_type = resource.get("listing_type")
    if listing_type == "Donate":
        verb = "Request this donation"
    elif listing_type == "Sell":
        verb = "Request to buy this item"
    else:
        verb = "Request to borrow"

    st.subheader(verb)
    _request_form(user, resource, _k(prefix, f"detailform_{resource['id']}"))
    st.caption("The owner will be notified and can approve or reject your request.")


# --------------------------------------------------
# MAIN ENTRY
# --------------------------------------------------

def render_marketplace(user, prefix="mp", forced_type=None, hide_own=False,
                       heading=None):
    """Render the marketplace for one context.

    prefix      keeps filter/selection state separate per page.
    forced_type "Lend" or "Donate" locks the listing type (and hides that filter).
    hide_own    hides the user's own listings (borrow / donate browse tabs).
    """

    ui.show_flash()
    _ensure_defaults(prefix)

    selected = st.session_state.get(_k(prefix, "selected"))
    if selected:
        render_detail(user, prefix, selected)
        return

    if heading:
        st.subheader(heading)

    # ---- Search ----
    st.text_input(
        "Search",
        key=_k(prefix, "search"),
        placeholder="🔍  Search textbooks, notes, equipment…",
        label_visibility="collapsed"
    )

    # ---- Category navigation ----
    ui.pill_select(
        "Category",
        [ALL_CATEGORIES] + CATEGORIES,
        key=_k(prefix, "category"),
        format_func=lambda c: (
            c if c == ALL_CATEGORIES
            else f"{ui.CATEGORY_ICONS.get(c, '📦')} {c}"
        )
    )

    # ---- Filters ----
    columns = st.columns([3, 2, 2, 2, 1.4] if not forced_type else [3, 2, 2, 1.4])
    index = 0

    with columns[index]:
        st.selectbox(
            "Campus",
            [ALL_CAMPUSES] + CAMPUSES,
            key=_k(prefix, "campus")
        )
    index += 1

    if not forced_type:
        with columns[index]:
            st.selectbox(
                "Listing type",
                [ALL_TYPES, "Lend", "Donate", "Sell"],
                key=_k(prefix, "type")
            )
        index += 1

    with columns[index]:
        st.selectbox(
            "Availability",
            AVAILABILITY_OPTIONS,
            key=_k(prefix, "avail")
        )
    index += 1

    with columns[index]:
        st.selectbox(
            "Sort by",
            SORT_OPTIONS,
            key=_k(prefix, "sort")
        )
    index += 1

    with columns[index]:
        st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
        st.button(
            "Clear filters",
            key=_k(prefix, "clear"),
            **ui.stretch(),
            on_click=_clear_filters,
            args=(prefix,)
        )

    # ---- Results ----
    try:
        resources = get_resources()
    except Exception as error:
        st.error(f"Unable to load resources: {error}")
        return

    results = _filter_and_sort(resources, user, prefix, forced_type, hide_own)
    limit = st.session_state[_k(prefix, "limit")]
    visible = results[:limit]

    st.markdown(
        f'<div class="cl-meta" style="margin:0.4rem 0 0.8rem 0">'
        f'<b>{len(results)}</b> resource{"" if len(results) == 1 else "s"} found</div>',
        unsafe_allow_html=True
    )

    if not results:
        ui.empty_state(
            "🔎",
            "No resources match your filters",
            "Try a different search, or clear the filters."
        )
        return

    for start in range(0, len(visible), 3):
        row = st.columns(3, gap="medium")
        for column, resource in zip(row, visible[start:start + 3]):
            with column:
                resource_card(resource, user, prefix)

    if len(results) > len(visible):
        left, middle, right = st.columns([2, 1, 2])
        with middle:
            st.button(
                f"Show more ({len(results) - len(visible)} left)",
                key=_k(prefix, "more"),
                **ui.stretch(),
                on_click=_load_more,
                args=(prefix,)
            )
