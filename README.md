# CampusFind — College Campus Lost & Found Portal

## 1. Project Overview
**CampusFind** is a full-stack web application built for college campuses to help students, faculty, and staff report, search, and recover lost and found belongings. It combines a responsive Bootstrap 5 interface with a Python Flask backend, a MySQL relational database, the Google Maps JavaScript API, and the Browser Geolocation API to provide real-time location context and a verified ownership claim workflow.

---

## 2. Problem Statement & Objectives

### Problem Statement
On large college campuses, personal items such as ID cards, laptops, wallets, keys, and textbooks are frequently misplaced. Traditional physical notice boards, WhatsApp groups, and word-of-mouth channels are fragmented, lack accurate location metadata, and provide no structured way to verify ownership before returning an item.

### Objectives
- Centralize lost and found item reporting in a single, searchable campus portal.
- Capture accurate campus location data using interactive map pins and browser geolocation.
- Automatically match lost and found reports using title, description, category, and location similarity.
- Provide a secure, admin-verified claim and recovery workflow to prevent fraudulent claims.
- Keep users informed through real-time in-app notifications.

---

## 3. Project Features
- **Authentication & Role-Based Access Control**: Student registration, login via Email or USN, Werkzeug password hashing, session management, and a dedicated Admin Control Panel.
- **Student Dashboard**: Live MySQL statistics (Lost, Found, Recovered), AI-Powered Possible Matches cards with 0–100% similarity scores, recent reports, unread notification badge, responsive sidebar, and Light/Dark theme support.
- **AI-Powered Lost & Found Item Matching**:
  - Compares lost and found item names, descriptions, categories, and campus locations (including optional GPS proximity) using token/cosine similarity, semantic synonyms, and fuzzy string matching.
  - Calculates an explainable 0–100% matching score with per-dimension breakdowns (`Name`, `Description`, `Category`, `Location`) and persists match results in MySQL (`item_matches`).
  - Displays matching items directly on the Student Dashboard with a **View Match Details** button, side-by-side item comparison (`/matches/<match_id>`), strong-match notifications (`>= 65%`), match dismissal (`/matches/<match_id>/dismiss`), and a **Submit Secure Claim Request** workflow (`/matches/<match_id>/claim`).
- **Report Lost & Found Items**: Structured submission forms with image upload & live preview, server-side and client-side validation, Browser Geolocation API ("Get Current Location"), and interactive Google Maps marker selection.
- **Campus Live Map**: Interactive map centered on the campus with color-coded markers (Red = Lost, Green = Found), category/type filters, and Google Maps directions.
- **Search & Smart Matching**: Multi-filter search (keyword, category, item type, location, date) and a similarity-scoring engine that surfaces potential matches.
- **Secure Claim & Recovery Workflow**: Private identifying-details submission, admin ownership verification, status lifecycle (`open` → `claim_requested` → `verified` → `returned` / `recovered`), and automatic reopening if a claim is rejected.

---

## 4. Project Folder Structure
```text
loss/
├── app.py                      # Flask application factory, blueprints, error handlers
├── config.py                   # Environment-based configuration (DB, uploads, Maps API)
├── requirements.txt            # Python dependencies
├── .env.example                # Sample environment variables
├── README.md                   # Project documentation
├── database/
│   ├── __init__.py
│   ├── db.py                   # MySQL connection pool & db_cursor context manager
│   └── schema.sql              # Database schema, foreign keys, and indexes
├── models/
│   ├── __init__.py
│   ├── admin.py                # Admin statistics, student & item management queries
│   ├── claim.py                # Ownership claims, verification, return, rejection
│   ├── item.py                 # Lost/found CRUD, search, matching, map markers
│   ├── match.py                # Persisted AI match storage, sync & strong-match alerts
│   ├── matching_engine.py      # 0-100 AI similarity scoring (name, desc, category, location)
│   ├── notification.py         # User notifications & unread counts
│   └── user.py                 # User registration, lookup, password verification
├── routes/
│   ├── __init__.py
│   ├── admin.py                # Admin dashboard, student/item moderation routes
│   ├── auth.py                 # Login, register, logout, forgot password routes
│   └── main.py                 # Dashboard, report forms, search, map, claims, profile
├── static/
│   ├── css/
│   │   └── style.css           # Custom styling, theme variables, responsive rules
│   ├── images/
│   └── js/
│       ├── auth.js             # Auth form interactions
│       ├── campus_map.js       # Google Maps markers & filtering
│       ├── dashboard.js        # Sidebar toggle, theme switcher, dashboard UI
│       ├── main.js             # Global UI helpers
│       └── report_item.js      # Image preview, geolocation, map pin picker
├── templates/
│   ├── base.html               # Public layout template
│   ├── layouts/
│   │   └── dashboard_base.html # Authenticated dashboard layout
│   ├── auth/                   # Login, register, forgot password templates
│   ├── admin/                  # Admin dashboard, items, returned, students
│   ├── errors/                 # 404 and 500 error pages
│   ├── index.html              # Landing page
│   ├── dashboard.html          # Student dashboard
│   ├── report_lost.html        # Report lost item form
│   ├── report_found.html       # Report found item form
│   ├── search.html             # Search & filter items
│   ├── campus_map.html         # Live campus map
│   ├── item_detail.html        # Item details, smart matches, contact/claim modals
│   ├── match_detail.html       # AI match score breakdown, side-by-side comparison & secure claim
│   ├── item_claims.html        # Claims management for an item
│   ├── my_reports.html         # User's submitted reports
│   └── notifications.html      # Notification history
├── tests/                      # Automated unit & route tests for matching system
└── uploads/                    # Uploaded item images
```

