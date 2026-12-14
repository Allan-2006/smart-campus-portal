import io
import os
import math
import sqlite3
from datetime import datetime, timedelta
from typing import Optional

import jwt
import qrcode
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

app = FastAPI(title="Smart Campus Portal")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET_KEY = "smart_campus_secret_key_change_in_prod"
ALGORITHM = "HS256"
DB_PATH = "database/smart_campus.db"


def get_db():
    os.makedirs("database", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS portal_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT DEFAULT '',
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            phone TEXT DEFAULT '',
            role TEXT NOT NULL,
            department TEXT DEFAULT 'GENERAL',
            assigned_hour INTEGER DEFAULT 1,
            linked_student_id TEXT DEFAULT ''
        )
    """)

    # Auto-add missing columns if portal_users already existed from earlier run
    cur.execute("PRAGMA table_info(portal_users)")
    existing_cols = [row[1] for row in cur.fetchall()]
    if "email" not in existing_cols:
        cur.execute("ALTER TABLE portal_users ADD COLUMN email TEXT DEFAULT ''")
    if "phone" not in existing_cols:
        cur.execute("ALTER TABLE portal_users ADD COLUMN phone TEXT DEFAULT ''")
    if "assigned_hour" not in existing_cols:
        cur.execute("ALTER TABLE portal_users ADD COLUMN assigned_hour INTEGER DEFAULT 1")
    if "linked_student_id" not in existing_cols:
        cur.execute("ALTER TABLE portal_users ADD COLUMN linked_student_id TEXT DEFAULT ''")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS enrolled_students (
            unique_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            department TEXT NOT NULL,
            semester TEXT NOT NULL,
            student_phone TEXT DEFAULT '',
            parent_phone TEXT NOT NULL,
            photo_base64 TEXT DEFAULT '',
            total_classes INTEGER DEFAULT 0,
            present_classes INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TRIGGER IF NOT EXISTS prevent_unique_id_update
        BEFORE UPDATE OF unique_id ON enrolled_students
        BEGIN
            SELECT RAISE(ABORT, 'Unique Student ID is permanent and cannot be edited.');
        END;
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS shortage_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            student_name TEXT NOT NULL,
            department TEXT NOT NULL,
            attendance_pct REAL NOT NULL,
            target_role TEXT NOT NULL,
            message TEXT NOT NULL,
            whatsapp_url TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)

    default_users = [
        ("principal@kmmcollege.edu.in", "principal@kmmcollege.edu.in", "admin123", "College Principal", "9876543210", "PRINCIPAL", "ALL", 1, ""),
        ("hod_bca@kmmcollege.edu.in", "hod_bca@kmmcollege.edu.in", "hod123", "HOD - BCA", "9876543211", "HOD", "BCA", 1, ""),
        ("soya@kmmcollege.edu.in", "soya@kmmcollege.edu.in", "teach123", "Prof. Soya (AI)", "9876543212", "TEACHER", "BCA", 1, ""),
        ("frontdesk@kmmcollege.edu.in", "frontdesk@kmmcollege.edu.in", "desk123", "Front Desk Staff", "9876543213", "FRONT_DESK", "ALL", 1, ""),
    ]
    for u in default_users:
        cur.execute("""
            INSERT OR IGNORE INTO portal_users
            (username, email, password, full_name, phone, role, department, assigned_hour, linked_student_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, u)

    conn.commit()
    conn.close()


init_db()


# --- PYDANTIC SCHEMAS ---
class FrontDeskEnrollRequest(BaseModel):
    full_name: str
    department: str
    semester: str = "S1"
    student_phone: str = ""
    parent_phone: str
    password: str = "Pass@123"
    photo_base64: str = ""


class MarkAttendanceRequest(BaseModel):
    student_id: str
    present: bool


# --- HELPER: 75% ATTENDANCE & MULTI-ROLE ALERTS ---
def calculate_eligibility(total_classes: int, present_classes: int):
    absent_classes = max(0, total_classes - present_classes)
    if total_classes == 0:
        return {
            "total": 0,
            "present": 0,
            "absent": 0,
            "percentage": 100.0,
            "status": "NO_CLASSES",
            "safe_leaves": 0,
            "recovery_classes": 0,
        }
    pct = round((present_classes / total_classes) * 100, 2)
    if pct > 75.0:
        safe_leaves = math.floor((present_classes / 0.75) - total_classes)
        status = "GOOD"
        recovery_classes = 0
    elif pct == 75.0:
        safe_leaves = 0
        status = "BORDERLINE"
        recovery_classes = 0
    else:
        safe_leaves = 0
        status = "SHORTAGE"
        recovery_classes = math.ceil((0.75 * total_classes - present_classes) / 0.25)
    return {
        "total": total_classes,
        "present": present_classes,
        "absent": absent_classes,
        "percentage": pct,
        "status": status,
        "safe_leaves": safe_leaves,
        "recovery_classes": recovery_classes,
    }


