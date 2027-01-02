"""
Selfie Analyzer routes:
  - GET/POST /analyze                                  (upload / live camera + multi-face + Grad-CAM)
  - GET      /results/<id>                             (result page with Grad-CAM & group breakdown)
  - GET      /compare?a=<id1>&b=<id2>                  (side-by-side comparison + deltas)
  - GET      /uploads/<id>/<variant>                   (protected original/annotated/face/gradcam)
  - GET      /uploads/<id>/face/<idx>/<kind>           (protected secondary face crop/gradcam)
"""

from __future__ import annotations

from pathlib import Path
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from backend.services.activity_service import log_user_activity
from backend.services.analysis_service import (
    get_analysis_for_user,
    get_comparison_payload,
    run_model_on_prepared_face,
    save_analysis_to_db,
    update_analysis_context_tag,
)
from backend.services.dashboard_service import get_filtered_history
from backend.services.db import DatabaseUnavailableError
from backend.services.image_service import (
    CONTEXT_TAGS,
    InvalidImageError,
    NoFaceDetectedError,
    cleanup_prepared_files,
    process_uploaded_selfie,
)
from backend.services.wellness_service import get_suggestions_for_emotion
from backend.utils.security import login_required, verify_csrf_token
from ml.predict import ModelNotReadyError

analyzer_bp = Blueprint("analyzer", __name__)


def _pipeline_status() -> dict:
    model_path = Path(current_app.config["MODEL_PATH"])
    class_map_path = Path(current_app.config["CLASS_MAPPING_PATH"])
    inspection_report = Path(current_app.config["DATASET_INSPECTION_DIR"]) / "inspection_report.json"
    split_summary = Path(current_app.config["DATASET_SPLITS_DIR"]) / "split_summary.json"
    return {
        "model_ready": model_path.exists() and class_map_path.exists(),
        "inspection_ready": inspection_report.exists(),
        "split_ready": split_summary.exists(),
        "max_upload_mb": current_app.config["MAX_CONTENT_LENGTH_MB"],
    }


def _wants_json() -> bool:
    return (
        request.headers.get("X-Requested-With") == "fetch"
        or "application/json" in (request.headers.get("Accept") or "")
    )


def _sanitize_context_tag(raw_tag: str | None) -> str | None:
    tag = (raw_tag or "").strip()
    return tag if tag in CONTEXT_TAGS else None


def _error_response(message: str, status_code: int = 400):
    if _wants_json():
        return jsonify({"ok": False, "error": message}), status_code
    flash(message, "error")
    return render_template(
        "analyze.html",
        active_nav="analyze",
        initial_mode="upload",
        context_tags=CONTEXT_TAGS,
        **_pipeline_status(),
    ), status_code


def _serve_private_file(user_id: int, filename: str):
    user_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve() / str(user_id)
    target_path = (user_dir / filename).resolve()
    if user_dir not in target_path.parents or not target_path.is_file():
        abort(404)
    response = send_from_directory(str(user_dir), filename, conditional=True)
    response.headers["Cache-Control"] = "private, max-age=300"
    return response


@analyzer_bp.route("/analyze", methods=["GET", "POST"])
@login_required
def analyze():
    if request.method == "GET":
        initial_mode = "camera" if request.args.get("mode", "").strip().lower() == "camera" else "upload"
        active_nav = "camera" if initial_mode == "camera" else "analyze"
        return render_template(
            "analyze.html",
            active_nav=active_nav,
            initial_mode=initial_mode,
            context_tags=CONTEXT_TAGS,
            **_pipeline_status(),
        )

    verify_csrf_token()
    user_id = int(g.current_user["id"])
    uploaded_file = request.files.get("selfie")
    context_tag = _sanitize_context_tag(request.form.get("context_tag"))

    prepared = None
    t0 = time.perf_counter()
    try:
        prepared = process_uploaded_selfie(
            file_storage=uploaded_file,
            user_id=user_id,
            upload_root=Path(current_app.config["UPLOAD_FOLDER"]),
            max_bytes=int(current_app.config["MAX_CONTENT_LENGTH"]),
        )
        t_detect = time.perf_counter()
        prediction = run_model_on_prepared_face(prepared)
        t_predict = time.perf_counter()
        analysis_id = save_analysis_to_db(
            user_id=user_id,
            prepared=prepared,
            prediction=prediction,
            context_tag=context_tag,
        )
        t_done = time.perf_counter()
        log_user_activity(
            "analysis_created",
            user_id=user_id,
            status="success",
            details=(
                f"Analysis #{analysis_id}: {prediction.get('predicted_emotion_label')} "
                f"({prediction.get('confidence_percent')}%)"
            ),
        )
        timings = {
            "detect_ms": int((t_detect - t0) * 1000),
            "predict_ms": int((t_predict - t_detect) * 1000),
            "db_ms": int((t_done - t_predict) * 1000),
            "total_ms": int((t_done - t0) * 1000),
        }
        current_app.logger.info(
            "Selfie #%s analyzed in %dms (detect=%dms, predict=%dms, db=%dms)",
            analysis_id,
            timings["total_ms"],
            timings["detect_ms"],
            timings["predict_ms"],
            timings["db_ms"],
        )
    except (InvalidImageError, NoFaceDetectedError) as exc:
        cleanup_prepared_files(prepared)
        return _error_response(str(exc), status_code=400)
    except (ModelNotReadyError, DatabaseUnavailableError) as exc:
        cleanup_prepared_files(prepared)
        return _error_response(str(exc), status_code=503)
    except Exception:
        cleanup_prepared_files(prepared)
        current_app.logger.exception("Unexpected error during selfie analysis")
        return _error_response(
            "An unexpected error occurred while analyzing the selfie. Please try again.",
            status_code=500,
        )

    result_url = url_for("analyzer.result", analysis_id=analysis_id, t=timings["total_ms"])
    if _wants_json():
        return jsonify({
            "ok": True,
            "analysis_id": analysis_id,
            "redirect_url": result_url,
            "timings": timings,
        })

    flash("Selfie analyzed successfully.", "success")
    return redirect(result_url)


