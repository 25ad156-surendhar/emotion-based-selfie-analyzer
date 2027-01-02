"""
ReportLab PDF report generation & persistence service.

Generates two types of REAL, MySQL-backed PDF reports strictly per user:
  1. Individual Analysis PDF (`report_type = 'individual'`)
     Includes selfie thumbnail/bbox, all 7 class confidence percentages,
     embedded Matplotlib probability chart, metadata, timestamp, and disclaimer.
  2. Full Summary PDF (`report_type = 'full'`)
     Contains all 9 required sections:
       1) Project title
       2) User information
       3) Total selfies analyzed
       4) Emotion distribution
       5) Most frequent predicted expression (and least frequent)
       6) Analysis history
       7) Prediction confidence percentages
       8) Embedded real emotion charts (distribution & monthly activity)
       9) Report generation date
"""

from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.services.analysis_service import get_analysis_for_user
from backend.services.dashboard_service import get_filtered_history, get_user_dashboard_stats
from backend.services.db import get_db_cursor
from backend.services.wellness_service import get_suggestions_for_emotion
from config import Config

EMOTION_HEX = {
    "angry": "#ef4444",
    "disgust": "#84cc16",
    "fear": "#8b5cf6",
    "happy": "#10b981",
    "neutral": "#64748b",
    "sad": "#3b82f6",
    "surprise": "#f59e0b",
}


def _pdf_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base["Heading1"],
            fontSize=20,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=4,
        ),
        "sub": ParagraphStyle(
            "ReportSub",
            parent=base["Normal"],
            fontSize=9.5,
            textColor=colors.HexColor("#475569"),
            spaceAfter=14,
        ),
        "section": ParagraphStyle(
            "ReportSection",
            parent=base["Heading2"],
            fontSize=12.5,
            textColor=colors.HexColor("#312e81"),
            spaceBefore=14,
            spaceAfter=7,
        ),
        "body": ParagraphStyle(
            "ReportBody",
            parent=base["Normal"],
            fontSize=9.5,
            textColor=colors.HexColor("#334155"),
            spaceAfter=6,
        ),
        "note": ParagraphStyle(
            "ReportNote",
            parent=base["Normal"],
            fontSize=8.5,
            textColor=colors.HexColor("#334155"),
            backColor=colors.HexColor("#eef2ff"),
            borderColor=colors.HexColor("#c7d2fe"),
            borderWidth=0.6,
            borderPadding=8,
            leading=12,
        ),
    }


