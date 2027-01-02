"""
Authentication routes: register, login, logout, forgot password, reset password.
"""

from __future__ import annotations

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from backend.services.activity_service import log_user_activity
from backend.services.auth_service import (
    DuplicateAccountError,
    authenticate_user,
    consume_reset_token_and_set_password,
    create_password_reset_token,
    create_user,
    verify_reset_token,
)
from backend.services.db import DatabaseUnavailableError
from backend.utils.security import (
    USER_SESSION_KEY,
    generate_csrf_token,
    is_safe_redirect_url,
    verify_csrf_token,
)
from backend.utils.validators import (
    validate_email,
    validate_password,
    validate_registration_form,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if session.get(USER_SESSION_KEY):
        return redirect(url_for("dashboard.home"))

    form_data = {"full_name": "", "email": "", "username": ""}
    errors: dict[str, str] = {}

    if request.method == "POST":
        verify_csrf_token()
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {"full_name": full_name, "email": email, "username": username}
        errors = validate_registration_form(
            full_name=full_name,
            email=email,
            username=username,
            password=password,
            confirm_password=confirm_password,
        )

        if not errors:
            try:
                user = create_user(
                    full_name=full_name,
                    username=username,
                    email=email,
                    password=password,
                )
            except DuplicateAccountError as exc:
                errors[exc.field] = str(exc)
            except DatabaseUnavailableError as exc:
                flash(str(exc), "error")
            else:
                # Start a fresh persistent session cookie so users stay signed in after closing tabs
                session.clear()
                session.permanent = True
                session[USER_SESSION_KEY] = user["id"]
                generate_csrf_token()
                log_user_activity(
                    "register",
                    user_id=user["id"],
                    status="success",
                    details=f"Registered account @{user['username']}",
                    identifier_tried=user["email"],
                )
                flash(f"Welcome, {user['full_name']}! Your account has been created.", "success")
                return redirect(url_for("dashboard.home"))

    return render_template("register.html", form_data=form_data, errors=errors)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get(USER_SESSION_KEY):
        return redirect(url_for("dashboard.home"))

    identifier = ""
    errors: dict[str, str] = {}
    next_url = request.args.get("next", "")

    if request.method == "POST":
        verify_csrf_token()
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        next_url = request.form.get("next", "")

        if not identifier:
            errors["identifier"] = "Please enter your username or email address."
        if not password:
            errors["password"] = "Please enter your password."

        if not errors:
            try:
                user = authenticate_user(identifier, password)
            except DatabaseUnavailableError as exc:
                flash(str(exc), "error")
            else:
                if user is None:
                    log_user_activity(
                        "login_failed",
                        user_id=None,
                        status="failed",
                        details="Invalid username/email or password",
                        identifier_tried=identifier,
                    )
                    errors["form"] = "Invalid username/email or password."
                else:
                    # Regenerate session to guard against session fixation
                    remember_me = request.form.get("remember_me") == "1"
                    session.clear()
                    session.permanent = remember_me
                    session[USER_SESSION_KEY] = user["id"]
                    generate_csrf_token()
                    log_user_activity(
                        "login_success",
                        user_id=user["id"],
                        status="success",
                        details=f"Signed in as @{user['username']}",
                        identifier_tried=identifier,
                    )
                    flash(f"Welcome back, {user['full_name']}!", "success")
                    if is_safe_redirect_url(next_url):
                        return redirect(next_url)
                    return redirect(url_for("dashboard.home"))

    return render_template(
        "login.html",
        identifier=identifier,
        errors=errors,
        next_url=next_url,
    )


@auth_bp.post("/logout")
def logout():
    verify_csrf_token()
    uid = session.get(USER_SESSION_KEY)
    if uid is not None:
        log_user_activity("logout", user_id=int(uid), status="info", details="Signed out")
    session.clear()
    generate_csrf_token()
    flash("You have been signed out safely.", "success")
    return redirect(url_for("main.landing"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if session.get(USER_SESSION_KEY):
        return redirect(url_for("dashboard.home"))

    email = ""
    errors: dict[str, str] = {}
    submitted = False
    dev_reset_url: str | None = None

    if request.method == "POST":
        verify_csrf_token()
        email = request.form.get("email", "").strip().lower()
        if err := validate_email(email):
            errors["email"] = err
        else:
            try:
                raw_token = create_password_reset_token(email)
            except DatabaseUnavailableError as exc:
                flash(str(exc), "error")
            else:
                submitted = True
                # Only surface the local reset URL in development mode when SMTP is not configured
                if raw_token and current_app.config.get("FLASK_ENV") == "development":
                    dev_reset_url = url_for("auth.reset_password", token=raw_token, _external=True)

    return render_template(
        "forgot_password.html",
        email=email,
        errors=errors,
        submitted=submitted,
        dev_reset_url=dev_reset_url,
        expiry_minutes=current_app.config.get("PASSWORD_RESET_EXPIRY_MINUTES", 30),
    )


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    if session.get(USER_SESSION_KEY):
        return redirect(url_for("dashboard.home"))

    token_info = None
    db_error = False
    try:
        token_info = verify_reset_token(token)
    except DatabaseUnavailableError as exc:
        db_error = True
        flash(str(exc), "error")

    errors: dict[str, str] = {}
    if request.method == "POST" and token_info is not None:
        verify_csrf_token()
        new_password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        pw_errors = validate_password(new_password, confirm_password)
        if pw_errors:
            errors["password"] = pw_errors[0]
            if new_password != confirm_password:
                errors["confirm_password"] = "Password and confirm password do not match."
        else:
            try:
                ok = consume_reset_token_and_set_password(token, new_password)
            except DatabaseUnavailableError as exc:
                flash(str(exc), "error")
            else:
                if ok:
                    log_user_activity(
                        "password_reset",
                        user_id=token_info.get("user_id"),
                        status="success",
                        details="Password reset using single-use token",
                        identifier_tried=token_info.get("email"),
                    )
                    flash("Your password has been updated. Please sign in with your new password.", "success")
                    return redirect(url_for("auth.login"))
                token_info = None

    return render_template(
        "reset_password.html",
        token=token,
        token_valid=token_info is not None,
        db_error=db_error,
        errors=errors,
    )