@analyzer_bp.get("/results/<int:analysis_id>")
@login_required
def result(analysis_id: int):
    user_id = int(g.current_user["id"])
    try:
        analysis = get_analysis_for_user(analysis_id=analysis_id, user_id=user_id)
    except DatabaseUnavailableError as exc:
        flash(str(exc), "error")
        return redirect(url_for("dashboard.home"))

    if analysis is None:
        abort(404, description="Analysis result not found or you do not have access to it.")

    raw_total_ms = request.args.get("t", "").strip()
    total_ms = int(raw_total_ms) if raw_total_ms.isdigit() else None

    return render_template(
        "result.html",
        active_nav="analyze",
        analysis=analysis,
        suggestions=get_suggestions_for_emotion(analysis.get("emotion_name")),
        context_tags=CONTEXT_TAGS,
        total_ms=total_ms,
    )


@analyzer_bp.post("/results/<int:analysis_id>/tag")
@login_required
def save_context_tag(analysis_id: int):
    verify_csrf_token()
    user_id = int(g.current_user["id"])
    context_tag = _sanitize_context_tag(request.form.get("context_tag"))
    try:
        updated = update_analysis_context_tag(analysis_id=analysis_id, user_id=user_id, context_tag=context_tag)
    except DatabaseUnavailableError as exc:
        flash(str(exc), "error")
        return redirect(url_for("analyzer.result", analysis_id=analysis_id))
    if not updated:
        abort(404)
    flash("Context tag updated." if context_tag else "Context tag cleared.", "success")
    return redirect(url_for("analyzer.result", analysis_id=analysis_id))


@analyzer_bp.get("/compare")
@login_required
def compare():
    user_id = int(g.current_user["id"])
    db_warning = None
    all_records = []
    comparison = None

    raw_a = request.args.get("a", "").strip()
    raw_b = request.args.get("b", "").strip()

    try:
        all_records = get_filtered_history(user_id=user_id, limit=100)
        if raw_a.isdigit() and raw_b.isdigit() and raw_a != raw_b:
            comparison = get_comparison_payload(int(raw_a), int(raw_b), user_id)
            if comparison is None:
                flash("One or both selected analyses could not be found under your account.", "warning")
    except DatabaseUnavailableError as exc:
        db_warning = str(exc)

    return render_template(
        "compare.html",
        active_nav="history",
        records=all_records,
        selected_a=int(raw_a) if raw_a.isdigit() else None,
        selected_b=int(raw_b) if raw_b.isdigit() else None,
        comparison=comparison,
        db_warning=db_warning,
    )


@analyzer_bp.get("/uploads/<int:analysis_id>/<string:variant>")
@login_required
def serve_analysis_image(analysis_id: int, variant: str):
    """Serve original, annotated, face crop, or Grad-CAM overlay strictly to owner."""
    if variant not in {"original", "annotated", "face", "gradcam"}:
        abort(404)

    user_id = int(g.current_user["id"])
    try:
        analysis = get_analysis_for_user(analysis_id=analysis_id, user_id=user_id)
    except DatabaseUnavailableError:
        abort(503)

    if analysis is None:
        abort(404)

    filename_map = {
        "original": analysis["stored_filename"],
        "annotated": analysis["annotated_filename"],
        "face": analysis["face_filename"],
        "gradcam": analysis["gradcam_filename"],
    }
    return _serve_private_file(user_id, filename_map[variant])


@analyzer_bp.get("/uploads/<int:analysis_id>/face/<int:face_index>/<string:kind>")
@login_required
def serve_face_image(analysis_id: int, face_index: int, kind: str):
    """Serve a numbered face crop or Grad-CAM heatmap from a multi-face analysis."""
    if kind not in {"crop", "gradcam"}:
        abort(404)

    user_id = int(g.current_user["id"])
    try:
        analysis = get_analysis_for_user(analysis_id=analysis_id, user_id=user_id)
    except DatabaseUnavailableError:
        abort(503)

    if analysis is None:
        abort(404)

    target = next((f for f in analysis.get("faces", []) if f["face_index"] == face_index), None)
    if not target:
        abort(404)

    fname = target["face_filename"] if kind == "crop" else target["gradcam_filename"]
    if not fname:
        abort(404)
    return _serve_private_file(user_id, fname)
