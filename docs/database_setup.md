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

## Schema Overview (7 Normalized Tables, InnoDB, `utf8mb4`)

| Table | Purpose |
| --- | --- |
| `users` | Registered accounts (`full_name`, unique `username`, unique `email`, salted `scrypt` `password_hash`, `is_active`, timestamps). |
| `password_reset_tokens` | Single-use SHA-256 hashed password reset tokens with expiry (`expires_at`, `used_at`). |
| `emotion_classes` | Reference rows for the 7 FER-2013 categories (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`). |
| `selfie_analyses` | Per-user selfie analysis records (`user_id` FK, `original_filename`, UUID `stored_filename`, bounding box, `dominant_emotion_id`, `confidence_score`, `model_version`, `inference_time_ms`, `analyzed_at`). |
| `emotion_probabilities` | Full 7-class softmax scores for every analysis (`analysis_id` FK, `emotion_id` FK, `probability`). |
| `generated_reports` | Metadata for generated ReportLab PDFs (`user_id` FK, nullable `analysis_id` FK, `report_type` `'individual'`/`'full'`, filename, path, size). |
| `model_runs` | Optional log table for storing verified trained model metrics. |

> **Note**: If you created the database using an earlier version of `schema.sql`, recreate the schema cleanly so `users`, `password_reset_tokens`, `selfie_analyses.user_id`, and `generated_reports.user_id` / `report_type` exist.
