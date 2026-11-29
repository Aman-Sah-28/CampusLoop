
import requests
import streamlit as st
from modules import session, ui
from config.firebase_config import db
from firebase_admin import firestore as admin_firestore

AUTH_URL = "https://identitytoolkit.googleapis.com/v1/accounts"

CAMPUSES = [
    "Bangalore Central Campus",
    "Bangalore Bannerghatta Road Campus",
    "Bangalore Kengeri Campus",
    "Bangalore Yeshwanthpur Campus",
    "Delhi NCR Campus",
    "Pune Lavasa Campus"
]


def get_api_key():
    return st.secrets["firebase"]["web_api_key"]


def firebase_auth(endpoint, payload):
    url = f"{AUTH_URL}:{endpoint}?key={get_api_key()}"

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=20
        )

        data = response.json()

        if response.status_code == 200:
            return data

        error = data.get("error", {}).get("message", "Authentication failed")

        error_messages = {
            "EMAIL_EXISTS": "This email is already registered.",
            "INVALID_EMAIL": "Please enter a valid email address.",
            "WEAK_PASSWORD": "Password must contain at least 6 characters.",
            "EMAIL_NOT_FOUND": "No account exists with this email.",
            "INVALID_PASSWORD": "Incorrect password.",
            "INVALID_LOGIN_CREDENTIALS": "Incorrect email or password.",
            "USER_DISABLED": "This account has been disabled.",
            "TOO_MANY_ATTEMPTS_TRY_LATER": "Too many attempts. Please try later."
        }

        raise ValueError(
            error_messages.get(error, error)
        )

    except requests.RequestException:
        raise ValueError(
            "Unable to connect to Firebase. Check your internet connection."
        )


def register_user(name, email, password, campus):
    if not name.strip():
        raise ValueError("Please enter your full name.")

    if len(password) < 6:
        raise ValueError("Password must contain at least 6 characters.")

    result = firebase_auth(
        "signUp",
        {
            "email": email.strip().lower(),
            "password": password,
            "returnSecureToken": True
        }
    )

    uid = result["localId"]

    profile = {
        "uid": uid,
        "name": name.strip(),
        "email": email.strip().lower(),
        "campus": campus,
        "role": "student",
        "created_at": admin_firestore.SERVER_TIMESTAMP
    }

    db.collection("users").document(uid).set(profile)

    return {
        "uid": uid,
        "name": name.strip(),
        "email": email.strip().lower(),
        "campus": campus,
        "role": "student"
    }


def login_user(email, password):
    result = firebase_auth(
        "signInWithPassword",
        {
            "email": email.strip().lower(),
            "password": password,
            "returnSecureToken": True
        }
    )

    uid = result["localId"]

    user_ref = db.collection("users").document(uid)
    user_doc = user_ref.get()

    if not user_doc.exists:
        raise ValueError(
            "Student profile not found. Please contact the administrator."
        )

    profile = user_doc.to_dict()

    return {
        "uid": uid,
        "name": profile.get("name", "Student"),
        "email": profile.get("email", email),
        "campus": profile.get("campus", ""),
        "role": profile.get("role", "student")
    }


def logout_user():
    for key in ["logged_in", "user"]:
        st.session_state.pop(key, None)

    st.rerun()


def show_auth_page():

    hero_col, form_col = st.columns([5, 4], gap="large")

    with hero_col:
        st.markdown(
            """
            <div class="cl-hero">
                <div class="cl-brand"><span class="cl-brand-mark">🔄</span>CampusLoop</div>
                <h1>Share more. Buy less.</h1>
                <p>The resource-sharing marketplace for CHRIST University students —
                   lend, borrow and donate academic resources across campuses.</p>
                <ul>
                    <li>📚 Borrow textbooks, notes and lab equipment</li>
                    <li>🎁 Pass on what you no longer need</li>
                    <li>📍 Discover resources on every CHRIST campus</li>
                    <li>🔔 Stay updated on every request in real time</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True
        )

    with form_col:

        login_tab, register_tab = st.tabs(
            ["Student Login", "Create Account"]
        )

        with login_tab:

            st.markdown("### Welcome back")
            st.caption("Sign in to continue to your marketplace.")

            with st.form("login_form"):

                email = st.text_input(
                    "University / Email Address",
                    key="login_email"
                )

                password = st.text_input(
                    "Password",
                    type="password",
                    key="login_password"
                )

                remember = st.checkbox(
                    "Keep me signed in on this device",
                    value=True,
                    key="login_remember"
                )

                submitted = st.form_submit_button(
                    "Login",
                    type="primary",
                    **ui.stretch()
                )

                if submitted:

                    if not email.strip() or not password:
                        st.error("Please enter your email and password.")

                    else:
                        try:
                            user = login_user(email, password)

                            st.session_state.logged_in = True
                            st.session_state.user = user

                            if remember:
                                session.remember_login()

                            st.success("Login successful!")
                            st.rerun()

                        except ValueError as error:
                            st.error(str(error))

                        except Exception:
                            st.error(
                                "Something went wrong. Please try again."
                            )

        with register_tab:

            st.markdown("### Join CampusLoop")
            st.caption("Create your free student account in a minute.")

            with st.form("register_form"):

                name = st.text_input("Full Name", max_chars=80)

                email = st.text_input("Email Address")

                campus = st.selectbox(
                    "Select Your Campus",
                    CAMPUSES
                )

                password = st.text_input(
                    "Create Password",
                    type="password",
                    help="At least 6 characters."
                )

                confirm_password = st.text_input(
                    "Confirm Password",
                    type="password"
                )

                submitted = st.form_submit_button(
                    "Create Account",
                    type="primary",
                    **ui.stretch()
                )

                if submitted:

                    if not all([
                        name.strip(),
                        email.strip(),
                        password,
                        confirm_password
                    ]):
                        st.error("Please complete all fields.")

                    elif password != confirm_password:
                        st.error("Passwords do not match.")

                    else:
                        try:
                            user = register_user(
                                name,
                                email,
                                password,
                                campus
                            )

                            st.session_state.logged_in = True
                            st.session_state.user = user

                            session.remember_login()

                            st.success(
                                "Your CampusLoop account was created!"
                            )

                            st.rerun()

                        except ValueError as error:
                            st.error(str(error))

                        except Exception:
                            st.error(
                                "Registration failed. Please try again."
                            )