def _make_distribution_bar_png(items: list[dict], title: str, is_percent: bool = False) -> io.BytesIO:
    """Render a crisp real Matplotlib bar chart into an in-memory PNG buffer."""
    labels = [it["display_label"] for it in items]
    values = [it["confidence_percent"] if is_percent else it["count"] for it in items]
    bar_colors = [EMOTION_HEX.get(it["name"], "#4f46e5") for it in items]

    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    bars = ax.bar(labels, values, color=bar_colors, edgecolor="none", width=0.58)
    ax.set_title(title, fontsize=11, fontweight="bold", color="#0f172a", pad=10)
    ax.set_ylabel("Confidence %" if is_percent else "Analyses Count", fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", labelsize=8.5)
    ax.tick_params(axis="y", labelsize=8.5)
    if is_percent:
        ax.set_ylim(0, 105)
    else:
        max_v = max(values) if values else 1
        ax.set_ylim(0, max(2, max_v * 1.25))

    for bar, val in zip(bars, values):
        text = f"{val:.1f}%" if is_percent else f"{int(val)}"
        ax.annotate(
            text,
            xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8,
            color="#334155",
        )

    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf


def _make_monthly_trend_png(monthly_items: list[dict]) -> io.BytesIO:
    """Render real 12-month analysis count trend into an in-memory PNG buffer."""
    labels = [it["label"] for it in monthly_items]
    values = [int(it["count"]) for it in monthly_items]

    fig, ax = plt.subplots(figsize=(6.4, 2.7))
    ax.plot(labels, values, marker="o", linewidth=2.2, color="#4f46e5", markersize=4.5)
    ax.fill_between(range(len(labels)), values, alpha=0.14, color="#4f46e5")
    ax.set_title("Monthly Analysis Activity (Last 12 Months)", fontsize=11, fontweight="bold", color="#0f172a", pad=10)
    ax.set_ylabel("Count", fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.tick_params(axis="x", rotation=30, labelsize=7.5)
    ax.tick_params(axis="y", labelsize=8.5)
    max_v = max(values) if values else 1
    ax.set_ylim(0, max(2, max_v * 1.25))

    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf


def _record_report(
    user_id: int,
    analysis_id: int | None,
    report_type: str,
    report_filename: str,
    relative_path: str,
    file_size: int,
) -> dict:
    with get_db_cursor(dictionary=True, commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO generated_reports (user_id, analysis_id, report_type, report_filename, relative_path, file_size_bytes)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (int(user_id), int(analysis_id) if analysis_id is not None else None, report_type, report_filename, relative_path, int(file_size)),
        )
        report_id = int(cursor.lastrowid)
    return {
        "id": report_id,
        "user_id": int(user_id),
        "analysis_id": analysis_id,
        "report_type": report_type,
        "report_filename": report_filename,
        "relative_path": relative_path,
        "file_size_bytes": file_size,
    }


def generate_pdf_report(analysis_id: int, user: dict) -> dict:
    """Create a real ReportLab PDF report for a single analysis owned by `user`."""
    user_id = int(user["id"])
    analysis = get_analysis_for_user(analysis_id=analysis_id, user_id=user_id)
    if analysis is None:
        raise LookupError("Analysis record not found or access denied.")

    user_reports_dir = Path(Config.REPORTS_FOLDER) / str(user_id)
    user_reports_dir.mkdir(parents=True, exist_ok=True)

    generated_at_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    report_filename = f"emotion_analysis_{analysis_id}_{uuid.uuid4().hex[:8]}.pdf"
    report_path = user_reports_dir / report_filename
    relative_path = f"{user_id}/{report_filename}"

    doc = SimpleDocTemplate(
        str(report_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"Emotion-Based Selfie Analyzer — Analysis #{analysis_id}",
    )
    styles = _pdf_styles()

    elements = [
        Paragraph("Emotion-Based Selfie Analyzer", styles["title"]),
        Paragraph(
            f"Individual Facial-Expression Report #{analysis['id']} &middot; "
            f"User: {xml_escape(user['full_name'])} (@{xml_escape(user['username'])}) &middot; "
            f"Generated: {generated_at_str}",
            styles["sub"],
        ),
    ]

    conf_text = (
        f"{analysis['confidence_percent']:.2f}%"
        if analysis.get("confidence_percent") is not None
        else "—"
    )
    summary_data = [
        ["Predicted Facial Expression", str(analysis.get("emotion_label") or "—")],
        ["Confidence Percentage", conf_text],
        ["Original Filename", str(analysis.get("original_filename") or "—")],
        ["Analysis Date & Time", f"{analysis['analysis_date']} {analysis['analysis_time']}"],
        [
            "Detected Face Region",
            f"x={analysis['face_bbox_x']}, y={analysis['face_bbox_y']}, "
            f"w={analysis['face_bbox_w']}, h={analysis['face_bbox_h']}",
        ],
        ["Model Version", str(analysis.get("model_version") or "—")],
        ["Inference Latency", f"{analysis.get('inference_time_ms', '—')} ms"],
    ]
    summary_table = Table(summary_data, colWidths=[6.2 * cm, 10.6 * cm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#334155")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 6.5),
            ]
        )
    )
    elements.append(summary_table)

    # Embedded annotated selfie + chart
    upload_dir = Path(Config.UPLOAD_FOLDER) / str(user_id)
    annotated_path = upload_dir / analysis["annotated_filename"]
    if annotated_path.is_file():
        elements.append(Paragraph("Detected Face Region", styles["section"]))
        elements.append(RLImage(str(annotated_path), width=5.8 * cm, height=5.8 * cm, kind="proportional"))

    if analysis["probabilities"]:
        elements.append(Paragraph("Confidence Distribution Chart (All 7 Classes)", styles["section"]))
        chart_buf = _make_distribution_bar_png(
            analysis["probabilities"],
            title=f"Prediction Confidence Scores — Analysis #{analysis['id']}",
            is_percent=True,
        )
        elements.append(RLImage(chart_buf, width=15.5 * cm, height=7.2 * cm, kind="proportional"))

        elements.append(Paragraph("Exact Probability Breakdown", styles["section"]))
        prob_rows = [["Emotion Category", "Probability", "Confidence %"]]
        for item in analysis["probabilities"]:
            prob_rows.append(
                [item["display_label"], f"{item['probability']:.5f}", f"{item['confidence_percent']:.2f}%"]
            )
        prob_table = Table(prob_rows, colWidths=[6.8 * cm, 5.0 * cm, 5.0 * cm])
        prob_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("PADDING", (0, 0), (-1, -1), 6.5),
                ]
            )
        )
        elements.append(prob_table)

    # Previous Analysis Summary (real database aggregates)
    try:
        user_stats = get_user_dashboard_stats(user_id)
    except Exception:
        user_stats = None
    if user_stats is not None:
        elements.append(Paragraph("Previous Analysis Summary", styles["section"]))
        top_txt = (
            f"{user_stats['top_emotion']['display_label']} ({user_stats['top_emotion']['occurrence_count']}×)"
            if user_stats.get("top_emotion")
            else "None yet"
        )
        avg_txt = (
            f"{user_stats['summary']['avg_confidence_percent']:.2f}%"
            if user_stats["summary"].get("avg_confidence_percent") is not None
            else "—"
        )
        prev_table = Table(
            [
                ["Total Selfies Analyzed", str(user_stats["total_analyses"])],
                ["Most Frequent Predicted Expression", top_txt],
                ["Average Top Confidence", avg_txt],
            ],
            colWidths=[7.4 * cm, 9.4 * cm],
        )
        prev_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9.2),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(prev_table)

    # Supportive Suggestions (optional everyday tips)
    suggestions = get_suggestions_for_emotion(analysis.get("emotion_name"))
    if suggestions:
        elements.append(Paragraph("Supportive Suggestions (Optional)", styles["section"]))
        for sug in suggestions:
            elements.append(
                Paragraph(
                    f"&bull; <b>{xml_escape(sug['title'])}:</b> {xml_escape(sug['detail'])}",
                    styles["body"],
                )
            )

    elements.append(Spacer(1, 14))
    elements.append(
        Paragraph(
            "<b>Disclaimer:</b> This report shows a predicted facial expression derived from "
            "a 48×48 grayscale crop using a TensorFlow/Keras CNN trained on FER-2013. "
            "It is not a guaranteed description of a person's actual feelings, mental state, "
            "personality, or health condition.",
            styles["note"],
        )
    )

    doc.build(elements)
    return _record_report(
        user_id=user_id,
        analysis_id=analysis_id,
        report_type="individual",
        report_filename=report_filename,
        relative_path=relative_path,
        file_size=report_path.stat().st_size,
    )


