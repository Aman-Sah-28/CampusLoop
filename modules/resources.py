
"""CampusLoop resource listing management."""

import cloudinary
import cloudinary.uploader
import streamlit as st
from firebase_admin import firestore as admin_firestore
from config.firebase_config import db
from modules import ui


CAMPUSES = [
    "Bangalore Central Campus",
    "Bangalore Bannerghatta Road Campus",
    "Bangalore Kengeri Campus",
    "Bangalore Yeshwanthpur Campus",
    "Delhi NCR Campus",
    "Pune Lavasa Campus"
]

CATEGORIES = [
    "Books",
    "Notes and Study Materials",
    "Electronics",
    "Lab Equipment",
    "Stationery",
    "Sports Equipment",
    "Other"
]

ACTIVE_STATUSES = ["Available", "Unavailable", "Borrowed", "Reserved"]
EDITABLE_STATUSES = ["Available", "Unavailable"]
CONDITIONS = ["New", "Like New", "Good", "Fair"]
RESOURCE_SECTIONS = ["Marketplace", "Add a Listing", "My Listings"]


# --------------------------------------------------
# CLOUDINARY IMAGE UPLOAD
# --------------------------------------------------

def upload_resource_image(uploaded_file):

    if uploaded_file is None:
        return None

    if uploaded_file.size > 5 * 1024 * 1024:
        raise ValueError("Image size must not exceed 5 MB.")

    allowed_extensions = ("jpg", "jpeg", "png", "webp")
    extension = uploaded_file.name.rsplit(".", 1)[-1].lower()

    if extension not in allowed_extensions:
        raise ValueError(
            "Only JPG, JPEG, PNG and WEBP images are supported."
        )

    cloudinary.config(
        cloud_name=st.secrets["cloudinary"]["cloud_name"],
        api_key=st.secrets["cloudinary"]["api_key"],
        api_secret=st.secrets["cloudinary"]["api_secret"],
        secure=True
    )

    result = cloudinary.uploader.upload(
        uploaded_file,
        folder="campusloop/resources",
        resource_type="image"
    )

    return result["secure_url"]


# --------------------------------------------------
# FETCH RESOURCES
# --------------------------------------------------

def get_resources():

    documents = db.collection("resources").stream()
    resources = []

    for document in documents:
        resource_data = document.to_dict()
        resource_data["id"] = document.id
        resources.append(resource_data)

    return resources


# --------------------------------------------------
# DUPLICATE LISTING CHECK
# --------------------------------------------------

def check_duplicate_listing(
    user_id,
    title,
    category,
    listing_type,
    campus,
    exclude_resource_id=None
):

    resources = get_resources()
    normalized_title = title.strip().casefold()

    for resource_data in resources:

        if resource_data.get("owner_uid") != user_id:
            continue

        if resource_data.get("id") == exclude_resource_id:
            continue

        if resource_data.get("status") not in ACTIVE_STATUSES:
            continue

        same_title = (
            resource_data.get("title", "").strip().casefold()
            == normalized_title
        )

        same_category = resource_data.get("category") == category
        same_type = resource_data.get("listing_type") == listing_type
        same_campus = resource_data.get("campus") == campus

        if same_title and same_category and same_type and same_campus:
            return True

    return False


# --------------------------------------------------
# ADD RESOURCE
# --------------------------------------------------

def add_resource(
    user,
    title,
    category,
    listing_type,
    description,
    condition,
    campus,
    image_file=None,
    price=None
):

    if not title.strip():
        raise ValueError("Please enter a resource name.")

    if not description.strip():
        raise ValueError("Please provide a description.")

    if listing_type == "Sell":
        if price is None or price <= 0:
            raise ValueError("Please enter a valid selling price.")

    duplicate = check_duplicate_listing(
        user["uid"],
        title,
        category,
        listing_type,
        campus
    )

    if duplicate:
        raise ValueError(
            "You already have an active listing with the same "
            "name, category, listing type and campus."
        )

    image_url = upload_resource_image(image_file)

    resource_data = {
        "title": title.strip(),
        "category": category,
        "listing_type": listing_type,
        "description": description.strip(),
        "condition": condition,
        "campus": campus,
        "owner_uid": user["uid"],
        "owner_name": user["name"],
        "owner_email": user["email"],
        "status": "Available",
        "image_url": image_url,
        "created_at": admin_firestore.SERVER_TIMESTAMP,
        "price": price if listing_type == "Sell" else None,
        "sale_status": "Available" if listing_type == "Sell" else None,
    }

    db.collection("resources").add(resource_data)


