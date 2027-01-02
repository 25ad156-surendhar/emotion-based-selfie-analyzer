"""
User activity & login audit logging service.

Safely adds the `user_activity` table and non-destructive read-only SQL views
(`emotion_analysis`, `emotion_history`, `chatbot_conversations`) mirroring the
existing normalized tables (`selfie_analyses`, `emotion_classes`,
`assistant_messages`) without renaming, resetting, or deleting any user data.
"""

from __future__ import annotations

from flask import request

from backend.services.db import get_db_connection, get_db_cursor, is_postgres, is_sqlite

_schema_ready = False


def ensure_activity_schema_and_views() -> None:
    """Create `user_activity` table and compatibility views non-destructively."""
    global _schema_ready
    if _schema_ready:
        return

    with get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            if is_postgres():
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_activity (
                        id BIGSERIAL PRIMARY KEY,
                        user_id BIGINT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE SET NULL,
                        event_type VARCHAR(48) NOT NULL,
                        identifier_tried VARCHAR(254) NULL,
                        status VARCHAR(16) NOT NULL DEFAULT 'success',
                        details TEXT NULL,
                        ip_address VARCHAR(64) NULL,
                        user_agent VARCHAR(255) NULL,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_activity_user_time ON user_activity (user_id, created_at)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_activity_event_time ON user_activity (event_type, created_at)"
                )
                cursor.execute(
                    """
                    CREATE OR REPLACE VIEW emotion_analysis AS
                    SELECT
                        sa.id, sa.user_id, sa.original_filename, sa.stored_filename,
                        ec.name AS predicted_emotion, ec.display_label AS emotion_label,
                        sa.confidence_score, sa.face_detected, sa.context_tag,
                        sa.model_version, sa.inference_time_ms, sa.analyzed_at
                    FROM selfie_analyses sa
                    LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
                    """
                )
                cursor.execute(
                    """
                    CREATE OR REPLACE VIEW emotion_history AS
                    SELECT
                        sa.id, sa.user_id, ec.name AS emotion_name, ec.display_label AS emotion_label,
                        sa.confidence_score, sa.original_filename, sa.context_tag, sa.analyzed_at
                    FROM selfie_analyses sa
                    LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS assistant_messages (
                        id BIGSERIAL PRIMARY KEY,
                        user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
                        role VARCHAR(16) NOT NULL,
                        emotion VARCHAR(32) NULL,
                        emoji VARCHAR(16) NULL,
                        message_text TEXT NOT NULL,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chatbot_conversations (
                        id BIGSERIAL PRIMARY KEY,
                        user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
                        analysis_id BIGINT NULL REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE SET NULL,
                        detected_emotion VARCHAR(32) NULL,
                        user_message TEXT NOT NULL,
                        assistant_response TEXT NOT NULL,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            elif is_sqlite():
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_activity (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NULL,
                        event_type TEXT NOT NULL,
                        identifier_tried TEXT NULL,
                        status TEXT NOT NULL DEFAULT 'success',
                        details TEXT NULL,
                        ip_address TEXT NULL,
                        user_agent TEXT NULL,
                        created_at TEXT NOT NULL DEFAULT (datetime('now')),
                        FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE SET NULL
                    )
                    """
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_activity_user_time ON user_activity (user_id, created_at)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_activity_event_time ON user_activity (event_type, created_at)"
                )
                cursor.execute(
                    """
                    CREATE VIEW IF NOT EXISTS emotion_analysis AS
                    SELECT
                        sa.id, sa.user_id, sa.original_filename, sa.stored_filename,
                        ec.name AS predicted_emotion, ec.display_label AS emotion_label,
                        sa.confidence_score, sa.face_detected, sa.context_tag,
                        sa.model_version, sa.inference_time_ms, sa.analyzed_at
                    FROM selfie_analyses sa
                    LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
                    """
                )
                cursor.execute(
                    """
                    CREATE VIEW IF NOT EXISTS emotion_history AS
                    SELECT
                        sa.id, sa.user_id, ec.name AS emotion_name, ec.display_label AS emotion_label,
                        sa.confidence_score, sa.original_filename, sa.context_tag, sa.analyzed_at
                    FROM selfie_analyses sa
                    LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS assistant_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        role TEXT NOT NULL,
                        emotion TEXT,
                        emoji TEXT,
                        message_text TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT (datetime('now')),
                        FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE
                    )
                    """
                )
                # Migrate legacy read-only VIEW (never touches tables or user data)
                cursor.execute(
                    "SELECT type FROM sqlite_master WHERE name='chatbot_conversations'"
                )
                cc_row = cursor.fetchone()
                if cc_row and cc_row["type"] == "view":
                    cursor.execute("DROP VIEW chatbot_conversations")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chatbot_conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        analysis_id INTEGER NULL,
                        detected_emotion TEXT NULL,
                        user_message TEXT NOT NULL,
                        assistant_response TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT (datetime('now')),
                        FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
                        FOREIGN KEY (analysis_id) REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE SET NULL
                    )
                    """
                )
            else:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS `user_activity` (
                        `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        `user_id` BIGINT UNSIGNED NULL,
                        `event_type` VARCHAR(48) NOT NULL,
                        `identifier_tried` VARCHAR(254) NULL,
                        `status` VARCHAR(16) NOT NULL DEFAULT 'success',
                        `details` TEXT NULL,
                        `ip_address` VARCHAR(64) NULL,
                        `user_agent` VARCHAR(255) NULL,
                        `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (`id`),
                        KEY `idx_user_activity_user_time` (`user_id`, `created_at`),
                        KEY `idx_user_activity_event_time` (`event_type`, `created_at`),
                        CONSTRAINT `fk_user_activity_user`
                            FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
                            ON UPDATE CASCADE ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS `assistant_messages` (
                        `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        `user_id` BIGINT UNSIGNED NOT NULL,
                        `role` VARCHAR(16) NOT NULL,
                        `emotion` VARCHAR(32) NULL,
                        `emoji` VARCHAR(16) NULL,
                        `message_text` TEXT NOT NULL,
                        `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (`id`),
                        KEY `idx_assistant_messages_user` (`user_id`, `id`),
                        CONSTRAINT `fk_assistant_messages_user`
                            FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
                            ON UPDATE CASCADE ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
                cursor.execute(
                    """
                    CREATE OR REPLACE VIEW `emotion_analysis` AS
                    SELECT
                        sa.`id`, sa.`user_id`, sa.`original_filename`, sa.`stored_filename`,
                        ec.`name` AS `predicted_emotion`, ec.`display_label` AS `emotion_label`,
                        sa.`confidence_score`, sa.`face_detected`, sa.`context_tag`,
                        sa.`model_version`, sa.`inference_time_ms`, sa.`analyzed_at`
                    FROM `selfie_analyses` sa
                    LEFT JOIN `emotion_classes` ec ON ec.`id` = sa.`dominant_emotion_id`
                    """
                )
                cursor.execute(
                    """
                    CREATE OR REPLACE VIEW `emotion_history` AS
                    SELECT
                        sa.`id`, sa.`user_id`, ec.`name` AS `emotion_name`, ec.`display_label` AS `emotion_label`,
                        sa.`confidence_score`, sa.`original_filename`, sa.`context_tag`, sa.`analyzed_at`
                    FROM `selfie_analyses` sa
                    LEFT JOIN `emotion_classes` ec ON ec.`id` = sa.`dominant_emotion_id`
                    """
                )
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS `chatbot_conversations` (
                        `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        `user_id` BIGINT UNSIGNED NOT NULL,
                        `analysis_id` BIGINT UNSIGNED NULL,
                        `detected_emotion` VARCHAR(32) NULL,
                        `user_message` TEXT NOT NULL,
                        `assistant_response` TEXT NOT NULL,
                        `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (`id`),
                        KEY `idx_chatbot_conv_user_time` (`user_id`, `created_at`),
                        CONSTRAINT `fk_chatbot_conv_user`
                            FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
                            ON UPDATE CASCADE ON DELETE CASCADE,
                        CONSTRAINT `fk_chatbot_conv_analysis`
                            FOREIGN KEY (`analysis_id`) REFERENCES `selfie_analyses` (`id`)
                            ON UPDATE CASCADE ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            conn.commit()
            _schema_ready = True
        finally:
            cursor.close()


def _client_meta() -> tuple[str | None, str | None]:
    try:
        fwd = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        ip = (fwd or request.remote_addr or "")[:64] or None
        ua = (request.headers.get("User-Agent") or "")[:255] or None
        return ip, ua
    except RuntimeError:
        return None, None


def log_user_activity(
    event_type: str,
    user_id: int | None = None,
    status: str = "success",
    details: str | None = None,
    identifier_tried: str | None = None,
) -> None:
    """Record an auditable event in `user_activity` without disrupting caller flows."""
    try:
        ensure_activity_schema_and_views()
        ip_address, user_agent = _client_meta()
        with get_db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO user_activity
                    (user_id, event_type, identifier_tried, status, details, ip_address, user_agent)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    int(user_id) if user_id is not None else None,
                    str(event_type)[:48],
                    (identifier_tried or "").strip()[:254] or None,
                    str(status)[:16],
                    (details or "").strip()[:500] or None,
                    ip_address,
                    user_agent,
                ),
            )
    except Exception:
        # Logging must never block authentication or core workflows
        return


def get_user_activity_logs(user_id: int, limit: int = 60) -> list[dict]:
    """Fetch recent activity events belonging strictly to `user_id`."""
    ensure_activity_schema_and_views()
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT id, event_type, status, details, ip_address, user_agent, created_at
            FROM user_activity
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT %s
            """,
            (int(user_id), int(limit)),
        )
        return cursor.fetchall() or []


