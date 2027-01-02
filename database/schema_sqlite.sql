-- ==============================================================================
-- EMOTION-BASED SELFIE ANALYZER - Local SQLite Schema (1:1 mirror of schema.sql)
-- Used when DB_ENGINE=sqlite in `.env`.
-- ==============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_login_at TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used_at TEXT DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS emotion_classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    display_label TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS selfie_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    file_size_bytes INTEGER NOT NULL,
    mime_type TEXT NOT NULL,
    image_width INTEGER,
    image_height INTEGER,
    face_detected INTEGER NOT NULL DEFAULT 0,
    face_bbox_x INTEGER,
    face_bbox_y INTEGER,
    face_bbox_w INTEGER,
    face_bbox_h INTEGER,
    dominant_emotion_id INTEGER,
    confidence_score REAL,
    model_version TEXT,
    inference_time_ms INTEGER,
    context_tag TEXT DEFAULT NULL,
    analyzed_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (dominant_emotion_id) REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS analysis_faces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL,
    face_index INTEGER NOT NULL,
    face_bbox_x INTEGER,
    face_bbox_y INTEGER,
    face_bbox_w INTEGER,
    face_bbox_h INTEGER,
    dominant_emotion_id INTEGER,
    confidence_score REAL,
    probabilities_json TEXT,
    face_filename TEXT,
    gradcam_filename TEXT,
    UNIQUE (analysis_id, face_index),
    FOREIGN KEY (analysis_id) REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (dominant_emotion_id) REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS emotion_probabilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id INTEGER NOT NULL,
    emotion_id INTEGER NOT NULL,
    probability REAL NOT NULL,
    UNIQUE (analysis_id, emotion_id),
    FOREIGN KEY (analysis_id) REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (emotion_id) REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS generated_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    analysis_id INTEGER,
    report_type TEXT NOT NULL DEFAULT 'individual' CHECK (report_type IN ('individual', 'full')),
    report_filename TEXT NOT NULL UNIQUE,
    relative_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    generated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (analysis_id) REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS model_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_version TEXT NOT NULL UNIQUE,
    architecture TEXT NOT NULL,
    val_accuracy REAL,
    val_macro_f1 REAL,
    test_accuracy REAL,
    test_macro_f1 REAL,
    notes TEXT,
    trained_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS assistant_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    emotion TEXT,
    emoji TEXT,
    message_text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE
);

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
);

CREATE INDEX IF NOT EXISTS idx_user_activity_user_time ON user_activity (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_user_activity_event_time ON user_activity (event_type, created_at);

CREATE VIEW IF NOT EXISTS emotion_analysis AS
SELECT
    sa.id, sa.user_id, sa.original_filename, sa.stored_filename,
    ec.name AS predicted_emotion, ec.display_label AS emotion_label,
    sa.confidence_score, sa.face_detected, sa.context_tag,
    sa.model_version, sa.inference_time_ms, sa.analyzed_at
FROM selfie_analyses sa
LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id;

CREATE VIEW IF NOT EXISTS emotion_history AS
SELECT
    sa.id, sa.user_id, ec.name AS emotion_name, ec.display_label AS emotion_label,
    sa.confidence_score, sa.original_filename, sa.context_tag, sa.analyzed_at
FROM selfie_analyses sa
LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id;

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
);

INSERT OR IGNORE INTO emotion_classes (name, display_label, description) VALUES
    ('angry',    'Angry',    'Facial expression indicating anger or frustration'),
    ('disgust',  'Disgust',  'Facial expression indicating disgust or aversion'),
    ('fear',     'Fear',     'Facial expression indicating fear or apprehension'),
    ('happy',    'Happy',    'Facial expression indicating happiness or joy'),
    ('neutral',  'Neutral',  'Relaxed facial expression without strong emotion'),
    ('sad',      'Sad',      'Facial expression indicating sadness or distress'),
    ('surprise', 'Surprise', 'Facial expression indicating surprise or shock');
