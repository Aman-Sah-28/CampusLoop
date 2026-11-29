"""Firebase Admin SDK initialization for CampusLoop.

Local development:
- Put serviceAccountKey.json in the project root (never commit it), OR
- Configure [firebase.service_account] in .streamlit/secrets.toml.

Streamlit Community Cloud:
- Add the same values under the app Secrets settings.
"""

import os

import firebase_admin
import streamlit as st
from firebase_admin import credentials, firestore


@st.cache_resource
def initialize_firebase():
    if firebase_admin._apps:
        return firestore.client()

    service_account_path = os.getenv(
        "GOOGLE_APPLICATION_CREDENTIALS",
        "serviceAccountKey.json"
    )

    if os.path.isfile(service_account_path):
        credential = credentials.Certificate(service_account_path)
    else:
        try:
            firebase_secrets = st.secrets["firebase"]
        except Exception as exc:
            raise RuntimeError(
                "Firebase credentials are missing. Add serviceAccountKey.json "
                "to the project root or configure [firebase.service_account] "
                "in .streamlit/secrets.toml."
            ) from exc

        service_account_data = firebase_secrets.get(
            "service_account",
            firebase_secrets
        )

        required = {
            "type", "project_id", "private_key_id", "private_key",
            "client_email", "client_id", "token_uri"
        }
        missing = sorted(required.difference(service_account_data.keys()))
        if missing:
            raise RuntimeError(
                "Firebase service-account configuration is incomplete. "
                f"Missing: {', '.join(missing)}"
            )

        credential = credentials.Certificate(
            dict(service_account_data)
        )

    if not firebase_admin._apps:
        firebase_admin.initialize_app(credential)

    return firestore.client()


db = initialize_firebase()