def generate_full_pdf_report(user: dict) -> dict:
    """
    Create a comprehensive ReportLab PDF summarizing ALL real MySQL records
    for the logged-in user (all 9 required sections).
    """
    user_id = int(user["id"])
    stats = get_user_dashboard_stats(user_id)
    history_rows = get_filtered_history(user_id=user_id, limit=500)

    user_reports_dir = Path(Config.REPORTS_FOLDER) / str(user_id)
    user_reports_dir.mkdir(parents=True, exist_ok=True)

    generated_at_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    report_filename = f"full_emotion_report_{user_id}_{uuid.uuid4().hex[:8]}.pdf"
    report_path = user_reports_dir / report_filename
    relative_path = f"{user_id}/{report_filename}"

    doc = SimpleDocTemplate(
        str(report_path),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title="Emotion-Based Selfie Analyzer — Full Analysis Report",
    )
    styles = _pdf_styles()

    # 1. Project Title & 9. Report Generation Date
    elements = [
        Paragraph("Emotion-Based Selfie Analyzer", styles["title"]),
        Paragraph(f"Full Personal Expression Analytics Report &middot; Generated on: {generated_at_str}", styles["sub"]),
    ]

    # 2. User Information & 3/5 Summary Metrics
    top_label = (
        f"{stats['top_emotion']['display_label']} ({stats['top_emotion']['occurrence_count']}×)"
        if stats.get("top_emotion")
        else "None yet"
    )
    least_label = (
        f"{stats['least_emotion']['display_label']} ({stats['least_emotion']['occurrence_count']}×)"
        if stats.get("least_emotion")
        else "None yet"
    )
    avg_conf = (
        f"{stats['summary']['avg_confidence_percent']:.2f}%"
        if stats["summary"].get("avg_confidence_percent") is not None
        else "—"
    )
    member_since = user["created_at"].strftime("%Y-%m-%d") if user.get("created_at") else "—"

    elements.append(Paragraph("User Information & Summary", styles["section"]))
    info_data = [
        ["Full Name", str(user["full_name"])],
        ["Username", f"@{user['username']}"],
        ["Email Address", str(user["email"])],
        ["Member Since", member_since],
        ["Total Selfies Analyzed", str(stats["total_analyses"])],
        ["Most Frequent Predicted Expression", top_label],
        ["Least Frequent Predicted Expression", least_label],
        ["Average Top Confidence Percentage", avg_conf],
        ["Analyses (Last 7 Days)", str(stats["summary"]["analyses_last_7_days"])],
        ["Report Generation Date", generated_at_str],
    ]
    info_table = Table(info_data, colWidths=[7.2 * cm, 10.0 * cm])
    info_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8fafc")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(info_table)

    # 4. Emotion Distribution Table
    elements.append(Paragraph("Emotion Distribution (All 7 Categories)", styles["section"]))
    dist_rows = [["Expression", "Count", "Share %", "Avg. Confidence %"]]
    for item in stats["emotion_stats"]:
        ac = f"{item['avg_confidence_percent']:.2f}%" if item.get("avg_confidence_percent") is not None else "—"
        dist_rows.append([item["display_label"], str(item["count"]), f"{item['percentage']:.1f}%", ac])
    dist_table = Table(dist_rows, colWidths=[5.4 * cm, 3.2 * cm, 4.0 * cm, 4.6 * cm])
    dist_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.2),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(dist_table)

    # 8. Real Emotion Charts embedded via Matplotlib
    elements.append(Paragraph("Emotion Analytics Charts", styles["section"]))
    if stats["total_analyses"] > 0:
        bar_buf = _make_distribution_bar_png(
            stats["charts"]["frequency"],
            title="Emotion Frequency Across All Recorded Analyses",
            is_percent=False,
        )
        elements.append(RLImage(bar_buf, width=16.0 * cm, height=7.4 * cm, kind="proportional"))
        elements.append(Spacer(1, 8))
        trend_buf = _make_monthly_trend_png(stats["charts"]["monthly_activity"])
        elements.append(RLImage(trend_buf, width=16.0 * cm, height=6.6 * cm, kind="proportional"))
    else:
        elements.append(
            Paragraph(
                "No selfie analyses exist in MySQL for this user yet. Charts will populate "
                "automatically once real predictions are recorded.",
                styles["body"],
            )
        )

    # 6 & 7. Analysis History + Confidence Percentages
    elements.append(Paragraph("Analysis History", styles["section"]))
    if history_rows:
        hist_data = [["ID", "Date & Time", "Filename", "Expression", "Confidence"]]
        for r in history_rows:
            when = r["analyzed_at"].strftime("%Y-%m-%d %H:%M") if r.get("analyzed_at") else "—"
            conf = f"{float(r['confidence_score']) * 100:.2f}%" if r.get("confidence_score") is not None else "—"
            fname = str(r.get("original_filename") or "—")
            if len(fname) > 28:
                fname = fname[:25] + "..."
            hist_data.append(
                [f"#{r['id']}", when, fname, str(r.get("emotion_label") or "—"), conf]
            )
        hist_table = Table(hist_data, colWidths=[1.5 * cm, 3.6 * cm, 5.6 * cm, 3.3 * cm, 3.2 * cm], repeatRows=1)
        hist_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312e81")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.6),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(hist_table)
    else:
        elements.append(Paragraph("No previous selfie analysis records found in MySQL.", styles["body"]))

    elements.append(Spacer(1, 14))
    elements.append(
        Paragraph(
            "<b>Disclaimer:</b> All values and charts in this PDF are aggregated strictly from "
            "actual MySQL records belonging to the user. Facial-expression predictions reflect "
            "visual patterns learned from FER-2013 and are not guaranteed descriptions of a "
            "person's actual feelings, mental state, personality, or health condition.",
            styles["note"],
        )
    )

    doc.build(elements)
    return _record_report(
        user_id=user_id,
        analysis_id=None,
        report_type="full",
        report_filename=report_filename,
        relative_path=relative_path,
        file_size=report_path.stat().st_size,
    )


def list_reports_for_user(user_id: int) -> list[dict]:
    """List all generated individual & full PDF reports strictly owned by `user_id`."""
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                gr.id,
                gr.user_id,
                gr.analysis_id,
                gr.report_type,
                gr.report_filename,
                gr.relative_path,
                gr.file_size_bytes,
                gr.generated_at,
                sa.original_filename,
                sa.confidence_score,
                ec.display_label AS emotion_label
            FROM generated_reports gr
            LEFT JOIN selfie_analyses sa ON sa.id = gr.analysis_id
            LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE gr.user_id = %s
            ORDER BY gr.generated_at DESC, gr.id DESC
            """,
            (int(user_id),),
        )
        return cursor.fetchall() or []


def get_report_for_user(report_id: int, user_id: int) -> dict | None:
    """Fetch a single report record strictly verifying ownership by `user_id`."""
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                id,
                user_id,
                analysis_id,
                report_type,
                report_filename,
                relative_path,
                file_size_bytes,
                generated_at
            FROM generated_reports
            WHERE id = %s AND user_id = %s
            LIMIT 1
            """,
            (int(report_id), int(user_id)),
        )
        return cursor.fetchone()
