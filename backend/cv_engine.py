"""
Smart Campus Portal - OpenCV Face Recognition & Anti-Spoof Liveness Engine
Course: MG6SECBCA300 - Software Development Lab (Phase 2)

Features:
- Viola-Jones Haar Cascade face & eye detection (with profile cascade fallback)
- 512-D L2-Normalized Intensity + Sobel Gradient feature descriptor
- Cosine Similarity matching (default threshold >= 0.78) + duplicate face check
- Multi-frame Eye-Blink & Micro-Motion Liveness verification against photo/screen spoofs
"""

from __future__ import annotations

import base64
import hashlib
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np


class FaceRecognitionEngine:
    """Self-contained OpenCV face feature extractor, matcher, and liveness detector."""

    def __init__(self, similarity_threshold: float = 0.78) -> None:
        self.similarity_threshold = similarity_threshold
        haar_dir = cv2.data.haarcascades
        self.face_cascade = cv2.CascadeClassifier(
            haar_dir + "haarcascade_frontalface_default.xml"
        )
        self.profile_cascade = cv2.CascadeClassifier(
            haar_dir + "haarcascade_profileface.xml"
        )
        self.eye_cascade = cv2.CascadeClassifier(
            haar_dir + "haarcascade_eye_tree_eyeglasses.xml"
        )
        if self.eye_cascade.empty():
            self.eye_cascade = cv2.CascadeClassifier(haar_dir + "haarcascade_eye.xml")

    @staticmethod
    def decode_base64_image(image_b64: str) -> Optional[np.ndarray]:
        """Decode a raw or data-URI base64 string into a BGR OpenCV image."""
        if not image_b64:
            return None
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(image_b64)
            arr = np.frombuffer(raw, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            return frame
        except Exception:
            return None

    def detect_largest_face(
        self, frame: np.ndarray, allow_profile: bool = False
    ) -> Optional[Tuple[int, int, int, int]]:
        """Detect the primary (largest) face bounding box (x, y, w, h)."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=5, minSize=(80, 80)
        )
        if len(faces) == 0 and allow_profile and not self.profile_cascade.empty():
            faces = self.profile_cascade.detectMultiScale(
                gray, scaleFactor=1.15, minNeighbors=4, minSize=(80, 80)
            )
            if len(faces) == 0:
                flipped = cv2.flip(gray, 1)
                flipped_faces = self.profile_cascade.detectMultiScale(
                    flipped, scaleFactor=1.15, minNeighbors=4, minSize=(80, 80)
                )
                if len(flipped_faces) > 0:
                    img_w = gray.shape[1]
                    faces = np.array(
                        [[img_w - x - w, y, w, h] for (x, y, w, h) in flipped_faces]
                    )

        if len(faces) == 0:
            return None

        x, y, w, h = max(faces, key=lambda b: int(b[2]) * int(b[3]))
        return int(x), int(y), int(w), int(h)

    def extract_512d_descriptor(
        self, frame: np.ndarray, bbox: Tuple[int, int, int, int]
    ) -> np.ndarray:
        """
        Compute a 512-dimensional L2-normalized descriptor:
        - 256-D downsampled CLAHE grayscale intensity (16x16)
        - 256-D Sobel gradient magnitude map (16x16)
        """
        x, y, w, h = bbox
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        roi = gray[max(0, y) : y + h, max(0, x) : x + w]

        # Normalize lighting via CLAHE and resize to 64x64 for gradient calculation
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        norm_face = clahe.apply(cv2.resize(roi, (64, 64), interpolation=cv2.INTER_AREA))

        # 1. 256-D Intensity Vector (16x16)
        intensity_16 = cv2.resize(
            norm_face, (16, 16), interpolation=cv2.INTER_AREA
        ).astype(np.float32)
        intensity_vec = intensity_16.flatten()
        intensity_vec = (intensity_vec - np.mean(intensity_vec)) / (
            np.std(intensity_vec) + 1e-6
        )

        # 2. 256-D Sobel Edge Gradient Magnitude Vector (16x16)
        gx = cv2.Sobel(norm_face, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(norm_face, cv2.CV_32F, 0, 1, ksize=3)
        grad_mag = cv2.magnitude(gx, gy)
        grad_16 = cv2.resize(grad_mag, (16, 16), interpolation=cv2.INTER_AREA)
        grad_vec = grad_16.flatten()
        grad_vec = (grad_vec - np.mean(grad_vec)) / (np.std(grad_vec) + 1e-6)

        descriptor = np.concatenate([intensity_vec, grad_vec]).astype(np.float32)
        norm = np.linalg.norm(descriptor)
        if norm > 1e-8:
            descriptor = descriptor / norm
        return descriptor

    @staticmethod
    def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        """Compute cosine similarity between two 512-D descriptors."""
        denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
        if denom < 1e-8:
            return 0.0
        return float(np.dot(vec_a, vec_b) / denom)

    @staticmethod
    def vector_to_bytes(vec: np.ndarray) -> Tuple[bytes, str]:
        """Serialize float32 vector to BLOB bytes and SHA-256 hash."""
        raw = vec.astype(np.float32).tobytes()
        digest = hashlib.sha256(raw).hexdigest()
        return raw, digest

    @staticmethod
    def bytes_to_vector(raw: bytes) -> np.ndarray:
        """Deserialize BLOB bytes back to float32 numpy array."""
        return np.frombuffer(raw, dtype=np.float32)

    def _count_eyes_in_upper_face(
        self, frame: np.ndarray, bbox: Tuple[int, int, int, int]
    ) -> int:
        """Detect eyes inside the upper 55% region of the detected face."""
        x, y, w, h = bbox
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        upper_face = gray[max(0, y) : y + int(h * 0.55), max(0, x) : x + w]
        if upper_face.size == 0:
            return 0
        upper_face = cv2.equalizeHist(upper_face)
        eyes = self.eye_cascade.detectMultiScale(
            upper_face,
            scaleFactor=1.1,
            minNeighbors=4,
            minSize=(max(14, w // 10), max(12, h // 12)),
        )
        return len(eyes)

    def verify_liveness_sequence(
        self, frames: List[np.ndarray], require_blink: bool = True
    ) -> Dict[str, object]:
        """
        Verify anti-spoofing liveness across a burst of webcam frames (e.g., 4-8 frames):
        1. Eye-blink transition: eyes open (>=1) -> eyes closed (0) -> eyes open (>=1)
        2. Natural facial micro-motion / bounding-box shift (blocks static photo spoofs)
        """
        if not frames:
            return {"live": False, "blink_detected": False, "reason": "No frames received."}

        eye_counts: List[int] = []
        centers: List[Tuple[float, float]] = []
        valid_bboxes: List[Tuple[int, int, int, int]] = []

        for frame in frames:
            bbox = self.detect_largest_face(frame, allow_profile=False)
            if bbox is None:
                continue
            valid_bboxes.append(bbox)
            x, y, w, h = bbox
            centers.append((x + w / 2.0, y + h / 2.0))
            eye_counts.append(self._count_eyes_in_upper_face(frame, bbox))

        if len(valid_bboxes) < 2:
            return {
                "live": False,
                "blink_detected": False,
                "reason": "Face not clearly visible across frames. Look straight at camera.",
            }

        # Check eye-blink state transition (open -> closed -> open)
        saw_open_before = False
        saw_closed = False
        blink_detected = False
        for count in eye_counts:
            if count >= 1 and not saw_closed:
                saw_open_before = True
            elif count == 0 and saw_open_before:
                saw_closed = True
            elif count >= 1 and saw_closed:
                blink_detected = True
                break

        # Check micro-motion across frames (prevents static printed photo attacks)
        xs = [c[0] for c in centers]
        ys = [c[1] for c in centers]
        motion_span = float(np.hypot(max(xs) - min(xs), max(ys) - min(ys)))
        has_micro_motion = motion_span >= 1.5

        if require_blink and not blink_detected:
            return {
                "live": False,
                "blink_detected": False,
                "motion_span": round(motion_span, 2),
                "reason": "Blink liveness check failed. Please blink naturally while scanning.",
            }

        if not has_micro_motion and not blink_detected:
            return {
                "live": False,
                "blink_detected": False,
                "motion_span": round(motion_span, 2),
                "reason": "Static image detected. Live movement required.",
            }

        return {
            "live": True,
            "blink_detected": blink_detected,
            "motion_span": round(motion_span, 2),
            "reason": "Liveness verified.",
        }

    def enroll_face(
        self, image_b64: str, angle_type: str = "FRONT"
    ) -> Tuple[Optional[np.ndarray], Optional[str]]:
        """Extract a 512-D face descriptor from an enrollment image."""
        frame = self.decode_base64_image(image_b64)
        if frame is None:
            return None, "Invalid or corrupted image payload."

        allow_profile = angle_type.upper() in ("LEFT", "RIGHT")
        bbox = self.detect_largest_face(frame, allow_profile=allow_profile)
        if bbox is None:
            return None, f"No {angle_type.lower()} face detected. Ensure good lighting."

        descriptor = self.extract_512d_descriptor(frame, bbox)
        return descriptor, None

    def match_descriptor(
        self,
        probe_vec: np.ndarray,
        stored_templates: List[Dict[str, object]],
        threshold: Optional[float] = None,
    ) -> Optional[Dict[str, object]]:
        """
        Compare a 512-D probe vector against stored templates.
        Each template dict must contain: {'student_id': int, 'vector': np.ndarray, ...}
        """
        cutoff = threshold if threshold is not None else self.similarity_threshold
        best_match: Optional[Dict[str, object]] = None
        best_score = -1.0

        for item in stored_templates:
            ref_vec = item["vector"]
            score = self.cosine_similarity(probe_vec, ref_vec)
            if score > best_score:
                best_score = score
                best_match = {**item, "similarity_score": round(score, 4)}

        if best_match is not None and best_score >= cutoff:
            return best_match
        return None