# --------------------------------------------------
# EDIT RESOURCE
# --------------------------------------------------

def edit_resource(
    resource_id,
    user,
    title,
    category,
    listing_type,
    description,
    condition,
    campus,
    image_file=None,
    price=None
):

    resource_ref = db.collection("resources").document(resource_id)
    resource_doc = resource_ref.get()

    if not resource_doc.exists:
        raise ValueError("Resource not found.")

    existing_resource = resource_doc.to_dict()

    if existing_resource.get("owner_uid") != user["uid"]:
        raise PermissionError(
            "You cannot edit another student's listing."
        )

    if existing_resource.get("status") not in EDITABLE_STATUSES:
        raise ValueError(
            "This listing cannot be edited while it is borrowed, "
            "reserved, claimed or removed."
        )

    if not title.strip():
        raise ValueError("Please enter a resource name.")

    if not description.strip():
        raise ValueError("Please provide a description.")

    if listing_type == "Sell":
        if price is None or price <= 0:
            raise ValueError("Please enter a valid selling price.")

    duplicate = check_duplicate_listing(
        user["uid"],
        title,
        category,
        listing_type,
        campus,
        exclude_resource_id=resource_id
    )

    if duplicate:
        raise ValueError(
            "Another active listing already has the same "
            "name, category, listing type and campus."
        )

    image_url = upload_resource_image(image_file)

    updates = {
        "title": title.strip(),
        "category": category,
        "listing_type": listing_type,
        "description": description.strip(),
        "condition": condition,
        "campus": campus,
        "updated_at": admin_firestore.SERVER_TIMESTAMP,
        "price": price if listing_type == "Sell" else None,
        "sale_status": "Available" if listing_type == "Sell" else None,
    }

    if image_url:
        updates["image_url"] = image_url

    resource_ref.update(updates)


# --------------------------------------------------
# MARK RESOURCE UNAVAILABLE
# --------------------------------------------------

def mark_unavailable(resource_id, user_id):

    ref = db.collection("resources").document(resource_id)
    document = ref.get()

    if not document.exists:
        raise ValueError("Resource not found.")

    resource_data = document.to_dict()

    if resource_data.get("owner_uid") != user_id:
        raise PermissionError(
            "You cannot modify another student's listing."
        )

    if resource_data.get("status") != "Available":
        raise ValueError(
            "Only available listings can be marked unavailable."
        )

    ref.update({
        "status": "Unavailable"
    })


# --------------------------------------------------
# REMOVE RESOURCE (SOFT DELETE)
# --------------------------------------------------

def remove_resource(resource_id, user_id):

    ref = db.collection("resources").document(resource_id)
    document = ref.get()

    if not document.exists:
        raise ValueError("Resource not found.")

    resource_data = document.to_dict()

    if resource_data.get("owner_uid") != user_id:
        raise PermissionError(
            "You cannot remove another student's listing."
        )

    status = resource_data.get("status", "Available")

    if status not in EDITABLE_STATUSES:
        raise ValueError(
            "Only Available or Unavailable listings can be removed. "
            "Borrowed, Reserved and Claimed resources cannot be removed."
        )

    ref.update({
        "status": "Removed",
        "removed_at": admin_firestore.SERVER_TIMESTAMP,
        "removed_by": user_id
    })


# ==================================================
# UI LAYER
# ==================================================


def show_browse_resources(user):

    from modules.marketplace import render_marketplace

    render_marketplace(user, prefix="mp")


def show_resource_card(resource_data, user):

    from modules.marketplace import resource_card

    resource_card(resource_data, user, "mp")


# --------------------------------------------------
# ADD RESOURCE FORM
# FIXED: DYNAMIC WIDGETS OUTSIDE st.form()
# --------------------------------------------------

