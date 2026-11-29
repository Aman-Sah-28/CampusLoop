
import pandas as pd
import plotly.express as px
import streamlit as st

from config.firebase_config import db
from modules import ui

CHART_COLOURS = [
    "#0e9aa7", "#1b2a4a", "#38bdf8", "#f59e0b",
    "#6b3fa0", "#1b7a3d", "#b42318", "#64748b"
]


# --------------------------------------------------
# FETCH FIRESTORE DATA
# --------------------------------------------------

def fetch_records(collection_name):

    documents = db.collection(collection_name).stream()

    records = []

    for document in documents:
        record = document.to_dict()
        record["id"] = document.id
        records.append(record)

    return records


# --------------------------------------------------
# CHART HELPERS
# --------------------------------------------------

def _style(figure, height=320):
    figure.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=40, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, Segoe UI, sans-serif", color=ui.TEXT),
        title_font=dict(size=15),
        showlegend=False,
        colorway=CHART_COLOURS
    )
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(gridcolor="#e3e8ef")
    return figure


def bar_chart(counts, label, value_label, title, horizontal=False):
    """Render a bar chart from a {label: count} dict."""
    frame = pd.DataFrame(
        list(counts.items()),
        columns=[label, value_label]
    )

    if horizontal:
        figure = px.bar(
            frame, x=value_label, y=label, orientation="h", title=title,
            color_discrete_sequence=[CHART_COLOURS[0]]
        )
        figure.update_yaxes(autorange="reversed")
    else:
        figure = px.bar(
            frame, x=label, y=value_label, title=title,
            color_discrete_sequence=[CHART_COLOURS[0]]
        )

    st.plotly_chart(_style(figure), **ui.stretch())


def donut_chart(counts, title):
    """Render a donut from a {label: count} dict (zero slices omitted)."""
    data = {k: v for k, v in counts.items() if v}

    if not data:
        st.info("No data to chart yet.")
        return

    figure = px.pie(
        names=list(data.keys()),
        values=list(data.values()),
        hole=0.55,
        title=title,
        color_discrete_sequence=CHART_COLOURS
    )
    figure.update_traces(textinfo="label+value")
    st.plotly_chart(_style(figure), **ui.stretch())


# --------------------------------------------------
# STUDENT ANALYTICS
# --------------------------------------------------

def show_student_analytics(users):

    st.subheader("Student Analytics")

    total_students = len(users)

    campus_counts = {}

    for user in users:

        campus = user.get("campus", "Not specified")

        campus_counts[campus] = campus_counts.get(campus, 0) + 1

    ui.stat_row([("🎓", total_students, "Total registered students")])

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    if campus_counts:
        bar_chart(
            campus_counts, "Campus", "Students",
            "Students by campus", horizontal=True
        )

    else:
        st.info("No student data available.")


# --------------------------------------------------
# RESOURCE ANALYTICS
# --------------------------------------------------

def show_resource_analytics(resources):

    st.subheader("Resource Analytics")

    total = len(resources)

    statuses = [
        "Available",
        "Borrowed",
        "Reserved",
        "Claimed",
        "Unavailable",
        "Removed"
    ]

    status_counts = {
        status: sum(
            1 for resource in resources
            if resource.get("status") == status
        )
        for status in statuses
    }

    ui.stat_row([
        ("📦", total, "Total resources"),
        ("🟢", status_counts["Available"], "Available"),
        ("📤", status_counts["Borrowed"], "Borrowed"),
    ])
    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    ui.stat_row([
        ("🔒", status_counts["Reserved"], "Reserved"),
        ("🎉", status_counts["Claimed"], "Claimed"),
        ("🗑️", status_counts["Removed"], "Removed"),
    ])

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    left, right = st.columns(2)

    with left:
        donut_chart(status_counts, "Resource status distribution")

    # Resource categories
    category_counts = {}

    for resource in resources:

        category = resource.get("category", "Other")

        category_counts[category] = (
            category_counts.get(category, 0) + 1
        )

    with right:
        if category_counts:
            bar_chart(
                category_counts, "Category", "Resources",
                "Resources by category", horizontal=True
            )
        else:
            st.info("No resource categories available.")


