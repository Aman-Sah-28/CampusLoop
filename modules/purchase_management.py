import streamlit as st

from modules import ui
from modules.purchases import (
    get_purchase_requests_for_user,
    respond_to_purchase,
    cancel_purchase_request,
    confirm_purchase_received,
)


def show_purchase_management(user):
    ui.page_header(
        "Purchases",
        "Manage purchase requests and completed sales."
    )

    buyer_tab, seller_tab = st.tabs(
        ["My Purchase Requests", "Requests Received"]
    )

    with buyer_tab:
        requests = get_purchase_requests_for_user(
            user["uid"], "buyer_uid"
        )

        if not requests:
            ui.empty_state(
                "🛒",
                "No purchase requests",
                "Browse the marketplace to find items for sale."
            )

        for request in requests:
            status = request.get("status", "Pending")

            with ui.card_container():
                st.markdown(
                    f"### {ui.esc(request.get('resource_title', 'Item'))}"
                )
                st.write(f"Seller: {request.get('seller_name', '')}")
                st.write(f"Price: ₹{request.get('price', 0):,.2f}")
                st.write(f"Status: **{status}**")

                if status == "Pending":
                    if st.button(
                        "Cancel Request",
                        key=f"cancel_purchase_{request['id']}"
                    ):
                        try:
                            cancel_purchase_request(
                                request["id"], user
                            )
                            ui.flash("Purchase request cancelled.")
                            st.rerun()
                        except Exception as error:
                            st.error(str(error))

                elif status == "Approved":
                    st.info(
                        "Your purchase was approved. Coordinate "
                        "the handover with the seller in Messages."
                    )

                    if st.button(
                        "Confirm Item Received",
                        key=f"confirm_purchase_{request['id']}"
                    ):
                        try:
                            confirm_purchase_received(
                                request["id"], user
                            )
                            ui.flash("Purchase completed!")
                            st.rerun()
                        except Exception as error:
                            st.error(str(error))

                    with st.expander("Open purchase chat"):
                        from modules.messages import render_request_chat
                        render_request_chat(
                            user,
                            "purchase",
                            request["id"],
                            request.get("resource_title")
                        )

                elif status == "Completed":
                    st.success("Purchase completed.")

                elif status == "Rejected":
                    st.warning("The seller rejected your request.")

                elif status == "Cancelled":
                    st.caption("You cancelled this request.")

    with seller_tab:
        requests = get_purchase_requests_for_user(
            user["uid"], "seller_uid"
        )

        if not requests:
            ui.empty_state(
                "📦",
                "No purchase requests received",
                "Requests for your Sell listings will appear here."
            )

        for request in requests:
            status = request.get("status", "Pending")

            with ui.card_container():
                st.markdown(
                    f"### {ui.esc(request.get('resource_title', 'Item'))}"
                )
                st.write(f"Buyer: {request.get('buyer_name', '')}")
                st.write(f"Price: ₹{request.get('price', 0):,.2f}")
                st.write(f"Message: {request.get('message', '')}")
                st.write(f"Status: **{status}**")

                if status == "Pending":
                    approve_col, reject_col = st.columns(2)

                    with approve_col:
                        if st.button(
                            "Approve",
                            key=f"approve_purchase_{request['id']}",
                            type="primary"
                        ):
                            try:
                                respond_to_purchase(
                                    request["id"], user, True
                                )
                                ui.flash("Purchase request approved.")
                                st.rerun()
                            except Exception as error:
                                st.error(str(error))

                    with reject_col:
                        if st.button(
                            "Reject",
                            key=f"reject_purchase_{request['id']}"
                        ):
                            try:
                                respond_to_purchase(
                                    request["id"], user, False
                                )
                                ui.flash("Purchase request rejected.")
                                st.rerun()
                            except Exception as error:
                                st.error(str(error))

                elif status == "Approved":
                    st.info(
                        "Item reserved. Coordinate handover in Messages."
                    )
                    with st.expander("Open purchase chat"):
                        from modules.messages import render_request_chat
                        render_request_chat(
                            user,
                            "purchase",
                            request["id"],
                            request.get("resource_title")
                        )

                elif status == "Completed":
                    st.success("Sale completed.")

                elif status in ("Rejected", "Cancelled"):
                    st.caption(f"Request {status.lower()}.")
