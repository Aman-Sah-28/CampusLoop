"""End-to-end UI flow tests using Streamlit's AppTest and a fake Firestore.

They drive the real app.py and the real business-logic functions; only the
Firestore client is replaced. Run with:  pytest -q
"""

import pytest

from tests.helpers import (
    ADMIN, ALICE, BOB, app_as, btn, make_db, switch_user, texts
)


@pytest.fixture()
def db():
    return make_db()


def nav_labels(at):
    return [b.label for b in at.sidebar.button if b.key and b.key.startswith("nav_")]


def no_exceptions(at):
    assert not at.exception, [str(e.value) for e in at.exception]


# ---------------------------------------------------------------- rendering

PAGES = ["Dashboard", "Resources", "Borrowings", "Donations",
         "Notifications", "My Profile"]


@pytest.mark.parametrize("who", [ALICE, BOB, ADMIN])
def test_every_student_page_renders(db, who):
    at = app_as(who)
    for page in PAGES:
        at.session_state["nav_page"] = page
        at.run()
        no_exceptions(at)


def test_auth_page_renders_when_logged_out(db):
    from streamlit.testing.v1 import AppTest
    from tests.helpers import APP_PATH
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    no_exceptions(at)
    labels = [t.label for t in at.text_input]
    assert "University / Email Address" in labels and "Full Name" in labels


def test_login_form_validates_empty_fields(db):
    from streamlit.testing.v1 import AppTest
    from tests.helpers import APP_PATH
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    [b for b in at.button if b.label == "Login"][0].click().run()
    assert any("enter your email and password" in e.value for e in at.error)


# ------------------------------------------------------- role-based access

def test_student_nav_has_no_admin_entry(db):
    at = app_as(ALICE).run()
    assert not any("Admin" in label for label in nav_labels(at))


def test_student_with_stale_admin_nav_falls_back_to_dashboard(db):
    at = app_as(ALICE, "Admin").run()
    no_exceptions(at)
    assert at.session_state["nav_page"] == "Dashboard"
    assert not any("Administration" in m.value for m in at.markdown)


def test_admin_nav_has_admin_entry_and_all_sections(db):
    at = app_as(ADMIN, "Admin").run()
    no_exceptions(at)
    assert any("Admin" in label for label in nav_labels(at))
    for section in ["Dashboard", "Students", "Resources",
                    "Borrowings", "Donations", "Analytics"]:
        at.session_state["admin_section"] = section
        at.run()
        no_exceptions(at)


def test_show_admin_denies_non_admin_directly(db):
    from streamlit.testing.v1 import AppTest

    def script():
        from modules.admin import show_admin
        show_admin({"uid": "bob", "role": "student", "name": "x"})

    at = AppTest.from_function(script, default_timeout=30).run()
    assert any("Access denied" in e.value for e in at.error)


# ------------------------------------------------------------- marketplace

def test_marketplace_lists_cards_with_actions(db):
    at = app_as(BOB, "Resources").run()
    no_exceptions(at)
    keys = [b.key for b in at.button]
    assert "mp_view_r_lend" in keys and "mp_view_r_donate" in keys
    assert "mp_view_r_bob" in keys            # own listing still visible
    assert "mp_own_r_bob" in keys             # ...but flagged, and disabled
    assert btn(at, "mp_own_r_bob").disabled


def test_search_category_type_and_sort_filters(db):
    at = app_as(BOB, "Resources").run()

    at.session_state["mp_search"] = "graph"
    at.run()
    keys = [b.key for b in at.button]
    assert "mp_view_r_donate" in keys and "mp_view_r_lend" not in keys

    btn(at, "mp_clear").click().run()
    assert at.session_state["mp_search"] == ""

    at.session_state["mp_type"] = "Lend"
    at.run()
    keys = [b.key for b in at.button]
    assert "mp_view_r_donate" not in keys and "mp_view_r_lend" in keys

    btn(at, "mp_clear").click().run()
    at.session_state["mp_category"] = "Electronics"
    at.run()
    keys = [b.key for b in at.button]
    assert keys.count("mp_view_r_bob") == 1 and "mp_view_r_lend" not in keys

    btn(at, "mp_clear").click().run()
    at.session_state["mp_campus"] = "Pune Lavasa Campus"
    at.run()
    keys = [b.key for b in at.button]
    assert "mp_view_r_bob" in keys and "mp_view_r_lend" not in keys


