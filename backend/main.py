"""
Smart Campus Portal - FastAPI Application Server
Course: MG6SECBCA300 - Software Development Lab
Complete 6-Role Live-Photo, Fees, 75% Subject-Wise Leave Engine, Condonation (OD), Hall Ticket & LMS
"""

from __future__ import annotations

import base64
import csv
from datetime import date, datetime, timedelta, timezone
import io
import math
import os
from pathlib import Path
import shutil
from typing import Dict, List, Optional
from urllib.parse import quote
import uuid

import bcrypt
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from pydantic import BaseModel, Field
import qrcode
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.cv_engine import FaceRecognitionEngine
from backend.database import check_db_health, get_db, init_db

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOADS_DIR = BASE_DIR / "uploads"

for sub in ("assignments", "notes", "seminars", "condonations"):
    (UPLOADS_DIR / sub).mkdir(parents=True, exist_ok=True)

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "smart-campus-portal-mgu-bca-2026-secret")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480

security = HTTPBearer(auto_error=False)
cv_engine = FaceRecognitionEngine(similarity_threshold=0.74)

app = FastAPI(
    title="Smart Campus Portal API",
    description="AI-Powered Face Recognition Attendance, Fees, LMS, Condonation & Hall Ticket System",
    version="2.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    if errors:
        field = errors[0].get("loc", ["field"])[-1]
        msg = errors[0].get("msg", "Invalid input")
        return JSONResponse(status_code=422, content={"detail": f"{field}: {msg}"})
    return JSONResponse(status_code=422, content={"detail": "Invalid request payload."})


def init_extension_schema(db: Session) -> None:
    """Create non-editable ID triggers, fee tracker, department working days, alerts, LMS, and condonation tables."""
    db.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS prevent_student_roll_update
            BEFORE UPDATE OF roll_no ON students
            BEGIN
                SELECT RAISE(ABORT, 'Unique Student ID is permanent and cannot be edited.');
            END;
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS student_fees (
                fee_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER UNIQUE NOT NULL,
                fee_plan TEXT DEFAULT 'MONTHLY_5000',
                semester_status TEXT DEFAULT 'UNPAID',
                monthly_amount REAL DEFAULT 5000.0,
                months_paid INTEGER DEFAULT 0,
                total_months INTEGER DEFAULT 6,
                current_month_status TEXT DEFAULT 'UNPAID',
                last_paid_note TEXT DEFAULT '',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS department_configs (
                dept_code TEXT PRIMARY KEY,
                total_working_days INTEGER DEFAULT 100,
                updated_by TEXT DEFAULT '',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS id_card_assets (
                asset_key TEXT PRIMARY KEY,
                image_base64 TEXT NOT NULL,
                updated_by TEXT DEFAULT '',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS shortage_alerts (
                alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                unique_id TEXT NOT NULL,
                student_name TEXT NOT NULL,
                dept_code TEXT NOT NULL,
                attendance_pct REAL NOT NULL,
                target_role TEXT NOT NULL,
                message TEXT NOT NULL,
                whatsapp_url TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS assignments (
                assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                due_date TEXT NOT NULL,
                max_marks REAL DEFAULT 20.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS assignment_submissions (
                submission_id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                file_url TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                submission_status TEXT DEFAULT 'ON_TIME',
                marks_awarded REAL,
                teacher_remarks TEXT DEFAULT '',
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(assignment_id, student_id)
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS teacher_notifications (
                notif_id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_id INTEGER NOT NULL,
                student_name TEXT NOT NULL,
                roll_no TEXT NOT NULL,
                course_code TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS class_notes (
                note_id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                teacher_id INTEGER NOT NULL,
                module_tag TEXT DEFAULT 'Module 1',
                topic_title TEXT NOT NULL,
                summary_text TEXT NOT NULL,
                class_date TEXT NOT NULL,
                file_url TEXT DEFAULT '',
                original_filename TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    # Upgrade existing class_notes table safely if module_tag wasn't present
    try:
        db.execute(text("ALTER TABLE class_notes ADD COLUMN module_tag TEXT DEFAULT 'Module 1'"))
    except Exception:
        pass

    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS seminar_papers (
                seminar_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                dept_code TEXT NOT NULL,
                semester INTEGER NOT NULL,
                topic_title TEXT NOT NULL,
                abstract_text TEXT DEFAULT '',
                file_url TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                review_status TEXT DEFAULT 'PENDING',
                reviewer_name TEXT DEFAULT '',
                reviewer_remarks TEXT DEFAULT '',
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS condonation_requests (
                condonation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                leave_date TEXT NOT NULL,
                reason_type TEXT DEFAULT 'MEDICAL',
                description TEXT DEFAULT '',
                proof_url TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                status TEXT DEFAULT 'PENDING',
                reviewed_by TEXT DEFAULT '',
                reviewer_remarks TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )

    # Lower default similarity cutoff to 0.74 for smooth, fast recognition
    db.execute(
        text(
            """
            UPDATE system_settings
            SET setting_value = '0.74'
            WHERE setting_key = 'cosine_similarity_threshold' AND setting_value = '0.78'
            """
        )
    )

    db.execute(
        text(
            """
            INSERT OR IGNORE INTO department_configs (dept_code, total_working_days, updated_by)
            VALUES ('BCA', 100, 'SYSTEM')
            """
        )
    )

    existing_fd = db.execute(
        text("SELECT user_id FROM users WHERE email = 'frontdesk@kmmcollege.edu.in'")
    ).first()
    if not existing_fd:
        try:
            db.execute(
                text(
                    """
                    INSERT INTO users (full_name, email, phone, password_hash, role, dept_id, assigned_hour)
                    VALUES ('Front Desk Admission Staff', 'frontdesk@kmmcollege.edu.in', '9000000001', :pw, 'FRONT_DESK', NULL, 1)
                    """
                ),
                {"pw": hash_password("desk123")},
            )
        except Exception:
            db.rollback()
    db.commit()


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    db_gen = get_db()
    db = next(db_gen)
    try:
        init_extension_schema(db)
    finally:
        db.close()


# ----------------------------------------------------------------------------
# Password Hashing Helpers
# ----------------------------------------------------------------------------
def hash_password(plain_password: str) -> str:
    pw_bytes = plain_password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        pw_bytes = plain_password.encode("utf-8")[:72]
        return bcrypt.checkpw(pw_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False


# ----------------------------------------------------------------------------
# Pydantic Request Schemas
# ----------------------------------------------------------------------------
class RegisterUserRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=4)
    phone: str = Field(..., min_length=10, max_length=15)
    password: str = Field(..., min_length=4)
    role: str = Field(..., pattern="^(PRINCIPAL|HOD|TEACHER|FRONT_DESK|STUDENT|PARENT)$")
    dept_code: Optional[str] = "BCA"
    assigned_hour: Optional[int] = Field(None, ge=1, le=5)


class LoginRequest(BaseModel):
    email: str
    password: str


class CreateCourseRequest(BaseModel):
    course_code: str
    course_name: str
    dept_code: str = "BCA"
    semester: int = Field(..., ge=1, le=8)
    teacher_id: Optional[int] = None


class CreateStudentRequest(BaseModel):
    roll_no: str = Field(..., min_length=2, max_length=30)
    full_name: str = Field(..., min_length=2, max_length=100)
    dept_code: str = "BCA"
    semester: int = Field(..., ge=1, le=8)
    parent_name: str
    parent_whatsapp: str = Field(..., min_length=10, max_length=15)


class FrontDeskEnrollRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    department: str = Field(..., min_length=2, max_length=20)
    semester: str = "1"
    parent_name: str = "Parent / Guardian"
    parent_phone: str = Field(..., min_length=10, max_length=15)
    student_phone: str = ""
    password: str = "Pass@123"
    fee_plan: str = "MONTHLY_5000"
    initial_fee_status: str = "UNPAID"
    photo_base64: str = ""


class FeeUpdateRequest(BaseModel):
    student_id: int
    action: str
    note: str = ""


class DeptWorkingDaysRequest(BaseModel):
    dept_code: str
    total_working_days: int = Field(..., ge=1, le=365)


class EnrollFaceRequest(BaseModel):
    student_id: int
    angle_type: str = Field("FRONT", pattern="^(FRONT|LEFT|RIGHT)$")
    image_base64: str


class OpenSessionRequest(BaseModel):
    course_id: int
    session_date: Optional[str] = None
    hour_slot: int = Field(..., ge=1, le=5)


class ScanAttendanceRequest(BaseModel):
    session_id: int
    frames_base64: List[str] = Field(..., min_length=1, max_length=12)


class ManualOverrideRequest(BaseModel):
    session_id: int
    student_id: int
    status: str = Field(..., pattern="^(PRESENT|ABSENT|LATE|OD)$")


class MarksEntryRequest(BaseModel):
    student_id: int
    course_id: int
    exam_type: str = Field(..., pattern="^(INTERNAL_1|INTERNAL_2|MODEL|ASSIGNMENT)$")
    marks_obtained: float = Field(..., ge=0)
    max_marks: float = Field(..., gt=0)


class SettingUpdateRequest(BaseModel):
    setting_key: str
    setting_value: str


class CreateAssignmentRequest(BaseModel):
    course_id: int
    title: str = Field(..., min_length=2, max_length=150)
    description: str = ""
    due_date: str
    max_marks: float = Field(20.0, gt=0)


class GradeSubmissionRequest(BaseModel):
    marks_awarded: float = Field(..., ge=0)
    teacher_remarks: str = ""


class ReviewSeminarRequest(BaseModel):
    review_status: str = Field(..., pattern="^(APPROVED|NEEDS_REVISION|PENDING)$")
    reviewer_remarks: str = ""


class ReviewCondonationRequest(BaseModel):
    status: str = Field(..., pattern="^(APPROVED|REJECTED|PENDING)$")
    reviewer_remarks: str = ""


# ----------------------------------------------------------------------------
# Auth, Eligibility & Helper Utilities
# ----------------------------------------------------------------------------
def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> dict:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
        )
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        )

    user = db.execute(
        text("SELECT * FROM users WHERE user_id = :uid AND is_active = 1"),
        {"uid": user_id},
    ).mappings().first()
    if not user:
        raise HTTPException(status_code=401, detail="User account inactive or missing.")
    return dict(user)


def get_setting(db: Session, key: str, default: str) -> str:
    row = db.execute(
        text("SELECT setting_value FROM system_settings WHERE setting_key = :k"),
        {"k": key},
    ).scalar()
    return row if row is not None else default


def build_whatsapp_url(phone: str, message: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    return f"https://wa.me/{digits}?text={quote(message)}"


def get_or_create_dept(db: Session, dept_code: str) -> int:
    code = dept_code.upper().strip()
    dept_id = db.execute(
        text("SELECT dept_id FROM departments WHERE dept_code = :c"),
        {"c": code},
    ).scalar()
    if not dept_id:
        db.execute(
            text("INSERT INTO departments (dept_code, dept_name) VALUES (:c, :n)"),
            {"c": code, "n": f"Department of {code}"},
        )
        dept_id = db.execute(
            text("SELECT dept_id FROM departments WHERE dept_code = :c"),
            {"c": code},
        ).scalar()
    db.execute(
        text(
            """
            INSERT OR IGNORE INTO department_configs (dept_code, total_working_days, updated_by)
            VALUES (:c, 100, 'SYSTEM')
            """
        ),
        {"c": code},
    )
    return int(dept_id)


def get_dept_working_days(db: Session, dept_code: str) -> int:
    val = db.execute(
        text("SELECT total_working_days FROM department_configs WHERE UPPER(dept_code) = :c"),
        {"c": dept_code.upper().strip()},
    ).scalar()
    return int(val) if val else 100


def save_uploaded_file(upload: UploadFile, folder_name: str) -> tuple[str, str]:
    safe_ext = Path(upload.filename or "file.pdf").suffix.lower()
    if not safe_ext:
        safe_ext = ".bin"
    unique_name = f"{uuid.uuid4().hex[:12]}{safe_ext}"
    dest = UPLOADS_DIR / folder_name / unique_name
    with dest.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)
    return f"/uploads/{folder_name}/{unique_name}", (upload.filename or unique_name)


def resolve_student_by_identifier(db: Session, ident: str) -> Optional[dict]:
    clean = ident.strip()
    if clean.isdigit():
        row = db.execute(
            text(
                """
                SELECT s.*, d.dept_code
                FROM students s
                JOIN departments d ON s.dept_id = d.dept_id
                WHERE s.student_id = :sid AND s.is_active = 1
                """
            ),
            {"sid": int(clean)},
        ).mappings().first()
    else:
        row = db.execute(
            text(
                """
                SELECT s.*, d.dept_code
                FROM students s
                JOIN departments d ON s.dept_id = d.dept_id
                WHERE UPPER(s.roll_no) = :uid AND s.is_active = 1
                """
            ),
            {"uid": clean.upper()},
        ).mappings().first()
    return dict(row) if row else None


def calculate_75_rule(
    conducted_hours: int,
    attended_hours: int,
    planned_total_days: int = 100,
    min_pct: float = 75.0,
) -> dict:
    absent_hours = max(0, conducted_hours - attended_hours)
    threshold_ratio = min_pct / 100.0

    if conducted_hours == 0:
        live_pct = 100.0
        next_leave_pct = round(((planned_total_days - 1) / max(1, planned_total_days)) * 100, 2)
        next_leave_drop = round(100.0 - next_leave_pct, 2)
        max_allowed_leaves_in_term = math.floor(planned_total_days * (1.0 - threshold_ratio))
        return {
            "total": 0,
            "present": 0,
            "absent": 0,
            "planned_working_days": planned_total_days,
            "max_term_leaves": max_allowed_leaves_in_term,
            "remaining_term_leaves": max_allowed_leaves_in_term,
            "percentage": 100.0,
            "next_leave_pct": next_leave_pct,
            "next_leave_drop": next_leave_drop,
            "status": "NO_CLASSES",
            "eligible": True,
            "safe_leaves": max_allowed_leaves_in_term,
            "recovery_classes": 0,
        }

    live_pct = round((attended_hours / conducted_hours) * 100, 2)
    next_leave_pct = round((attended_hours / (conducted_hours + 1)) * 100, 2)
    next_leave_drop = round(max(0.0, live_pct - next_leave_pct), 2)

    max_term_leaves = math.floor(planned_total_days * (1.0 - threshold_ratio))
    remaining_term_leaves = max(0, max_term_leaves - absent_hours)

    if live_pct > min_pct:
        safe_leaves_now = max(0, math.floor((attended_hours / threshold_ratio) - conducted_hours))
        status_label = "GOOD"
        recovery_classes = 0
        eligible = True
    elif live_pct == min_pct:
        safe_leaves_now = 0
        status_label = "BORDERLINE"
        recovery_classes = 0
        eligible = True
    else:
        safe_leaves_now = 0
        status_label = "SHORTAGE"
        recovery_classes = math.ceil(
            (threshold_ratio * conducted_hours - attended_hours) / (1.0 - threshold_ratio)
        )
        eligible = False

    return {
        "total": conducted_hours,
        "present": attended_hours,
        "absent": absent_hours,
        "planned_working_days": planned_total_days,
        "max_term_leaves": max_term_leaves,
        "remaining_term_leaves": remaining_term_leaves,
        "percentage": live_pct,
        "next_leave_pct": next_leave_pct,
        "next_leave_drop": next_leave_drop,
        "status": status_label,
        "eligible": eligible,
        "safe_leaves": safe_leaves_now,
        "recovery_classes": recovery_classes,
    }


def dispatch_shortage_alerts(
    db: Session,
    student_id: int,
    unique_id: str,
    student_name: str,
    dept_code: str,
    parent_whatsapp: str,
    stats: dict,
) -> None:
    if stats["status"] == "SHORTAGE":
        msg = (
            f"Attendance Shortage Alert: {student_name} ({unique_id}, {dept_code}) is at "
            f"{stats['percentage']}% ({stats['present']}/{stats['total']} classes). "
            f"Must attend {stats['recovery_classes']} consecutive classes to regain 75% eligibility."
        )
    elif 75.0 <= stats["percentage"] <= 80.0 and stats["total"] > 0:
        msg = (
            f"Early 80% Leave Warning: {student_name} ({unique_id}, {dept_code}) is now at "
            f"{stats['percentage']}% ({stats['absent']} leaves taken). Only {stats['safe_leaves']} safe leave(s) left before <75% shortage."
        )
    else:
        return

    wa_url = build_whatsapp_url(parent_whatsapp, msg) if parent_whatsapp else ""
    for role in ("PARENT", "TEACHER", "HOD", "PRINCIPAL"):
        db.execute(
            text(
                """
                INSERT INTO shortage_alerts
                    (student_id, unique_id, student_name, dept_code, attendance_pct, target_role, message, whatsapp_url)
                VALUES
                    (:sid, :uid, :sname, :dept, :pct, :role, :msg, :wa)
                """
            ),
            {
                "sid": student_id,
                "uid": unique_id,
                "sname": student_name,
                "dept": dept_code,
                "pct": stats["percentage"],
                "role": role,
                "msg": msg,
                "wa": wa_url if role == "PARENT" else "",
            },
        )


def decode_data_url_to_imagereader(data_url: str) -> Optional[ImageReader]:
    if not data_url:
        return None
    try:
        raw = data_url.split(",", 1)[1] if "," in data_url else data_url
        img_bytes = base64.b64decode(raw)
        return ImageReader(io.BytesIO(img_bytes))
    except Exception:
        return None


# ----------------------------------------------------------------------------
# System & Authentication Endpoints
# ----------------------------------------------------------------------------
@app.get("/api/health")
def api_health():
    return {"status": "ok", "database": check_db_health()}


@app.post("/api/auth/register", status_code=201)
def register_user(req: RegisterUserRequest, db: Session = Depends(get_db)):
    dept_id = get_or_create_dept(db, req.dept_code) if req.dept_code else None

    existing = db.execute(
        text("SELECT user_id FROM users WHERE email = :e OR phone = :p"),
        {"e": req.email.lower().strip(), "p": req.phone.strip()},
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email or phone already registered.")

    hashed = hash_password(req.password)
    db.execute(
        text(
            """
            INSERT INTO users (full_name, email, phone, password_hash, role, dept_id, assigned_hour)
            VALUES (:name, :email, :phone, :pw, :role, :dept_id, :hour)
            """
        ),
        {
            "name": req.full_name.strip(),
            "email": req.email.lower().strip(),
            "phone": req.phone.strip(),
            "pw": hashed,
            "role": req.role,
            "dept_id": dept_id,
            "hour": req.assigned_hour,
        },
    )
    db.commit()
    return {"message": f"{req.role} account registered successfully."}


@app.post("/api/auth/login")
def login_user(req: LoginRequest, db: Session = Depends(get_db)):
    identifier = req.email.lower().strip()
    user = db.execute(
        text("SELECT * FROM users WHERE LOWER(email) = :e AND is_active = 1"),
        {"e": identifier},
    ).mappings().first()

    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email / ID or password.")

    dept_code = "BCA"
    if user["dept_id"]:
        dc = db.execute(
            text("SELECT dept_code FROM departments WHERE dept_id = :did"),
            {"did": user["dept_id"]},
        ).scalar()
        if dc:
            dept_code = dc

    linked_roll_no = None
    if user["role"] == "STUDENT":
        linked_roll_no = user["email"].upper()
    elif user["role"] == "PARENT" and user["email"].lower().startswith("p-"):
        linked_roll_no = user["email"][2:].upper()

    token = create_access_token({"sub": str(user["user_id"]), "role": user["role"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
            "dept_id": user["dept_id"],
            "dept_code": dept_code,
            "assigned_hour": user["assigned_hour"],
            "linked_roll_no": linked_roll_no,
        },
    }


@app.get("/api/auth/me")
def get_me(current_user: dict = Depends(get_current_user)):
    current_user.pop("password_hash", None)
    return current_user


# ----------------------------------------------------------------------------
# Academic LMS: Assignments, Deadlines, Notifications, Module Notes, Seminars & Condonation
# ----------------------------------------------------------------------------
@app.post("/api/lms/assignments", status_code=201)
def create_assignment(
    req: CreateAssignmentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("TEACHER", "HOD", "PRINCIPAL"):
        raise HTTPException(status_code=403, detail="Only faculty can create assignments.")

    course = db.execute(
        text("SELECT * FROM courses WHERE course_id = :cid"),
        {"cid": req.course_id},
    ).mappings().first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    db.execute(
        text(
            """
            INSERT INTO assignments (course_id, teacher_id, title, description, due_date, max_marks)
            VALUES (:cid, :tid, :title, :desc, :due, :maxm)
            """
        ),
        {
            "cid": req.course_id,
            "tid": current_user["user_id"],
            "title": req.title.strip(),
            "desc": req.description.strip(),
            "due": req.due_date.strip(),
            "maxm": req.max_marks,
        },
    )
    db.commit()
    return {"message": f"Assignment '{req.title}' assigned with deadline {req.due_date}."}


@app.get("/api/lms/assignments")
def list_assignments(
    student_roll: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    student = resolve_student_by_identifier(db, student_roll) if student_roll else None
    rows = db.execute(
        text(
            """
            SELECT a.*, c.course_code, c.course_name, c.semester, u.full_name AS teacher_name
            FROM assignments a
            JOIN courses c ON a.course_id = c.course_id
            LEFT JOIN users u ON a.teacher_id = u.user_id
            ORDER BY a.due_date ASC, a.assignment_id DESC
            """
        )
    ).mappings().all()

    today_str = date.today().isoformat()
    result = []
    for r in rows:
        item = dict(r)
        item["is_overdue"] = today_str > str(r["due_date"])
        if student:
            sub = db.execute(
                text(
                    """
                    SELECT * FROM assignment_submissions
                    WHERE assignment_id = :aid AND student_id = :sid
                    """
                ),
                {"aid": r["assignment_id"], "sid": student["student_id"]},
            ).mappings().first()
            item["my_submission"] = dict(sub) if sub else None
            if not sub and item["is_overdue"] and student.get("parent_whatsapp"):
                warn_msg = (
                    f"Smart Campus Alert: Your ward {student['full_name']} ({student['roll_no']}) "
                    f"has NOT submitted the assignment '{r['title']}' ({r['course_code']}) "
                    f"which was due on {r['due_date']}."
                )
                item["parent_overdue_whatsapp"] = build_whatsapp_url(student["parent_whatsapp"], warn_msg)
            else:
                item["parent_overdue_whatsapp"] = None
        else:
            sub_count = db.execute(
                text("SELECT COUNT(*) FROM assignment_submissions WHERE assignment_id = :aid"),
                {"aid": r["assignment_id"]},
            ).scalar() or 0
            item["submission_count"] = int(sub_count)
        result.append(item)
    return result


@app.post("/api/lms/assignments/{assignment_id}/submit")
def submit_student_assignment(
    assignment_id: int,
    student_roll: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    assignment = db.execute(
        text(
            """
            SELECT a.*, c.course_code, c.course_name
            FROM assignments a
            JOIN courses c ON a.course_id = c.course_id
            WHERE a.assignment_id = :aid
            """
        ),
        {"aid": assignment_id},
    ).mappings().first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")

    student = resolve_student_by_identifier(db, student_roll)
    if not student:
        raise HTTPException(status_code=404, detail="Valid Student ID is required to submit.")

    file_url, orig_name = save_uploaded_file(file, "assignments")
    today_str = date.today().isoformat()
    sub_status = "LATE" if today_str > str(assignment["due_date"]) else "ON_TIME"

    db.execute(
        text(
            """
            INSERT INTO assignment_submissions
                (assignment_id, student_id, file_url, original_filename, submission_status, submitted_at)
            VALUES
                (:aid, :sid, :url, :fname, :st, CURRENT_TIMESTAMP)
            ON CONFLICT(assignment_id, student_id) DO UPDATE SET
                file_url = excluded.file_url,
                original_filename = excluded.original_filename,
                submission_status = excluded.submission_status,
                submitted_at = CURRENT_TIMESTAMP
            """
        ),
        {
            "aid": assignment_id,
            "sid": student["student_id"],
            "url": file_url,
            "fname": orig_name,
            "st": sub_status,
        },
    )

    notif_msg = (
        f"Student {student['full_name']} ({student['roll_no']}) submitted assignment "
        f"'{assignment['title']}' for {assignment['course_code']} ({sub_status})."
    )
    db.execute(
        text(
            """
            INSERT INTO teacher_notifications (teacher_id, student_name, roll_no, course_code, message)
            VALUES (:tid, :sname, :roll, :ccode, :msg)
            """
        ),
        {
            "tid": assignment["teacher_id"],
            "sname": student["full_name"],
            "roll": student["roll_no"],
            "ccode": assignment["course_code"],
            "msg": notif_msg,
        },
    )
    db.commit()

    return {
        "message": f"Assignment submitted ({sub_status})! Teacher notified.",
        "submission_status": sub_status,
        "file_url": file_url,
    }


@app.get("/api/lms/assignments/{assignment_id}/submissions")
def list_assignment_submissions(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT sub.*, st.roll_no, st.full_name, a.max_marks
            FROM assignment_submissions sub
            JOIN students st ON sub.student_id = st.student_id
            JOIN assignments a ON sub.assignment_id = a.assignment_id
            WHERE sub.assignment_id = :aid
            ORDER BY sub.submitted_at DESC
            """
        ),
        {"aid": assignment_id},
    ).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/lms/submissions/{submission_id}/grade")
def grade_assignment_submission(
    submission_id: int,
    req: GradeSubmissionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    sub = db.execute(
        text(
            """
            SELECT sub.*, a.course_id, a.max_marks
            FROM assignment_submissions sub
            JOIN assignments a ON sub.assignment_id = a.assignment_id
            WHERE sub.submission_id = :subid
            """
        ),
        {"subid": submission_id},
    ).mappings().first()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found.")

    if req.marks_awarded > float(sub["max_marks"]):
        raise HTTPException(status_code=400, detail="Marks awarded cannot exceed assignment max marks.")

    db.execute(
        text(
            """
            UPDATE assignment_submissions
            SET marks_awarded = :m, teacher_remarks = :rem
            WHERE submission_id = :subid
            """
        ),
        {"m": req.marks_awarded, "rem": req.teacher_remarks.strip(), "subid": submission_id},
    )

    db.execute(
        text(
            """
            INSERT INTO marks (student_id, course_id, exam_type, marks_obtained, max_marks, recorded_by)
            VALUES (:sid, :cid, 'ASSIGNMENT', :obt, :maxm, :uid)
            ON CONFLICT(student_id, course_id, exam_type) DO UPDATE SET
                marks_obtained = excluded.marks_obtained,
                max_marks = excluded.max_marks,
                recorded_by = excluded.recorded_by,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {
            "sid": sub["student_id"],
            "cid": sub["course_id"],
            "obt": req.marks_awarded,
            "maxm": sub["max_marks"],
            "uid": current_user["user_id"],
        },
    )
    db.commit()
    return {"message": "Assignment graded and synced to Marks & Statistics."}


@app.get("/api/lms/teacher-notifications")
def get_teacher_notifications(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] in ("PRINCIPAL", "HOD"):
        rows = db.execute(
            text("SELECT * FROM teacher_notifications ORDER BY notif_id DESC LIMIT 30")
        ).mappings().all()
    else:
        rows = db.execute(
            text(
                """
                SELECT * FROM teacher_notifications
                WHERE teacher_id = :tid
                ORDER BY notif_id DESC LIMIT 30
                """
            ),
            {"tid": current_user["user_id"]},
        ).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/lms/notes", status_code=201)
def upload_daily_class_note(
    course_id: int = Form(...),
    module_tag: str = Form("Module 1"),
    topic_title: str = Form(...),
    summary_text: str = Form(...),
    class_date: str = Form(""),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("TEACHER", "HOD", "PRINCIPAL"):
        raise HTTPException(status_code=403, detail="Only faculty can upload class notes.")

    file_url, orig_name = "", ""
    if file and file.filename:
        file_url, orig_name = save_uploaded_file(file, "notes")

    dt = class_date.strip() or date.today().isoformat()
    db.execute(
        text(
            """
            INSERT INTO class_notes
                (course_id, teacher_id, module_tag, topic_title, summary_text, class_date, file_url, original_filename)
            VALUES
                (:cid, :tid, :mtag, :topic, :summary, :dt, :url, :fname)
            """
        ),
        {
            "cid": course_id,
            "tid": current_user["user_id"],
            "mtag": module_tag.strip() or "Module 1",
            "topic": topic_title.strip(),
            "summary": summary_text.strip(),
            "dt": dt,
            "url": file_url,
            "fname": orig_name,
        },
    )
    db.commit()
    return {"message": f"Notes ({module_tag}) for '{topic_title}' published to students & parents."}


@app.get("/api/lms/notes")
def list_daily_class_notes(
    course_id: Optional[int] = Query(None),
    module_tag: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    query = """
        SELECT n.*, c.course_code, c.course_name, c.semester, u.full_name AS teacher_name
        FROM class_notes n
        JOIN courses c ON n.course_id = c.course_id
        LEFT JOIN users u ON n.teacher_id = u.user_id
        WHERE 1=1
    """
    params: Dict[str, object] = {}
    if course_id:
        query += " AND n.course_id = :cid"
        params["cid"] = course_id
    if module_tag and module_tag.upper() != "ALL":
        query += " AND UPPER(COALESCE(n.module_tag, 'Module 1')) = :mtag"
        params["mtag"] = module_tag.upper().strip()
    query += " ORDER BY n.class_date DESC, n.note_id DESC"
    rows = db.execute(text(query), params).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/lms/seminars", status_code=201)
def upload_seminar_paper(
    student_roll: str = Form(...),
    topic_title: str = Form(...),
    abstract_text: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    student = resolve_student_by_identifier(db, student_roll)
    if not student:
        raise HTTPException(status_code=404, detail="Valid Student ID is required.")

    file_url, orig_name = save_uploaded_file(file, "seminars")
    db.execute(
        text(
            """
            INSERT INTO seminar_papers
                (student_id, dept_code, semester, topic_title, abstract_text, file_url, original_filename, review_status)
            VALUES
                (:sid, :dept, :sem, :topic, :abs, :url, :fname, 'PENDING')
            """
        ),
        {
            "sid": student["student_id"],
            "dept": student["dept_code"],
            "sem": student["semester"],
            "topic": topic_title.strip(),
            "abs": abstract_text.strip(),
            "url": file_url,
            "fname": orig_name,
        },
    )
    db.commit()
    return {"message": f"Seminar paper '{topic_title}' uploaded for Teacher & HOD review."}


@app.get("/api/lms/seminars")
def list_seminar_papers(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT sp.*, st.roll_no, st.full_name
            FROM seminar_papers sp
            JOIN students st ON sp.student_id = st.student_id
            ORDER BY sp.seminar_id DESC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/lms/seminars/{seminar_id}/review")
def review_seminar_paper(
    seminar_id: int,
    req: ReviewSeminarRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("TEACHER", "HOD", "PRINCIPAL"):
        raise HTTPException(status_code=403, detail="Only HOD, Principal, or Teacher can review seminars.")

    db.execute(
        text(
            """
            UPDATE seminar_papers
            SET review_status = :st,
                reviewer_name = :rname,
                reviewer_remarks = :rem
            WHERE seminar_id = :semid
            """
        ),
        {
            "st": req.review_status,
            "rname": f"{current_user['full_name']} ({current_user['role']})",
            "rem": req.reviewer_remarks.strip(),
            "semid": seminar_id,
        },
    )
    db.commit()
    return {"message": f"Seminar paper marked as {req.review_status}."}


# ----------------------------------------------------------------------------
# Medical / On-Duty (OD) Condonation Workflow
# ----------------------------------------------------------------------------
@app.post("/api/lms/condonation", status_code=201)
def submit_condonation_request(
    student_roll: str = Form(...),
    leave_date: str = Form(...),
    reason_type: str = Form("MEDICAL"),
    description: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    student = resolve_student_by_identifier(db, student_roll)
    if not student:
        raise HTTPException(status_code=404, detail="Valid Student ID is required.")

    proof_url, orig_name = save_uploaded_file(file, "condonations")
    db.execute(
        text(
            """
            INSERT INTO condonation_requests
                (student_id, leave_date, reason_type, description, proof_url, original_filename, status)
            VALUES
                (:sid, :ldt, :rtype, :desc, :url, :fname, 'PENDING')
            """
        ),
        {
            "sid": student["student_id"],
            "ldt": leave_date.strip(),
            "rtype": reason_type.upper().strip(),
            "desc": description.strip(),
            "url": proof_url,
            "fname": orig_name,
        },
    )
    db.commit()
    return {"message": f"Condonation / {reason_type} proof submitted for HOD approval."}


@app.get("/api/lms/condonation")
def list_condonation_requests(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT cr.*, st.roll_no, st.full_name, d.dept_code
            FROM condonation_requests cr
            JOIN students st ON cr.student_id = st.student_id
            JOIN departments d ON st.dept_id = d.dept_id
            ORDER BY cr.condonation_id DESC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/lms/condonation/{condonation_id}/review")
def review_condonation_request(
    condonation_id: int,
    req: ReviewCondonationRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("HOD", "PRINCIPAL"):
        raise HTTPException(status_code=403, detail="Only HOD or Principal can approve Medical/OD condonation.")

    item = db.execute(
        text("SELECT * FROM condonation_requests WHERE condonation_id = :cid"),
        {"cid": condonation_id},
    ).mappings().first()
    if not item:
        raise HTTPException(status_code=404, detail="Condonation request not found.")

    db.execute(
        text(
            """
            UPDATE condonation_requests
            SET status = :st,
                reviewed_by = :rby,
                reviewer_remarks = :rem
            WHERE condonation_id = :cid
            """
        ),
        {
            "st": req.status,
            "rby": f"{current_user['full_name']} ({current_user['role']})",
            "rem": req.reviewer_remarks.strip(),
            "cid": condonation_id,
        },
    )

    converted_count = 0
    if req.status == "APPROVED":
        # Convert any ABSENT records on that leave_date to OD so 75% attendance recalculates automatically
        res = db.execute(
            text(
                """
                UPDATE attendance_records
                SET status = 'OD',
                    verification_mode = 'OD_CONDONATION'
                WHERE student_id = :sid
                  AND status = 'ABSENT'
                  AND session_id IN (
                      SELECT session_id FROM attendance_sessions WHERE session_date = :ldt
                  )
                """
            ),
            {"sid": item["student_id"], "ldt": item["leave_date"]},
        )
        converted_count = res.rowcount or 0

    db.commit()
    return {
        "message": f"Condonation {req.status}. {converted_count} absent hour(s) on {item['leave_date']} converted to OD.",
        "converted_hours": converted_count,
    }


# ----------------------------------------------------------------------------
# Front Desk Live-Photo Enrollment, Fee Tracker & Live-Photo ID Card PDF
# ----------------------------------------------------------------------------
@app.post("/api/frontdesk/enroll", status_code=201)
def frontdesk_enroll_student(
    req: FrontDeskEnrollRequest,
    db: Session = Depends(get_db),
):
    if not req.photo_base64.strip():
        raise HTTPException(
            status_code=400,
            detail="Live camera photo capture is required before enrolling.",
        )

    dept_clean = req.department.upper().strip()
    dept_id = get_or_create_dept(db, dept_clean)

    sem_digits = "".join(ch for ch in str(req.semester) if ch.isdigit())
    sem_num = max(1, min(8, int(sem_digits) if sem_digits else 1))

    year = datetime.now().year
    prefix = f"KMM-{year}-{dept_clean}-"
    count = db.execute(
        text("SELECT COUNT(*) FROM students WHERE roll_no LIKE :p"),
        {"p": f"{prefix}%"},
    ).scalar() or 0
    unique_id = f"{prefix}{count + 1:04d}"

    db.execute(
        text(
            """
            INSERT INTO students (roll_no, full_name, dept_id, semester, parent_name, parent_whatsapp)
            VALUES (:roll, :name, :dept_id, :sem, :pname, :pwa)
            """
        ),
        {
            "roll": unique_id,
            "name": req.full_name.strip(),
            "dept_id": dept_id,
            "sem": sem_num,
            "pname": req.parent_name.strip() or f"Parent of {req.full_name.strip()}",
            "pwa": req.parent_phone.strip(),
        },
    )

    student_db_id = db.execute(
        text("SELECT student_id FROM students WHERE roll_no = :r"),
        {"r": unique_id},
    ).scalar()

    db.execute(
        text(
            """
            INSERT INTO id_card_assets (asset_key, image_base64, updated_by)
            VALUES (:k, :img, 'FRONT_DESK_LIVE')
            ON CONFLICT(asset_key) DO UPDATE SET
                image_base64 = excluded.image_base64,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {"k": f"STUDENT_PHOTO_{student_db_id}", "img": req.photo_base64},
    )

    descriptor, err = cv_engine.enroll_face(req.photo_base64, angle_type="FRONT")
    if not err and descriptor is not None:
        blob, vec_hash = cv_engine.vector_to_bytes(descriptor)
        db.execute(
            text(
                """
                INSERT INTO face_templates (student_id, angle_type, feature_vector, vector_hash)
                VALUES (:sid, 'FRONT', :vec, :vhash)
                ON CONFLICT(student_id, angle_type) DO UPDATE SET
                    feature_vector = excluded.feature_vector,
                    vector_hash = excluded.vector_hash,
                    captured_at = CURRENT_TIMESTAMP
                """
            ),
            {"sid": student_db_id, "vec": blob, "vhash": vec_hash},
        )

    is_paid = req.initial_fee_status.upper() == "PAID"
    sem_status = "PAID" if (req.fee_plan == "SEMESTER_FULL" and is_paid) else "UNPAID"
    months_paid = 1 if (req.fee_plan == "MONTHLY_5000" and is_paid) else 0
    month_status = "PAID" if is_paid else "UNPAID"
    note = (
        "Full Semester Paid at Admission"
        if sem_status == "PAID"
        else ("Month 1 Paid (₹5,000) at Admission" if months_paid == 1 else "Pending Payment")
    )
    db.execute(
        text(
            """
            INSERT INTO student_fees
                (student_id, fee_plan, semester_status, monthly_amount, months_paid, current_month_status, last_paid_note)
            VALUES
                (:sid, :plan, :sstat, 5000.0, :mpaid, :mstat, :note)
            """
        ),
        {
            "sid": student_db_id,
            "plan": req.fee_plan,
            "sstat": sem_status,
            "mpaid": months_paid,
            "mstat": month_status,
            "note": note,
        },
    )

    student_login = unique_id.lower()
    parent_login = f"p-{unique_id.lower()}"
    hashed_pw = hash_password(req.password)
    try:
        db.execute(
            text(
                """
                INSERT OR IGNORE INTO users (full_name, email, phone, password_hash, role, dept_id)
                VALUES (:name, :email, :phone, :pw, 'STUDENT', :dept_id)
                """
            ),
            {
                "name": req.full_name.strip(),
                "email": student_login,
                "phone": req.student_phone.strip() or f"91{count + 1:08d}",
                "pw": hashed_pw,
                "dept_id": dept_id,
            },
        )
        db.execute(
            text(
                """
                INSERT OR IGNORE INTO users (full_name, email, phone, password_hash, role, dept_id)
                VALUES (:name, :email, :phone, :pw, 'PARENT', :dept_id)
                """
            ),
            {
                "name": f"Parent of {req.full_name.strip()}",
                "email": parent_login,
                "phone": req.parent_phone.strip(),
                "pw": hashed_pw,
                "dept_id": dept_id,
            },
        )
    except Exception:
        pass

    db.commit()

    return {
        "message": "Student enrolled permanently with live camera photo.",
        "student_id": student_db_id,
        "unique_id": unique_id,
        "student_username": unique_id,
        "parent_username": f"P-{unique_id}",
        "default_password": req.password,
        "department": dept_clean,
        "semester": sem_num,
        "id_card_pdf_url": f"/api/frontdesk/id-card/{unique_id}",
    }


@app.post("/api/fees/update")
def update_student_fee(
    req: FeeUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("FRONT_DESK", "PRINCIPAL", "HOD"):
        raise HTTPException(status_code=403, detail="Only Front Desk, HOD, or Principal can update fees.")

    db.execute(
        text(
            """
            INSERT OR IGNORE INTO student_fees (student_id, fee_plan, semester_status, months_paid, current_month_status)
            VALUES (:sid, 'MONTHLY_5000', 'UNPAID', 0, 'UNPAID')
            """
        ),
        {"sid": req.student_id},
    )

    if req.action == "PAY_MONTH_5000":
        cur_paid = db.execute(
            text("SELECT months_paid FROM student_fees WHERE student_id = :sid"),
            {"sid": req.student_id},
        ).scalar() or 0
        new_paid = int(cur_paid) + 1
        note = req.note.strip() or f"Month {new_paid} Paid (₹5,000) on {date.today().isoformat()}"
        db.execute(
            text(
                """
                UPDATE student_fees
                SET fee_plan = 'MONTHLY_5000',
                    months_paid = :mp,
                    current_month_status = 'PAID',
                    semester_status = CASE WHEN :mp >= 6 THEN 'PAID' ELSE semester_status END,
                    last_paid_note = :note,
                    updated_at = CURRENT_TIMESTAMP
                WHERE student_id = :sid
                """
            ),
            {"mp": new_paid, "note": note, "sid": req.student_id},
        )
    elif req.action == "SET_SEM_PAID":
        note = req.note.strip() or f"Full Semester Fee PAID on {date.today().isoformat()}"
        db.execute(
            text(
                """
                UPDATE student_fees
                SET fee_plan = 'SEMESTER_FULL',
                    semester_status = 'PAID',
                    current_month_status = 'PAID',
                    last_paid_note = :note,
                    updated_at = CURRENT_TIMESTAMP
                WHERE student_id = :sid
                """
            ),
            {"note": note, "sid": req.student_id},
        )
    elif req.action == "SET_MONTH_UNPAID":
        db.execute(
            text(
                """
                UPDATE student_fees
                SET current_month_status = 'UNPAID',
                    last_paid_note = 'Current Month ₹5,000 Pending',
                    updated_at = CURRENT_TIMESTAMP
                WHERE student_id = :sid
                """
            ),
            {"sid": req.student_id},
        )
    else:
        db.execute(
            text(
                """
                UPDATE student_fees
                SET semester_status = 'UNPAID',
                    current_month_status = 'UNPAID',
                    last_paid_note = 'Semester Fee Unpaid',
                    updated_at = CURRENT_TIMESTAMP
                WHERE student_id = :sid
                """
            ),
            {"sid": req.student_id},
        )

    db.commit()
    return {"message": "Fee status updated successfully."}


@app.get("/api/fees/list")
def list_all_fees(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT s.student_id, s.roll_no, s.full_name, s.semester, d.dept_code,
                   COALESCE(f.fee_plan, 'MONTHLY_5000') AS fee_plan,
                   COALESCE(f.semester_status, 'UNPAID') AS semester_status,
                   COALESCE(f.monthly_amount, 5000.0) AS monthly_amount,
                   COALESCE(f.months_paid, 0) AS months_paid,
                   COALESCE(f.current_month_status, 'UNPAID') AS current_month_status,
                   COALESCE(f.last_paid_note, 'No payments recorded') AS last_paid_note
            FROM students s
            JOIN departments d ON s.dept_id = d.dept_id
            LEFT JOIN student_fees f ON s.student_id = f.student_id
            WHERE s.is_active = 1
            ORDER BY s.roll_no ASC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@app.get("/api/frontdesk/id-card/{student_identifier}")
def download_student_id_card_pdf(student_identifier: str, db: Session = Depends(get_db)):
    student = resolve_student_by_identifier(db, student_identifier)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    assets_rows = db.execute(text("SELECT asset_key, image_base64 FROM id_card_assets")).mappings().all()
    assets = {r["asset_key"]: r["image_base64"] for r in assets_rows}

    logo_img = decode_data_url_to_imagereader(assets.get("COLLEGE_LOGO", ""))
    photo_img = decode_data_url_to_imagereader(assets.get(f"STUDENT_PHOTO_{student['student_id']}", ""))
    sign_img = decode_data_url_to_imagereader(
        assets.get("PRINCIPAL_SIGN", "") or assets.get("HOD_SIGN", "")
    )

    if not photo_img:
        raise HTTPException(
            status_code=400,
            detail="Live camera photo not captured yet. Capture live face photo first to generate ID card.",
        )

    card_w, card_h = 85.6 * mm, 54 * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(card_w, card_h))

    c.setFillColorRGB(0.06, 0.11, 0.22)
    c.rect(0, card_h - 13 * mm, card_w, 13 * mm, fill=1, stroke=0)

    text_left = 4 * mm
    if logo_img:
        c.drawImage(logo_img, 3 * mm, card_h - 11.5 * mm, width=9 * mm, height=9 * mm, mask="auto")
        text_left = 14 * mm

    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(text_left, card_h - 6 * mm, "KMM COLLEGE OF ARTS & SCIENCE")
    c.setFont("Helvetica", 6)
    c.drawString(text_left, card_h - 10.2 * mm, "OFFICIAL STUDENT IDENTITY CARD")

    photo_x, photo_y, photo_w, photo_h = 4 * mm, 13 * mm, 18 * mm, 22 * mm
    c.drawImage(photo_img, photo_x, photo_y, width=photo_w, height=photo_h, mask="auto")

    details_x = 24.5 * mm
    c.setFillColorRGB(0.05, 0.05, 0.05)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(details_x, card_h - 18.5 * mm, student["full_name"].upper()[:24])

    c.setFont("Helvetica-Bold", 7)
    c.setFillColorRGB(0.02, 0.45, 0.75)
    c.drawString(details_x, card_h - 23 * mm, f"ID: {student['roll_no']}")

    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont("Helvetica", 6.5)
    c.drawString(details_x, card_h - 27.5 * mm, f"Dept: {student['dept_code']} | Sem {student['semester']}")
    c.drawString(details_x, card_h - 31.5 * mm, f"Guardian: {student['parent_name'][:20]}")
    c.drawString(details_x, card_h - 35.5 * mm, f"Contact: {student['parent_whatsapp']}")

    if sign_img:
        c.drawImage(sign_img, 24.5 * mm, 6 * mm, width=16 * mm, height=6 * mm, mask="auto")
    c.setFont("Helvetica", 5)
    c.setFillColorRGB(0.35, 0.35, 0.35)
    c.drawString(24.5 * mm, 5.2 * mm, "Principal / HOD Auth.")

    qr = qrcode.make(f"SMARTCAMPUS|{student['roll_no']}|{student['dept_code']}")
    qr_buf = io.BytesIO()
    qr.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    c.drawImage(ImageReader(qr_buf), card_w - 20 * mm, 7 * mm, width=16 * mm, height=16 * mm)

    c.setFillColorRGB(0.02, 0.45, 0.75)
    c.rect(0, 0, card_w, 4.2 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica", 5.2)
    c.drawCentredString(card_w / 2, 1.4 * mm, "Live-Photo Verified Permanent ID • Smart Campus Portal")

    c.showPage()
    c.save()
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={student['roll_no']}_ID_Card.pdf"},
    )


# ----------------------------------------------------------------------------
# Department Working Days, Overall & Subject-Wise 75% Eligibility & Exam Hall Ticket PDF
# ----------------------------------------------------------------------------
@app.get("/api/department/working-days")
def list_department_working_days(db: Session = Depends(get_db)):
    rows = db.execute(
        text(
            """
            SELECT d.dept_code, d.dept_name, COALESCE(dc.total_working_days, 100) AS total_working_days,
                   COALESCE(dc.updated_by, 'SYSTEM') AS updated_by
            FROM departments d
            LEFT JOIN department_configs dc ON UPPER(d.dept_code) = UPPER(dc.dept_code)
            ORDER BY d.dept_code ASC
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


@app.post("/api/department/working-days")
def set_department_working_days(
    req: DeptWorkingDaysRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("PRINCIPAL", "HOD"):
        raise HTTPException(status_code=403, detail="Only Principal or HOD can set department working days.")
    code = req.dept_code.upper().strip()
    get_or_create_dept(db, code)
    db.execute(
        text(
            """
            INSERT INTO department_configs (dept_code, total_working_days, updated_by, updated_at)
            VALUES (:c, :days, :by, CURRENT_TIMESTAMP)
            ON CONFLICT(dept_code) DO UPDATE SET
                total_working_days = excluded.total_working_days,
                updated_by = excluded.updated_by,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {"c": code, "days": req.total_working_days, "by": current_user["full_name"]},
    )
    db.commit()
    return {
        "message": f"Set {code} total working days to {req.total_working_days}.",
        "dept_code": code,
        "total_working_days": req.total_working_days,
    }


@app.get("/api/student/{unique_id}/eligibility")
def get_student_75_eligibility(unique_id: str, db: Session = Depends(get_db)):
    min_pct = float(get_setting(db, "min_attendance_percentage", "75.0"))
    row = db.execute(
        text(
            """
            SELECT st.student_id, st.roll_no, st.full_name, st.semester, st.dept_id, d.dept_code,
                   COUNT(ar.record_id) AS total_hours,
                   SUM(CASE WHEN ar.status IN ('PRESENT', 'LATE', 'OD') THEN 1 ELSE 0 END) AS attended_hours,
                   COALESCE(f.fee_plan, 'MONTHLY_5000') AS fee_plan,
                   COALESCE(f.semester_status, 'UNPAID') AS semester_status,
                   COALESCE(f.months_paid, 0) AS months_paid,
                   COALESCE(f.current_month_status, 'UNPAID') AS current_month_status,
                   COALESCE(f.last_paid_note, 'Pending') AS last_paid_note
            FROM students st
            JOIN departments d ON st.dept_id = d.dept_id
            LEFT JOIN attendance_records ar ON st.student_id = ar.student_id
            LEFT JOIN student_fees f ON st.student_id = f.student_id
            WHERE UPPER(st.roll_no) = :uid AND st.is_active = 1
            GROUP BY st.student_id
            """
        ),
        {"uid": unique_id.upper().strip()},
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Student not found.")

    planned_days = get_dept_working_days(db, row["dept_code"])
    stats = calculate_75_rule(
        int(row["total_hours"] or 0),
        int(row["attended_hours"] or 0),
        planned_days,
        min_pct,
    )

    # Subject-wise 75% leave breakdown
    course_rows = db.execute(
        text(
            """
            SELECT c.course_id, c.course_code, c.course_name,
                   COUNT(ar.record_id) AS total_hours,
                   SUM(CASE WHEN ar.status IN ('PRESENT', 'LATE', 'OD') THEN 1 ELSE 0 END) AS attended_hours
            FROM courses c
            LEFT JOIN attendance_sessions s ON c.course_id = s.course_id
            LEFT JOIN attendance_records ar ON s.session_id = ar.session_id AND ar.student_id = :sid
            WHERE c.dept_id = :did AND c.semester = :sem
            GROUP BY c.course_id
            ORDER BY c.course_code
            """
        ),
        {"sid": row["student_id"], "did": row["dept_id"], "sem": row["semester"]},
    ).mappings().all()

    subjects = []
    for cr in course_rows:
        c_stat = calculate_75_rule(
            int(cr["total_hours"] or 0),
            int(cr["attended_hours"] or 0),
            max(1, planned_days // 5),
            min_pct,
        )
        subjects.append(
            {
                "course_code": cr["course_code"],
                "course_name": cr["course_name"],
                "total": c_stat["total"],
                "present": c_stat["present"],
                "absent": c_stat["absent"],
                "percentage": c_stat["percentage"],
                "safe_leaves": c_stat["safe_leaves"],
                "recovery_classes": c_stat["recovery_classes"],
                "eligible": c_stat["eligible"],
            }
        )

    # Check Hall Ticket Gate: 75% Attendance + Fees Paid + Zero Overdue Missing Assignments
    today_str = date.today().isoformat()
    overdue_missing = db.execute(
        text(
            """
            SELECT COUNT(*) FROM assignments a
            JOIN courses c ON a.course_id = c.course_id
            WHERE c.dept_id = :did AND c.semester = :sem AND a.due_date < :today
              AND a.assignment_id NOT IN (
                  SELECT assignment_id FROM assignment_submissions WHERE student_id = :sid
              )
            """
        ),
        {"did": row["dept_id"], "sem": row["semester"], "today": today_str, "sid": row["student_id"]},
    ).scalar() or 0

    fee_cleared = row["current_month_status"] == "PAID" or row["semester_status"] == "PAID"
    hall_ticket_ready = bool(stats["eligible"] and fee_cleared and int(overdue_missing) == 0)

    return {
        "student_id": row["student_id"],
        "unique_id": row["roll_no"],
        "full_name": row["full_name"],
        "department": row["dept_code"],
        "semester": row["semester"],
        "eligibility": stats,
        "subjects": subjects,
        "hall_ticket": {
            "eligible": hall_ticket_ready,
            "attendance_ok": bool(stats["eligible"]),
            "fee_ok": fee_cleared,
            "assignments_ok": int(overdue_missing) == 0,
            "overdue_missing_count": int(overdue_missing),
            "pdf_url": f"/api/student/{row['roll_no']}/hall-ticket",
        },
        "fees": {
            "fee_plan": row["fee_plan"],
            "semester_status": row["semester_status"],
            "months_paid": row["months_paid"],
            "current_month_status": row["current_month_status"],
            "last_paid_note": row["last_paid_note"],
        },
    }


@app.get("/api/student/{unique_id}/hall-ticket")
def download_exam_hall_ticket_pdf(unique_id: str, db: Session = Depends(get_db)):
    info = get_student_75_eligibility(unique_id, db)
    ht = info["hall_ticket"]
    if not ht["eligible"]:
        reasons = []
        if not ht["attendance_ok"]:
            reasons.append("Attendance < 75%")
        if not ht["fee_ok"]:
            reasons.append("Fee Unpaid")
        if not ht["assignments_ok"]:
            reasons.append(f"{ht['overdue_missing_count']} Overdue Assignment(s) Pending")
        raise HTTPException(
            status_code=403,
            detail=f"Hall Ticket Locked ({', '.join(reasons)}).",
        )

    student = resolve_student_by_identifier(db, unique_id)
    assets_rows = db.execute(text("SELECT asset_key, image_base64 FROM id_card_assets")).mappings().all()
    assets = {r["asset_key"]: r["image_base64"] for r in assets_rows}
    photo_img = decode_data_url_to_imagereader(assets.get(f"STUDENT_PHOTO_{student['student_id']}", ""))

    buf = io.BytesIO()
    w, h = 210 * mm, 148 * mm  # A5 Landscape Hall Ticket
    c = canvas.Canvas(buf, pagesize=(w, h))

    c.setFillColorRGB(0.06, 0.11, 0.22)
    c.rect(0, h - 24 * mm, w, 24 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(12 * mm, h - 10 * mm, "KMM COLLEGE OF ARTS & SCIENCE, CHOVVARA")
    c.setFont("Helvetica", 9.5)
    c.drawString(12 * mm, h - 17 * mm, "PROVISIONAL UNIVERSITY EXAMINATION HALL TICKET (VERIFIED)")

    if photo_img:
        c.drawImage(photo_img, 12 * mm, h - 68 * mm, width=28 * mm, height=34 * mm, mask="auto")

    x_info = 46 * mm
    c.setFillColorRGB(0.05, 0.05, 0.05)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(x_info, h - 38 * mm, f"Candidate Name: {info['full_name'].upper()}")
    c.setFont("Helvetica-Bold", 10.5)
    c.setFillColorRGB(0.02, 0.45, 0.75)
    c.drawString(x_info, h - 46 * mm, f"Permanent Register ID: {info['unique_id']}")

    c.setFillColorRGB(0.15, 0.15, 0.15)
    c.setFont("Helvetica", 10)
    c.drawString(x_info, h - 54 * mm, f"Department & Semester: {info['department']} — Semester {info['semester']}")
    c.drawString(x_info, h - 61 * mm, f"Verified Attendance: {info['eligibility']['percentage']}% (75% Rule Cleared)")
    c.drawString(x_info, h - 68 * mm, "Fee & Assignment Clearance: APPROVED")

    qr = qrcode.make(f"HALLTICKET|{info['unique_id']}|SEM{info['semester']}|CLEARED")
    qr_buf = io.BytesIO()
    qr.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    c.drawImage(ImageReader(qr_buf), w - 42 * mm, h - 68 * mm, width=30 * mm, height=30 * mm)

    c.setStrokeColorRGB(0.7, 0.7, 0.7)
    c.line(12 * mm, 24 * mm, w - 12 * mm, 24 * mm)
    c.setFont("Helvetica", 8.5)
    c.drawString(12 * mm, 16 * mm, "Candidate Signature")
    c.drawRightString(w - 12 * mm, 16 * mm, "Controller of Examinations / Principal")

    c.showPage()
    c.save()
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={info['unique_id']}_Hall_Ticket.pdf"},
    )


@app.get("/api/alerts/{role}")
def get_role_shortage_alerts(role: str, db: Session = Depends(get_db)):
    rows = db.execute(
        text(
            """
            SELECT * FROM shortage_alerts
            WHERE UPPER(target_role) = :r
            ORDER BY alert_id DESC
            LIMIT 30
            """
        ),
        {"r": role.upper().strip()},
    ).mappings().all()
    return {"role": role.upper().strip(), "alerts": [dict(r) for r in rows]}


# ----------------------------------------------------------------------------
# Principal System Governance Endpoints
# ----------------------------------------------------------------------------
@app.get("/api/settings")
def list_settings(
    db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    rows = db.execute(text("SELECT * FROM system_settings")).mappings().all()
    return [dict(r) for r in rows]


@app.put("/api/settings")
def update_setting(
    req: SettingUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ("PRINCIPAL", "HOD"):
        raise HTTPException(status_code=403, detail="Only Principal or HOD can modify settings.")

    db.execute(
        text(
            """
            INSERT INTO system_settings (setting_key, setting_value, updated_by, updated_at)
            VALUES (:k, :v, :uid, CURRENT_TIMESTAMP)
            ON CONFLICT(setting_key) DO UPDATE SET
                setting_value = excluded.setting_value,
                updated_by = excluded.updated_by,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {"k": req.setting_key, "v": req.setting_value, "uid": current_user["user_id"]},
    )
    db.commit()
    return {"message": "System setting updated.", "key": req.setting_key, "value": req.setting_value}


# ----------------------------------------------------------------------------
# Courses Management
# ----------------------------------------------------------------------------
@app.post("/api/courses", status_code=201)
def create_course(
    req: CreateCourseRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    dept_id = get_or_create_dept(db, req.dept_code)

    teacher_id = req.teacher_id or current_user["user_id"]
    try:
        db.execute(
            text(
                """
                INSERT INTO courses (course_code, course_name, dept_id, semester, teacher_id)
                VALUES (:code, :name, :dept_id, :sem, :tid)
                """
            ),
            {
                "code": req.course_code.upper().strip(),
                "name": req.course_name.strip(),
                "dept_id": dept_id,
                "sem": req.semester,
                "tid": teacher_id,
            },
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Could not create course: {exc}")

    return {"message": "Course created successfully."}


@app.get("/api/courses")
def list_courses(
    db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)
):
    rows = db.execute(
        text(
            """
            SELECT c.*, d.dept_code, u.full_name AS teacher_name
            FROM courses c
            JOIN departments d ON c.dept_id = d.dept_id
            LEFT JOIN users u ON c.teacher_id = u.user_id
            ORDER BY c.semester, c.course_code
            """
        )
    ).mappings().all()
    return [dict(r) for r in rows]


# ----------------------------------------------------------------------------
# Student Record Management & Face ID Enrollment
# ----------------------------------------------------------------------------
@app.post("/api/students", status_code=201)
def create_student(
    req: CreateStudentRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    dept_id = get_or_create_dept(db, req.dept_code)

    dup = db.execute(
        text("SELECT student_id FROM students WHERE roll_no = :r"),
        {"r": req.roll_no.upper().strip()},
    ).first()
    if dup:
        raise HTTPException(status_code=400, detail="Roll number already exists.")

    db.execute(
        text(
            """
            INSERT INTO students (roll_no, full_name, dept_id, semester, parent_name, parent_whatsapp)
            VALUES (:roll, :name, :dept_id, :sem, :pname, :pwa)
            """
        ),
        {
            "roll": req.roll_no.upper().strip(),
            "name": req.full_name.strip(),
            "dept_id": dept_id,
            "sem": req.semester,
            "pname": req.parent_name.strip(),
            "pwa": req.parent_whatsapp.strip(),
        },
    )
    db.commit()
    new_id = db.execute(
        text("SELECT student_id FROM students WHERE roll_no = :r"),
        {"r": req.roll_no.upper().strip()},
    ).scalar()
    db.execute(
        text(
            """
            INSERT OR IGNORE INTO student_fees (student_id, fee_plan, semester_status, months_paid, current_month_status)
            VALUES (:sid, 'MONTHLY_5000', 'UNPAID', 0, 'UNPAID')
            """
        ),
        {"sid": new_id},
    )
    db.commit()
    return {"message": "Student profile created.", "student_id": new_id}


@app.get("/api/students")
def list_students(
    search: Optional[str] = Query(None),
    semester: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    query = """
        SELECT s.*, d.dept_code,
               COUNT(ft.template_id) AS enrolled_angles,
               COALESCE(f.semester_status, 'UNPAID') AS semester_status,
               COALESCE(f.current_month_status, 'UNPAID') AS current_month_status,
               COALESCE(f.months_paid, 0) AS months_paid
        FROM students s
        JOIN departments d ON s.dept_id = d.dept_id
        LEFT JOIN face_templates ft ON s.student_id = ft.student_id
        LEFT JOIN student_fees f ON s.student_id = f.student_id
        WHERE s.is_active = 1
    """
    params: Dict[str, object] = {}
    if search:
        query += " AND (s.roll_no LIKE :q OR s.full_name LIKE :q)"
        params["q"] = f"%{search.strip()}%"
    if semester:
        query += " AND s.semester = :sem"
        params["sem"] = semester

    query += " GROUP BY s.student_id ORDER BY s.roll_no"
    rows = db.execute(text(query), params).mappings().all()
    return [dict(r) for r in rows]


@app.delete("/api/students/{student_id}")
def delete_student(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    res = db.execute(
        text("DELETE FROM students WHERE student_id = :sid"), {"sid": student_id}
    )
    db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Student not found.")
    return {"message": "Student deleted."}


@app.post("/api/students/enroll-face")
def enroll_student_face(
    req: EnrollFaceRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    student = db.execute(
        text("SELECT * FROM students WHERE student_id = :sid AND is_active = 1"),
        {"sid": req.student_id},
    ).mappings().first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    descriptor, err = cv_engine.enroll_face(req.image_base64, angle_type=req.angle_type)
    if err or descriptor is None:
        raise HTTPException(status_code=400, detail=err or "Face extraction failed.")

    existing_rows = db.execute(
        text(
            """
            SELECT ft.student_id, ft.feature_vector, s.roll_no, s.full_name
            FROM face_templates ft
            JOIN students s ON ft.student_id = s.student_id
            WHERE ft.student_id != :sid
            """
        ),
        {"sid": req.student_id},
    ).mappings().all()

    templates = [
        {
            "student_id": r["student_id"],
            "roll_no": r["roll_no"],
            "full_name": r["full_name"],
            "vector": cv_engine.bytes_to_vector(r["feature_vector"]),
        }
        for r in existing_rows
    ]
    duplicate_match = cv_engine.match_descriptor(descriptor, templates, threshold=0.82)
    if duplicate_match is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Duplicate face blocked! Matches existing student "
                f"{duplicate_match['full_name']} ({duplicate_match['roll_no']}) "
                f"with similarity {duplicate_match['similarity_score']}."
            ),
        )

    blob, vec_hash = cv_engine.vector_to_bytes(descriptor)
    db.execute(
        text(
            """
            INSERT INTO face_templates (student_id, angle_type, feature_vector, vector_hash)
            VALUES (:sid, :angle, :vec, :vhash)
            ON CONFLICT(student_id, angle_type) DO UPDATE SET
                feature_vector = excluded.feature_vector,
                vector_hash = excluded.vector_hash,
                captured_at = CURRENT_TIMESTAMP
            """
        ),
        {
            "sid": req.student_id,
            "angle": req.angle_type.upper(),
            "vec": blob,
            "vhash": vec_hash,
        },
    )

    if req.angle_type.upper() == "FRONT":
        db.execute(
            text(
                """
                INSERT INTO id_card_assets (asset_key, image_base64, updated_by)
                VALUES (:k, :img, 'FACE_ENROLL_LIVE')
                ON CONFLICT(asset_key) DO UPDATE SET image_base64 = excluded.image_base64, updated_at = CURRENT_TIMESTAMP
                """
            ),
            {"k": f"STUDENT_PHOTO_{req.student_id}", "img": req.image_base64},
        )

    db.commit()

    return {
        "message": f"{req.angle_type} live face template enrolled for {student['full_name']}.",
        "student_id": student["student_id"],
        "roll_no": student["roll_no"],
        "full_name": student["full_name"],
        "angle_type": req.angle_type.upper(),
        "id_card_pdf_url": f"/api/frontdesk/id-card/{student['roll_no']}",
    }


# ----------------------------------------------------------------------------
# Hour-Wise Attendance Sessions, Live Liveness Scan & Auto-Absent Close
# ----------------------------------------------------------------------------
@app.post("/api/attendance/sessions/open", status_code=201)
def open_attendance_session(
    req: OpenSessionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    session_dt = req.session_date or date.today().isoformat()

    course = db.execute(
        text("SELECT * FROM courses WHERE course_id = :cid"), {"cid": req.course_id}
    ).mappings().first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    existing = db.execute(
        text(
            """
            SELECT * FROM attendance_sessions
            WHERE course_id = :cid AND session_date = :sdt AND hour_slot = :hr
            """
        ),
        {"cid": req.course_id, "sdt": session_dt, "hr": req.hour_slot},
    ).mappings().first()

    if existing:
        return {"message": "Session already exists.", "session": dict(existing)}

    db.execute(
        text(
            """
            INSERT INTO attendance_sessions (course_id, teacher_id, session_date, hour_slot, status)
            VALUES (:cid, :tid, :sdt, :hr, 'OPEN')
            """
        ),
        {
            "cid": req.course_id,
            "tid": current_user["user_id"],
            "sdt": session_dt,
            "hr": req.hour_slot,
        },
    )
    db.commit()

    created = db.execute(
        text(
            """
            SELECT * FROM attendance_sessions
            WHERE course_id = :cid AND session_date = :sdt AND hour_slot = :hr
            """
        ),
        {"cid": req.course_id, "sdt": session_dt, "hr": req.hour_slot},
    ).mappings().first()
    return {"message": "Hour session opened.", "session": dict(created)}


@app.post("/api/attendance/scan")
def scan_live_attendance(
    req: ScanAttendanceRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    session = db.execute(
        text(
            """
            SELECT s.*, c.dept_id, c.semester, c.course_name
            FROM attendance_sessions s
            JOIN courses c ON s.course_id = c.course_id
            WHERE s.session_id = :sid
            """
        ),
        {"sid": req.session_id},
    ).mappings().first()

    if not session:
        raise HTTPException(status_code=404, detail="Attendance session not found.")
    if session["status"] != "OPEN":
        raise HTTPException(status_code=400, detail="Session is already CLOSED.")

    frames = []
    for b64 in req.frames_base64:
        img = cv_engine.decode_base64_image(b64)
        if img is not None:
            frames.append(img)

    if not frames:
        raise HTTPException(status_code=400, detail="No valid webcam frames decoded.")

    require_blink = get_setting(db, "liveness_blink_required", "1") == "1"
    liveness = cv_engine.verify_liveness_sequence(frames, require_blink=require_blink)
    if not liveness["live"]:
        raise HTTPException(status_code=400, detail=str(liveness["reason"]))

    probe_vec = None
    for frame in reversed(frames):
        bbox = cv_engine.detect_largest_face(frame, allow_profile=False)
        if bbox is not None:
            probe_vec = cv_engine.extract_512d_descriptor(frame, bbox)
            break

    if probe_vec is None:
        raise HTTPException(status_code=400, detail="Could not isolate frontal face.")

    threshold = float(get_setting(db, "cosine_similarity_threshold", "0.74"))
    candidate_rows = db.execute(
        text(
            """
            SELECT ft.student_id, ft.feature_vector, s.roll_no, s.full_name, s.parent_whatsapp
            FROM face_templates ft
            JOIN students s ON ft.student_id = s.student_id
            WHERE s.dept_id = :dept_id AND s.semester = :sem AND s.is_active = 1
            """
        ),
        {"dept_id": session["dept_id"], "sem": session["semester"]},
    ).mappings().all()

    if not candidate_rows:
        raise HTTPException(
            status_code=404,
            detail="No enrolled face templates found for this class/semester.",
        )

    templates = [
        {
            "student_id": r["student_id"],
            "roll_no": r["roll_no"],
            "full_name": r["full_name"],
            "parent_whatsapp": r["parent_whatsapp"],
            "vector": cv_engine.bytes_to_vector(r["feature_vector"]),
        }
        for r in candidate_rows
    ]

    match = cv_engine.match_descriptor(probe_vec, templates, threshold=threshold)
    if match is None:
        raise HTTPException(
            status_code=404,
            detail="Face not recognized above similarity threshold. Try better lighting.",
        )

    db.execute(
        text(
            """
            INSERT INTO attendance_records
                (session_id, student_id, status, verification_mode, similarity_score, blink_verified)
            VALUES
                (:sess_id, :stud_id, 'PRESENT', 'FACE_LIVENESS', :score, :blink)
            ON CONFLICT(session_id, student_id) DO UPDATE SET
                status = 'PRESENT',
                verification_mode = 'FACE_LIVENESS',
                similarity_score = excluded.similarity_score,
                blink_verified = excluded.blink_verified,
                marked_at = CURRENT_TIMESTAMP
            """
        ),
        {
            "sess_id": req.session_id,
            "stud_id": match["student_id"],
            "score": match["similarity_score"],
            "blink": 1 if liveness["blink_detected"] else 0,
        },
    )
    db.commit()

    return {
        "message": f"Attendance marked PRESENT for {match['full_name']} ({match['roll_no']}).",
        "student_id": match["student_id"],
        "roll_no": match["roll_no"],
        "full_name": match["full_name"],
        "similarity_score": match["similarity_score"],
        "liveness": liveness,
    }


@app.post("/api/attendance/override")
def manual_override_attendance(
    req: ManualOverrideRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    db.execute(
        text(
            """
            INSERT INTO attendance_records
                (session_id, student_id, status, verification_mode, blink_verified)
            VALUES
                (:sess_id, :stud_id, :st, 'MANUAL_OVERRIDE', 0)
            ON CONFLICT(session_id, student_id) DO UPDATE SET
                status = excluded.status,
                verification_mode = 'MANUAL_OVERRIDE',
                marked_at = CURRENT_TIMESTAMP
            """
        ),
        {"sess_id": req.session_id, "stud_id": req.student_id, "st": req.status},
    )
    db.commit()
    return {"message": f"Attendance updated to {req.status}."}


@app.post("/api/attendance/sessions/{session_id}/close")
def close_attendance_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    session = db.execute(
        text(
            """
            SELECT s.*, c.dept_id, c.semester, c.course_name, c.course_code, d.dept_code
            FROM attendance_sessions s
            JOIN courses c ON s.course_id = c.course_id
            JOIN departments d ON c.dept_id = d.dept_id
            WHERE s.session_id = :sid
            """
        ),
        {"sid": session_id},
    ).mappings().first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    db.execute(
        text(
            """
            INSERT OR IGNORE INTO attendance_records
                (session_id, student_id, status, verification_mode, blink_verified)
            SELECT :sid, st.student_id, 'ABSENT', 'AUTO_ABSENT', 0
            FROM students st
            WHERE st.dept_id = :dept_id AND st.semester = :sem AND st.is_active = 1
            """
        ),
        {
            "sid": session_id,
            "dept_id": session["dept_id"],
            "sem": session["semester"],
        },
    )

    db.execute(
        text(
            """
            UPDATE attendance_sessions
            SET status = 'CLOSED', closed_at = CURRENT_TIMESTAMP
            WHERE session_id = :sid
            """
        ),
        {"sid": session_id},
    )
    db.commit()

    absentees = db.execute(
        text(
            """
            SELECT st.student_id, st.roll_no, st.full_name, st.parent_name, st.parent_whatsapp
            FROM attendance_records ar
            JOIN students st ON ar.student_id = st.student_id
            WHERE ar.session_id = :sid AND ar.status = 'ABSENT'
            ORDER BY st.roll_no
            """
        ),
        {"sid": session_id},
    ).mappings().all()

    min_pct = float(get_setting(db, "min_attendance_percentage", "75.0"))
    planned_days = get_dept_working_days(db, session["dept_code"])
    alerts = []
    for ab in absentees:
        msg = (
            f"Smart Campus Alert: Dear {ab['parent_name']}, your ward "
            f"{ab['full_name']} (Roll No: {ab['roll_no']}) was marked ABSENT for "
            f"{session['course_name']} (Hour {session['hour_slot']}) on {session['session_date']}."
        )
        alerts.append(
            {
                "student_id": ab["student_id"],
                "roll_no": ab["roll_no"],
                "full_name": ab["full_name"],
                "parent_whatsapp": ab["parent_whatsapp"],
                "whatsapp_url": build_whatsapp_url(ab["parent_whatsapp"], msg),
            }
        )

        totals = db.execute(
            text(
                """
                SELECT COUNT(record_id) AS total_hours,
                       SUM(CASE WHEN status IN ('PRESENT', 'LATE', 'OD') THEN 1 ELSE 0 END) AS attended_hours
                FROM attendance_records
                WHERE student_id = :sid
                """
            ),
            {"sid": ab["student_id"]},
        ).mappings().first()
        stats = calculate_75_rule(
            int(totals["total_hours"] or 0),
            int(totals["attended_hours"] or 0),
            planned_days,
            min_pct,
        )
        dispatch_shortage_alerts(
            db,
            ab["student_id"],
            ab["roll_no"],
            ab["full_name"],
            session["dept_code"],
            ab["parent_whatsapp"],
            stats,
        )

    db.commit()

    return {
        "message": "Session closed. Unscanned students marked ABSENT.",
        "session_id": session_id,
        "absent_count": len(alerts),
        "whatsapp_alerts": alerts,
    }


# ----------------------------------------------------------------------------
# Marks & Statistical Insights
# ----------------------------------------------------------------------------
@app.post("/api/marks")
def upsert_marks(
    req: MarksEntryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if req.marks_obtained > req.max_marks:
        raise HTTPException(
            status_code=400, detail="Marks obtained cannot exceed maximum marks."
        )

    db.execute(
        text(
            """
            INSERT INTO marks (student_id, course_id, exam_type, marks_obtained, max_marks, recorded_by)
            VALUES (:sid, :cid, :etype, :obt, :maxm, :uid)
            ON CONFLICT(student_id, course_id, exam_type) DO UPDATE SET
                marks_obtained = excluded.marks_obtained,
                max_marks = excluded.max_marks,
                recorded_by = excluded.recorded_by,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {
            "sid": req.student_id,
            "cid": req.course_id,
            "etype": req.exam_type,
            "obt": req.marks_obtained,
            "maxm": req.max_marks,
            "uid": current_user["user_id"],
        },
    )
    db.commit()
    return {"message": "Exam marks saved successfully."}


@app.get("/api/marks/stats/{course_id}")
def get_course_mark_stats(
    course_id: int,
    exam_type: str = Query("INTERNAL_1"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT m.*, s.roll_no, s.full_name
            FROM marks m
            JOIN students s ON m.student_id = s.student_id
            WHERE m.course_id = :cid AND m.exam_type = :etype
            ORDER BY s.roll_no
            """
        ),
        {"cid": course_id, "etype": exam_type},
    ).mappings().all()

    if not rows:
        return {"count": 0, "average": 0, "highest": 0, "lowest": 0, "pass_rate": 0, "records": []}

    scores = [float(r["marks_obtained"]) for r in rows]
    max_m = float(rows[0]["max_marks"])
    passed = sum(1 for r in rows if (float(r["marks_obtained"]) / float(r["max_marks"])) >= 0.40)

    return {
        "count": len(scores),
        "average": round(sum(scores) / len(scores), 2),
        "highest": max(scores),
        "lowest": min(scores),
        "pass_rate": round((passed / len(scores)) * 100, 2),
        "max_marks": max_m,
        "records": [dict(r) for r in rows],
    }


# ----------------------------------------------------------------------------
# Attendance Reports (<75% Eligibility Alerts & CSV Export)
# ----------------------------------------------------------------------------
@app.get("/api/reports/attendance-summary")
def attendance_summary_report(
    semester: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    min_pct = float(get_setting(db, "min_attendance_percentage", "75.0"))
    query = """
        SELECT st.student_id, st.roll_no, st.full_name, st.parent_whatsapp, d.dept_code,
               COUNT(ar.record_id) AS total_hours,
               SUM(CASE WHEN ar.status IN ('PRESENT', 'LATE', 'OD') THEN 1 ELSE 0 END) AS attended_hours
        FROM students st
        JOIN departments d ON st.dept_id = d.dept_id
        LEFT JOIN attendance_records ar ON st.student_id = ar.student_id
        WHERE st.is_active = 1
    """
    params = {}
    if semester:
        query += " AND st.semester = :sem"
        params["sem"] = semester
    query += " GROUP BY st.student_id ORDER BY st.roll_no"

    rows = db.execute(text(query), params).mappings().all()
    report = []
    for r in rows:
        total = int(r["total_hours"] or 0)
        attended = int(r["attended_hours"] or 0)
        planned_days = get_dept_working_days(db, r["dept_code"])
        stats = calculate_75_rule(total, attended, planned_days, min_pct)
        alert_url = None
        if not stats["eligible"]:
            msg = (
                f"Attendance Shortage Warning: {r['full_name']} ({r['roll_no']}) "
                f"currently has {stats['percentage']}% attendance (minimum required: {min_pct}%)."
            )
            alert_url = build_whatsapp_url(r["parent_whatsapp"], msg)
        elif 75.0 <= stats["percentage"] <= 80.0 and total > 0:
            msg = (
                f"Early 80% Leave Warning: {r['full_name']} ({r['roll_no']}) is at "
                f"{stats['percentage']}% ({stats['safe_leaves']} safe leaves remaining)."
            )
            alert_url = build_whatsapp_url(r["parent_whatsapp"], msg)

        report.append(
            {
                "student_id": r["student_id"],
                "roll_no": r["roll_no"],
                "full_name": r["full_name"],
                "dept_code": r["dept_code"],
                "total_hours": total,
                "attended_hours": attended,
                "absent_hours": stats["absent"],
                "planned_working_days": planned_days,
                "remaining_term_leaves": stats["remaining_term_leaves"],
                "safe_leaves": stats["safe_leaves"],
                "next_leave_pct": stats["next_leave_pct"],
                "next_leave_drop": stats["next_leave_drop"],
                "recovery_classes": stats["recovery_classes"],
                "percentage": stats["percentage"],
                "below_threshold": not stats["eligible"],
                "whatsapp_alert_url": alert_url,
            }
        )
    return {"min_threshold": min_pct, "students": report}


@app.get("/api/reports/export-csv")
def export_attendance_csv(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT sess.session_date, sess.hour_slot, c.course_code, c.course_name,
                   st.roll_no, st.full_name, ar.status, ar.verification_mode,
                   ar.similarity_score, ar.blink_verified
            FROM attendance_records ar
            JOIN attendance_sessions sess ON ar.session_id = sess.session_id
            JOIN courses c ON sess.course_id = c.course_id
            JOIN students st ON ar.student_id = st.student_id
            ORDER BY sess.session_date DESC, sess.hour_slot ASC, st.roll_no ASC
            """
        )
    ).mappings().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Date",
            "Hour",
            "Course Code",
            "Course Name",
            "Roll No",
            "Student Name",
            "Status",
            "Verification Mode",
            "Similarity",
            "Blink Verified",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["session_date"],
                r["hour_slot"],
                r["course_code"],
                r["course_name"],
                r["roll_no"],
                r["full_name"],
                r["status"],
                r["verification_mode"],
                r["similarity_score"] or "",
                "Yes" if r["blink_verified"] else "No",
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=attendance_report.csv"},
    )


# ----------------------------------------------------------------------------
# Serve Uploaded Academic Files & Frontend Static Pages
# ----------------------------------------------------------------------------
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists() and index_file.stat().st_size > 0:
        return FileResponse(str(index_file))
    return {
        "application": "Smart Campus Portal",
        "docs_url": "/docs",
        "health_url": "/api/health",
    }
