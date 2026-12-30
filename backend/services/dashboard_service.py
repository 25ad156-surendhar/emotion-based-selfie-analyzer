"""
Real MySQL analytics service powering Dashboard KPIs, Emotion Analytics,
all charts (daily, weekly, monthly, distribution, frequency), and PDF reports.

Strict guarantees:
  - Every query is parameterized and strictly scoped to `user_id`.
  - Zero fake counts, fake dates, or placeholder predictions.
"""

from __future__ import annotations

from datetime import date, timedelta

from backend.services.db import get_db_cursor, is_postgres, is_sqlite

ALL_CLASSES = [
    ("angry", "Angry"),
    ("disgust", "Disgust"),
    ("fear", "Fear"),
    ("happy", "Happy"),
    ("neutral", "Neutral"),
    ("sad", "Sad"),
    ("surprise", "Surprise"),
]


def _last_12_months(today: date) -> list[tuple[str, str]]:
    """Return ordered list of `(YYYY-MM, Mon YY)` tuples for the last 12 months."""
    year = today.year
    month = today.month
    months = []
    for _ in range(12):
        key = f"{year:04d}-{month:02d}"
        label = date(year, month, 1).strftime("%b %y")
        months.append((key, label))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    months.reverse()
    return months


def empty_dashboard_payload() -> dict:
    today = date.today()
    last_30 = [
        {"date": (today - timedelta(days=i)).isoformat(), "label": (today - timedelta(days=i)).strftime("%b %d"), "count": 0}
        for i in range(29, -1, -1)
    ]
    last_7 = [
        {"date": (today - timedelta(days=i)).isoformat(), "label": (today - timedelta(days=i)).strftime("%a"), "count": 0}
        for i in range(6, -1, -1)
    ]
    last_12 = [{"month": k, "label": lbl, "count": 0} for k, lbl in _last_12_months(today)]

    return {
        "total_analyses": 0,
        "happy_count": 0,
        "sad_count": 0,
        "angry_count": 0,
        "top_emotion": None,
        "least_emotion": None,
        "latest_analysis": None,
        "emotion_stats": [
            {
                "name": slug,
                "display_label": label,
                "count": 0,
                "percentage": 0.0,
                "avg_confidence_percent": None,
            }
            for slug, label in ALL_CLASSES
        ],
        "charts": {
            "distribution": [],
            "frequency": [
                {"name": slug, "display_label": label, "count": 0, "percentage": 0.0}
                for slug, label in ALL_CLASSES
            ],
            "over_time": last_30,
            "weekly_activity": last_7,
            "monthly_activity": last_12,
        },
        "summary": {
            "avg_confidence_percent": None,
            "peak_day": None,
            "first_analysis_at": None,
            "active_days_last_30": 0,
            "analyses_last_7_days": 0,
            "analyses_last_12_months": 0,
        },
    }


