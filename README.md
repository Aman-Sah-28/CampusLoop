# CampusLoop

**CampusLoop** is a student-focused resource marketplace built for CHRIST University students. It allows students across campuses to lend, borrow, donate and sell academic and useful items, making resource sharing easier within the university community.

🔗 **Live Application:** https://campusloop-christ.streamlit.app

## Features

- **Student Authentication:** Registration, login and profile management using Firebase Authentication.
- **Marketplace:** Browse, search, filter and sort resources listed across CHRIST campuses.
- **Lend:** List items for borrowing, receive requests, approve or reject requests and manage returns.
- **Donate:** Give away items, manage donation requests and confirm receipt.
- **Sell:** List items for sale with a price and manage purchase requests.
- **Purchase Management:** Buyers can request items, sellers can approve or reject requests, and buyers can confirm receipt.
- **Private Messaging:** Request-linked conversations between students for coordinating borrowing, donations and purchases.
- **Notifications:** Notifications for requests, approvals, rejections and other activities.
- **Dashboard:** Overview of listings, requests, notifications and marketplace activity.
- **Profile:** Student profile and activity information.
- **Admin Panel:** Administrative management and statistics for authorised users.

## Tech Stack

- **Python**
- **Streamlit**
- **Firebase Authentication**
- **Cloud Firestore**
- **Firebase Admin SDK**
- **Cloudinary**
- **Pandas**
- **Plotly**

## Requirements

- Python 3.10 or newer
- Firebase project with Email/Password Authentication enabled
- Cloud Firestore
- Cloudinary account (optional, for image uploads)

## Installation

Clone the repository:

```bash
git clone https://github.com/Aman-Sah-28/CampusLoop.git
cd CampusLoop
```

Create and activate a virtual environment:

```bash
python -m venv .venv
```

Activate it:

**macOS/Linux**
```bash
source .venv/bin/activate
```

**Windows**
```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

### Firebase

CampusLoop requires Firebase Authentication and Cloud Firestore.

1. Create a Firebase project.
2. Enable Email/Password Authentication.
3. Enable Cloud Firestore.
4. Configure Firebase credentials in `.streamlit/secrets.toml` or using the service-account configuration supported by the application.

The Firebase Web API key is required for authentication.

### Cloudinary (Optional)

Configure your Cloudinary credentials in `.streamlit/secrets.toml` to enable image uploads for resource listings.

## Run the Application

Start CampusLoop locally:

```bash
streamlit run app.py
```

## Project Structure

```text
CampusLoop/
│
├── .streamlit/
│   ├── config.toml
│   └── secrets.toml.example
│
├── config/
│   └── firebase_config.py
│
├── modules/
│   ├── ui.py
│   ├── marketplace.py
│   ├── dashboard.py
│   ├── authentication.py
│   ├── resources.py
│   ├── borrowings.py
│   ├── donations.py
│   ├── purchases.py
│   ├── purchase_management.py
│   ├── messages.py
│   ├── notifications.py
│   ├── profile.py
│   ├── admin.py
│   └── analytics.py
│
├── tests/
├── app.py
├── requirements.txt
├── requirements-dev.txt
├── README.md
└── .gitignore
```

---

Built to encourage sharing, reuse and collaboration among students across CHRIST University campuses.