def test_sorting_orders(db):
    at = app_as(BOB, "Resources").run()

    def order():
        return [b.key for b in at.button if b.key and b.key.startswith("mp_view_")]

    assert order() == ["mp_view_r_donate", "mp_view_r_bob", "mp_view_r_lend"]  # newest
    at.session_state["mp_sort"] = "Oldest"; at.run()
    assert order() == ["mp_view_r_lend", "mp_view_r_bob", "mp_view_r_donate"]
    at.session_state["mp_sort"] = "A-Z"; at.run()
    assert order() == ["mp_view_r_donate", "mp_view_r_lend", "mp_view_r_bob"]


def test_unavailable_and_removed_hidden_from_default_view(db):
    db.data["resources"]["r_lend"]["status"] = "Borrowed"
    db.data["resources"]["r_donate"]["status"] = "Removed"
    at = app_as(BOB, "Resources").run()
    keys = [b.key for b in at.button]
    assert "mp_view_r_lend" not in keys and "mp_view_r_donate" not in keys
    at.session_state["mp_avail"] = "All"; at.run()
    keys = [b.key for b in at.button]
    assert "mp_view_r_lend" in keys and "mp_view_r_donate" not in keys   # removed never shown
    assert btn(at, "mp_na_r_lend").disabled                              # no action on Borrowed


def test_detail_view_and_back(db):
    at = app_as(BOB, "Resources").run()
    btn(at, "mp_view_r_lend").click().run()
    no_exceptions(at)
    assert at.session_state["mp_selected"] == "r_lend"
    assert "Python Textbook" in texts(at)
    assert "Send Borrowing Request" in [b.label for b in at.button]
    btn(at, "mp_back").click().run()
    assert "mp_selected" not in at.session_state


def test_owner_cannot_request_own_resource(db):
    at = app_as(ALICE, "Resources", mp_selected="r_lend").run()
    no_exceptions(at)
    assert "own listing" in texts(at)
    assert "Send Borrowing Request" not in [b.label for b in at.button]


def test_backend_still_blocks_own_resource(db):
    from modules.borrowings import create_borrow_request
    from modules.donations import create_donation_request
    with pytest.raises(ValueError, match="own resource"):
        create_borrow_request(ALICE, "r_lend", "hi", 7)
    with pytest.raises(ValueError, match="own donation"):
        create_donation_request(ALICE, "r_donate", "hi")


# --------------------------------------------------- borrowing lifecycle

def _submit(at, label):
    [b for b in at.button if b.label == label][0].click().run()


def test_full_borrowing_lifecycle(db):
    # Bob requests Alice's book from the detail page.
    at = app_as(BOB, "Resources", mp_selected="r_lend").run()
    at.text_area(key="mp_detailform_r_lend_message").set_value("Need it for exams")
    at.selectbox(key="mp_detailform_r_lend_days").set_value(14)
    _submit(at, "Send Borrowing Request")
    no_exceptions(at)

    req = db.data["borrowing_requests"]["r_lend_bob"]
    assert req["status"] == "Pending" and req["requested_days"] == 14
    assert any(n["recipient_uid"] == "alice" and n["type"] == "borrowing_new"
               for n in db.data["notifications"].values())

    # Duplicate request is blocked by the UI (existing active request).
    at.session_state["nav_page"] = "Resources"
    at.session_state["mp_selected"] = "r_lend"
    at.run()
    assert "active request" in texts(at)

    # Alice sees it under Requests Received and approves.
    switch_user(at, ALICE, "Borrowings", bw_section="Requests Received")
    at.run(); no_exceptions(at)
    assert "mp_selected" not in at.session_state    # leaving the page closes detail
    btn(at, "approve_r_lend_bob").click().run(); no_exceptions(at)
    assert db.data["borrowing_requests"]["r_lend_bob"]["status"] == "Approved"
    assert db.data["resources"]["r_lend"]["status"] == "Borrowed"

    # Bob requests return.
    switch_user(at, BOB, "Borrowings", bw_section="My Requests")
    at.run(); btn(at, "return_r_lend_bob").click().run(); no_exceptions(at)
    assert db.data["borrowing_requests"]["r_lend_bob"]["status"] == "Return Requested"

    # Alice confirms the return.
    switch_user(at, ALICE, "Borrowings", bw_section="Requests Received")
    at.run(); btn(at, "confirm_r_lend_bob").click().run(); no_exceptions(at)
    assert db.data["borrowing_requests"]["r_lend_bob"]["status"] == "Returned"
    assert db.data["resources"]["r_lend"]["status"] == "Available"

    # It now appears in History for both sides.
    for who in (ALICE, BOB):
        switch_user(at, who, "Borrowings", bw_section="History")
        at.run(); no_exceptions(at)
        assert "Python Textbook" in texts(at)


