-- ==============================================================================
-- EMOTION-BASED SELFIE ANALYZER - MySQL Database Schema
-- Engine: InnoDB | Charset: utf8mb4
-- ==============================================================================
-- Usage:
--   mysql -u root -p < database/schema.sql
--   OR run: python -m database.init_db
-- ==============================================================================

CREATE DATABASE IF NOT EXISTS `emotion_selfie_analyzer`
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE `emotion_selfie_analyzer`;

-- ------------------------------------------------------------------------------
-- 1. Registered Users (Authentication & Profile)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `users` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `full_name` VARCHAR(120) NOT NULL,
    `username` VARCHAR(40) NOT NULL,
    `email` VARCHAR(254) NOT NULL,
    `password_hash` VARCHAR(255) NOT NULL,
    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `last_login_at` TIMESTAMP NULL DEFAULT NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_users_username` (`username`),
    UNIQUE KEY `uq_users_email` (`email`),
    KEY `idx_users_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------------------
-- 2. Password Reset Tokens (Hashed single-use tokens for Forgot Password)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `password_reset_tokens` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `user_id` BIGINT UNSIGNED NOT NULL,
    `token_hash` CHAR(64) NOT NULL COMMENT 'SHA-256 hex digest of reset token',
    `expires_at` DATETIME NOT NULL,
    `used_at` DATETIME NULL DEFAULT NULL,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_password_reset_token_hash` (`token_hash`),
    KEY `idx_password_reset_user_id` (`user_id`),
    CONSTRAINT `fk_password_reset_user`
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------------------
-- 3. Emotion class reference table (matches FER-2013 7 classes)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `emotion_classes` (
    `id` TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `name` VARCHAR(32) NOT NULL,
    `display_label` VARCHAR(32) NOT NULL,
    `description` VARCHAR(255) NULL,
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_emotion_classes_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------------------
-- 4. Selfie analysis records (scoped per user)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `selfie_analyses` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `user_id` BIGINT UNSIGNED NOT NULL,
    `original_filename` VARCHAR(255) NOT NULL,
    `stored_filename` VARCHAR(255) NOT NULL,
    `file_size_bytes` INT UNSIGNED NOT NULL,
    `mime_type` VARCHAR(64) NOT NULL,
    `image_width` SMALLINT UNSIGNED NULL,
    `image_height` SMALLINT UNSIGNED NULL,
    `face_detected` TINYINT(1) NOT NULL DEFAULT 0,
    `face_bbox_x` SMALLINT UNSIGNED NULL,
    `face_bbox_y` SMALLINT UNSIGNED NULL,
    `face_bbox_w` SMALLINT UNSIGNED NULL,
    `face_bbox_h` SMALLINT UNSIGNED NULL,
    `dominant_emotion_id` TINYINT UNSIGNED NULL,
    `confidence_score` DECIMAL(6, 5) NULL COMMENT 'Probability in [0.00000, 1.00000]',
    `model_version` VARCHAR(64) NULL,
    `inference_time_ms` INT UNSIGNED NULL,
    `context_tag` VARCHAR(32) NULL,
    `analyzed_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_selfie_analyses_stored_filename` (`stored_filename`),
    KEY `idx_selfie_analyses_user_analyzed` (`user_id`, `analyzed_at`),
    KEY `idx_selfie_analyses_dominant_emotion` (`dominant_emotion_id`),
    CONSTRAINT `fk_selfie_analyses_user`
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT `fk_selfie_analyses_dominant_emotion`
        FOREIGN KEY (`dominant_emotion_id`) REFERENCES `emotion_classes` (`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------------------
-- 5. Full per-class probability distribution (for Chart.js visualization)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `emotion_probabilities` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `analysis_id` BIGINT UNSIGNED NOT NULL,
    `emotion_id` TINYINT UNSIGNED NOT NULL,
    `probability` DECIMAL(6, 5) NOT NULL COMMENT 'Softmax score in [0.00000, 1.00000]',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_analysis_emotion` (`analysis_id`, `emotion_id`),
    KEY `idx_emotion_probabilities_emotion_id` (`emotion_id`),
    CONSTRAINT `fk_emotion_prob_analysis`
        FOREIGN KEY (`analysis_id`) REFERENCES `selfie_analyses` (`id`)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT `fk_emotion_prob_class`
        FOREIGN KEY (`emotion_id`) REFERENCES `emotion_classes` (`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------------------
-- 6. Generated ReportLab PDF reports (individual & full user summary reports)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `generated_reports` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `user_id` BIGINT UNSIGNED NOT NULL,
    `analysis_id` BIGINT UNSIGNED NULL,
    `report_type` ENUM('individual', 'full') NOT NULL DEFAULT 'individual',
    `report_filename` VARCHAR(255) NOT NULL,
    `relative_path` VARCHAR(512) NOT NULL,
    `file_size_bytes` INT UNSIGNED NOT NULL,
    `generated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_generated_reports_filename` (`report_filename`),
    KEY `idx_generated_reports_user_id` (`user_id`),
    KEY `idx_generated_reports_analysis_id` (`analysis_id`),
    CONSTRAINT `fk_generated_reports_user`
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT `fk_generated_reports_analysis`
        FOREIGN KEY (`analysis_id`) REFERENCES `selfie_analyses` (`id`)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------------------
-- 7. Model evaluation run log (stores real trained model metrics only)
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `model_runs` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
    `model_version` VARCHAR(64) NOT NULL,
    `architecture` VARCHAR(128) NOT NULL,
    `val_accuracy` DECIMAL(6, 5) NULL,
    `val_macro_f1` DECIMAL(6, 5) NULL,
    `test_accuracy` DECIMAL(6, 5) NULL,
    `test_macro_f1` DECIMAL(6, 5) NULL,
    `notes` TEXT NULL,
    `trained_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_model_runs_version` (`model_version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Reference emotion class rows (FER-2013 taxonomy; no fake users or predictions)
INSERT INTO `emotion_classes` (`name`, `display_label`, `description`) VALUES
    ('angry',    'Angry',    'Facial expression indicating anger or frustration'),
    ('disgust',  'Disgust',  'Facial expression indicating disgust or aversion'),
    ('fear',     'Fear',     'Facial expression indicating fear or apprehension'),
    ('happy',    'Happy',    'Facial expression indicating happiness or joy'),
    ('neutral',  'Neutral',  'Relaxed facial expression without strong emotion'),
    ('sad',      'Sad',      'Facial expression indicating sadness or distress'),
    ('surprise', 'Surprise', 'Facial expression indicating surprise or shock')
ON DUPLICATE KEY UPDATE
    `display_label` = VALUES(`display_label`),
    `description`   = VALUES(`description`);