def trigger_shortage_alerts(student_id: str, student_name: str, department: str, parent_phone: str, stats: dict):
    if stats["status"] != "SHORTAGE":
        return
    conn = get_db()
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = (
        f"ALERT: {student_name} ({student_id}, {department}) attendance is "
        f"{stats['percentage']}% ({stats['present']}/{stats['total']}). "
        f"Attend {stats['recovery_classes']} consecutive classes to reach 75%."
    )
    clean_phone = "".join(filter(str.isdigit, parent_phone))
    wa_url = f"https://wa.me/{clean_phone}?text={msg.replace(' ', '%20')}" if clean_phone else ""

    for role in ["PARENT", "TEACHER", "HOD", "PRINCIPAL"]:
        cur.execute("""
            INSERT INTO shortage_alerts (student_id, student_name, department, attendance_pct, target_role, message, whatsapp_url, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (student_id, student_name, department, stats["percentage"], role, msg, wa_url if role == "PARENT" else "", now))
    conn.commit()
    conn.close()


# --- FLEXIBLE AUTH ENDPOINTS ---
@app.post("/api/login")
@app.post("/api/auth/login")
async def login(request: Request):
    data = await request.json()
    identifier = (data.get("email") or data.get("username") or "").strip()
    password = (data.get("password") or "").strip()

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM portal_users WHERE (username = ? OR email = ?) AND password = ?",
        (identifier, identifier, password),
    )
    user = cur.fetchone()
    conn.close()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid email/username or password")

    token = jwt.encode(
        {
            "sub": user["username"],
            "role": user["role"],
            "department": user["department"],
            "exp": datetime.utcnow() + timedelta(hours=12),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    user_info = {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"] or user["username"],
        "full_name": user["full_name"],
        "name": user["full_name"],
        "role": user["role"],
        "department": user["department"],
        "assigned_hour": user["assigned_hour"],
        "linked_student_id": user["linked_student_id"],
    }
    return {
        "access_token": token,
        "token": token,
        "token_type": "bearer",
        "user": user_info,
        **user_info,
    }


@app.post("/api/register")
@app.post("/api/auth/register")
@app.post("/api/users/register")
async def register_user(request: Request):
    data = await request.json()
    email = (data.get("email") or data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    full_name = (data.get("full_name") or data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    role = (data.get("role") or "TEACHER").strip().upper()
    department = (data.get("department") or "BCA").strip().upper()
    assigned_hour = int(data.get("assigned_hour") or 1)
    linked_student_id = (data.get("linked_student_id") or "").strip()

    if not email or not password or not full_name:
        raise HTTPException(status_code=400, detail="Name, email, and password are required")

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("""
            INSERT INTO portal_users
            (username, email, password, full_name, phone, role, department, assigned_hour, linked_student_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (email, email, password, full_name, phone, role, department, assigned_hour, linked_student_id))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Account with this email/username already exists")
    conn.close()
    return {"message": "Account created successfully", "username": email, "email": email, "role": role}


# --- FRONT DESK ENROLLMENT & PDF ID CARD ---
@app.post("/api/frontdesk/enroll")
def frontdesk_enroll(payload: FrontDeskEnrollRequest):
    conn = get_db()
    cur = conn.cursor()
    dept_clean = payload.department.strip().upper()
    year = datetime.now().year

    cur.execute("SELECT COUNT(*) FROM enrolled_students WHERE department = ?", (dept_clean,))
    seq = cur.fetchone()[0] + 1
    unique_id = f"KMM-{year}-{dept_clean}-{seq:04d}"
    parent_username = f"P-{unique_id}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        cur.execute("""
            INSERT INTO enrolled_students (unique_id, full_name, department, semester, student_phone, parent_phone, photo_base64, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            unique_id,
            payload.full_name.strip(),
            dept_clean,
            payload.semester.strip(),
            payload.student_phone.strip(),
            payload.parent_phone.strip(),
            payload.photo_base64,
            now,
        ))

        cur.execute("""
            INSERT OR IGNORE INTO portal_users (username, email, password, full_name, phone, role, department, linked_student_id)
            VALUES (?, ?, ?, ?, ?, 'STUDENT', ?, ?)
        """, (unique_id, unique_id, payload.password, payload.full_name.strip(), payload.student_phone.strip(), dept_clean, unique_id))

        cur.execute("""
            INSERT OR IGNORE INTO portal_users (username, email, password, full_name, phone, role, department, linked_student_id)
            VALUES (?, ?, ?, ?, ?, 'PARENT', ?, ?)
        """, (parent_username, parent_username, payload.password, f"Parent of {payload.full_name.strip()}", payload.parent_phone.strip(), dept_clean, unique_id))

        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Enrollment ID collision. Try again.")

    conn.close()
    return {
        "message": "Student enrolled permanently.",
        "unique_id": unique_id,
        "student_username": unique_id,
        "parent_username": parent_username,
        "default_password": payload.password,
        "department": dept_clean,
        "id_card_pdf_url": f"/api/frontdesk/id-card/{unique_id}",
    }