def test_borrow_reject_and_cancel(db):
    from modules.borrowings import create_borrow_request
    create_borrow_request(BOB, "r_lend", "please", 3)

    at = app_as(BOB, "Borrowings", bw_section="My Requests").run()
    btn(at, "cancel_r_lend_bob").click().run(); no_exceptions(at)
    assert db.data["borrowing_requests"]["r_lend_bob"]["status"] == "Cancelled"

    create_borrow_request(BOB, "r_lend", "again", 3)   # new request after cancel
    switch_user(at, ALICE, "Borrowings", bw_section="Requests Received")
    at.run(); btn(at, "reject_r_lend_bob").click().run(); no_exceptions(at)
    assert db.data["borrowing_requests"]["r_lend_bob"]["status"] == "Rejected"
    assert db.data["resources"]["r_lend"]["status"] == "Available"


def test_borrow_form_requires_message(db):
    at = app_as(BOB, "Resources", mp_selected="r_lend").run()
    _submit(at, "Send Borrowing Request")
    assert any("enter a message" in e.value for e in at.error)
    assert not db.data.get("borrowing_requests")


def test_borrow_from_card_popover(db):
    at = app_as(BOB, "Borrowings", bw_section="Browse").run()
    no_exceptions(at)
    keys = [b.key for b in at.button]
    assert "bw_view_r_lend" in keys
    assert "bw_view_r_donate" not in keys     # donations excluded from borrow browse
    assert "bw_view_r_bob" not in keys        # own listing hidden
    at.text_area(key="bw_cardform_r_lend_message").set_value("quick one")
    _submit(at, "Send Borrowing Request")
    no_exceptions(at)
    assert db.data["borrowing_requests"]["r_lend_bob"]["status"] == "Pending"


# --------------------------------------------------- donation lifecycle

def test_full_donation_lifecycle(db):
    at = app_as(BOB, "Donations", bw_section="Browse").run()
    no_exceptions(at)
    keys = [b.key for b in at.button]
    assert "dn_view_r_donate" in keys and "dn_view_r_lend" not in keys

    at.text_area(key="dn_cardform_r_donate_message").set_value("For my lab")
    _submit(at, "Request Donation")
    no_exceptions(at)
    assert db.data["donation_requests"]["r_donate_bob"]["status"] == "Pending"

    switch_user(at, ALICE, "Donations", dn_section="Requests Received")
    at.run(); no_exceptions(at)
    btn(at, "approve_donation_r_donate_bob").click().run(); no_exceptions(at)
    assert db.data["donation_requests"]["r_donate_bob"]["status"] == "Approved"
    assert db.data["resources"]["r_donate"]["status"] == "Reserved"

    switch_user(at, BOB, "Donations", dn_section="My Requests")
    at.run(); no_exceptions(at)
    assert "Reserved" in texts(at)                        # Reserved badge shown
    btn(at, "received_donation_r_donate_bob").click().run(); no_exceptions(at)
    assert db.data["donation_requests"]["r_donate_bob"]["status"] == "Completed"
    assert db.data["resources"]["r_donate"]["status"] == "Claimed"

    switch_user(at, BOB, "Donations", dn_section="History")
    at.run(); no_exceptions(at)
    assert "Graph Paper Pack" in texts(at) and "Claimed" in texts(at)


