"""
Real emotion inference, Grad-CAM explainability, multi-face storage &
comparison service backed strictly by SQLite/MySQL.

Strict integrity:
  - Raises `ModelNotReadyError` when no trained model exists in `models/`.
  - Never returns random, mock, or predefined emotion scores.
  - Scopes every query strictly by `user_id` to prevent unauthorized access.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from backend.services.db import get_db_connection, get_db_cursor, is_postgres, is_sqlite
from backend.services.image_service import PreparedFace, PreparedSelfie
from config import Config
from ml.gradcam import predict_and_gradcam
from ml.predict import EmotionPredictor, ModelNotReadyError

_predictor_lock = threading.Lock()
_predictor_instance: EmotionPredictor | None = None
_loaded_model_mtime: float | None = None
_schema_ensured = False


def ensure_feature_schema() -> None:
    """
    Safely ensure the additive `analysis_faces` table exists without touching
    existing user records.
    """
    global _schema_ensured
    if _schema_ensured:
        return

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            if is_postgres():
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS analysis_faces (
                        id BIGSERIAL PRIMARY KEY,
                        analysis_id BIGINT NOT NULL REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
                        face_index SMALLINT NOT NULL,
                        face_bbox_x INTEGER NULL,
                        face_bbox_y INTEGER NULL,
                        face_bbox_w INTEGER NULL,
                        face_bbox_h INTEGER NULL,
                        dominant_emotion_id INTEGER NULL REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE SET NULL,
                        confidence_score DOUBLE PRECISION NULL,
                        probabilities_json TEXT NULL,
                        face_filename VARCHAR(255) NULL,
                        gradcam_filename VARCHAR(255) NULL,
                        UNIQUE (analysis_id, face_index)
                    )
                    """
                )
                cursor.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'selfie_analyses' AND column_name = 'context_tag'
                    """
                )
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE selfie_analyses ADD COLUMN context_tag VARCHAR(32) NULL")
            elif is_sqlite():
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS analysis_faces (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        analysis_id INTEGER NOT NULL,
                        face_index INTEGER NOT NULL,
                        face_bbox_x INTEGER,
                        face_bbox_y INTEGER,
                        face_bbox_w INTEGER,
                        face_bbox_h INTEGER,
                        dominant_emotion_id INTEGER,
                        confidence_score REAL,
                        probabilities_json TEXT,
                        face_filename TEXT,
                        gradcam_filename TEXT,
                        UNIQUE (analysis_id, face_index),
                        FOREIGN KEY (analysis_id) REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
                        FOREIGN KEY (dominant_emotion_id) REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE SET NULL
                    )
                    """
                )
                cursor.execute("PRAGMA table_info(selfie_analyses)")
                existing_cols = {row["name"] for row in cursor.fetchall()}
                if "context_tag" not in existing_cols:
                    cursor.execute("ALTER TABLE selfie_analyses ADD COLUMN context_tag TEXT DEFAULT NULL")
            else:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS `analysis_faces` (
                        `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        `analysis_id` BIGINT UNSIGNED NOT NULL,
                        `face_index` SMALLINT UNSIGNED NOT NULL,
                        `face_bbox_x` SMALLINT UNSIGNED NULL,
                        `face_bbox_y` SMALLINT UNSIGNED NULL,
                        `face_bbox_w` SMALLINT UNSIGNED NULL,
                        `face_bbox_h` SMALLINT UNSIGNED NULL,
                        `dominant_emotion_id` TINYINT UNSIGNED NULL,
                        `confidence_score` DECIMAL(6, 5) NULL,
                        `probabilities_json` TEXT NULL,
                        `face_filename` VARCHAR(255) NULL,
                        `gradcam_filename` VARCHAR(255) NULL,
                        PRIMARY KEY (`id`),
                        UNIQUE KEY `uq_analysis_face_index` (`analysis_id`, `face_index`),
                        CONSTRAINT `fk_analysis_faces_analysis`
                            FOREIGN KEY (`analysis_id`) REFERENCES `selfie_analyses` (`id`)
                            ON UPDATE CASCADE ON DELETE CASCADE,
                        CONSTRAINT `fk_analysis_faces_emotion`
                            FOREIGN KEY (`dominant_emotion_id`) REFERENCES `emotion_classes` (`id`)
                            ON UPDATE CASCADE ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    SELECT COLUMN_NAME FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'selfie_analyses' AND COLUMN_NAME = 'context_tag'
                    """
                )
                if not cursor.fetchone():
                    cursor.execute("ALTER TABLE `selfie_analyses` ADD COLUMN `context_tag` VARCHAR(32) NULL")
            conn.commit()
            _schema_ensured = True
        finally:
            cursor.close()


def get_loaded_predictor() -> EmotionPredictor:
    """Return a lazily loaded, thread-safe `EmotionPredictor`."""
    global _predictor_instance, _loaded_model_mtime

    model_path = Path(Config.MODEL_PATH)
    class_map_path = Path(Config.CLASS_MAPPING_PATH)
    if not model_path.exists():
        raise ModelNotReadyError(
            "No trained TensorFlow/Keras model was found in `models/`. "
            "Train the model on your FER-2013 dataset using `python -m ml.train` "
            "before analyzing selfies."
        )
    if not class_map_path.exists():
        raise ModelNotReadyError(
            "The model class-label mapping (`models/class_indices.json`) is missing. "
            "Re-run `python -m ml.train` so predictions match training class order."
        )

    current_mtime = model_path.stat().st_mtime
    with _predictor_lock:
        if _predictor_instance is None or _loaded_model_mtime != current_mtime:
            predictor = EmotionPredictor(
                model_path=model_path,
                class_indices_path=class_map_path,
            )
            predictor.load()
            _predictor_instance = predictor
            _loaded_model_mtime = current_mtime
        return _predictor_instance


def warmup_models() -> None:
    """
    Pre-load and warm up the Keras CNN + YuNet detector in the background so the
    user's first selfie click runs in ~0.2–1.5s instead of waiting for cold import.
    """
    try:
        predictor = get_loaded_predictor()
        dummy = np.zeros((1, 48, 48, 1), dtype=np.float32)
        predictor._model(dummy, training=False)
    except Exception:
        pass
    try:
        from ml.preprocessing import detect_all_faces

        detect_all_faces(np.zeros((160, 160, 3), dtype=np.uint8), max_faces=1)
    except Exception:
        pass


def _predict_single_face(predictor: EmotionPredictor, face: PreparedFace) -> dict:
    """Predict all 7 emotions and Grad-CAM overlay in ONE fast forward pass."""
    enable_gradcam = os.getenv("ENABLE_GRADCAM", "true").strip().lower() in {"1", "true", "yes", "on"}
    start = time.perf_counter()
    raw_probs, overlay = predict_and_gradcam(
        model=predictor._model,
        model_input=face.model_input,
        face_gray_48=face.face_48,
        output_size=(240, 240),
        alpha=0.45,
        enable_gradcam=enable_gradcam,
    )
    inference_ms = int((time.perf_counter() - start) * 1000)

    class_names = predictor._index_to_class
    if len(raw_probs) != len(class_names):
        raise RuntimeError(
            f"Model output count ({len(raw_probs)}) does not match saved class mapping ({len(class_names)})."
        )

    best_idx = int(np.argmax(raw_probs))
    best_name = class_names[best_idx]
    best_prob = float(raw_probs[best_idx])

    has_gradcam = False
    if overlay is not None:
        cv2.imwrite(str(face.gradcam_path), overlay)
        has_gradcam = face.gradcam_path.is_file()

    class_probabilities = [
        {
            "name": name,
            "display_label": name.capitalize(),
            "probability": round(float(prob), 5),
            "confidence_percent": round(float(prob) * 100.0, 2),
        }
        for name, prob in zip(class_names, raw_probs)
    ]

    return {
        "face_index": face.face_index,
        "bbox": face.bbox,
        "face_filename": face.face_filename,
        "gradcam_filename": face.gradcam_filename if has_gradcam else None,
        "predicted_emotion": best_name,
        "predicted_emotion_label": best_name.capitalize(),
        "confidence_score": round(best_prob, 5),
        "confidence_percent": round(best_prob * 100.0, 2),
        "probabilities": class_probabilities,
        "class_order": list(class_names),
        "model_version": predictor._model_version,
        "inference_time_ms": inference_ms,
    }


def run_model_on_prepared_face(prepared: PreparedSelfie) -> dict:
    """
    Run the real trained Keras CNN + Grad-CAM on ALL detected faces in the photo.
    Top-level keys mirror the primary face (`faces[0]`) for full compatibility.
    """
    predictor = get_loaded_predictor()
    faces_to_run = prepared.faces or [
        PreparedFace(
            face_index=1,
            bbox=prepared.face_bbox,
            face_48=cv2.imread(str(prepared.face_path), cv2.IMREAD_GRAYSCALE),
            model_input=prepared.model_input,
            face_filename=prepared.face_filename,
            face_path=prepared.face_path,
            gradcam_filename=prepared.gradcam_filename,
            gradcam_path=prepared.gradcam_path,
        )
    ]

    total_ms = 0
    per_face_results = []
    for face in faces_to_run:
        res = _predict_single_face(predictor, face)
        total_ms += res["inference_time_ms"]
        per_face_results.append(res)

    primary = dict(per_face_results[0])
    primary["inference_time_ms"] = total_ms
    primary["faces"] = per_face_results
    primary["face_count"] = len(per_face_results)
    return primary


def save_analysis_to_db(
    user_id: int,
    prepared: PreparedSelfie,
    prediction: dict,
    context_tag: str | None = None,
) -> int:
    """Persist analysis metadata, primary 7-class scores, context tag, and all detected faces."""
    ensure_feature_schema()
    bbox_x, bbox_y, bbox_w, bbox_h = prepared.face_bbox
    clean_tag = (context_tag or "").strip()[:32] or None

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, name FROM emotion_classes")
            class_id_map = {row["name"].lower(): int(row["id"]) for row in cursor.fetchall()}

            dominant_slug = prediction["predicted_emotion"].lower()
            dominant_id = class_id_map.get(dominant_slug)
            if dominant_id is None:
                raise RuntimeError(
                    f"Emotion class `{dominant_slug}` is missing from table `emotion_classes`."
                )

            cursor.execute(
                """
                INSERT INTO selfie_analyses (
                    user_id,
                    original_filename,
                    stored_filename,
                    file_size_bytes,
                    mime_type,
                    image_width,
                    image_height,
                    face_detected,
                    face_bbox_x,
                    face_bbox_y,
                    face_bbox_w,
                    face_bbox_h,
                    dominant_emotion_id,
                    confidence_score,
                    model_version,
                    inference_time_ms,
                    context_tag
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    int(user_id),
                    prepared.original_filename,
                    prepared.stored_filename,
                    int(prepared.file_size_bytes),
                    prepared.mime_type,
                    int(prepared.image_width),
                    int(prepared.image_height),
                    1,
                    int(bbox_x),
                    int(bbox_y),
                    int(bbox_w),
                    int(bbox_h),
                    dominant_id,
                    float(prediction["confidence_score"]),
                    str(prediction["model_version"]),
                    int(prediction["inference_time_ms"]),
                    clean_tag,
                ),
            )
            analysis_id = int(cursor.lastrowid)

            prob_rows = []
            for item in prediction["probabilities"]:
                emo_id = class_id_map.get(item["name"].lower())
                if emo_id is not None:
                    prob_rows.append((analysis_id, emo_id, float(item["probability"])))
            if prob_rows:
                cursor.executemany(
                    """
                    INSERT INTO emotion_probabilities (analysis_id, emotion_id, probability)
                    VALUES (%s, %s, %s)
                    """,
                    prob_rows,
                )

            # Persist ALL detected faces (group photo support + Grad-CAM metadata)
            face_results = prediction.get("faces") or []
            for fr in face_results:
                fx, fy, fw, fh = fr["bbox"]
                f_emo_id = class_id_map.get(fr["predicted_emotion"].lower())
                cursor.execute(
                    """
                    INSERT INTO analysis_faces (
                        analysis_id,
                        face_index,
                        face_bbox_x,
                        face_bbox_y,
                        face_bbox_w,
                        face_bbox_h,
                        dominant_emotion_id,
                        confidence_score,
                        probabilities_json,
                        face_filename,
                        gradcam_filename
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        analysis_id,
                        int(fr["face_index"]),
                        int(fx),
                        int(fy),
                        int(fw),
                        int(fh),
                        f_emo_id,
                        float(fr["confidence_score"]),
                        json.dumps(fr["probabilities"]),
                        fr["face_filename"],
                        fr.get("gradcam_filename"),
                    ),
                )

            conn.commit()
            return analysis_id
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def get_analysis_image_filename(analysis_id: int, user_id: int, variant: str) -> str | None:
    """Fast single-query ownership check returning only the requested image filename."""
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT stored_filename
            FROM selfie_analyses
            WHERE id = %s AND user_id = %s
            LIMIT 1
            """,
            (int(analysis_id), int(user_id)),
        )
        row = cursor.fetchone()
    if not row or not row.get("stored_filename"):
        return None
    stored = row["stored_filename"]
    stem = Path(stored).stem
    return {
        "original": stored,
        "annotated": f"{stem}_bbox.jpg",
        "face": f"{stem}_face.png",
        "gradcam": f"{stem}_gradcam.png",
    }.get(variant)


def get_analysis_for_user(analysis_id: int, user_id: int) -> dict | None:
    """Fetch a single analysis, its 7-class scores, detected faces, and Grad-CAM state."""
    ensure_feature_schema()
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                sa.id,
                sa.user_id,
                sa.original_filename,
                sa.stored_filename,
                sa.file_size_bytes,
                sa.mime_type,
                sa.image_width,
                sa.image_height,
                sa.face_detected,
                sa.face_bbox_x,
                sa.face_bbox_y,
                sa.face_bbox_w,
                sa.face_bbox_h,
                sa.confidence_score,
                sa.model_version,
                sa.inference_time_ms,
                sa.context_tag,
                sa.analyzed_at,
                ec.name AS emotion_name,
                ec.display_label AS emotion_label
            FROM selfie_analyses sa
            LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE sa.id = %s AND sa.user_id = %s
            LIMIT 1
            """,
            (int(analysis_id), int(user_id)),
        )
        analysis = cursor.fetchone()
        if not analysis:
            return None

        cursor.execute(
            """
            SELECT ec.name, ec.display_label, ep.probability
            FROM emotion_probabilities ep
            INNER JOIN emotion_classes ec ON ec.id = ep.emotion_id
            WHERE ep.analysis_id = %s
            ORDER BY ep.probability DESC, ec.display_label ASC
            """,
            (int(analysis_id),),
        )
        probs = cursor.fetchall() or []

        cursor.execute(
            """
            SELECT
                af.face_index,
                af.face_bbox_x,
                af.face_bbox_y,
                af.face_bbox_w,
                af.face_bbox_h,
                af.confidence_score,
                af.probabilities_json,
                af.face_filename,
                af.gradcam_filename,
                ec.name AS emotion_name,
                ec.display_label AS emotion_label
            FROM analysis_faces af
            LEFT JOIN emotion_classes ec ON ec.id = af.dominant_emotion_id
            WHERE af.analysis_id = %s
            ORDER BY af.face_index ASC
            """,
            (int(analysis_id),),
        )
        face_rows = cursor.fetchall() or []

    stem = Path(analysis["stored_filename"]).stem
    user_dir = Path(Config.UPLOAD_FOLDER) / str(int(user_id))
    gradcam_filename = f"{stem}_gradcam.png"

    analysis["annotated_filename"] = f"{stem}_bbox.jpg"
    analysis["face_filename"] = f"{stem}_face.png"
    analysis["gradcam_filename"] = gradcam_filename
    analysis["has_gradcam"] = (user_dir / gradcam_filename).is_file()
    analysis["confidence_percent"] = (
        round(float(analysis["confidence_score"]) * 100.0, 2)
        if analysis.get("confidence_score") is not None
        else None
    )
    analysis["analysis_date"] = (
        analysis["analyzed_at"].strftime("%Y-%m-%d") if analysis.get("analyzed_at") else "—"
    )
    analysis["analysis_time"] = (
        analysis["analyzed_at"].strftime("%H:%M:%S") if analysis.get("analyzed_at") else "—"
    )
    analysis["probabilities"] = [
        {
            "name": row["name"],
            "display_label": row["display_label"],
            "probability": float(row["probability"]),
            "confidence_percent": round(float(row["probability"]) * 100.0, 2),
        }
        for row in probs
    ]

    parsed_faces = []
    for fr in face_rows:
        f_probs = []
        if fr.get("probabilities_json"):
            try:
                f_probs = sorted(
                    json.loads(fr["probabilities_json"]),
                    key=lambda p: float(p.get("confidence_percent", 0.0)),
                    reverse=True,
                )
            except (TypeError, ValueError):
                f_probs = []
        parsed_faces.append(
            {
                "face_index": int(fr["face_index"]),
                "bbox": (fr["face_bbox_x"], fr["face_bbox_y"], fr["face_bbox_w"], fr["face_bbox_h"]),
                "emotion_name": fr["emotion_name"],
                "emotion_label": fr["emotion_label"],
                "confidence_percent": (
                    round(float(fr["confidence_score"]) * 100.0, 2)
                    if fr.get("confidence_score") is not None
                    else None
                ),
                "face_filename": fr["face_filename"],
                "gradcam_filename": fr["gradcam_filename"],
                "has_gradcam": bool(fr["gradcam_filename"]) and (user_dir / fr["gradcam_filename"]).is_file(),
                "probabilities": f_probs,
            }
        )
    analysis["faces"] = parsed_faces
    analysis["face_count"] = len(parsed_faces) if parsed_faces else 1
    return analysis


def update_analysis_context_tag(analysis_id: int, user_id: int, context_tag: str | None) -> bool:
    """Update only the `context_tag` on an analysis strictly owned by `user_id`."""
    ensure_feature_schema()
    clean_tag = (context_tag or "").strip()[:32] or None
    with get_db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE selfie_analyses SET context_tag = %s WHERE id = %s AND user_id = %s",
            (clean_tag, int(analysis_id), int(user_id)),
        )
        return cursor.rowcount > 0


def get_comparison_payload(analysis_a_id: int, analysis_b_id: int, user_id: int) -> dict | None:
    """Load two analyses belonging strictly to `user_id` and compute per-class deltas (B - A)."""
    a = get_analysis_for_user(analysis_id=analysis_a_id, user_id=user_id)
    b = get_analysis_for_user(analysis_id=analysis_b_id, user_id=user_id)
    if not a or not b:
        return None

    map_a = {p["name"]: p for p in a["probabilities"]}
    map_b = {p["name"]: p for p in b["probabilities"]}
    all_names = sorted(set(map_a) | set(map_b))

    deltas = []
    for name in all_names:
        pa = float(map_a.get(name, {}).get("confidence_percent", 0.0))
        pb = float(map_b.get(name, {}).get("confidence_percent", 0.0))
        label = map_a.get(name, map_b.get(name, {})).get("display_label", name.capitalize())
        deltas.append(
            {
                "name": name,
                "display_label": label,
                "a_percent": round(pa, 2),
                "b_percent": round(pb, 2),
                "delta": round(pb - pa, 2),
            }
        )
    deltas.sort(key=lambda d: abs(d["delta"]), reverse=True)
    return {"a": a, "b": b, "deltas": deltas}


def get_recent_analyses_for_user(user_id: int, limit: int = 5) -> list[dict]:
    """Return the user's most recent real selfie analyses."""
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                sa.id,
                sa.original_filename,
                sa.confidence_score,
                sa.analyzed_at,
                ec.display_label AS emotion_label
            FROM selfie_analyses sa
            LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE sa.user_id = %s
            ORDER BY sa.analyzed_at DESC, sa.id DESC
            LIMIT %s
            """,
            (int(user_id), int(limit)),
        )
        return cursor.fetchall() or []


def delete_analysis_for_user(analysis_id: int, user_id: int) -> bool:
    """Delete an analysis row, cascaded child rows, and all private images/PDFs."""
    ensure_feature_schema()
    uid = int(user_id)
    aid = int(analysis_id)

    extra_files: list[str] = []
    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, stored_filename FROM selfie_analyses WHERE id = %s AND user_id = %s LIMIT 1",
                (aid, uid),
            )
            row = cursor.fetchone()
            if not row:
                return False

            cursor.execute(
                "SELECT face_filename, gradcam_filename FROM analysis_faces WHERE analysis_id = %s",
                (aid,),
            )
            for fr in cursor.fetchall() or []:
                if fr.get("face_filename"):
                    extra_files.append(fr["face_filename"])
                if fr.get("gradcam_filename"):
                    extra_files.append(fr["gradcam_filename"])

            cursor.execute(
                "SELECT report_filename FROM generated_reports WHERE analysis_id = %s AND user_id = %s",
                (aid, uid),
            )
            report_files = [r["report_filename"] for r in (cursor.fetchall() or [])]

            cursor.execute(
                "DELETE FROM selfie_analyses WHERE id = %s AND user_id = %s",
                (aid, uid),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    stored_filename = row["stored_filename"]
    stem = Path(stored_filename).stem
    upload_dir = (Path(Config.UPLOAD_FOLDER).resolve() / str(uid))
    to_remove = {stored_filename, f"{stem}_bbox.jpg", f"{stem}_face.png", f"{stem}_gradcam.png", *extra_files}
    for fname in to_remove:
        target = (upload_dir / fname).resolve()
        if upload_dir in target.parents and target.is_file():
            try:
                target.unlink()
            except OSError:
                pass

    reports_dir = (Path(Config.REPORTS_FOLDER).resolve() / str(uid))
    for rname in report_files:
        target = (reports_dir / rname).resolve()
        if reports_dir in target.parents and target.is_file():
            try:
                target.unlink()
            except OSError:
                pass

    return True
