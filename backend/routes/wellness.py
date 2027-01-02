"""
Wellness Tools blueprint:
  - GET /wellness                 : Interactive Breathing Exercise + Offline Music Recommendations
  - GET /api/wellness/music       : Predefined emotion-based playlist ideas (no external APIs)
  - GET /api/wellness/motivation  : Daily positive motivation pool
"""

from __future__ import annotations

from flask import Blueprint, g, jsonify, render_template, request

from backend.services.dashboard_service import ALL_CLASSES, get_user_dashboard_stats
from backend.services.db import DatabaseUnavailableError
from backend.services.wellness_service import (
    MUSIC_RECOMMENDATIONS,
    get_all_motivations,
    get_daily_motivation,
    get_music_for_emotion,
    get_suggestions_for_emotion,
)
from backend.utils.security import login_required

wellness_bp = Blueprint("wellness", __name__)


@wellness_bp.get("/wellness")
@login_required
def wellness_page():
    user_id = int(g.current_user["id"])
    selected_emotion = request.args.get("emotion", "").strip().lower()
    valid_slugs = {slug for slug, _ in ALL_CLASSES}

    latest_emotion = None
    try:
        stats = get_user_dashboard_stats(user_id)
        if stats.get("latest_analysis") and stats["latest_analysis"].get("emotion_name"):
            latest_emotion = stats["latest_analysis"]["emotion_name"].lower()
    except DatabaseUnavailableError:
        pass

    if selected_emotion not in valid_slugs:
        selected_emotion = latest_emotion if latest_emotion in valid_slugs else "neutral"

    return render_template(
        "wellness.html",
        active_nav="wellness",
        emotion_classes=ALL_CLASSES,
        selected_emotion=selected_emotion,
        music_pack=get_music_for_emotion(selected_emotion),
        all_music=MUSIC_RECOMMENDATIONS,
        suggestions=get_suggestions_for_emotion(selected_emotion),
        motivation=get_daily_motivation(user_id),
    )


@wellness_bp.get("/api/wellness/music")
@login_required
def api_music():
    emotion = request.args.get("emotion", "neutral").strip().lower()
    return jsonify({"ok": True, "music": get_music_for_emotion(emotion), "suggestions": get_suggestions_for_emotion(emotion)})


@wellness_bp.get("/api/wellness/motivation")
@login_required
def api_motivation():
    user_id = int(g.current_user["id"])
    return jsonify({"ok": True, "daily": get_daily_motivation(user_id), "pool": get_all_motivations()})
