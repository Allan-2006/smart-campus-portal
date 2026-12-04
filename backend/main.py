"""
Smart Campus Portal - FastAPI Application Server
Course: MG6SECBCA300 - Software Development Lab (Phase 2)
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
import io
import os
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.cv_engine import FaceRecognitionEngine
from backend.database import check_db_health, get_db, init_db

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "smart-campus-portal-mgu-bca-2026-secret")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480

security = HTTPBearer(auto_error=False)
cv_engine = FaceRecognitionEngine(similarity_threshold=0.78)

app = FastAPI(
    title="Smart Campus Portal API",
    description="AI-Powered Face Recognition Attendance & Student Management System",
    version="1.0.0",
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
    """Return human-readable validation error strings so the frontend alert always displays clearly."""
    errors = exc.errors()
    if errors:
        field = errors[0].get("loc", ["field"])[-1]
        msg = errors[0].get("msg", "Invalid input")
        return JSONResponse(status_code=422, content={"detail": f"{field}: {msg}"})
    return JSONResponse(status_code=422, content={"detail": "Invalid request payload."})


@app.on_event("startup")
def on_startup() -> None:
    init_db()


# ----------------------------------------------------------------------------
# Password Hashing Helpers (Direct bcrypt - Python 3.12 Safe)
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
    email: str = Field(..., min_length=5)
    phone: str = Field(..., min_length=10, max_length=15)
    password: str = Field(..., min_length=4)
    role: str = Field(..., pattern="^(PRINCIPAL|HOD|TEACHER)$")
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
    roll_no: str = Field(..., min_length=2, max_length=20)
    full_name: str = Field(..., min_length=2, max_length=100)
    dept_code: str = "BCA"
    semester: int = Field(..., ge=1, le=8)
    parent_name: str
    parent_whatsapp: str = Field(..., min_length=10, max_length=15)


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


# ----------------------------------------------------------------------------
# Auth & Helper Utilities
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


# ----------------------------------------------------------------------------
# System & Authentication Endpoints
# ----------------------------------------------------------------------------
@app.get("/api/health")
def api_health():
    return {"status": "ok", "database": check_db_health()}


@app.post("/api/auth/register", status_code=201)
def register_user(req: RegisterUserRequest, db: Session = Depends(get_db)):
    dept_id = None
    if req.dept_code:
        dept = db.execute(
            text("SELECT dept_id FROM departments WHERE dept_code = :c"),
            {"c": req.dept_code.upper()},
        ).scalar()
        if not dept:
            db.execute(
                text("INSERT INTO departments (dept_code, dept_name) VALUES (:c, :n)"),
                {"c": req.dept_code.upper(), "n": f"Department of {req.dept_code.upper()}"},
            )
            dept = db.execute(
                text("SELECT dept_id FROM departments WHERE dept_code = :c"),
                {"c": req.dept_code.upper()},
            ).scalar()
        dept_id = dept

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
    user = db.execute(
        text("SELECT * FROM users WHERE email = :e AND is_active = 1"),
        {"e": req.email.lower().strip()},
    ).mappings().first()

    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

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
            "assigned_hour": user["assigned_hour"],
        },
    }


@app.get("/api/auth/me")
def get_me(current_user: dict = Depends(get_current_user)):
    current_user.pop("password_hash", None)
    return current_user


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
    dept_id = db.execute(
        text("SELECT dept_id FROM departments WHERE dept_code = :c"),
        {"c": req.dept_code.upper()},
    ).scalar()
    if not dept_id:
        raise HTTPException(status_code=404, detail="Department not found.")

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
    dept_id = db.execute(
        text("SELECT dept_id FROM departments WHERE dept_code = :c"),
        {"c": req.dept_code.upper()},
    ).scalar()
    if not dept_id:
        raise HTTPException(status_code=404, detail="Department not found.")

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
               COUNT(ft.template_id) AS enrolled_angles
        FROM students s
        JOIN departments d ON s.dept_id = d.dept_id
        LEFT JOIN face_templates ft ON s.student_id = ft.student_id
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
    db.commit()

    return {
        "message": f"{req.angle_type} face template enrolled for {student['full_name']}.",
        "student_id": student["student_id"],
        "roll_no": student["roll_no"],
        "full_name": student["full_name"],
        "angle_type": req.angle_type.upper(),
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

    threshold = float(get_setting(db, "cosine_similarity_threshold", "0.78"))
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
            SELECT s.*, c.dept_id, c.semester, c.course_name, c.course_code
            FROM attendance_sessions s
            JOIN courses c ON s.course_id = c.course_id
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
        SELECT st.student_id, st.roll_no, st.full_name, st.parent_whatsapp,
               COUNT(ar.record_id) AS total_hours,
               SUM(CASE WHEN ar.status IN ('PRESENT', 'LATE', 'OD') THEN 1 ELSE 0 END) AS attended_hours
        FROM students st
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
        pct = round((attended / total) * 100, 2) if total > 0 else 100.0
        eligible = pct >= min_pct
        alert_url = None
        if not eligible:
            msg = (
                f"Attendance Shortage Warning: {r['full_name']} ({r['roll_no']}) "
                f"currently has {pct}% attendance (minimum required: {min_pct}%)."
            )
            alert_url = build_whatsapp_url(r["parent_whatsapp"], msg)

        report.append(
            {
                "student_id": r["student_id"],
                "roll_no": r["roll_no"],
                "full_name": r["full_name"],
                "total_hours": total,
                "attended_hours": attended,
                "percentage": pct,
                "below_threshold": not eligible,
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
# Serve Frontend Static Pages
# ----------------------------------------------------------------------------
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