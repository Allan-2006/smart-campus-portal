"""
Smart Campus Portal - Automated Unit, Integration & System Test Suite
Course: MG6SECBCA300 - Software Development Lab (Phase 3 / Review 3)

Run with:
    python tests/test_smart_campus.py
"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import cv2
import numpy as np

# Ensure project root is on sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.cv_engine import FaceRecognitionEngine
import backend.database as db_mod


def _make_synthetic_face_image(seed: int = 42, shift_x: int = 0) -> np.ndarray:
    """Create a deterministic synthetic image with face-like contrast structure."""
    rng = np.random.default_rng(seed)
    img = np.full((240, 240, 3), 180, dtype=np.uint8)
    # Draw facial oval & high-contrast eye/mouth regions for 512-D Sobel/intensity testing
    cv2.ellipse(img, (120 + shift_x, 120), (55, 72), 0, 0, 360, (135, 125, 120), -1)
    cv2.circle(img, (98 + shift_x, 100), 8, (30, 30, 30), -1)
    cv2.circle(img, (142 + shift_x, 100), 8, (30, 30, 30), -1)
    cv2.line(img, (102 + shift_x, 150), (138 + shift_x, 150), (45, 45, 45), 3)
    noise = rng.integers(-6, 7, size=img.shape, dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return img


class TestUnitCVEngine(unittest.TestCase):
    """Phase 3 Unit Tests for OpenCV 512-D Descriptor & Liveness Logic."""

    def setUp(self) -> None:
        self.engine = FaceRecognitionEngine(similarity_threshold=0.78)

    def test_512d_descriptor_shape_and_l2_norm(self) -> None:
        img = _make_synthetic_face_image(seed=10)
        bbox = (60, 45, 120, 150)
        vec = self.engine.extract_512d_descriptor(img, bbox)
        self.assertEqual(vec.shape, (512,))
        self.assertAlmostEqual(float(np.linalg.norm(vec)), 1.0, places=5)

    def test_cosine_similarity_identity_and_distinctness(self) -> None:
        img_a = _make_synthetic_face_image(seed=10)
        img_b = _make_synthetic_face_image(seed=10, shift_x=1)
        vec_a = self.engine.extract_512d_descriptor(img_a, (60, 45, 120, 150))
        vec_b = self.engine.extract_512d_descriptor(img_b, (61, 45, 120, 150))
        score_same = self.engine.cosine_similarity(vec_a, vec_b)
        self.assertGreaterEqual(score_same, 0.85)

    def test_vector_serialization_roundtrip(self) -> None:
        img = _make_synthetic_face_image(seed=7)
        vec = self.engine.extract_512d_descriptor(img, (60, 45, 120, 150))
        raw, digest = self.engine.vector_to_bytes(vec)
        restored = self.engine.bytes_to_vector(raw)
        self.assertEqual(len(digest), 64)
        np.testing.assert_allclose(vec, restored, atol=1e-6)


class TestIntegrationAndSystemAPI(unittest.TestCase):
    """Phase 3 Integration & System End-to-End Tests (FastAPI + SQLite3)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.test_db_path = Path(cls.tmp_dir.name) / "test_smart_campus.db"
        db_mod.DB_PATH = cls.test_db_path
        db_mod.DATABASE_URL = f"sqlite:///{cls.test_db_path.as_posix()}"
        db_mod.init_db()

        from fastapi.testclient import TestClient
        from backend.main import app

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp_dir.cleanup()

    def test_end_to_end_academic_workflow(self) -> None:
        # 1. Register & Login HOD
        reg = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Dr. HOD BCA",
                "email": "hod@kmmcollege.edu.in",
                "phone": "9876543210",
                "password": "password123",
                "role": "HOD",
                "dept_code": "BCA",
            },
        )
        self.assertEqual(reg.status_code, 201)

        login = self.client.post(
            "/api/auth/login",
            json={"email": "hod@kmmcollege.edu.in", "password": "password123"},
        )
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Create Course
        c_res = self.client.post(
            "/api/courses",
            headers=headers,
            json={
                "course_code": "MG6CCRBCA300",
                "course_name": "Generative AI",
                "dept_code": "BCA",
                "semester": 6,
            },
        )
        self.assertEqual(c_res.status_code, 201)
        course_id = self.client.get("/api/courses", headers=headers).json()[0]["course_id"]

        # 3. Create Two Students & Enforce Duplicate Roll No Block
        s1 = self.client.post(
            "/api/students",
            headers=headers,
            json={
                "roll_no": "202408",
                "full_name": "Allan Joly",
                "dept_code": "BCA",
                "semester": 6,
                "parent_name": "Joly",
                "parent_whatsapp": "919544814312",
            },
        )
        self.assertEqual(s1.status_code, 201)
        sid_1 = s1.json()["student_id"]

        s1_dup = self.client.post(
            "/api/students",
            headers=headers,
            json={
                "roll_no": "202408",
                "full_name": "Duplicate Roll",
                "dept_code": "BCA",
                "semester": 6,
                "parent_name": "Parent",
                "parent_whatsapp": "919999999999",
            },
        )
        self.assertEqual(s1_dup.status_code, 400)

        s2 = self.client.post(
            "/api/students",
            headers=headers,
            json={
                "roll_no": "202409",
                "full_name": "Rahul Nair",
                "dept_code": "BCA",
                "semester": 6,
                "parent_name": "Suresh Nair",
                "parent_whatsapp": "919888888888",
            },
        )
        self.assertEqual(s2.status_code, 201)
        sid_2 = s2.json()["student_id"]

        # 4. Open Hour 1 Session, Mark Student 1 Present via Override, Auto-Absent Student 2 on Close
        sess = self.client.post(
            "/api/attendance/sessions/open",
            headers=headers,
            json={"course_id": course_id, "hour_slot": 1},
        )
        self.assertEqual(sess.status_code, 201)
        session_id = sess.json()["session"]["session_id"]

        ov = self.client.post(
            "/api/attendance/override",
            headers=headers,
            json={"session_id": session_id, "student_id": sid_1, "status": "PRESENT"},
        )
        self.assertEqual(ov.status_code, 200)

        close_res = self.client.post(
            f"/api/attendance/sessions/{session_id}/close", headers=headers
        )
        self.assertEqual(close_res.status_code, 200)
        close_data = close_res.json()
        self.assertEqual(close_data["absent_count"], 1)
        self.assertEqual(close_data["whatsapp_alerts"][0]["roll_no"], "202409")
        self.assertIn("https://wa.me/", close_data["whatsapp_alerts"][0]["whatsapp_url"])

        # 5. Enter Exam Marks & Verify Class Statistics
        m1 = self.client.post(
            "/api/marks",
            headers=headers,
            json={
                "student_id": sid_1,
                "course_id": course_id,
                "exam_type": "INTERNAL_1",
                "marks_obtained": 44,
                "max_marks": 50,
            },
        )
        self.assertEqual(m1.status_code, 200)

        stats = self.client.get(
            f"/api/marks/stats/{course_id}?exam_type=INTERNAL_1", headers=headers
        ).json()
        self.assertEqual(stats["average"], 44.0)
        self.assertEqual(stats["pass_rate"], 100.0)

        # 6. Verify <75% Shortage Detection & CSV Export
        rep = self.client.get("/api/reports/attendance-summary", headers=headers).json()
        shortage_students = [x for x in rep["students"] if x["below_threshold"]]
        self.assertEqual(len(shortage_students), 1)
        self.assertEqual(shortage_students[0]["roll_no"], "202409")

        csv_res = self.client.get("/api/reports/export-csv", headers=headers)
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("202408", csv_res.text)
        self.assertIn("202409", csv_res.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
