# Smart Campus Portal
**AI-Powered Face Recognition Attendance, Live-Photo ID & Student Management System**

- **Programme:** BCA (Honours) — Sixth Semester (`MG6SECBCA300`: Software Development Lab)
- **Institution:** Department of Computer Applications, KMM College of Arts and Science, Chovvara (Mahatma Gandhi University, Kottayam)
- **Developer:** Allan Joly (`Allan-2006`)

---

## Overview
Smart Campus Portal is a full-stack web-based academic administration, fee management, and biometric attendance system built with **Python 3.12**, **FastAPI**, **OpenCV**, **ReportLab**, and **SQLite3**. It enforces **mandatory live-camera photo capture** during student enrollment to generate official **Live-Photo PDF ID Cards** (`CR80` format with QR verification), automates hour-wise classroom attendance (Hours 1–5) using live webcam 512-D facial recognition and anti-spoof eye-blink liveness verification, and locks manual attendance entry unless live facial recognition fails. The platform provides isolated workspaces for **Principal**, **HOD**, **Teachers**, **Front Desk**, **Parents**, and **Students (with an AI Classroom Tutor)**, department & semester (`S1`–`S6`) attendance analytics with SVG pie charts, predictive `<75%` leave impact calculators, fee tracking, CSV/PDF reports, and instant WhatsApp-only parent notifications.

---

## Daily / Phase-Wise Development Log (GitHub Tracking)

| Phase / Date | Module & Milestone Completed | Key Deliverables & Updates |
| :--- | :--- | :--- |
| **Phase 0** *(Dec 1–2, 2026)* | Project Proposal & System Architecture | Problem statement, 14-point index, system flowcharts, algorithm selection, and `docs/phase0_project_proposal.pdf`. |
| **Phase 1** *(Dec 3, 2026)* | 3NF Database & Core Backend Setup | Normalized SQLite3 schema (`database/schema.sql`), SQLAlchemy models (`backend/database.py`), and SRS document (`docs/srs_and_design.pdf`). |
| **Phase 2** *(Dec 4, 2026)* | OpenCV 512-D Biometric Engine & RBAC | Haar Cascade face detection, 512-D Intensity + Sobel Gradient extractor, eye-blink liveness check (`backend/cv_engine.py`), and JWT/role-based dashboards. |
| **Phase 3** *(Dec 4, 2026)* | Automated Testing & Final Report | Unit, integration, and system test suite (`tests/test_smart_campus.py`), `tests/test_plan_and_results.pdf`, and `docs/final_project_report.pdf`. |
| **Phase 4** *(Dec 5, 2026)* | Live Auto-Recognition, Timetables & Student AI | Biometric face enrollment with duplicate blocking (`>= 0.88`), real-time auto-recognition (`>= 0.78`), HOD timetable uploads, teacher leave approvals, and Student AI Classroom Tutor (`frontend/index.html`). |
| **Phase 5** *(Dec 6, 2026)* | Isolated Role-Selection Gate & Manual Fallback | Replaced open top navigation tabs with a dedicated Role-Selection Gate and added manual roll-number/name attendance fallback (`frontend/index.html`). |
| **Phase 6** *(Dec 7, 2026)* | Zero-Lag Auto-Step UI, Semester Pie Charts & WhatsApp-Only Alerts | Optimized UI rendering speed, added auto-step enrollment progression, Department + Semester (`S1`–`S6`) attendance percentage drill-downs with working-day counters and SVG Pie Charts, `<75%` class recovery counters, white-label branding settings, and direct WhatsApp-only parent alerts (`frontend/index.html`). |
| **Phase 7** *(Dec 14, 2026)* | Live-Photo Enrollment & ID Cards, Fee Ledger, Predictive 75% Leave Tracker & Locked Manual Fallback | Enforced mandatory live webcam photo capture at Front Desk enrollment for **CR80 Live-Photo PDF ID Card** generation (`ReportLab` + `QRCode`), added immutable student ID triggers, semester/monthly (`₹5,000`) fee ledger, department working-days configuration, predictive 75% leave-drop calculator, and strict manual override locking until live face scan fails (`backend/main.py`, `frontend/dashboard.html`, `frontend/script.js`). |

---

