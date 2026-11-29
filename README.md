# CampusLoop

CampusLoop is a Streamlit marketplace where CHRIST University students list,
discover, lend, borrow and donate academic and useful resources across
campuses.

**Stack:** Python · Streamlit · Firebase Authentication (REST) · Cloud
Firestore (Firebase Admin SDK) · Cloudinary · Pandas · Plotly.

## Features

- Student registration / login (Firebase Authentication) and profile editing
- **Marketplace** with search, category pills, campus / type / availability
  filters, sorting (Newest, Oldest, A-Z, Z-A), clear-filters, pagination,
  fixed-ratio product cards and a full detail view
- Add / edit / mark-unavailable / remove listings, with image upload
  (Cloudinary) and live image preview
- Borrowing: request, approve, reject, cancel, request return, confirm return
- Donations: request, approve, reject, cancel, confirm receipt
- Each of those pages is organised as **Browse · My Requests · Requests
  Received · History**
- Notification centre with unread count, icons per event type, relative
  timestamps, Mark as Read and Mark All as Read
- Student dashboard with stats, quick actions, latest resources, recent
  notifications and open requests
- Profile page with activity summary
- Admin area (role-gated): overview and campus statistics, students,
  resource moderation, borrowing and donation records, Plotly analytics

## 1. Requirements

- Python 3.10 or newer
- A Firebase project with **Authentication → Email/Password** enabled
- Cloud Firestore enabled
- A Cloudinary account (only if you want image uploads)

## 2. Install

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 3. Configure credentials (nothing is hard-coded)

### Firebase

Either:

- **Option A (local):** download a service-account key from Firebase Console →
  Project settings → Service accounts and save it as `serviceAccountKey.json`
  in the project root; **or**
- **Option B:** copy `.streamlit/secrets.toml.example` to
  `.streamlit/secrets.toml` and fill in the `[firebase.service_account]`
  values.

In both cases `.streamlit/secrets.toml` must contain your Firebase **Web API
key** (`[firebase] web_api_key`), which the login/registration REST calls use.

### Cloudinary (optional)

Fill in the `[cloudinary]` section of `.streamlit/secrets.toml`. Without it,
listings can still be created without an image.

`serviceAccountKey.json` and `.streamlit/secrets.toml` are git-ignored.
`.streamlit/config.toml` (theme colours only) is safe to commit.

## 4. Run

```bash
streamlit run app.py
```

## 5. Create an administrator

New accounts are always `student`. To promote one, open the `users` collection
in the Firestore console, find the document whose ID is the student's UID and
change `role` from `student` to `admin`. There is deliberately no in-app role
selector.

## Project layout

```
app.py                  Entry point: theme, sidebar navigation, page routing
config/firebase_config.py   Firebase Admin initialisation (unchanged)
modules/
  ui.py                 NEW  Shared theme CSS, badges, cards, helpers
  marketplace.py        NEW  Filterable card grid, detail view, request forms
  dashboard.py          NEW  Student dashboard
  authentication.py     Login / registration (logic unchanged, new layout)
  resources.py          Listing logic (unchanged) + new Add / My Listings UI
  borrowings.py         Borrowing logic (unchanged) + new UI
  donations.py          Donation logic (unchanged) + new UI
  notifications.py      Notification logic (unchanged) + new centre
  profile.py            Profile page
  admin.py              Admin console (access control unchanged)
  analytics.py          Plotly analytics (admin only)
.streamlit/config.toml  Theme (light, teal accent)
tests/                  Automated tests (see below)
```

### What changed and what did not

Business logic, Firestore collections, field names, status transitions and
transactions are **unchanged**: every function that reads or writes Firestore
or Firebase Auth is byte-for-byte equivalent to the original. Only the
presentation layer was rewritten. Behaviour changes that are deliberate:

- *My Requests* / *Requests Received* now show **active** requests only;
  finished ones (Returned, Rejected, Cancelled, Completed) moved to **History**.
- Action results use flash messages that survive the page refresh (previously
  the success text disappeared immediately).
- Form input is kept when validation fails (the old Add Listing form wiped it).
- The Resources page previously had no borrow/claim control; the marketplace
  now offers **Borrow** / **Request Donation** on each card and in the detail
  view. Both call the original `create_borrow_request` /
  `create_donation_request`, which still enforce ownership, availability and
  duplicate-request rules. Your own listings show as "Your listing" and cannot
  be requested.
- Dashboard and profile queries use single-field equality filters, so **no
  Firestore composite indexes are required**.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite drives the real `app.py` with Streamlit's `AppTest` against an
in-memory Firestore stand-in (`tests/fake_firestore.py`). It covers every page,
role-based access, marketplace filtering/sorting, complete borrowing and
donation lifecycles between two students, notifications, listing management,
profile editing and the UI helpers. It does **not** contact Firebase or
Cloudinary.

## Known limitations

- The tests use a fake Firestore, so real Firestore transaction behaviour and
  Cloudinary uploads are not exercised by them. Run the manual checklist below
  against a **test** Firebase project before real use.
- An owner can mark a listing *Unavailable* but the original logic has no
  "make available again" action; that was left as is.
- The marketplace reads the whole `resources` collection on each interaction
  (as the original did). For a large catalogue, move filtering into Firestore
  queries and add pagination cursors.
- Styling uses stable hooks (ARIA roles, `data-testid`, keyed containers) and
  native Streamlit widgets so it survives upgrades, but Streamlit's internal
  markup can change; check the look after upgrading Streamlit.

## Manual workflow checklist

Use two student accounts (A and B):

1. Register both; confirm profiles exist in `users`.
2. A lists a *Lend* item; B requests it from a card and from the detail view.
3. A approves or rejects; B receives a notification.
4. B requests return; A confirms; the listing becomes Available again.
5. A lists a *Donate* item; B requests it; A approves (Reserved); B confirms
   receipt (Claimed).
6. A cannot request A's own listings; borrowed/reserved/claimed listings
   cannot be edited or removed.
7. Only an account with `role: admin` sees the Admin page.

## Security notes

- Never publish `serviceAccountKey.json`, `.streamlit/secrets.toml` or
  Cloudinary secrets.
- The app uses the Firebase Admin SDK on the server, which bypasses Firestore
  Security Rules. Deploy only in a trusted environment.
- All user-supplied text shown in custom HTML is HTML-escaped.
