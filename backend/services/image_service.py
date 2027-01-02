"""
Secure selfie validation, OpenCV multi-face detection, cropping, and
preprocessing service.

Features:
  - Accepts only real JPG, JPEG, and PNG images (verified by extension AND
    actual image decoding with Pillow + OpenCV).
  - Detects ALL faces in group photos (up to 8) using OpenCV YuNet (or Haar
    fallback on OpenCV 4.x), sorted largest-first.
  - Draws sleek numbered bounding boxes for group selfies.
  - Saves original selfie, annotated image, per-face 48x48 grayscale crops,
    and prepares paths for Grad-CAM explainability heatmaps.
"""

from __future__ import annotations

import io
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from config import Config
from ml.preprocessing import detect_all_faces

ALLOWED_FORMATS = {"JPEG", "PNG"}
FORMAT_TO_EXT = {"JPEG": "jpg", "PNG": "png"}
FORMAT_TO_MIME = {"JPEG": "image/jpeg", "PNG": "image/png"}
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

CONTEXT_TAGS = (
    "Exam",
    "Work",
    "Study",
    "Friends",
    "Family",
    "Group Photo",
    "Exercise",
    "Celebration",
    "Rest",
    "Travel",
    "Other",
)


class InvalidImageError(ValueError):
    """Raised when an uploaded file fails extension, format, size, or decode validation."""


class NoFaceDetectedError(ValueError):
    """Raised when OpenCV cannot locate a face in the uploaded selfie."""


@dataclass
class PreparedFace:
    face_index: int  # 1-based index matching drawn labels
    bbox: tuple[int, int, int, int]
    face_48: np.ndarray
    model_input: np.ndarray  # shape (1, 48, 48, 1), float32 in [0.0, 1.0]
    face_filename: str
    face_path: Path
    gradcam_filename: str
    gradcam_path: Path


@dataclass
class PreparedSelfie:
    original_filename: str
    stored_filename: str
    annotated_filename: str
    face_filename: str
    gradcam_filename: str
    original_path: Path
    annotated_path: Path
    face_path: Path
    gradcam_path: Path
    file_size_bytes: int
    mime_type: str
    image_width: int
    image_height: int
    face_bbox: tuple[int, int, int, int]
    model_input: np.ndarray  # primary face tensor (1, 48, 48, 1)
    faces: list[PreparedFace] = field(default_factory=list)


