-- ==============================================================================
-- EMOTION-BASED SELFIE ANALYZER - Neon PostgreSQL Schema
-- 1:1 mirror of schema_sqlite.sql / schema.sql (runs automatically on boot)
-- ==============================================================================

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    username VARCHAR(40) NOT NULL UNIQUE,
    email VARCHAR(254) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    is_active SMALLINT NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMP NULL DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    token_hash CHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    used_at TIMESTAMP NULL DEFAULT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS emotion_classes (
    id SERIAL PRIMARY KEY,
    name VARCHAR(32) NOT NULL UNIQUE,
    display_label VARCHAR(32) NOT NULL,
    description VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS selfie_analyses (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL UNIQUE,
    file_size_bytes INTEGER NOT NULL,
    mime_type VARCHAR(64) NOT NULL,
    image_width INTEGER NULL,
    image_height INTEGER NULL,
    face_detected SMALLINT NOT NULL DEFAULT 0,
    face_bbox_x INTEGER NULL,
    face_bbox_y INTEGER NULL,
    face_bbox_w INTEGER NULL,
    face_bbox_h INTEGER NULL,
    dominant_emotion_id INTEGER NULL REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE SET NULL,
    confidence_score DOUBLE PRECISION NULL,
    model_version VARCHAR(64) NULL,
    inference_time_ms INTEGER NULL,
    context_tag VARCHAR(32) NULL,
    analyzed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_selfie_analyses_user_analyzed
    ON selfie_analyses (user_id, analyzed_at);

CREATE TABLE IF NOT EXISTS analysis_faces (
    id BIGSERIAL PRIMARY KEY,
    analysis_id BIGINT NOT NULL REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
    face_index SMALLINT NOT NULL,
    face_bbox_x INTEGER NULL,
    face_bbox_y INTEGER NULL,
    face_bbox_w INTEGER NULL,
    face_bbox_h INTEGER NULL,
    dominant_emotion_id INTEGER NULL REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE SET NULL,
    confidence_score DOUBLE PRECISION NULL,
    probabilities_json TEXT NULL,
    face_filename VARCHAR(255) NULL,
    gradcam_filename VARCHAR(255) NULL,
    UNIQUE (analysis_id, face_index)
);

CREATE TABLE IF NOT EXISTS emotion_probabilities (
    id BIGSERIAL PRIMARY KEY,
    analysis_id BIGINT NOT NULL REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
    emotion_id INTEGER NOT NULL REFERENCES emotion_classes (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    probability DOUBLE PRECISION NOT NULL,
    UNIQUE (analysis_id, emotion_id)
);

CREATE TABLE IF NOT EXISTS generated_reports (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    analysis_id BIGINT NULL REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE CASCADE,
    report_type VARCHAR(16) NOT NULL DEFAULT 'individual' CHECK (report_type IN ('individual', 'full')),
    report_filename VARCHAR(255) NOT NULL UNIQUE,
    relative_path VARCHAR(512) NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    generated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS model_runs (
    id SERIAL PRIMARY KEY,
    model_version VARCHAR(64) NOT NULL UNIQUE,
    architecture VARCHAR(128) NOT NULL,
    val_accuracy DOUBLE PRECISION NULL,
    val_macro_f1 DOUBLE PRECISION NULL,
    test_accuracy DOUBLE PRECISION NULL,
    test_macro_f1 DOUBLE PRECISION NULL,
    notes TEXT NULL,
    trained_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS assistant_messages (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    role VARCHAR(16) NOT NULL,
    emotion VARCHAR(32) NULL,
    emoji VARCHAR(16) NULL,
    message_text TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_assistant_messages_user
    ON assistant_messages (user_id, id);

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
);

CREATE INDEX IF NOT EXISTS idx_user_activity_user_time
    ON user_activity (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_user_activity_event_time
    ON user_activity (event_type, created_at);

CREATE OR REPLACE VIEW emotion_analysis AS
SELECT
    sa.id, sa.user_id, sa.original_filename, sa.stored_filename,
    ec.name AS predicted_emotion, ec.display_label AS emotion_label,
    sa.confidence_score, sa.face_detected, sa.context_tag,
    sa.model_version, sa.inference_time_ms, sa.analyzed_at
FROM selfie_analyses sa
LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id;

CREATE OR REPLACE VIEW emotion_history AS
SELECT
    sa.id, sa.user_id, ec.name AS emotion_name, ec.display_label AS emotion_label,
    sa.confidence_score, sa.original_filename, sa.context_tag, sa.analyzed_at
FROM selfie_analyses sa
LEFT JOIN emotion_classes ec ON ec.id = sa.dominant_emotion_id;

CREATE TABLE IF NOT EXISTS chatbot_conversations (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
    analysis_id BIGINT NULL REFERENCES selfie_analyses (id) ON UPDATE CASCADE ON DELETE SET NULL,
    detected_emotion VARCHAR(32) NULL,
    user_message TEXT NOT NULL,
    assistant_response TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO emotion_classes (name, display_label, description) VALUES
    ('angry',    'Angry',    'Facial expression indicating anger or frustration'),
    ('disgust',  'Disgust',  'Facial expression indicating disgust or aversion'),
    ('fear',     'Fear',     'Facial expression indicating fear or apprehension'),
    ('happy',    'Happy',    'Facial expression indicating happiness or joy'),
    ('neutral',  'Neutral',  'Relaxed facial expression without strong emotion'),
    ('sad',      'Sad',      'Facial expression indicating sadness or distress'),
    ('surprise', 'Surprise', 'Facial expression indicating surprise or shock')
ON CONFLICT (name) DO UPDATE SET
    display_label = EXCLUDED.display_label,
    description   = EXCLUDED.description;
