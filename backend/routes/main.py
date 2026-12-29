"""Public landing page blueprint."""

from __future__ import annotations

from flask import Blueprint, render_template

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def landing():
    """Render the Emotion-Based Selfie Analyzer landing page."""
    return render_template("landing.html")
