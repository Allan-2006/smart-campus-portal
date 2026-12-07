# Smart Campus Portal
**AI-Powered Face Recognition Attendance & Student Management System**

- **Programme:** BCA (Honours) — Sixth Semester (`MG6SECBCA300`: Software Development Lab)
- **Institution:** Department of Computer Applications, KMM College of Arts and Science, Chovvara (Mahatma Gandhi University, Kottayam)
- **Developer:** Allan Joly (`Allan-2006`)

---

## Overview
Smart Campus Portal is a full-stack web-based academic administration and biometric attendance system built with **Python 3.12**, **FastAPI**, **OpenCV**, and **SQLite3**. It automates hour-wise classroom attendance (Hours 1–5) using live webcam 512-D facial recognition, anti-spoof eye-blink liveness verification, and manual roll-number fallback, while providing isolated workspaces for **Principal**, **HOD**, **Teachers**, and **Students (with an AI Classroom Tutor)**, department & semester (`S1`–`S6`) attendance analytics with SVG pie charts, `<75%` recovery predictions, CSV/PDF reports, and instant WhatsApp-only parent notifications.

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

---

## Key Features
- **Isolated Role-Selection Gate & 4-Role Access Control:** Users select their role (`Principal`, `HOD`, `Teacher`, or `Student`) to access a dedicated sign-in screen and authorized workspace, with customizable white-label institution branding.
- **Zero-Lag Biometric Enrollment & Auto-Step Workflow:** Captures 512-D facial vectors via webcam or photo upload with automatic camera release and step-by-step focus progression (`Capture Face → Roll Number → Take Attendance`).
- **Live Recognition, Manual Roll Fallback & Anti-Spoof Liveness:** Identifies enrolled students via live camera (`Cosine Similarity`), checks multi-frame eye-blink liveness (`open → closed → open`), and supports instant manual Roll Number/Name attendance (`Present`, `Late`, `OD`).
- **Department & Semester (`S1`–`S6`) Pie Chart Analytics:** Enables HODs and Teachers to filter any department and semester (`S1`–`S6`) to inspect total working sessions, student-wise attendance percentages, SVG attendance distribution pie charts, and exact consecutive classes needed to recover `<75%` shortages.
- **Direct WhatsApp-Only Parent Alerts & CSV/PDF Reporting:** Generates pre-filled WhatsApp notifications (`https://wa.me/...`) for attendance, internal marks (`Exam 80 + CCA 20`), and direct faculty notes, alongside one-click CSV and printable PDF exports.
- **Student Dashboard & AI Classroom Tutor:** Displays personal attendance percentages, recovery targets, internal marks, and an interactive AI study assistant for syllabus explanations and exam preparation.

---

## Tech Stack & Algorithms
- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy, Passlib (`bcrypt`), Python-JOSE (`JWT`)
- **Computer Vision:** OpenCV (`opencv-contrib-python`), NumPy — Viola-Jones Haar Cascades (`frontalface`, `profileface`, `eye_tree_eyeglasses`), CLAHE illumination normalization, 512-D L2-normalized Intensity + Sobel Gradient descriptors, and Cosine Similarity matching
- **Database:** SQLite3 (3NF normalized relational schema with foreign keys, unique constraints, and WAL mode)
- **Frontend:** Lightweight HTML5, CSS3, Vanilla JavaScript, Inline SVG Data Visualization, Browser Webcam API (`navigator.mediaDevices.getUserMedia`), CSV Blob Export & Print/PDF Reports

---

## Project Structure
```text
smart-campus-portal/
├── backend/
│   ├── cv_engine.py          # Haar cascades, 512-D Sobel/intensity extractor & blink liveness
│   ├── database.py           # SQLAlchemy engine, PRAGMA hooks & automatic schema initializer
│   ├── main.py               # FastAPI REST endpoints, JWT auth, attendance, marks & CSV reports
│   └── requirements.txt      # Pinned Python dependencies
├── database/
│   └── schema.sql            # 3NF normalized SQLite3 schema & default seed data
├── docs/
│   ├── phase0_project_proposal.pdf
│   ├── srs_and_design.pdf
│   └── final_project_report.pdf
├── frontend/
│   ├── index.html            # Zero-lag role gate, 4-role portal, 512-D face recognition, S1-S6 pie analytics & AI Tutor
│   ├── login.html            # Role-based sign-in & faculty registration
│   ├── dashboard.html        # Academic & webcam attendance workspace
│   ├── style.css             # Responsive UI styling
│   └── script.js             # Webcam burst capture, API integration & reporting logic
├── tests/
│   ├── test_smart_campus.py  # Automated Unit, Integration & System test suite
│   └── test_plan_and_results.pdf
├── .gitignore
└── README.md