def show_add_resource(user):

    ui.show_flash()

    st.subheader("Share a Resource")

    st.caption(
        "List an academic or useful item that another CHRIST student "
        "can borrow, receive as a donation or purchase."
    )

    nonce = st.session_state.setdefault("add_form_nonce", 0)

    form_col, preview_col = st.columns([3, 2], gap="large")

    # ----------------------------------------------
    # IMAGE UPLOAD AND PREVIEW
    # ----------------------------------------------

    with preview_col:

        image_file = st.file_uploader(
            "Resource image (optional)",
            type=["jpg", "jpeg", "png", "webp"],
            help="JPG, PNG or WEBP, up to 5 MB.",
            key=f"add_image_{nonce}"
        )

        if image_file is not None:

            if image_file.size > 5 * 1024 * 1024:
                st.error("Image size must not exceed 5 MB.")

            else:
                st.image(
                    image_file,
                    caption="Preview",
                    width=260
                )

        else:

            st.markdown(
                ui.image_block(None, "Other"),
                unsafe_allow_html=True
            )

            st.caption(
                "A placeholder is shown if no image is added."
            )

    # ----------------------------------------------
    # LISTING INPUTS
    # ----------------------------------------------

    with form_col:

        title = st.text_input(
            "Resource name",
            placeholder="Example: Python Programming Textbook",
            max_chars=100,
            key=f"add_title_{nonce}"
        )

        left, right = st.columns(2)

        with left:

            category = st.selectbox(
                "Category",
                CATEGORIES,
                key=f"add_category_{nonce}"
            )

        with right:

            condition = st.selectbox(
                "Condition",
                CONDITIONS,
                key=f"add_condition_{nonce}"
            )

        # IMPORTANT: Radio button is outside st.form().
        # Selecting Sell immediately reruns the app.

        listing_type = st.radio(
            "What would you like to do?",
            ["Lend", "Donate", "Sell"],
            horizontal=True,
            key=f"add_listing_type_{nonce}"
        )

        # ------------------------------------------
        # DYNAMIC SELLING PRICE
        # ------------------------------------------

        price = None

        if listing_type == "Sell":

            price = st.number_input(
                "Selling price (₹)",
                min_value=1,
                max_value=1000000,
                step=10,
                value=100,
                help="Enter the price at which you want to sell this item.",
                key=f"add_price_{nonce}"
            )

        description = st.text_area(
            "Description",
            placeholder="Describe the resource and any important details...",
            max_chars=1000,
            key=f"add_description_{nonce}"
        )

        campus = st.selectbox(
            "Your campus",
            CAMPUSES,
            index=(
                CAMPUSES.index(user["campus"])
                if user.get("campus") in CAMPUSES
                else 0
            ),
            key=f"add_campus_{nonce}"
        )

        # ------------------------------------------
        # PUBLISH BUTTON
        # ------------------------------------------

        submitted = st.button(
            "Publish Listing",
            type="primary",
            **ui.stretch(),
            key=f"publish_listing_{nonce}"
        )

        if submitted:

            if not title.strip():

                st.error("Please enter a resource name.")

            elif not description.strip():

                st.error("Please provide a description.")

            elif (
                image_file is not None
                and image_file.size > 5 * 1024 * 1024
            ):

                st.error("Image size must not exceed 5 MB.")

            elif listing_type == "Sell" and (
                price is None or price <= 0
            ):

                st.error("Please enter a valid selling price.")

            else:

                try:

                    if image_file is not None:
                        image_file.seek(0)

                    add_resource(
                        user=user,
                        title=title,
                        category=category,
                        listing_type=listing_type,
                        description=description,
                        condition=condition,
                        campus=campus,
                        image_file=image_file,
                        price=price
                    )

                    st.session_state["add_form_nonce"] = nonce + 1

                    ui.flash(
                        "Your resource has been listed successfully!"
                    )

                    st.rerun()

                except Exception as error:

                    st.error(
                        f"Unable to publish listing: {error}"
                    )


# --------------------------------------------------
# EDIT RESOURCE FORM
# --------------------------------------------------

