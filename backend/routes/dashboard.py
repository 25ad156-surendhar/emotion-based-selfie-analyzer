"""
Authenticated workspace routes:
  - /dashboard                     (6 KPI cards + 4 real charts + latest analysis)
  - /history                       (thumbnails, filter by emotion/date/search, delete)
  - /history/delete/<id>   (POST)  (CSRF-protected delete + private file cleanup)
  - /analytics                     (Chart.js daily, weekly, monthly & distribution charts)
  - /reports                       (PDF report library)
  - /reports/generate/<id> (POST)  (generate & download individual PDF report)
  - /reports/generate-full (POST)  (generate & download full summary PDF report)
  - /reports/download/<id>         (ownership-protected PDF download)
  - /profile                       (user info, edit profile, change password, logout)
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from backend.services.analysis_service import delete_analysis_for_user
from backend.services.auth_service import (
    DuplicateAccountError,
    change_user_password,
    update_user_profile,
)
from backend.services.dashboard_service import (
    ALL_CLASSES,
    empty_dashboard_payload,
    get_filtered_history,
    get_user_dashboard_stats,
)
from backend.services.db import DatabaseUnavailableError
from backend.services.report_service import (
    generate_full_pdf_report,
    generate_pdf_report,
    get_report_for_user,
    list_reports_for_user,
)
from backend.utils.security import login_required, verify_csrf_token
from backend.utils.validators import validate_password, validate_profile_form

dashboard_bp = Blueprint("dashboard", __name__)


def _load_stats(user_id: int) -> tuple[dict, str | None]:
    try:
        return get_user_dashboard_stats(user_id), None
    except DatabaseUnavailableError as exc:
        return empty_dashboard_payload(), str(exc)


def _send_user_report(user_id: int, filename: str):
    user_reports_dir = Path(current_app.config["REPORTS_FOLDER"]).resolve() / str(user_id)
    target_path = (user_reports_dir / filename).resolve()
    if user_reports_dir not in target_path.parents or not target_path.is_file():
        abort(404)
    response = send_from_directory(
        str(user_reports_dir),
        filename,
        as_attachment=True,
        download_name=filename,
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@dashboard_bp.get("/dashboard")
@login_required
def home():
    user = g.current_user
    stats, db_warning = _load_stats(user["id"])
    model_path = Path(current_app.config["MODEL_PATH"])
    return render_template(
        "dashboard.html",
        active_nav="dashboard",
        stats=stats,
        model_ready=model_path.exists(),
        db_warning=db_warning,
    )


@dashboard_bp.get("/history")
@login_required
def history():
    user = g.current_user
    emotion_filter = request.args.get("emotion", "").strip().lower()
    date_filter = request.args.get("date", "").strip()
    search_query = request.args.get("q", "").strip()

    valid_slugs = {slug for slug, _ in ALL_CLASSES}
    if emotion_filter not in valid_slugs:
        emotion_filter = ""

    if date_filter:
        try:
            datetime.strptime(date_filter, "%Y-%m-%d")
        except ValueError:
            date_filter = ""

    db_warning = None
    records = []
    try:
        records = get_filtered_history(
            user_id=user["id"],
            emotion_filter=emotion_filter,
            date_filter=date_filter,
            search_query=search_query,
        )
    except DatabaseUnavailableError as exc:
        db_warning = str(exc)

    return render_template(
        "history.html",
        active_nav="history",
        records=records,
        emotion_filter=emotion_filter,
        date_filter=date_filter,
        search_query=search_query,
        emotion_classes=ALL_CLASSES,
        db_warning=db_warning,
    )


@dashboard_bp.post("/history/delete/<int:analysis_id>")
@login_required
def delete_history_record(analysis_id: int):
    verify_csrf_token()
    try:
        deleted = delete_analysis_for_user(
            analysis_id=analysis_id,
            user_id=int(g.current_user["id"]),
        )
    except DatabaseUnavailableError as exc:
        flash(str(exc), "error")
        return redirect(url_for("dashboard.history"))

    if not deleted:
        abort(404, description="Analysis record not found or access denied.")

    flash(f"Analysis record #{analysis_id} and its private files have been deleted.", "success")
    return redirect(url_for("dashboard.history"))


@dashboard_bp.get("/analytics")
@login_required
def analytics():
    user = g.current_user
    stats, db_warning = _load_stats(user["id"])
    return render_template(
        "analytics.html",
        active_nav="analytics",
        stats=stats,
        db_warning=db_warning,
    )


@dashboard_bp.get("/reports")
@login_required
def reports():
    user = g.current_user
    db_warning = None
    report_rows = []
    analyses = []
    try:
        report_rows = list_reports_for_user(user["id"])
        analyses = get_filtered_history(user_id=user["id"], limit=100)
    except DatabaseUnavailableError as exc:
        db_warning = str(exc)

    return render_template(
        "reports.html",
        active_nav="reports",
        reports=report_rows,
        analyses=analyses,
        db_warning=db_warning,
    )


@dashboard_bp.post("/reports/generate/<int:analysis_id>")
@login_required
def create_report(analysis_id: int):
    verify_csrf_token()
    try:
        report = generate_pdf_report(analysis_id=analysis_id, user=g.current_user)
    except LookupError:
        abort(404, description="Analysis record not found or access denied.")
    except DatabaseUnavailableError as exc:
        flash(str(exc), "error")
        return redirect(url_for("dashboard.reports"))
    except Exception:
        current_app.logger.exception("Failed to generate individual PDF report")
        flash("Unable to generate PDF report right now. Ensure ReportLab and Matplotlib are installed.", "error")
        return redirect(url_for("dashboard.reports"))

    return _send_user_report(int(g.current_user["id"]), report["report_filename"])


@dashboard_bp.post("/reports/generate-full")
@login_required
def create_full_report():
    verify_csrf_token()
    try:
        report = generate_full_pdf_report(user=g.current_user)
    except DatabaseUnavailableError as exc:
        flash(str(exc), "error")
        return redirect(url_for("dashboard.reports"))
    except Exception:
        current_app.logger.exception("Failed to generate full PDF report")
        flash("Unable to generate full PDF report right now. Ensure ReportLab and Matplotlib are installed.", "error")
        return redirect(url_for("dashboard.reports"))

    return _send_user_report(int(g.current_user["id"]), report["report_filename"])


@dashboard_bp.get("/reports/download/<int:report_id>")
@login_required
def download_report(report_id: int):
    user_id = int(g.current_user["id"])
    try:
        report = get_report_for_user(report_id=report_id, user_id=user_id)
    except DatabaseUnavailableError:
        abort(503)

    if report is None:
        abort(404)

    return _send_user_report(user_id, report["report_filename"])


@dashboard_bp.get("/profile")
@login_required
def profile():
    user = g.current_user
    return render_template(
        "profile.html",
        active_nav="profile",
        profile_form={
            "full_name": user["full_name"],
            "username": user["username"],
            "email": user["email"],
        },
        profile_errors={},
        password_errors={},
        active_tab=request.args.get("tab", "info"),
    )


@dashboard_bp.post("/profile/edit")
@login_required
def edit_profile():
    verify_csrf_token()
    user = g.current_user
    full_name = request.form.get("full_name", "").strip()
    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()

    profile_form = {"full_name": full_name, "username": username, "email": email}
    errors = validate_profile_form(full_name=full_name, email=email, username=username)

    if not errors:
        try:
            updated = update_user_profile(
                user_id=user["id"],
                full_name=full_name,
                username=username,
                email=email,
            )
        except DuplicateAccountError as exc:
            errors[exc.field] = str(exc)
        except DatabaseUnavailableError as exc:
            flash(str(exc), "error")
        else:
            g.current_user = updated
            flash("Your profile has been updated.", "success")
            return redirect(url_for("dashboard.profile"))

    return render_template(
        "profile.html",
        active_nav="profile",
        profile_form=profile_form,
        profile_errors=errors,
        password_errors={},
        active_tab="edit",
    ), 400


@dashboard_bp.post("/profile/password")
@login_required
def update_password():
    verify_csrf_token()
    user = g.current_user
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    errors: dict[str, str] = {}
    if not current_password:
        errors["current_password"] = "Please enter your current password."

    pw_errors = validate_password(new_password, confirm_password)
    if pw_errors:
        errors["new_password"] = pw_errors[0]
        if new_password != confirm_password:
            errors["confirm_password"] = "New password and confirmation do not match."
    elif current_password and current_password == new_password:
        errors["new_password"] = "New password must be different from your current password."

    if not errors:
        try:
            changed = change_user_password(
                user_id=user["id"],
                current_password=current_password,
                new_password=new_password,
            )
        except DatabaseUnavailableError as exc:
            flash(str(exc), "error")
        else:
            if not changed:
                errors["current_password"] = "Your current password is incorrect."
            else:
                flash("Your password has been changed successfully.", "success")
                return redirect(url_for("dashboard.profile"))

    return render_template(
        "profile.html",
        active_nav="profile",
        profile_form={
            "full_name": user["full_name"],
            "username": user["username"],
            "email": user["email"],
        },
        profile_errors={},
        password_errors=errors,
        active_tab="password",
    ), 400
