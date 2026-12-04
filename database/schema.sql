-- ============================================================================
-- Smart Campus Portal: Normalized Relational Database Schema (3NF)
-- Database Engine: SQLite3
-- Course: MG6SECBCA300 - Software Development Lab (Phase 1 / Review 1)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- 1. Departments Table
CREATE TABLE IF NOT EXISTS departments (
    dept_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dept_code VARCHAR(15) NOT NULL UNIQUE,
    dept_name VARCHAR(100) NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Users Table (Principal, HOD, and Subject Teachers)
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL UNIQUE,
    phone VARCHAR(15) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('PRINCIPAL', 'HOD', 'TEACHER')),
    dept_id INTEGER NULL,
    assigned_hour INTEGER NULL CHECK (assigned_hour BETWEEN 1 AND 5),
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dept_id) REFERENCES departments(dept_id) ON DELETE SET NULL
);

-- 3. Courses / Subjects Table
CREATE TABLE IF NOT EXISTS courses (
    course_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_code VARCHAR(20) NOT NULL UNIQUE,
    course_name VARCHAR(120) NOT NULL,
    dept_id INTEGER NOT NULL,
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8),
    teacher_id INTEGER NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dept_id) REFERENCES departments(dept_id) ON DELETE CASCADE,
    FOREIGN KEY (teacher_id) REFERENCES users(user_id) ON DELETE SET NULL
);

-- 4. Students Table
CREATE TABLE IF NOT EXISTS students (
    student_id INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no VARCHAR(20) NOT NULL UNIQUE,
    full_name VARCHAR(100) NOT NULL,
    dept_id INTEGER NOT NULL,
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8),
    parent_name VARCHAR(100) NOT NULL,
    parent_whatsapp VARCHAR(15) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dept_id) REFERENCES departments(dept_id) ON DELETE RESTRICT
);

-- 5. Face Embeddings / Templates Table (1-to-Many for Front & Side Profiles)
-- Prevents duplicate face registration via unique template hash and supports LBPH / 512-D Sobel vectors
CREATE TABLE IF NOT EXISTS face_templates (
    template_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    angle_type VARCHAR(20) NOT NULL DEFAULT 'FRONT' CHECK (angle_type IN ('FRONT', 'LEFT', 'RIGHT')),
    feature_vector BLOB NOT NULL,
    vector_hash VARCHAR(64) NOT NULL UNIQUE,
    image_path VARCHAR(255) NULL,
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    UNIQUE (student_id, angle_type)
);

-- 6. Attendance Sessions Table (Tracks Teacher Hour-Wise Class Sessions)
CREATE TABLE IF NOT EXISTS attendance_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL,
    teacher_id INTEGER NOT NULL,
    session_date DATE NOT NULL,
    hour_slot INTEGER NOT NULL CHECK (hour_slot BETWEEN 1 AND 5),
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED')),
    opened_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    closed_at TIMESTAMP NULL,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE,
    FOREIGN KEY (teacher_id) REFERENCES users(user_id) ON DELETE RESTRICT,
    UNIQUE (course_id, session_date, hour_slot)
);

-- 7. Attendance Records Table (Individual Student Hour-Wise Logs)
CREATE TABLE IF NOT EXISTS attendance_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    student_id INTEGER NOT NULL,
    status VARCHAR(15) NOT NULL CHECK (status IN ('PRESENT', 'ABSENT', 'LATE', 'OD')),
    verification_mode VARCHAR(20) NOT NULL DEFAULT 'FACE_LIVENESS' CHECK (verification_mode IN ('FACE_LIVENESS', 'MANUAL_OVERRIDE', 'AUTO_ABSENT')),
    similarity_score REAL NULL,
    blink_verified BOOLEAN NOT NULL DEFAULT 0,
    marked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    whatsapp_notified BOOLEAN NOT NULL DEFAULT 0,
    FOREIGN KEY (session_id) REFERENCES attendance_sessions(session_id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    UNIQUE (session_id, student_id)
);

-- 8. Exam Marks Table
CREATE TABLE IF NOT EXISTS marks (
    mark_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    exam_type VARCHAR(30) NOT NULL CHECK (exam_type IN ('INTERNAL_1', 'INTERNAL_2', 'MODEL', 'ASSIGNMENT')),
    marks_obtained REAL NOT NULL CHECK (marks_obtained >= 0),
    max_marks REAL NOT NULL CHECK (max_marks > 0),
    recorded_by INTEGER NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE,
    FOREIGN KEY (recorded_by) REFERENCES users(user_id) ON DELETE RESTRICT,
    UNIQUE (student_id, course_id, exam_type)
);

-- 9. System Feature Controls (For Principal Role Governance)
CREATE TABLE IF NOT EXISTS system_settings (
    setting_key VARCHAR(50) PRIMARY KEY,
    setting_value VARCHAR(100) NOT NULL,
    updated_by INTEGER NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (updated_by) REFERENCES users(user_id) ON DELETE SET NULL
);

-- ============================================================================
-- Performance Indexes
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_students_dept_sem ON students(dept_id, semester);
CREATE INDEX IF NOT EXISTS idx_sessions_date_hour ON attendance_sessions(session_date, hour_slot);
CREATE INDEX IF NOT EXISTS idx_records_student ON attendance_records(student_id);
CREATE INDEX IF NOT EXISTS idx_marks_student_course ON marks(student_id, course_id);

-- ============================================================================
-- Seed Default Data (Department & System Settings)
-- ============================================================================
INSERT OR IGNORE INTO departments (dept_code, dept_name) VALUES
    ('BCA', 'Department of Computer Applications');

INSERT OR IGNORE INTO system_settings (setting_key, setting_value) VALUES
    ('liveness_blink_required', '1'),
    ('cosine_similarity_threshold', '0.78'),
    ('min_attendance_percentage', '75.0'),
    ('whatsapp_alerts_enabled', '1');