def show_edit_resource_form(resource_data, user):

    with st.expander("✏️ Edit Listing"):

        current_category = resource_data.get(
            "category", "Other"
        )

        current_type = resource_data.get(
            "listing_type", "Lend"
        )

        current_condition = resource_data.get(
            "condition", "Good"
        )

        current_campus = resource_data.get(
            "campus", CAMPUSES[0]
        )

        if current_category not in CATEGORIES:
            current_category = "Other"

        if current_type not in ["Lend", "Donate", "Sell"]:
            current_type = "Lend"

        if current_condition not in CONDITIONS:
            current_condition = "Good"

        if current_campus not in CAMPUSES:
            current_campus = CAMPUSES[0]

        with st.form(f"edit_resource_{resource_data['id']}"):

            title = st.text_input(
                "Resource name",
                value=resource_data.get("title", ""),
                max_chars=100
            )

            category = st.selectbox(
                "Category",
                CATEGORIES,
                index=CATEGORIES.index(current_category)
            )

            listing_type = st.radio(
                "Listing type",
                ["Lend", "Donate", "Sell"],
                index=["Lend", "Donate", "Sell"].index(current_type),
                horizontal=True
            )

            price = None

            if listing_type == "Sell":

                existing_price = resource_data.get("price", 100)

                try:
                    existing_price = int(existing_price)
                except (TypeError, ValueError):
                    existing_price = 100

                existing_price = max(
                    1,
                    min(1000000, existing_price)
                )

                price = st.number_input(
                    "Selling price (₹)",
                    min_value=1,
                    max_value=1000000,
                    step=10,
                    value=existing_price,
                    key=f"edit_price_{resource_data['id']}"
                )

            description = st.text_area(
                "Description",
                value=resource_data.get("description", ""),
                max_chars=1000
            )

            condition = st.selectbox(
                "Condition",
                CONDITIONS,
                index=CONDITIONS.index(current_condition)
            )

            campus = st.selectbox(
                "Campus",
                CAMPUSES,
                index=CAMPUSES.index(current_campus)
            )

            image_file = st.file_uploader(
                "Replace image (optional)",
                type=["jpg", "jpeg", "png", "webp"],
                key=f"edit_image_{resource_data['id']}"
            )

            submitted = st.form_submit_button(
                "Save Changes",
                type="primary",
                **ui.stretch()
            )

            if submitted:

                if not title.strip():

                    st.error("Please enter a resource name.")

                elif not description.strip():

                    st.error("Please provide a description.")

                elif listing_type == "Sell" and (
                    price is None or price <= 0
                ):

                    st.error("Please enter a valid selling price.")

                else:

                    try:

                        edit_resource(
                            resource_id=resource_data["id"],
                            user=user,
                            title=title,
                            category=category,
                            listing_type=listing_type,
                            description=description,
                            condition=condition,
                            campus=campus,
                            image_file=image_file,
                            price=price
                        )

                        ui.flash("Your listing has been updated.")
                        st.rerun()

                    except Exception as error:

                        st.error(
                            f"Unable to update listing: {error}"
                        )


# --------------------------------------------------
# MY LISTINGS
# --------------------------------------------------