def get_user_dashboard_stats(user_id: int) -> dict:
    """Compute all KPI cards and daily/weekly/monthly/distribution chart data."""
    uid = int(user_id)
    today = date.today()
    start_30 = today - timedelta(days=29)
    months_meta = _last_12_months(today)
    first_month_str = f"{months_meta[0][0]}-01"

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_count,
                AVG(confidence_score) AS avg_confidence,
                MIN(analyzed_at) AS first_analysis_at
            FROM selfie_analyses
            WHERE user_id = %s
            """,
            (uid,),
        )
        totals_row = cursor.fetchone() or {}
        total_analyses = int(totals_row.get("total_count") or 0)
        avg_conf_raw = totals_row.get("avg_confidence")
        avg_conf_pct = round(float(avg_conf_raw) * 100.0, 2) if avg_conf_raw is not None else None
        first_analysis_at = totals_row.get("first_analysis_at")

        cursor.execute(
            """
            SELECT
                ec.name,
                ec.display_label,
                COUNT(sa.id) AS analysis_count,
                AVG(sa.confidence_score) AS avg_confidence
            FROM emotion_classes ec
            LEFT JOIN selfie_analyses sa
                ON sa.dominant_emotion_id = ec.id AND sa.user_id = %s
            GROUP BY ec.id, ec.name, ec.display_label
            ORDER BY ec.display_label ASC
            """,
            (uid,),
        )
        class_rows = cursor.fetchall() or []

        cursor.execute(
            """
            SELECT ec.name, ec.display_label, COUNT(*) AS occurrence_count
            FROM selfie_analyses sa
            INNER JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE sa.user_id = %s
            GROUP BY ec.id, ec.name, ec.display_label
            ORDER BY occurrence_count DESC, ec.display_label ASC
            LIMIT 1
            """,
            (uid,),
        )
        top_emotion = cursor.fetchone()

        cursor.execute(
            """
            SELECT ec.name, ec.display_label, COUNT(*) AS occurrence_count
            FROM selfie_analyses sa
            INNER JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE sa.user_id = %s
            GROUP BY ec.id, ec.name, ec.display_label
            ORDER BY occurrence_count ASC, ec.display_label ASC
            LIMIT 1
            """,
            (uid,),
        )
        least_emotion = cursor.fetchone()

        cursor.execute(
            """
            SELECT
                sa.id,
                sa.original_filename,
                sa.confidence_score,
                sa.analyzed_at,
                sa.face_detected,
                ec.name AS emotion_name,
                ec.display_label AS emotion_label
            FROM selfie_analyses sa
            LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE sa.user_id = %s
            ORDER BY sa.analyzed_at DESC, sa.id DESC
            LIMIT 1
            """,
            (uid,),
        )
        latest_analysis = cursor.fetchone()

        cursor.execute(
            """
            SELECT DATE(analyzed_at) AS analysis_day, COUNT(*) AS day_count
            FROM selfie_analyses
            WHERE user_id = %s AND DATE(analyzed_at) >= %s
            GROUP BY DATE(analyzed_at)
            ORDER BY analysis_day ASC
            """,
            (uid, start_30),
        )
        daily_rows = cursor.fetchall() or []

        if is_postgres():
            ym_expr = "TO_CHAR(analyzed_at, 'YYYY-MM')"
        elif is_sqlite():
            ym_expr = "strftime('%Y-%m', analyzed_at)"
        else:
            ym_expr = "DATE_FORMAT(analyzed_at, '%Y-%m')"
        cursor.execute(
            f"""
            SELECT {ym_expr} AS ym, COUNT(*) AS month_count
            FROM selfie_analyses
            WHERE user_id = %s AND DATE(analyzed_at) >= %s
            GROUP BY ym
            ORDER BY ym ASC
            """,
            (uid, first_month_str),
        )
        monthly_rows = cursor.fetchall() or []

        cursor.execute(
            """
            SELECT DATE(analyzed_at) AS analysis_day, COUNT(*) AS day_count
            FROM selfie_analyses
            WHERE user_id = %s
            GROUP BY DATE(analyzed_at)
            ORDER BY day_count DESC, analysis_day DESC
            LIMIT 1
            """,
            (uid,),
        )
        peak_day_row = cursor.fetchone()

    counts_by_name: dict[str, int] = {}
    emotion_stats = []
    distribution = []
    frequency = []

    for row in class_rows:
        slug = row["name"].lower()
        count = int(row["analysis_count"])
        pct = round((count / total_analyses) * 100.0, 1) if total_analyses > 0 else 0.0
        avg_c = (
            round(float(row["avg_confidence"]) * 100.0, 2)
            if row.get("avg_confidence") is not None
            else None
        )
        counts_by_name[slug] = count
        emotion_stats.append(
            {
                "name": slug,
                "display_label": row["display_label"],
                "count": count,
                "percentage": pct,
                "avg_confidence_percent": avg_c,
            }
        )
        frequency.append(
            {
                "name": slug,
                "display_label": row["display_label"],
                "count": count,
                "percentage": pct,
            }
        )
        if count > 0:
            distribution.append(
                {
                    "name": slug,
                    "display_label": row["display_label"],
                    "count": count,
                    "percentage": pct,
                }
            )

    daily_map: dict[str, int] = {}
    for row in daily_rows:
        d = row["analysis_day"]
        iso = d.isoformat() if hasattr(d, "isoformat") else str(d)
        daily_map[iso] = int(row["day_count"])

    over_time = []
    active_days_30 = 0
    for i in range(29, -1, -1):
        day_obj = today - timedelta(days=i)
        iso = day_obj.isoformat()
        c = daily_map.get(iso, 0)
        if c > 0:
            active_days_30 += 1
        over_time.append({"date": iso, "label": day_obj.strftime("%b %d"), "count": c})

    weekly_activity = []
    analyses_7 = 0
    for i in range(6, -1, -1):
        day_obj = today - timedelta(days=i)
        iso = day_obj.isoformat()
        c = daily_map.get(iso, 0)
        analyses_7 += c
        weekly_activity.append({"date": iso, "label": day_obj.strftime("%a"), "count": c})

    monthly_map = {str(r["ym"]): int(r["month_count"]) for r in monthly_rows}
    monthly_activity = []
    analyses_12m = 0
    for key, label in months_meta:
        c = monthly_map.get(key, 0)
        analyses_12m += c
        monthly_activity.append({"month": key, "label": label, "count": c})

    peak_day = None
    if peak_day_row and peak_day_row.get("analysis_day"):
        pd = peak_day_row["analysis_day"]
        peak_day = {
            "date": pd.isoformat() if hasattr(pd, "isoformat") else str(pd),
            "count": int(peak_day_row["day_count"]),
        }

    return {
        "total_analyses": total_analyses,
        "happy_count": counts_by_name.get("happy", 0),
        "sad_count": counts_by_name.get("sad", 0),
        "angry_count": counts_by_name.get("angry", 0),
        "top_emotion": top_emotion,
        "least_emotion": least_emotion,
        "latest_analysis": latest_analysis,
        "emotion_stats": emotion_stats,
        "charts": {
            "distribution": distribution,
            "frequency": frequency,
            "over_time": over_time,
            "weekly_activity": weekly_activity,
            "monthly_activity": monthly_activity,
        },
        "summary": {
            "avg_confidence_percent": avg_conf_pct,
            "peak_day": peak_day,
            "first_analysis_at": first_analysis_at,
            "active_days_last_30": active_days_30,
            "analyses_last_7_days": analyses_7,
            "analyses_last_12_months": analyses_12m,
        },
    }


def get_filtered_history(
    user_id: int,
    emotion_filter: str = "",
    date_filter: str = "",
    search_query: str = "",
    limit: int = 200,
) -> list[dict]:
    """
    Return filtered real analysis history strictly owned by `user_id`.
    Supports filtering by emotion category, exact date (YYYY-MM-DD), and
    keyword search across filename, predicted expression, or analysis ID.
    """
    uid = int(user_id)
    clauses = ["sa.user_id = %s"]
    params: list = [uid]

    if emotion_filter:
        clauses.append("LOWER(ec.name) = %s")
        params.append(emotion_filter.strip().lower())

    if date_filter:
        clauses.append("DATE(sa.analyzed_at) = %s")
        params.append(date_filter.strip())

    if search_query:
        like_term = f"%{search_query.strip().lower()}%"
        id_cast = "CAST(sa.id AS TEXT)" if (is_sqlite() or is_postgres()) else "CAST(sa.id AS CHAR)"
        clauses.append(
            f"(LOWER(sa.original_filename) LIKE %s OR LOWER(COALESCE(ec.display_label, '')) LIKE %s "
            f"OR LOWER(COALESCE(sa.context_tag, '')) LIKE %s OR {id_cast} = %s)"
        )
        params.extend([like_term, like_term, like_term, search_query.strip().lstrip("#")])

    where_sql = " AND ".join(clauses)
    params.append(int(limit))

    from backend.services.analysis_service import ensure_feature_schema
    ensure_feature_schema()

    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            f"""
            SELECT
                sa.id,
                sa.original_filename,
                sa.stored_filename,
                sa.confidence_score,
                sa.model_version,
                sa.inference_time_ms,
                sa.context_tag,
                sa.analyzed_at,
                ec.name AS emotion_name,
                ec.display_label AS emotion_label,
                (SELECT COUNT(*) FROM analysis_faces af WHERE af.analysis_id = sa.id) AS face_count
            FROM selfie_analyses sa
            LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
            WHERE {where_sql}
            ORDER BY sa.analyzed_at DESC, sa.id DESC
            LIMIT %s
            """,
            tuple(params),
        )
        return cursor.fetchall() or []
