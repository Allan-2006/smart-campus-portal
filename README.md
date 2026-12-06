# Smart Campus Portal
**AI-Powered Face Recognition Attendance & Student Management System**

- **Programme:** BCA (Honours) — Sixth Semester (`MG6SECBCA300`: Software Development Lab)
- **Institution:** Department of Computer Applications, KMM College of Arts and Science, Chovvara (Mahatma Gandhi University, Kottayam)
- **Developer:** Allan Joly (`Allan-2006`)

---

## Overview
Smart Campus Portal is a full-stack web-based academic administration and biometric attendance system built with **Python 3.12**, **FastAPI**, **OpenCV**, and **SQLite3**. It automates hour-wise classroom attendance (Hours 1–5) using live webcam 512-D facial recognition and anti-spoof eye-blink liveness verification, while integrating an isolated role-selection login gate and dedicated portals for **Principal**, **HOD**, **Teachers**, **Parents**, and **Students (with an AI Classroom Tutor)**, department timetable uploads, instant period adjustments, `<75%` eligibility alerts, CSV/PDF reports, and automated WhatsApp parent notifications.

---

## Daily / Phase-Wise Development Log (GitHub Tracking)

| Phase / Date | Module & Milestone Completed | Key Deliverables & Updates |
| :--- | :--- | :--- |
| **Phase 0** *(Dec 1–2, 2026)* | Project Proposal & System Architecture | Problem statement, 14-point index, system flowcharts, algorithm selection, and `docs/phase0_project_proposal.pdf`. |
| **Phase 1** *(Dec 3, 2026)* | 3NF Database & Core Backend Setup | Normalized SQLite3 schema (`database/schema.sql`), SQLAlchemy models (`backend/database.py`), and SRS document (`docs/srs_and_design.pdf`). |
| **Phase 2** *(Dec 4, 2026)* | OpenCV 512-D Biometric Engine & RBAC | Haar Cascade face detection, 512-D Intensity + Sobel Gradient extractor, eye-blink liveness check (`backend/cv_engine.py`), and JWT/role-based dashboards. |
| **Phase 3** *(Dec 4, 2026)* | Automated Testing & Final Report | Unit, integration, and system test suite (`tests/test_smart_campus.py`), `tests/test_plan_and_results.pdf`, and `docs/final_project_report.pdf`. |
| **Phase 4** *(Dec 5, 2026)* | Live Auto-Recognition, Timetables & Student AI | Biometric face enrollment with duplicate blocking (`>= 0.88`), real-time auto-recognition (`>= 0.78`), HOD timetable uploads, instant period adjustments, teacher leave approvals, parent star-rating verification, and Student AI Classroom Tutor (`frontend/index.html`). |
| **Phase 5** *(Dec 6, 2026)* | Isolated Role-Selection Gate & Access Security | Replaced open top navigation tabs with a dedicated Role-Selection Gate (`Principal`, `HOD`, `Teacher`, `Parent`, `Student`) so each user sees only their own sign-in screen and authorized workspace (`frontend/index.html`). |

---

## Key Features
- **Isolated Role-Selection Gate & 5-Role Access Control:** Users first select their role (`Principal`, `HOD`, `Teacher`, `Parent`, or `Student`) and see only their dedicated sign-in interface and authorized dashboard.
- **Biometric Face Enrollment & Automatic Recognition:** Captures 512-D facial vectors during student enrollment, blocks duplicate face registrations across students, and automatically identifies enrolled students via live camera (`Cosine Similarity >= 0.78`).
- **Anti-Spoof Liveness Detection:** Evaluates multi-frame webcam captures for eye-blink transitions (`open → closed → open`) and facial micro-motion to prevent photo/screen spoofing.
- **Department Timetables, Instant Adjustments & Teacher Leaves:** Allows HODs to publish department timetables (text + image) to parents, teachers to broadcast instant period substitutions, and faculty to submit leave requests for HOD/Principal approval.
- **Hour-Wise Attendance & WhatsApp / Portal Parent Alerts:** Marks recognized students `PRESENT` or `LATE`, flags `<75%` attendance shortages, delivers live unread alert badges to the Parent Portal, and generates instant WhatsApp alert links (`https://wa.me/...`).
- **Academic Marks, Dual Verification & AI Classroom Tutor:** Computes Exam (80) + CCA (20) totals and pass probabilities, supports 2nd-level parent star-rating verification, and provides students with an AI Classroom Tutor for concept explanations and exam revision.

---

## Tech Stack & Algorithms
- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy, Passlib (`bcrypt`), Python-JOSE (`JWT`)
- **Computer Vision:** OpenCV (`opencv-contrib-python`), NumPy — Viola-Jones Haar Cascades (`frontalface`, `profileface`, `eye_tree_eyeglasses`), CLAHE illumination normalization, 512-D L2-normalized Intensity + Sobel Gradient descriptors, and Cosine Similarity matching (`>= 0.78`)
- **Database:** SQLite3 (3NF normalized relational schema with foreign keys, unique constraints, and WAL mode)
- **Frontend:** Responsive HTML5, CSS3, Vanilla JavaScript, Browser Webcam API (`navigator.mediaDevices.getUserMedia`), Print/PDF Progress Cards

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
│   ├── index.html            # Role-selection gate, 5-role portal, 512-D face recognition & Student AI Tutor
│   ├── login.html            # Role-based sign-in & faculty registration
│   ├── dashboard.html        # Academic & webcam attendance workspace
│   ├── style.css             # Responsive UI styling
│   └── script.js             # Webcam burst capture, API integration & reporting logic
├── tests/
│   ├── test_smart_campus.py  # Automated Unit, Integration & System test suite
│   └── test_plan_and_results.pdf
├── .gitignore
└── README.md