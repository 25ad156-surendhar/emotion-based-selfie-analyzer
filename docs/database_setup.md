# MySQL Database Setup Instructions

## Option A: Initialize via Python Script (Recommended)
1. Ensure MySQL Server is running locally.
2. Verify your `.env` credentials (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`).
3. Run:
   ```powershell
   python -m database.init_db
   ```

## Option B: Initialize via MySQL CLI / Workbench
```powershell
mysql -u root -p < database/schema.sql
```

## Schema Overview (11 Normalized InnoDB Tables + 2 Compatibility Views, `utf8mb4`)

| Table / View | Purpose |
| --- | --- |
| `users` | Registered accounts (`full_name`, unique `username`, unique `email`, salted `scrypt` `password_hash`, `is_active`, timestamps). |
| `password_reset_tokens` | Single-use SHA-256 hashed password reset tokens with expiry (`expires_at`, `used_at`). |
| `emotion_classes` | Reference rows for the 7 FER-2013 categories (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`). |
| `selfie_analyses` | Per-user selfie analysis records (`user_id` FK, `original_filename`, UUID `stored_filename`, bounding box, `dominant_emotion_id`, `confidence_score`, `context_tag`, `model_version`, `inference_time_ms`, `analyzed_at`). |
| `analysis_faces` | Multi-face group photo predictions & Grad-CAM metadata (`analysis_id` FK, `face_index`, bbox, probabilities JSON). |
| `emotion_probabilities` | Full 7-class softmax scores for every analysis (`analysis_id` FK, `emotion_id` FK, `probability`). |
| `generated_reports` | Metadata for generated ReportLab PDFs (`user_id` FK, nullable `analysis_id` FK, `report_type` `'individual'`/`'full'`, filename, path, size). |
| `assistant_messages` | Per-user Emotion AI Assistant conversation history (`user_id` FK, `role`, `emotion`, `message_text`, `created_at`). |
| `user_activity` | Audit log for registrations, logins, failed attempts, logouts, password resets, analyses, reports, and profile updates. |
| `model_runs` | Optional log table for storing verified trained model metrics. |
| `emotion_analysis` *(view)* | Non-destructive read view over `selfie_analyses` + `emotion_classes`. |
| `emotion_history` *(view)* | Non-destructive read view over `selfie_analyses` + `emotion_classes`. |
| `chatbot_conversations` | Paired-turn conversation history (`user_id` FK, nullable `analysis_id` FK, `detected_emotion`, `user_message`, `assistant_response`, `created_at`). |

> **Note**: If you created the database using an earlier version of `schema.sql`, recreate the schema cleanly so `users`, `password_reset_tokens`, `selfie_analyses.user_id`, and `generated_reports.user_id` / `report_type` exist.