def _my_listing_card(resource_data, user):

    status = resource_data.get("status", "Available")
    category = resource_data.get("category", "Other")
    rid = resource_data["id"]

    with ui.card_container():

        image_col, info_col = st.columns(
            [1, 3],
            gap="medium"
        )

        with image_col:

            st.markdown(
                ui.image_block(
                    resource_data.get("image_url"),
                    category
                ),
                unsafe_allow_html=True
            )

        with info_col:

            st.markdown(
                f'<div class="cl-card-title" style="min-height:0">'
                f'{ui.esc(resource_data.get("title", "Untitled"))}</div>'
                '<div class="cl-row">'
                + ui.type_chip(
                    resource_data.get("listing_type", "Lend")
                )
                + f'<span class="cl-chip">{ui.CATEGORY_ICONS.get(category, "📦")} {ui.esc(category)}</span>'
                + f'<span class="cl-chip">{ui.esc(resource_data.get("condition", ""))}</span>'
                + ui.status_badge(status)
                + "</div>"
                f'<div class="cl-meta">📍 {ui.esc(resource_data.get("campus", ""))}</div>',
                unsafe_allow_html=True
            )

            if resource_data.get("listing_type") == "Sell":

                st.markdown(
                    f"**Price: ₹{resource_data.get('price', 0):,.2f}**"
                )

        if status in ("Borrowed", "Reserved", "Claimed", "Sold"):

            st.caption(
                "This listing is part of an active or completed "
                "transaction, so it can't be edited or removed."
            )

        if status in EDITABLE_STATUSES:

            show_edit_resource_form(resource_data, user)

            action_cols = st.columns(2)

            with action_cols[0]:

                if status == "Available":

                    if st.button(
                        "Mark Unavailable",
                        key=f"unavailable_{rid}",
                        **ui.stretch()
                    ):

                        try:

                            mark_unavailable(rid, user["uid"])
                            ui.flash("Listing marked unavailable.")
                            st.rerun()

                        except Exception as error:

                            st.error(str(error))

            confirm_key = f"confirm_remove_{rid}"

            with action_cols[1]:

                if st.button(
                    "Remove Listing",
                    key=f"remove_{rid}",
                    **ui.stretch()
                ):

                    st.session_state[confirm_key] = True

            if st.session_state.get(confirm_key, False):

                st.warning(
                    "This hides the listing from browsing. "
                    "Its Firestore record and transaction references "
                    "will be preserved."
                )

                confirm_col, cancel_col = st.columns(2)

                with confirm_col:

                    if st.button(
                        "Confirm Removal",
                        key=f"confirm_remove_button_{rid}",
                        type="primary",
                        **ui.stretch()
                    ):

                        try:

                            remove_resource(rid, user["uid"])
                            st.session_state.pop(confirm_key, None)
                            ui.flash("Listing removed.")
                            st.rerun()

                        except Exception as error:

                            st.error(str(error))

                with cancel_col:

                    if st.button(
                        "Keep Listing",
                        key=f"cancel_remove_{rid}",
                        **ui.stretch()
                    ):

                        st.session_state.pop(confirm_key, None)
                        st.rerun()


def show_my_listings(user):

    ui.show_flash()
    st.subheader("My Listings")

    try:

        my_resources = (
            db.collection("resources")
            .where("owner_uid", "==", user["uid"])
            .stream()
        )

        my_resources = [
            {**doc.to_dict(), "id": doc.id}
            for doc in my_resources
        ]

        if not my_resources:

            ui.empty_state(
                "📦",
                "You haven't published any resources yet",
                "Use the “Add a Listing” section to share your first item."
            )

            return

        active_resources = [
            item for item in my_resources
            if item.get("status") != "Removed"
        ]

        removed_resources = [
            item for item in my_resources
            if item.get("status") == "Removed"
        ]

        active_resources.sort(
            key=lambda r: ui.timestamp_key(r.get("created_at")),
            reverse=True
        )

        st.caption(
            f"{len(active_resources)} active listings · "
            f"{len(removed_resources)} removed listings in history"
        )

        for resource_data in active_resources:

            _my_listing_card(resource_data, user)

        with st.expander(
            f"Listing History ({len(removed_resources)} removed)"
        ):

            if not removed_resources:

                st.info("No removed listings in your history.")

            else:

                for resource_data in removed_resources:

                    st.markdown(
                        f"**{resource_data.get('title', 'Untitled')}** "
                        + ui.status_badge("Removed"),
                        unsafe_allow_html=True
                    )

                    st.caption(
                        f"{resource_data.get('category', 'Other')} · "
                        f"{resource_data.get('campus', 'Not specified')}"
                    )

                    st.write(
                        resource_data.get(
                            "description",
                            "No description provided."
                        )
                    )

                    st.divider()

    except Exception as error:

        st.error(
            f"Unable to load your listings: {error}"
        )


# --------------------------------------------------
# MAIN RESOURCE PAGE
# --------------------------------------------------

def show_resources(user):

    ui.page_header(
        "Marketplace",
        "Discover, lend, donate and sell resources across CHRIST campuses."
    )

    section = ui.pill_select(
        "Section",
        RESOURCE_SECTIONS,
        key="res_section"
    )

    if section == "Marketplace":

        show_browse_resources(user)

    elif section == "Add a Listing":

        show_add_resource(user)

    else:

        show_my_listings(user)