# --------------------------------------------------
# CAMPUS RESOURCE ANALYTICS
# --------------------------------------------------

def show_campus_analytics(resources):

    st.subheader("Campus-wise Resource Distribution")

    campus_counts = {}

    for resource in resources:

        campus = resource.get("campus", "Not specified")

        campus_counts[campus] = (
            campus_counts.get(campus, 0) + 1
        )

    if campus_counts:
        bar_chart(
            campus_counts, "Campus", "Resources",
            "Resources by campus", horizontal=True
        )

    else:
        st.info("No campus resource data available.")


# --------------------------------------------------
# BORROWING ANALYTICS
# --------------------------------------------------

def show_borrowing_analytics(borrowings):

    st.subheader("Borrowing Analytics")

    statuses = [
        "Pending",
        "Approved",
        "Rejected",
        "Cancelled",
        "Return Requested",
        "Returned"
    ]

    status_counts = {
        status: sum(
            1 for request in borrowings
            if request.get("status") == status
        )
        for status in statuses
    }

    total = len(borrowings)

    ui.stat_row([
        ("📚", total, "Total requests"),
        ("⏳", status_counts["Pending"], "Pending"),
        ("✅", status_counts["Approved"], "Approved"),
    ])
    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    ui.stat_row([
        ("❌", status_counts["Rejected"], "Rejected"),
        ("📦", status_counts["Returned"], "Returned"),
        ("🚫", status_counts["Cancelled"], "Cancelled"),
    ])

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    bar_chart(
        status_counts, "Status", "Requests",
        "Borrowing request status"
    )


# --------------------------------------------------
# DONATION ANALYTICS
# --------------------------------------------------

def show_donation_analytics(donations):

    st.subheader("Donation Analytics")

    statuses = [
        "Pending",
        "Approved",
        "Rejected",
        "Cancelled",
        "Completed"
    ]

    status_counts = {
        status: sum(
            1 for request in donations
            if request.get("status") == status
        )
        for status in statuses
    }

    total = len(donations)

    ui.stat_row([
        ("🎁", total, "Total requests"),
        ("⏳", status_counts["Pending"], "Pending"),
        ("✅", status_counts["Approved"], "Approved"),
    ])
    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
    ui.stat_row([
        ("🎉", status_counts["Completed"], "Completed"),
        ("❌", status_counts["Rejected"], "Rejected"),
        ("🚫", status_counts["Cancelled"], "Cancelled"),
    ])

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    bar_chart(
        status_counts, "Status", "Requests",
        "Donation request status"
    )


# --------------------------------------------------
# MAIN ANALYTICS PAGE
# --------------------------------------------------

ANALYTICS_SECTIONS = [
    "Students", "Resources", "Campuses", "Borrowings", "Donations"
]


def show_analytics(user):

    if user.get("role") != "admin":
        st.error("Access denied.")
        return

    st.subheader("Analytics")

    st.caption(
        "Monitor student registrations, resource sharing, "
        "borrowing and donation activity."
    )

    try:

        users = fetch_records("users")
        resources = fetch_records("resources")
        borrowings = fetch_records("borrowing_requests")
        donations = fetch_records("donation_requests")

        # Overall platform summary
        ui.stat_row([
            ("🎓", len(users), "Students"),
            ("📦", len(resources), "Resources"),
            ("📚", len(borrowings), "Borrowing requests"),
            ("🎁", len(donations), "Donation requests"),
        ])

        st.markdown("<div style='height:0.8rem'></div>", unsafe_allow_html=True)

        section = ui.pill_select(
            "Analytics section",
            ANALYTICS_SECTIONS,
            key="analytics_section"
        )

        if section == "Students":
            show_student_analytics(users)

        elif section == "Resources":
            show_resource_analytics(resources)

        elif section == "Campuses":
            show_campus_analytics(resources)

        elif section == "Borrowings":
            show_borrowing_analytics(borrowings)

        else:
            show_donation_analytics(donations)

    except Exception as error:
        st.error(f"Unable to load analytics: {error}")