@app.get("/api/frontdesk/id-card/{unique_id}")
def generate_id_card_pdf(unique_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM enrolled_students WHERE unique_id = ?", (unique_id,))
    student = cur.fetchone()
    conn.close()

    if not student:
        raise HTTPException(status_code=404, detail="Student ID not found")

    card_w, card_h = 85.6 * mm, 54 * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(card_w, card_h))

    c.setFillColorRGB(0.06, 0.09, 0.16)
    c.rect(0, card_h - 13 * mm, card_w, 13 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(4 * mm, card_h - 6 * mm, "KMM COLLEGE OF ARTS & SCIENCE")
    c.setFont("Helvetica", 6.5)
    c.drawString(4 * mm, card_h - 10.5 * mm, "OFFICIAL STUDENT IDENTITY CARD")

    c.setFillColorRGB(0.05, 0.05, 0.05)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(4 * mm, card_h - 19 * mm, student["full_name"].upper())

    c.setFont("Helvetica-Bold", 7.5)
    c.setFillColorRGB(0.02, 0.45, 0.75)
    c.drawString(4 * mm, card_h - 24 * mm, f"ID: {student['unique_id']}")

    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont("Helvetica", 7)
    c.drawString(4 * mm, card_h - 29 * mm, f"Department: {student['department']} ({student['semester']})")
    c.drawString(4 * mm, card_h - 33.5 * mm, f"Parent Contact: {student['parent_phone']}")
    c.drawString(4 * mm, card_h - 38 * mm, f"Issued: {student['created_at'][:10]}")

    qr = qrcode.make(f"SMARTCAMPUS|{student['unique_id']}|{student['department']}")
    qr_buf = io.BytesIO()
    qr.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    c.drawImage(ImageReader(qr_buf), card_w - 22 * mm, 8 * mm, width=18 * mm, height=18 * mm)

    c.setFillColorRGB(0.02, 0.45, 0.75)
    c.rect(0, 0, card_w, 4.5 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica", 5.5)
    c.drawCentredString(card_w / 2, 1.5 * mm, "Non-Editable Permanent Campus ID • Smart Campus Portal")

    c.showPage()
    c.save()
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={unique_id}_ID_Card.pdf"},
    )


# --- ATTENDANCE, DEPARTMENT ROSTER & ALERTS ---
@app.post("/api/attendance/mark")
def mark_attendance(payload: MarkAttendanceRequest):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM enrolled_students WHERE unique_id = ?", (payload.student_id.strip(),))
    student = cur.fetchone()
    if not student:
        conn.close()
        raise HTTPException(status_code=404, detail="Student not found")

    new_total = student["total_classes"] + 1
    new_present = student["present_classes"] + (1 if payload.present else 0)

    cur.execute("""
        UPDATE enrolled_students
        SET total_classes = ?, present_classes = ?
        WHERE unique_id = ?
    """, (new_total, new_present, student["unique_id"]))
    conn.commit()
    conn.close()

    stats = calculate_eligibility(new_total, new_present)
    trigger_shortage_alerts(
        student["unique_id"],
        student["full_name"],
        student["department"],
        student["parent_phone"],
        stats,
    )
    return {"student_id": student["unique_id"], "eligibility": stats}


@app.get("/api/student/{unique_id}/eligibility")
def get_student_eligibility(unique_id: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM enrolled_students WHERE unique_id = ?", (unique_id.strip(),))
    student = cur.fetchone()
    conn.close()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    stats = calculate_eligibility(student["total_classes"], student["present_classes"])
    return {
        "unique_id": student["unique_id"],
        "full_name": student["full_name"],
        "department": student["department"],
        "semester": student["semester"],
        "eligibility": stats,
    }


@app.get("/api/department/{dept}/summary")
def department_summary(dept: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM enrolled_students WHERE department = ? ORDER BY unique_id ASC", (dept.upper(),))
    rows = cur.fetchall()
    conn.close()

    students = []
    for r in rows:
        stats = calculate_eligibility(r["total_classes"], r["present_classes"])
        students.append({
            "unique_id": r["unique_id"],
            "full_name": r["full_name"],
            "department": r["department"],
            "semester": r["semester"],
            "parent_phone": r["parent_phone"],
            "eligibility": stats,
        })

    return {
        "department": dept.upper(),
        "total_students": len(students),
        "students": students,
    }


@app.get("/api/alerts/{role}")
def get_role_alerts(role: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM shortage_alerts WHERE target_role = ? ORDER BY id DESC LIMIT 30", (role.upper(),))
    alerts = [dict(row) for row in cur.fetchall()]
    conn.close()
    return {"role": role.upper(), "alerts": alerts}


# --- SERVE FRONTEND PAGES & /static ASSETS ---
if os.path.exists("frontend"):
    app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.get("/")
def serve_index():
    if os.path.exists("frontend/index.html"):
        return FileResponse("frontend/index.html")
    return FileResponse("frontend/login.html")


@app.get("/login")
@app.get("/login.html")
def serve_login():
    return FileResponse("frontend/login.html")


@app.get("/dashboard")
@app.get("/dashboard.html")
def serve_dashboard():
    return FileResponse("frontend/dashboard.html")