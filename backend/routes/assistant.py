"""
Dedicated Flask blueprint for the Intelligent Emotion AI Assistant.

Routes:
  - GET  /assistant         : Render chat UI hydrated from DB + session context
                              (supports `?from_analysis=<id>` for selfie support)
  - POST /assistant/message : Process message, detect emotion & situation, save
                              to SQLite/MySQL & return structured JSON
  - POST /assistant         : Alias for /assistant/message
  - POST /assistant/clear   : Clear user's conversation history & context
"""

from __future__ import annotations

from datetime import datetime

from flask import Blueprint, g, jsonify, redirect, render_template, request, session, url_for

from backend.services.activity_service import log_user_activity
from backend.services.assistant_service import (
    EMOTION_META,
    answer_with_meta,
    build_support_for_analysis,
    clear_user_chat_messages,
    load_conversations,
    load_recent_chat_messages,
    save_chat_message,
    save_conversation_turn,
)
from backend.services.dashboard_service import empty_dashboard_payload, get_user_dashboard_stats
from backend.services.db import DatabaseUnavailableError
from backend.services.llm_client import is_gemini_configured
from backend.utils.security import login_required, verify_csrf_token

assistant_bp = Blueprint("assistant", __name__)

CONTEXT_SESSION_KEY = "emotion_assistant_context"


def _now_label() -> str:
    return datetime.now().strftime("%H:%M")


def _build_welcome_message(user: dict, total_analyses: int) -> dict:
    noun = "analysis" if total_analyses == 1 else "analyses"
    meta = EMOTION_META["general"]
    return {
        "role": "bot",
        "emotion": "general",
        "emotion_label": meta["label"],
        "emoji": meta["emoji"],
        "text": (
            f"Hi {user['full_name']}! I'm your Emotion AI Assistant — here to listen, understand "
            "what you're going through, and give practical steps for everyday challenges.\n\n"
            f"You currently have {total_analyses} recorded selfie {noun}. Tell me how you're "
            "feeling or what's happening (an exam, stage fright, a tough conversation, good news, "
            "or an unexpected change) — or ask about your latest selfie result!"
        ),
        "timestamp": _now_label(),
    }


@assistant_bp.get("/assistant")
@login_required
def chat_page():
    user = g.current_user
    user_id = int(user["id"])
    db_warning = None
    try:
        stats = get_user_dashboard_stats(user_id)
    except DatabaseUnavailableError as exc:
        db_warning = str(exc)
        stats = empty_dashboard_payload()

    # Optional deep link from a selfie analysis result page
    from_analysis = request.args.get("from_analysis", "").strip()
    if from_analysis.isdigit():
        aid = int(from_analysis)
        try:
            reply_text, emo_key, new_ctx = build_support_for_analysis(user_id, aid)
            meta = EMOTION_META.get(emo_key, EMOTION_META["general"])
            save_chat_message(user_id, "bot", reply_text, emotion=emo_key, emoji=meta["emoji"])
            session[CONTEXT_SESSION_KEY] = new_ctx
            session.modified = True
        except DatabaseUnavailableError:
            pass
        return redirect(url_for("assistant.chat_page"))

    messages = load_recent_chat_messages(user_id, limit=30)
    if not messages:
        welcome = _build_welcome_message(user, stats["total_analyses"])
        messages = [welcome]

    return render_template(
        "assistant.html",
        active_nav="assistant",
        stats=stats,
        messages=messages,
        gemini_active=is_gemini_configured(),
        db_warning=db_warning,
    )


@assistant_bp.post("/assistant/message")
@assistant_bp.post("/assistant")
@assistant_bp.post("/api/assistant/chat")
@login_required
def send_message():
    verify_csrf_token()
    question = (
        request.form.get("question")
        or (request.get_json(silent=True) or {}).get("message")
        or (request.get_json(silent=True) or {}).get("question")
        or ""
    ).strip()
    if not question:
        return jsonify({"ok": False, "error": "Please type a message before sending."}), 400
    if len(question) > 1000:
        return jsonify({"ok": False, "error": "Please keep your message under 1000 characters."}), 400

    user_id = int(g.current_user["id"])
    now_ts = _now_label()
    current_context = dict(session.get(CONTEXT_SESSION_KEY) or {})

    try:
        reply_text, new_context, emo_meta = answer_with_meta(
            user_id=user_id,
            question=question,
            context=current_context,
        )
    except DatabaseUnavailableError as exc:
        err_text = f"Database unavailable: {exc}"
        return jsonify(
            {
                "ok": False,
                "error": err_text,
                "user_message": {"role": "user", "text": question, "timestamp": now_ts},
                "bot_message": {"role": "bot", "text": err_text, "timestamp": now_ts, "emotion": "general", "emoji": "⚠️", "emotion_label": "Error"},
            }
        ), 503
    except Exception:
        return jsonify({"ok": False, "error": "Something went wrong while generating a response. Please try again."}), 500

    session[CONTEXT_SESSION_KEY] = new_context
    session.modified = True

    save_chat_message(user_id, "user", question, emotion=emo_meta["emotion"], emoji=None)
    save_chat_message(user_id, "bot", reply_text, emotion=emo_meta["emotion"], emoji=emo_meta["emoji"])
    save_conversation_turn(
        user_id=user_id,
        user_message=question,
        assistant_response=reply_text,
        detected_emotion=new_context.get("last_emotion") or emo_meta["emotion"],
        analysis_id=new_context.get("last_analysis_id"),
    )
    log_user_activity(
        "assistant_message",
        user_id=user_id,
        status="info",
        details=f"Assistant chat ({emo_meta['emotion']})",
    )

    user_entry = {"role": "user", "text": question, "timestamp": now_ts}
    bot_entry = {
        "role": "bot",
        "text": reply_text,
        "timestamp": now_ts,
        "emotion": emo_meta["emotion"],
        "emotion_label": emo_meta["label"],
        "emoji": emo_meta["emoji"],
    }

    return jsonify(
        {
            "ok": True,
            "reply": reply_text,
            "emotion_meta": emo_meta,
            "user_message": user_entry,
            "bot_message": bot_entry,
        }
    )


@assistant_bp.get("/api/assistant/history")
@login_required
def api_history():
    user_id = int(g.current_user["id"])
    return jsonify({"ok": True, "conversations": load_conversations(user_id, limit=50)})


@assistant_bp.post("/assistant/clear")
@assistant_bp.post("/api/assistant/clear-history")
@login_required
def clear_chat():
    verify_csrf_token()
    clear_user_chat_messages(int(g.current_user["id"]))
    session.pop(CONTEXT_SESSION_KEY, None)
    session.modified = True
    if request.path.startswith("/api/") or request.headers.get("Accept", "").startswith("application/json"):
        return jsonify({"ok": True})
    return redirect(url_for("assistant.chat_page"))