def get_all_login_activity(limit: int = 100) -> list[dict]:
    """Admin-only view of login, register, logout, and failed login events across the site."""
    ensure_activity_schema_and_views()
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                ua.id,
                ua.user_id,
                u.full_name,
                u.username,
                u.email,
                ua.event_type,
                ua.identifier_tried,
                ua.status,
                ua.details,
                ua.ip_address,
                ua.user_agent,
                ua.created_at
            FROM user_activity ua
            LEFT JOIN users u ON u.id = ua.user_id
            WHERE ua.event_type IN ('register', 'login_success', 'login_failed', 'logout', 'password_reset')
            ORDER BY ua.id DESC
            LIMIT %s
            """,
            (int(limit),),
        )
        return cursor.fetchall() or []


def get_registered_users_summary() -> list[dict]:
    """Admin-only summary of all registered accounts and their real login & analysis counts."""
    ensure_activity_schema_and_views()
    with get_db_cursor(dictionary=True) as cursor:
        cursor.execute(
            """
            SELECT
                u.id,
                u.full_name,
                u.username,
                u.email,
                u.is_active,
                u.created_at,
                u.last_login_at,
                (SELECT COUNT(*) FROM selfie_analyses sa WHERE sa.user_id = u.id) AS total_analyses,
                (SELECT COUNT(*) FROM user_activity ua WHERE ua.user_id = u.id AND ua.event_type = 'login_success') AS login_count
            FROM users u
            ORDER BY COALESCE(u.last_login_at, u.created_at) DESC
            """
        )
        return cursor.fetchall() or []
