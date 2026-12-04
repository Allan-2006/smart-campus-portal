# Smart Campus Portal
**AI-Powered Face Recognition Attendance & Student Management System**

* **Programme:** BCA (Honours) — Sixth Semester (`MG6SECBCA300`: Software Development Lab)
* **Institution:** Department of Computer Applications, KMM College of Arts and Science, Chovvara (Mahatma Gandhi University, Kottayam)
* **Developer:** Allan Joly (`Allan-2006`)

---

## Overview
Smart Campus Portal is a web-based academic administration and biometric attendance system built with **Python 3.12**, **FastAPI**, **OpenCV**, and **SQLite3**. It automates hour-wise classroom attendance (Hours 1–5) using live webcam facial recognition and anti-spoof eye-blink liveness verification, while integrating student records, exam marks analytics, `<75%` eligibility tracking, CSV exports, and automated WhatsApp parent notifications.

---

## Key Features
* **Role-Based Access Control (RBAC):** Self-service registration and JWT-secured dashboards for **Principal**, **Head of Department (HOD)**, and **Teachers (Hours 1–5)**[cite: 50, 53].
* **Multi-Angle Face ID & Duplicate Blocking:** Captures `FRONT`, `LEFT`, and `RIGHT` facial templates and prevents duplicate roll-number or duplicate face registration across students[cite: 50, 51, 53].
* **Anti-Spoof Liveness Detection:** Evaluates a multi-frame webcam burst for natural eye-blink transitions (`open → closed → open`) and facial micro-motion to block printed photo and screen spoofs[cite: 50, 54].
* **Hour-Wise Attendance & Auto-Absent Close:** Marks recognized students `PRESENT`, supports manual `LATE`/`OD` overrides, automatically marks unscanned students `ABSENT` upon closing an hour session, and generates instant WhatsApp parent alert links (`https://wa.me/...`)[cite: 50, 53].
* **Academic Marks & Analytics:** Stores Internal 1, Internal 2, Model, and Assignment marks and computes class average, highest/lowest scores, and pass rates[cite: 50, 51, 53].
* **Eligibility Reporting & Governance:** Flags students below the `75%` attendance threshold, exports attendance logs as CSV, and lets Principal/HOD users tune cosine similarity (`>= 0.78`) and liveness toggles[cite: 50, 51, 53].

---

## Tech Stack & Algorithms
* **Backend:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy, Passlib (`bcrypt`), Python-JOSE (`JWT`)[cite: 52, 53]
* **Computer Vision:** OpenCV (`opencv-contrib-python`), NumPy — Viola-Jones Haar Cascades (`frontalface`, `profileface`, `eye_tree_eyeglasses`), CLAHE illumination normalization, 512-D L2-normalized Intensity + Sobel Gradient descriptors, and Cosine Similarity matching (`>= 0.78`)[cite: 50, 54]
* **Database:** SQLite3 (3NF normalized relational schema with foreign keys, unique constraints, and WAL mode)[cite: 50, 51, 52]
* **Frontend:** HTML5, CSS3, Vanilla JavaScript, Browser Webcam API (`navigator.mediaDevices.getUserMedia`)[cite: 50, 55]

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
│   ├── index.html            # Landing page
│   ├── login.html            # Role-based sign-in & faculty registration
│   ├── dashboard.html        # Main academic & webcam attendance workspace
│   ├── style.css             # Responsive dark-slate UI styling
│   └── script.js             # Webcam burst capture, API integration & reporting logic
├── tests/
│   ├── test_smart_campus.py  # Automated Unit, Integration & System test suite
│   └── test_plan_and_results.pdf
├── .gitignore
└── README.md