def _read_and_validate_bytes(
    raw_bytes: bytes,
    original_filename: str,
    max_bytes: int,
) -> tuple[np.ndarray, str, str, int, int]:
    """Validate file size, extension, Pillow format, and OpenCV BGR decoding."""
    if not raw_bytes:
        raise InvalidImageError("No image data was received. Please select a JPG, JPEG, or PNG image.")

    if len(raw_bytes) > max_bytes:
        limit_mb = round(max_bytes / (1024 * 1024), 1)
        raise InvalidImageError(f"Image exceeds the maximum allowed size of {limit_mb:g} MB.")

    ext = Path(original_filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise InvalidImageError("Unsupported file type. Please upload a JPG, JPEG, or PNG image.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidImageError(
            "The uploaded file is not a valid image or appears corrupted. "
            "Please upload a valid JPG, JPEG, or PNG selfie."
        ) from exc

    if img_format not in ALLOWED_FORMATS:
        raise InvalidImageError(
            f"Unsupported image format ({img_format or 'unknown'}). Only JPG, JPEG, and PNG images are allowed."
        )

    if width < 48 or height < 48:
        raise InvalidImageError("Image resolution is too small (minimum 48×48 pixels).")

    # Fix mobile EXIF orientation & downscale huge phone photos for fast OpenCV processing
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img_dec:
            fixed = ImageOps.exif_transpose(img_dec)
            if fixed.mode not in ("RGB", "L"):
                fixed = fixed.convert("RGB")
            if max(fixed.size) > 1280:
                fixed.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            arr = np.array(fixed)
            if arr.ndim == 2:
                bgr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
            else:
                bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            width, height = fixed.size
            return bgr, FORMAT_TO_EXT[img_format], FORMAT_TO_MIME[img_format], int(width), int(height)
    except Exception:
        pass

    buffer = np.frombuffer(raw_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if bgr is None:
        raise InvalidImageError("OpenCV could not decode this image. Please try another JPG or PNG selfie.")

    return bgr, FORMAT_TO_EXT[img_format], FORMAT_TO_MIME[img_format], int(width), int(height)


def _draw_face_annotations(
    image_bgr: np.ndarray,
    bboxes: list[tuple[int, int, int, int]],
) -> np.ndarray:
    """Draw sleek corner-accent bounding boxes (with `#1`, `#2`, ... labels for groups)."""
    annotated = image_bgr.copy()
    thickness = max(2, min(image_bgr.shape[0], image_bgr.shape[1]) // 220)
    show_labels = len(bboxes) > 1
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = max(0.5, min(image_bgr.shape[0], image_bgr.shape[1]) / 1000.0)

    palette = [
        (212, 182, 6),   # Cyan (#06b6d4)
        (129, 185, 16),  # Emerald (#10b981)
        (241, 102, 99),  # Indigo (#6366f1)
        (11, 158, 245),  # Amber (#f59e0b)
        (68, 68, 239),   # Coral (#ef4444)
        (246, 92, 139),  # Violet (#8b5cf6)
    ]

    for idx, (x, y, w, h) in enumerate(bboxes, start=1):
        c_color = palette[(idx - 1) % len(palette)]
        cv2.rectangle(annotated, (x, y), (x + w, y + h), (229, 70, 79), max(1, thickness - 1))
        corner = max(14, int(min(w, h) * 0.18))
        t = thickness + 1

        cv2.line(annotated, (x, y), (x + corner, y), c_color, t)
        cv2.line(annotated, (x, y), (x, y + corner), c_color, t)
        cv2.line(annotated, (x + w, y), (x + w - corner, y), c_color, t)
        cv2.line(annotated, (x + w, y), (x + w, y + corner), c_color, t)
        cv2.line(annotated, (x, y + h), (x + corner, y + h), c_color, t)
        cv2.line(annotated, (x, y + h), (x, y + h - corner), c_color, t)
        cv2.line(annotated, (x + w, y + h), (x + w - corner, y + h), c_color, t)
        cv2.line(annotated, (x + w, y + h), (x + w, y + h - corner), c_color, t)

        if show_labels:
            label = f"Face {idx}"
            (tw, th), baseline = cv2.getTextSize(label, font, font_scale, 2)
            ly = max(th + 8, y - 6)
            cv2.rectangle(annotated, (x, ly - th - 6), (x + tw + 12, ly + baseline + 2), c_color, -1)
            cv2.putText(annotated, label, (x + 6, ly - 2), font, font_scale, (15, 23, 42), 2, cv2.LINE_AA)

    return annotated


def cleanup_prepared_files(prepared: PreparedSelfie | None) -> None:
    """Safely remove all saved image & heatmap files on error."""
    if prepared is None:
        return
    paths = [prepared.original_path, prepared.annotated_path, prepared.face_path, prepared.gradcam_path]
    for f in prepared.faces:
        paths.extend([f.face_path, f.gradcam_path])
    for path in set(paths):
        try:
            if path.exists():
                path.unlink()
        except OSError:
            pass


def process_uploaded_selfie(
    file_storage: FileStorage,
    user_id: int,
    upload_root: Path | None = None,
    max_bytes: int | None = None,
) -> PreparedSelfie:
    """
    Validate an uploaded JPG/JPEG/PNG file, detect ALL faces (largest-first),
    crop each face to 48x48 grayscale, save original/annotated/face crops under
    `uploads/<user_id>/`, and prepare Grad-CAM output paths.
    """
    if file_storage is None or not file_storage.filename:
        raise InvalidImageError("Please select or capture a selfie before analyzing.")

    safe_orig = secure_filename(file_storage.filename) or "selfie.jpg"
    raw_bytes = file_storage.read()
    limit = max_bytes if max_bytes is not None else Config.MAX_CONTENT_LENGTH

    image_bgr, canonical_ext, mime_type, width, height = _read_and_validate_bytes(
        raw_bytes=raw_bytes,
        original_filename=safe_orig,
        max_bytes=limit,
    )

    bboxes = detect_all_faces(image_bgr, max_faces=8)
    if not bboxes:
        raise NoFaceDetectedError(
            "No face was detected in this image. Please upload or capture a clear, "
            "well-lit, front-facing selfie and try again."
        )

    gray_full = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    target_size = Config.EXPECTED_IMAGE_SIZE  # (48, 48)

    user_dir = (upload_root or Config.UPLOAD_FOLDER) / str(int(user_id))
    user_dir.mkdir(parents=True, exist_ok=True)

    token = uuid.uuid4().hex
    stored_filename = f"{token}.{canonical_ext}"
    annotated_filename = f"{token}_bbox.jpg"
    original_path = user_dir / stored_filename
    annotated_path = user_dir / annotated_filename

    if len(raw_bytes) > 500 * 1024 or max(width, height) >= 1280:
        canonical_ext = "jpg"
        mime_type = "image/jpeg"
        stored_filename = f"{token}.jpg"
        original_path = user_dir / stored_filename
        cv2.imwrite(str(original_path), image_bgr, [cv2.IMWRITE_JPEG_QUALITY, 88])
    else:
        original_path.write_bytes(raw_bytes)
    annotated_bgr = _draw_face_annotations(image_bgr, bboxes)
    cv2.imwrite(str(annotated_path), annotated_bgr, [cv2.IMWRITE_JPEG_QUALITY, 86])

    prepared_faces: list[PreparedFace] = []
    img_h, img_w = image_bgr.shape[:2]

    for idx, (x, y, w, h) in enumerate(bboxes, start=1):
        cx = max(0, int(x))
        cy = max(0, int(y))
        cw = min(int(w), img_w - cx)
        ch = min(int(h), img_h - cy)
        if cw <= 0 or ch <= 0:
            continue

        crop = gray_full[cy : cy + ch, cx : cx + cw]
        if (crop.shape[1], crop.shape[0]) != target_size:
            face_48 = cv2.resize(crop, target_size, interpolation=cv2.INTER_AREA)
        else:
            face_48 = crop

        model_input = np.expand_dims(face_48.astype(np.float32) / 255.0, axis=(0, -1))

        if idx == 1:
            face_fname = f"{token}_face.png"
            cam_fname = f"{token}_gradcam.png"
        else:
            face_fname = f"{token}_face_{idx}.png"
            cam_fname = f"{token}_gradcam_{idx}.png"

        face_path = user_dir / face_fname
        cam_path = user_dir / cam_fname
        cv2.imwrite(str(face_path), face_48)

        prepared_faces.append(
            PreparedFace(
                face_index=idx,
                bbox=(cx, cy, cw, ch),
                face_48=face_48,
                model_input=model_input,
                face_filename=face_fname,
                face_path=face_path,
                gradcam_filename=cam_fname,
                gradcam_path=cam_path,
            )
        )

    if not prepared_faces:
        if original_path.exists():
            original_path.unlink()
        if annotated_path.exists():
            annotated_path.unlink()
        raise NoFaceDetectedError("Detected face region was invalid. Please try another selfie.")

    primary = prepared_faces[0]
    return PreparedSelfie(
        original_filename=safe_orig[:255],
        stored_filename=stored_filename,
        annotated_filename=annotated_filename,
        face_filename=primary.face_filename,
        gradcam_filename=primary.gradcam_filename,
        original_path=original_path,
        annotated_path=annotated_path,
        face_path=primary.face_path,
        gradcam_path=primary.gradcam_path,
        file_size_bytes=len(raw_bytes),
        mime_type=mime_type,
        image_width=width,
        image_height=height,
        face_bbox=primary.bbox,
        model_input=primary.model_input,
        faces=prepared_faces,
    )