def test_donation_reject_and_cancel(db):
    from modules.donations import create_donation_request
    create_donation_request(BOB, "r_donate", "pls")
    at = app_as(BOB, "Donations", dn_section="My Requests").run()
    btn(at, "cancel_donation_r_donate_bob").click().run(); no_exceptions(at)
    assert db.data["donation_requests"]["r_donate_bob"]["status"] == "Cancelled"

    create_donation_request(BOB, "r_donate", "again")
    switch_user(at, ALICE, "Donations", dn_section="Requests Received")
    at.run(); btn(at, "reject_donation_r_donate_bob").click().run()
    assert db.data["donation_requests"]["r_donate_bob"]["status"] == "Rejected"
    assert db.data["resources"]["r_donate"]["status"] == "Available"


# ----------------------------------------------------------- notifications

def test_notifications_read_and_mark_all(db):
    from modules.borrowings import create_borrow_request
    from modules.donations import create_donation_request
    create_borrow_request(BOB, "r_lend", "hi", 7)
    create_donation_request(BOB, "r_donate", "hi")

    at = app_as(ALICE, "Notifications").run(); no_exceptions(at)
    unread_keys = [b.key for b in at.button if b.key and b.key.startswith("read_")]
    assert len(unread_keys) == 2
    assert any("Notifications" in l and "(2)" in l for l in nav_labels(at))  # unread badge

    btn(at, unread_keys[0]).click().run(); no_exceptions(at)
    assert sum(n["read"] for n in db.data["notifications"].values()) == 1

    btn(at, "notif_mark_all").click().run(); no_exceptions(at)
    assert all(n["read"] for n in db.data["notifications"].values())
    assert not any("Notifications" in l and "(" in l for l in nav_labels(at))


def test_user_cannot_mark_others_notifications(db):
    from modules.borrowings import create_borrow_request
    from modules.notifications import mark_notification_read
    create_borrow_request(BOB, "r_lend", "hi", 7)
    nid = next(iter(db.data["notifications"]))
    with pytest.raises(PermissionError):
        mark_notification_read(nid, "bob")


# ------------------------------------------------------ listings management

def test_add_listing_validation_and_success(db):
    at = app_as(ALICE, "Resources", res_section="Add a Listing").run()
    no_exceptions(at)
    _submit(at, "Publish Listing")
    assert any("resource name" in e.value for e in at.error)

    at.text_input[0].set_value("Chemistry Lab Coat")
    _submit(at, "Publish Listing")
    assert any("description" in e.value for e in at.error)

    at.text_area[0].set_value("Size M, washed")
    _submit(at, "Publish Listing")
    no_exceptions(at)
    created = [r for r in db.data["resources"].values() if r["title"] == "Chemistry Lab Coat"]
    assert len(created) == 1 and created[0]["status"] == "Available"
    assert created[0]["owner_uid"] == "alice"


def test_add_listing_duplicate_rejected(db):
    at = app_as(ALICE, "Resources", res_section="Add a Listing").run()
    at.text_input[0].set_value("Python Textbook")
    at.text_area[0].set_value("dup")
    _submit(at, "Publish Listing")
    assert any("already have an active listing" in e.value for e in at.error)


def test_quick_action_preselects_listing_type(db):
    at = app_as(ALICE, "Dashboard").run()
    btn(at, "dash_donate").click().run(); no_exceptions(at)
    assert at.session_state["nav_page"] == "Resources"
    assert at.session_state["res_section"] == "Add a Listing"
    assert at.radio(key="add_listing_type").value == "Donate"


def test_dashboard_view_shortcut_opens_detail(db):
    at = app_as(BOB, "Dashboard").run()
    btn(at, "dash_view_r_lend").click().run(); no_exceptions(at)
    assert at.session_state["nav_page"] == "Resources"
    assert at.session_state["mp_selected"] == "r_lend"
    assert "Python Textbook" in texts(at)


