"""
OpenCV image preprocessing & multi-face detection helpers aligned with FER-2013
(48x48 grayscale).

Supports:
  - OpenCV 5.x+ using YuNet neural face detector (`cv2.FaceDetectorYN` +
    `models/face_detection_yunet_2023mar.onnx`).
  - OpenCV 4.x fallback using `cv2.CascadeClassifier` if available.
"""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from config import Config

YUNET_MODEL_PATH = Config.MODEL_DIR / "face_detection_yunet_2023mar.onnx"

_yunet_lock = threading.Lock()
_yunet_detector = None


def load_grayscale_image(
    image_path: str | Path,
    target_size: tuple[int, int] = Config.EXPECTED_IMAGE_SIZE,
) -> np.ndarray:
    """Load an image as a normalized (H, W, 1) float32 grayscale tensor in [0, 1]."""
    img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"OpenCV could not decode image: {image_path}")
    if (img.shape[1], img.shape[0]) != target_size:
        img = cv2.resize(img, target_size, interpolation=cv2.INTER_AREA)
    normalized = img.astype(np.float32) / 255.0
    return np.expand_dims(normalized, axis=-1)


def _clamp_padded_box(fx: float, fy: float, fw: float, fh: float, img_w: int, img_h: int) -> tuple[int, int, int, int]:
    """Expand bounding box by 8% margin and clamp strictly inside image bounds."""
    pad_x = fw * 0.08
    pad_y = fh * 0.08
    x = max(0, int(round(fx - pad_x)))
    y = max(0, int(round(fy - pad_y)))
    x2 = min(img_w, int(round(fx + fw + pad_x)))
    y2 = min(img_h, int(round(fy + fh + pad_y)))
    return x, y, max(1, x2 - x), max(1, y2 - y)


def _detect_all_with_yunet(
    image_bgr: np.ndarray,
    score_threshold: float = 0.6,
) -> list[tuple[int, int, int, int]]:
    """Detect all faces using a cached OpenCV YuNet DNN detector, sorted largest-first."""
    global _yunet_detector
    if not hasattr(cv2, "FaceDetectorYN") or not YUNET_MODEL_PATH.is_file():
        return []

    h, w = image_bgr.shape[:2]
    max_side = 640
    scale = 1.0
    work = image_bgr
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        work = cv2.resize(image_bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    wh, ww = work.shape[:2]
    with _yunet_lock:
        if _yunet_detector is None:
            _yunet_detector = cv2.FaceDetectorYN.create(
                str(YUNET_MODEL_PATH),
                "",
                (ww, wh),
                score_threshold=score_threshold,
                nms_threshold=0.3,
                top_k=5000,
            )
        else:
            _yunet_detector.setInputSize((ww, wh))
            _yunet_detector.setScoreThreshold(score_threshold)
        _, faces = _yunet_detector.detect(work)
    if faces is None or len(faces) == 0:
        return []

    boxes = []
    for f in faces:
        fx, fy, fw, fh = [float(v) / scale for v in f[:4]]
        if fw < 24 or fh < 24:
            continue
        boxes.append(_clamp_padded_box(fx, fy, fw, fh, w, h))
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    return boxes


def _detect_all_with_haar(image_bgr: np.ndarray, min_neighbors: int = 5) -> list[tuple[int, int, int, int]]:
    """Legacy fallback for OpenCV 4.x installations containing Haar cascade XML."""
    if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data"):
        return []
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    if not Path(cascade_path).is_file():
        return []
    face_cascade = cv2.CascadeClassifier(cascade_path)
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=min_neighbors,
        minSize=(48, 48),
    )
    if len(faces) == 0:
        return []
    boxes = [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]
    boxes.sort(key=lambda b: b[2] * b[3], reverse=True)
    return boxes


def detect_all_faces(image_bgr: np.ndarray, max_faces: int = 8) -> list[tuple[int, int, int, int]]:
    """
    Detect all faces in a BGR image (up to `max_faces`), sorted largest-first.
    Returns an empty list if no faces are found.
    """
    if hasattr(cv2, "FaceDetectorYN") and YUNET_MODEL_PATH.is_file():
        boxes = _detect_all_with_yunet(image_bgr, score_threshold=0.6)
        if not boxes:
            boxes = _detect_all_with_yunet(image_bgr, score_threshold=0.45)
        return boxes[:max_faces]

    boxes = _detect_all_with_haar(image_bgr, min_neighbors=5)
    if not boxes:
        boxes = _detect_all_with_haar(image_bgr, min_neighbors=4)
    return boxes[:max_faces]


def detect_largest_face(image_bgr: np.ndarray) -> tuple[int, int, int, int] | None:
    """Detect the single largest face in a BGR selfie image, or None."""
    boxes = detect_all_faces(image_bgr, max_faces=1)
    return boxes[0] if boxes else None


def preprocess_face_crop(
    image_bgr: np.ndarray,
    bbox: tuple[int, int, int, int],
    target_size: tuple[int, int] = Config.EXPECTED_IMAGE_SIZE,
) -> np.ndarray:
    """Crop a detected face, convert to grayscale 48x48, and normalize to (1, H, W, 1)."""
    x, y, w, h = bbox
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    crop = gray[y : y + h, x : x + w]
    resized = cv2.resize(crop, target_size, interpolation=cv2.INTER_AREA)
    normalized = resized.astype(np.float32) / 255.0
    return np.expand_dims(normalized, axis=(0, -1))
