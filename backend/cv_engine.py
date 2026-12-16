"""
Smart Campus Portal - High-Speed 512-D Biometric & Liveness Engine
Optimized for fast webcam capture (320px width) and instant cosine matching.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np


class FaceRecognitionEngine:
    def __init__(self, similarity_threshold: float = 0.74) -> None:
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
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

    def decode_base64_image(self, image_base64: str) -> Optional[np.ndarray]:
        if not image_base64:
            return None
        try:
            raw = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
            buf = np.frombuffer(base64.b64decode(raw), dtype=np.uint8)
            img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            if img is None:
                return None
            # Downscale oversized frames to width 320 for 4x faster detection
            h, w = img.shape[:2]
            if w > 320:
                scale = 320.0 / float(w)
                img = cv2.resize(img, (320, int(h * scale)), interpolation=cv2.INTER_AREA)
            return img
        except Exception:
            return None

    def detect_largest_face(
        self, frame: np.ndarray, allow_profile: bool = False
    ) -> Optional[Tuple[int, int, int, int]]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = self.clahe.apply(gray)

        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=4, minSize=(55, 55)
        )
        if len(faces) == 0 and allow_profile:
            faces = self.profile_cascade.detectMultiScale(
                gray, scaleFactor=1.15, minNeighbors=4, minSize=(55, 55)
            )
            if len(faces) == 0:
                flipped = cv2.flip(gray, 1)
                f_faces = self.profile_cascade.detectMultiScale(
                    flipped, scaleFactor=1.15, minNeighbors=4, minSize=(55, 55)
                )
                if len(f_faces) > 0:
                    w_img = gray.shape[1]
                    faces = np.array(
                        [[w_img - x - w, y, w, h] for (x, y, w, h) in f_faces]
                    )

        if len(faces) == 0:
            return None

        best = max(faces, key=lambda b: int(b[2]) * int(b[3]))
        return int(best[0]), int(best[1]), int(best[2]), int(best[3])

    def extract_512d_descriptor(
        self, frame: np.ndarray, bbox: Tuple[int, int, int, int]
    ) -> np.ndarray:
        x, y, w, h = bbox
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        roi = gray[max(0, y) : y + h, max(0, x) : x + w]
        roi = self.clahe.apply(roi)
        resized = cv2.resize(roi, (16, 16), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )

        # 256 normalized intensity values
        norm_intensity = (resized - np.mean(resized)) / (np.std(resized) + 1e-6)
        vec_intensity = norm_intensity.flatten()

        # 256 Sobel edge-gradient magnitudes
        gx = cv2.Sobel(resized, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(resized, cv2.CV_32F, 0, 1, ksize=3)
        mag = np.sqrt(gx * gx + gy * gy)
        norm_mag = (mag - np.mean(mag)) / (np.std(mag) + 1e-6)
        vec_grad = norm_mag.flatten()

        descriptor = np.concatenate([vec_intensity, vec_grad]).astype(np.float32)
        l2 = float(np.linalg.norm(descriptor))
        if l2 > 1e-6:
            descriptor /= l2
        return descriptor

    def enroll_face(
        self, image_base64: str, angle_type: str = "FRONT"
    ) -> Tuple[Optional[np.ndarray], Optional[str]]:
        frame = self.decode_base64_image(image_base64)
        if frame is None:
            return None, "Invalid image frame."
        bbox = self.detect_largest_face(
            frame, allow_profile=(angle_type.upper() != "FRONT")
        )
        if bbox is None:
            return None, "No clear face detected. Ensure good lighting and face the camera."
        return self.extract_512d_descriptor(frame, bbox), None

    def verify_liveness_sequence(
        self, frames: List[np.ndarray], require_blink: bool = True
    ) -> Dict[str, object]:
        eye_counts: List[int] = []
        centers: List[Tuple[float, float]] = []

        for frame in frames:
            bbox = self.detect_largest_face(frame, allow_profile=False)
            if bbox is None:
                continue
            x, y, w, h = bbox
            centers.append((x + w / 2.0, y + h / 2.0))

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            upper_face = gray[y : y + int(h * 0.55), x : x + w]
            eyes = self.eye_cascade.detectMultiScale(
                upper_face, scaleFactor=1.1, minNeighbors=3, minSize=(14, 14)
            )
            eye_counts.append(len(eyes))

        if len(centers) == 0:
            return {
                "live": False,
                "blink_detected": False,
                "reason": "No frontal face detected in camera burst.",
            }

        blink_detected = (
            len(eye_counts) >= 2
            and max(eye_counts) >= 1
            and min(eye_counts) == 0
        )
        motion_detected = False
        if len(centers) >= 2:
            dx = max(c[0] for c in centers) - min(c[0] for c in centers)
            dy = max(c[1] for c in centers) - min(c[1] for c in centers)
            motion_detected = (dx + dy) >= 2.0

        if require_blink and not (blink_detected or motion_detected):
            return {
                "live": False,
                "blink_detected": False,
                "reason": "Liveness check failed: blink naturally or slightly move your head.",
            }

        return {
            "live": True,
            "blink_detected": blink_detected,
            "reason": "Verified live subject.",
        }

    def match_descriptor(
        self,
        probe: np.ndarray,
        templates: List[Dict[str, object]],
        threshold: Optional[float] = None,
    ) -> Optional[Dict[str, object]]:
        cutoff = threshold if threshold is not None else self.similarity_threshold
        best_match: Optional[Dict[str, object]] = None
        best_score = -1.0

        for tpl in templates:
            vec = tpl["vector"]
            score = float(np.dot(probe, vec))
            if score > best_score:
                best_score = score
                best_match = dict(tpl)
                best_match["similarity_score"] = round(score, 4)

        if best_match is not None and best_score >= cutoff:
            return best_match
        return None

    @staticmethod
    def vector_to_bytes(vec: np.ndarray) -> Tuple[bytes, str]:
        raw = vec.astype(np.float32).tobytes()
        digest = hashlib.sha256(raw).hexdigest()
        return raw, digest

    @staticmethod
    def bytes_to_vector(blob: bytes) -> np.ndarray:
        return np.frombuffer(blob, dtype=np.float32)