def test_my_listings_unavailable_and_remove(db):
    at = app_as(ALICE, "Resources", res_section="My Listings").run()
    no_exceptions(at)
    btn(at, "unavailable_r_lend").click().run(); no_exceptions(at)
    assert db.data["resources"]["r_lend"]["status"] == "Unavailable"

    btn(at, "remove_r_lend").click().run()
    btn(at, "confirm_remove_button_r_lend").click().run(); no_exceptions(at)
    assert db.data["resources"]["r_lend"]["status"] == "Removed"


def test_borrowed_listing_cannot_be_edited_or_removed(db):
    from modules.borrowings import create_borrow_request, update_request_status
    create_borrow_request(BOB, "r_lend", "hi", 7)
    update_request_status("r_lend_bob", ALICE, "approve")

    at = app_as(ALICE, "Resources", res_section="My Listings").run()
    no_exceptions(at)
    keys = [b.key for b in at.button]
    assert "remove_r_lend" not in keys and "unavailable_r_lend" not in keys
    assert "remove_r_donate" in keys


def test_edit_listing(db):
    before = {k: v["title"] for k, v in db.data["resources"].items()}
    at = app_as(ALICE, "Resources", res_section="My Listings").run()
    form_title = [t for t in at.text_input if t.label == "Resource name"][0]
    form_title.set_value("Renamed Item")
    [b for b in at.button if b.label == "Save Changes"][0].click().run()
    no_exceptions(at)
    changed = [k for k, v in db.data["resources"].items() if v["title"] != before[k]]
    assert len(changed) == 1
    assert db.data["resources"][changed[0]]["title"] == "Renamed Item"
    assert db.data["resources"][changed[0]]["owner_uid"] == "alice"


def test_add_listing_keeps_input_on_validation_error(db):
    at = app_as(ALICE, "Resources", res_section="Add a Listing").run()
    at.text_input[0].set_value("Half Typed Title")
    _submit(at, "Publish Listing")
    assert any("description" in e.value for e in at.error)
    assert at.text_input[0].value == "Half Typed Title"      # not wiped


# ----------------------------------------------------------------- profile

def test_profile_update_syncs_session(db):
    at = app_as(ALICE, "My Profile").run(); no_exceptions(at)
    [t for t in at.text_input if t.label == "Full Name"][0].set_value("Alice Renamed")
    [b for b in at.button if b.label == "Save Changes"][0].click().run()
    no_exceptions(at)
    assert db.data["users"]["alice"]["name"] == "Alice Renamed"
    assert at.session_state["user"]["name"] == "Alice Renamed"
    assert db.data["users"]["alice"]["role"] == "student"     # role untouched


def test_profile_rejects_empty_name(db):
    at = app_as(ALICE, "My Profile").run()
    [t for t in at.text_input if t.label == "Full Name"][0].set_value("   ")
    [b for b in at.button if b.label == "Save Changes"][0].click().run()
    assert any("full name" in e.value for e in at.error)
    assert db.data["users"]["alice"]["name"] == "Alice Owner"


# ------------------------------------------------------------------ admin

def test_admin_can_remove_listing_but_not_borrowed(db):
    at = app_as(ADMIN, "Admin", admin_section="Resources").run(); no_exceptions(at)
    btn(at, "admin_remove_r_donate").click().run(); no_exceptions(at)
    assert db.data["resources"]["r_donate"]["status"] == "Removed"

    db.data["resources"]["r_lend"]["status"] = "Borrowed"
    at.run()
    assert "admin_remove_r_lend" not in [b.key for b in at.button]


def test_sidebar_navigation_buttons_switch_pages(db):
    at = app_as(ALICE, "Dashboard").run()
    btn(at, "nav_Donations").click().run(); no_exceptions(at)
    assert at.session_state["nav_page"] == "Donations"
    assert [b for b in at.sidebar.button if b.key == "nav_Donations"][0].proto.type == "primary"


def test_logout_clears_session(db):
    at = app_as(ALICE, "Dashboard").run()
    [b for b in at.sidebar.button if b.label == "Logout"][0].click().run()
    assert "logged_in" not in at.session_state
    assert [t.label for t in at.text_input][:1] == ["University / Email Address"]
