"""
Activity & Website Login Audit routes.

- GET /activity : Shows the signed-in user's own login & activity log.
                  When signed in as an admin (`ADMIN_USERNAMES` / `ADMIN_EMAILS`),
                  also shows all registered accounts and website login events.
"""

from __future__ import annotations

from flask import Blueprint, g, render_template

from backend.services.activity_service import (
    get_all_login_activity,
    get_registered_users_summary,
    get_user_activity_logs,
)
from backend.services.db import DatabaseUnavailableError
from backend.utils.security import is_admin_user, login_required

activity_bp = Blueprint("activity", __name__)


@activity_bp.get("/activity")
@login_required
def activity_log():
    user = g.current_user
    user_id = int(user["id"])
    admin_mode = is_admin_user(user)
    db_warning = None
    my_logs = []
    all_logins = []
    users_summary = []

    try:
        my_logs = get_user_activity_logs(user_id=user_id, limit=60)
        if admin_mode:
            all_logins = get_all_login_activity(limit=120)
            users_summary = get_registered_users_summary()
    except DatabaseUnavailableError as exc:
        db_warning = str(exc)

    return render_template(
        "activity.html",
        active_nav="activity",
        my_logs=my_logs,
        admin_mode=admin_mode,
        all_logins=all_logins,
        users_summary=users_summary,
        db_warning=db_warning,
    )