## Key Features
- **6-Role Access Control & Isolated Login Gate:** Dedicated authentication and role-scoped workspaces for **Principal**, **HOD**, **Teacher**, **Front Desk**, **Parent**, and **Student**, with customizable white-label institution branding.
- **Mandatory Live-Photo Enrollment & Official PDF ID Card Generator:** Blocks blank or upload-only ID cards; Front Desk staff must capture a live webcam photo during admission to mint a permanent, database-locked student ID (`KMM-YYYY-DEPT-XXXX`), auto-enroll a 512-D facial descriptor, provision Student/Parent credentials, and generate a printable **CR80 Live-Photo PDF ID Card** with QR verification.
- **Live Face Liveness Attendance & Locked Manual Fallback:** Marks hour-wise attendance (`Hours 1–5`) via multi-frame webcam eye-blink liveness (`open → closed → open`) and 512-D Cosine Similarity matching; **manual attendance override remains strictly locked** and automatically unlocks only when live facial recognition fails to identify a student.
- **Predictive 75% Attendance & Leave Impact Calculator:** Computes exact safe leaves remaining based on HOD/Principal-configured department working days (e.g., 100 days), displays the exact percentage drop if the student misses the next class, and calculates consecutive recovery classes required for `<75%` shortages.
- **Student Fee Ledger (`Monthly ₹5,000` & `Full Semester`):** Tracks installment payments (`Paid / Unpaid`, months paid out of 6) and full-semester clearance across Front Desk, Student, and Parent dashboards.
- **Department & Semester (`S1`–`S6`) Analytics, WhatsApp Parent Alerts & CSV/PDF Reports:** Enables HODs and Teachers to filter any department and semester (`S1`–`S6`) to inspect SVG attendance pie charts, exam mark statistics, one-click CSV/PDF reports, and pre-filled WhatsApp-only parent notifications (`https://wa.me/...`).
- **Student Dashboard & AI Classroom Tutor:** Displays personal attendance percentages, safe leave allowances, fee payment status, internal marks, and an interactive AI study assistant for syllabus explanations and exam preparation.

---

## Tech Stack & Algorithms
- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy, `bcrypt`, Python-JOSE (`JWT`), ReportLab (`PDF`), `qrcode`
- **Computer Vision:** OpenCV (`opencv-contrib-python`), NumPy — Viola-Jones Haar Cascades (`frontalface`, `profileface`, `eye_tree_eyeglasses`), CLAHE illumination normalization, 512-D L2-normalized Intensity + Sobel Gradient descriptors, and Cosine Similarity matching
- **Database:** SQLite3 (3NF normalized relational schema with foreign keys, immutable student ID triggers, unique constraints, and WAL mode)
- **Frontend:** Lightweight HTML5, CSS3, Vanilla JavaScript, Inline SVG Data Visualization, Browser Webcam API (`navigator.mediaDevices.getUserMedia`), CSV Blob Export & Print/PDF Reports

---

## Project Structure
```text
smart-campus-portal/
├── backend/
│   ├── cv_engine.py          # Haar cascades, 512-D Sobel/intensity extractor & blink liveness
│   ├── database.py           # SQLAlchemy engine, PRAGMA hooks & automatic schema initializer
│   ├── main.py               # FastAPI REST endpoints, JWT auth, live-photo ID PDFs, fees & 75% leave engine
│   └── requirements.txt      # Pinned Python dependencies
├── database/
│   └── schema.sql            # 3NF normalized SQLite3 schema & default seed data
├── docs/
│   ├── phase0_project_proposal.pdf
│   ├── srs_and_design.pdf
│   └── final_project_report.pdf
├── frontend/
│   ├── index.html            # Zero-lag role gate, 4-role portal, 512-D face recognition, S1-S6 pie analytics & AI Tutor
│   ├── login.html            # 6-Role sign-in & faculty/staff registration
│   ├── dashboard.html        # Live-photo Front Desk enrollment, fee ledger, 75% leave calculator & locked fallback attendance
│   ├── style.css             # Responsive UI styling
│   └── script.js             # Webcam live capture, burst liveness scan, API integration & reporting logic
├── tests/
│   ├── test_smart_campus.py  # Automated Unit, Integration & System test suite
│   └── test_plan_and_results.pdf
├── .gitignore
└── README.md