---

## 5. System Architecture Diagram
```mermaid
flowchart TD
    User["Student / Admin Browser"] -->|"HTTP / HTTPS"| Flask["Flask App (app.py)"]
    Flask --> AuthBP["Auth Blueprint (routes/auth.py)"]
    Flask --> MainBP["Main Blueprint (routes/main.py)"]
    Flask --> AdminBP["Admin Blueprint (routes/admin.py)"]

    AuthBP --> Models["Data Access Models (models/)"]
    MainBP --> Models
    AdminBP --> Models

    Models -->|"MySQLConnectionPool"| DB["MySQL Database (campusfind_db)"]
    MainBP -->|"Image Uploads"| Storage["Local Uploads Folder (uploads/)"]
    User -->|"Maps & Geolocation"| GMaps["Google Maps JS API & Browser Geolocation"]
```

---

## 6. Lost & Found Workflow Diagram
```mermaid
flowchart LR
    A["User Logs In"] --> B["Report Lost or Found Item"]
    B --> C["Item Saved (status: open)"]
    C --> D["Visible in Search & Campus Map"]
    D --> E["Smart Matching Suggests Pairs"]
    D --> F["Claimant Submits Identifying Details"]
    F --> G["Item Status: claim_requested"]
    G --> H{"Admin Verifies Ownership?"}
    H -->|"Yes"| I["Status: verified -> returned"]
    H -->|"No (Rejected)"| J["Status Reverts to open"]
    I --> K["Notifications Sent to Users"]
```

---

## 7. Installation & Execution Steps

### 1. Clone & Create Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables
```bash
cp .env.example .env
```
Update `.env` with your MySQL credentials (`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`), `SECRET_KEY`, `GOOGLE_MAPS_API_KEY`, `CAMPUS_CENTER_LAT`, and `CAMPUS_CENTER_LNG`.

### 3. Initialize MySQL Database
```bash
mysql -u root -p < database/schema.sql
```

### 4. Run the Application
```bash
python3 app.py
```
Open `http://127.0.0.1:5000` in your browser.

### 5. Run Automated Tests
```bash
python -m unittest discover -s tests -v
```

---

## 8. Technologies Used
- **Frontend**: HTML5, CSS3, JavaScript (ES6), Bootstrap 5, Bootstrap Icons
- **Backend**: Python 3, Flask, Werkzeug
- **Database**: MySQL (`mysql-connector-python` with connection pooling)
- **Maps & Location**: Google Maps JavaScript API, Browser Geolocation API

---

## 9. Future Enhancements
- Email/SMS notifications for high-confidence item matches and claim updates.
- QR code generation for campus Lost & Found drop-off desks.
- Automated image similarity matching using computer vision embeddings.
- Exportable monthly recovery reports (CSV/PDF) for campus administration.

---

## 10. Team Members & Responsibilities

| Member | Role | GitHub Username | Responsibilities |
| :--- | :--- | :--- | :--- |
| **Member 1** | Frontend Developer | `mallappadodli93-rgb` | HTML, CSS & JavaScript, UI/UX design, responsive web design, homepage & dashboard |
| **Member 2** | Backend Developer | `malaanandd07git` | Backend development, API integration, server-side functionality, authentication, application logic |
| **Member 3** | Database Developer | `maleshmosalagi03` | Database design, connection pooling, tables & schema, CRUD operations, data management |
| **Member 4** | Testing & Development | `mallikarjunmm070-ux` | Application testing, bug fixing, feature improvements, code integration, README documentation |
