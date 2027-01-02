# Emotion-Based Selfie Analyzer

A full-stack cinematic AI web application built with **Python**, **Flask**, **TensorFlow/Keras**, **OpenCV (YuNet)**, **MySQL / SQLite**, **ReportLab**, **Matplotlib**, **HTML5**, **CSS3**, and **Vanilla JavaScript**.

> **Integrity Guarantee**: Zero fake predictions, zero fabricated accuracy metrics, zero hardcoded user accounts, and zero sample dashboard data. All KPIs, charts, assistant messages, audit logs, and PDFs read strictly from real database records and real trained model outputs.

---

## Complete Feature List

1. **Dark Navy Glassmorphism Cinematic UI** (`cinematic.css`, `motion.js`) — Midnight navy/black backdrop, electric purple & cyan-blue gradients, frosted glass cards, smooth view transitions, floating hero badges, scroll reveals, reduced-motion & print support.
2. **Landing Page (`/`)** — Project introduction, animated scanner hero, **Start Analysing** button, **How It Works**, **Features**, **AI Emotional Support Assistant** showcase, Login & Register links.
3. **Secure Authentication (`/register`, `/login`, `/logout`, `/forgot-password`, `/reset-password/<token>`)** — Salted `scrypt` password hashing, duplicate username/email prevention, `HttpOnly`/`SameSite=Lax` sessions, constant-time CSRF checks, `Cache-Control: private, no-store`, open-redirect guard, and single-use SHA-256 hashed password reset tokens.
4. **Live Selfie Upload & Webcam Capture (`/analyze`)** — JPG/JPEG/PNG format & size checks, drag-and-drop preview, mirrored live webcam capture, **cinematic face-scanning animation overlay** with live stage progress and elapsed timer, and multi-face group photo detection (up to 8 faces).
5. **Real 7-Emotion AI Detection & Explainability (`/results/<id>`)** — OpenCV YuNet face detection, `48×48` grayscale preprocessing, TensorFlow/Keras CNN (`emotion_cnn_best.keras`) prediction across **Happy, Sad, Angry, Fear, Surprise, Disgust, Neutral**, single-pass **Grad-CAM** heatmap overlay, animated decimal confidence count-up, 7-class probability bar chart & table, **Personalized Suggestions**, and scientific interpretation disclaimer.
6. **Premium Dashboard (`/dashboard`)** — Profile pill, quick actions (**Quick Selfie Analysis**, **Live Camera**, **AI Assistant**), **Daily Positive Motivation** card (non-repeating quote cycler), 6 live KPI cards, clickable **7-expression live count strip**, 4 interactive Canvas charts, and **Recent Analysis History** table.
7. **Emotion Analytics (`/analytics`)** — Total count, most/least frequent expression, avg. confidence, 5 interactive charts (**Emotion Distribution Doughnut**, **Emotion Frequency Bar**, **Analysis Activity Line**, **Weekly Bar**, **Monthly Bar**) with automatic **zero-dependency offline HTML5 Canvas fallback**.
8. **Analysis History (`/history`) & Side-by-Side Comparison (`/compare`)** — Selfie thumbnails, filters by emotion/date/search, View Details, Delete with confirmation + disk cleanup, and grouped comparison chart with clear non-diagnostic interpretation note.
9. **AI Emotional Support Assistant (`/assistant`, `/api/assistant/chat`, `/api/assistant/history`, `/api/assistant/clear-history`)** — Emotion-aware non-assuming openings linked directly from `?from_analysis=<id>`, multi-turn context awareness (e.g., exam failure → study recovery plan), all 7 emotion playbooks, situation-based support, safety crisis helpline override, User/AI avatars, typing indicator, **Latest Expression** card, floating AI Assistant button, and paired-turn `chatbot_conversations` persistence. Runs fully locally in **Built-In Mode** (upgrades to Gemini AI only when `GEMINI_API_KEY` is configured).
10. **Wellness Studio (`/wellness`, `/api/wellness/music`, `/api/wellness/motivation`)** — Interactive **4-4-6 animated breathing exercise** with Start/Stop/timer/cycle counter, **offline emotion-based music recommendations**, and **personalized suggestions**.
11. **ReportLab PDF Reports (`/reports`)** — Individual analysis PDF (annotated face, 7-class chart & table, **Previous Analysis Summary**, **Supportive Suggestions**) and full summary PDF (9 sections + embedded Matplotlib charts), ownership-protected download.
12. **User Profile & Data Management (`/profile`, `/profile/export-data`)** — View/edit profile, change password, quick links to analysis/chat/activity history, **Export My Data (JSON)** (no `password_hash`), and clear chatbot history.
13. **Login & Activity Audit Log (`/activity`)** — Tracks registrations, logins, failed attempts, logouts, password resets, analyses, deletions, reports, and chat events. Set `ADMIN_USERNAMES` / `ADMIN_EMAILS` in `.env` to unlock the **Admin Website Login Audit** view of all registered users and sign-ins.

---

## Folder Structure

```text
Emotion based selfie analyzer/
├── app.py                        # Root Flask entrypoint
├── config.py                     # Centralized config (.env, DB, ML, admin settings)
├── requirements.txt              # Python dependencies
├── .env / .env.example           # Local environment variables (never commit .env)
├── fix_mysql.bat                 # Windows helper to reset MySQL root access if needed
├── start_mobile.bat              # LAN Wi-Fi startup helper
│
├── backend/
│   ├── __init__.py               # Flask app factory, security headers, blueprints
│   ├── routes/                   # main, auth, dashboard, analyzer, assistant, activity, wellness
│   ├── services/                 # db, auth, dashboard, image, analysis, assistant, activity, wellness, report, llm_client
│   └── utils/                    # security.py, validators.py
│
├── frontend/
│   ├── templates/                # 19 Jinja2 HTML5 templates & partials
│   └── static/
│       ├── css/                  # styles.css + cinematic.css (Dark Navy Glass theme)
│       ├── js/                   # app, motion, analyzer, charts, analytics_charts, assistant, compare_chart, wellness, share
│       └── images/               # icons.svg (37 icons), hero-visual.svg, PWA icons
│
├── ml/                           # model, train, evaluate, predict, gradcam, preprocessing, data_loader, class_imbalance, create_splits, inspect_dataset
│   └── evaluation/               # Real training curves, confusion matrix & report
├── dataset/                      # FER-2013 train/ (28,709), test/ (7,178), splits/, inspection/
├── models/                       # emotion_cnn_best.keras, face_detection_yunet_2023mar.onnx, class_indices.json, model_metadata.json
├── database/                     # schema.sql (MySQL), schema_sqlite.sql, schema_postgres.sql, init_db.py, app.db
├── uploads/                      # Private user selfies, bbox, 48x48 crops, Grad-CAM maps
├── reports/                      # Private generated PDF reports
├── tests/                        # test_core.py (22 unit & security tests)
└── docs/                         # Installation, DB setup, architecture, dataset & testing report
```

---

## Dataset & Model Info

- **Dataset**: FER-2013 (`35,887` images — `train/`: `28,709`, `test/`: `7,178`) across 7 classes: `angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`.
- **Trained Model**: `models/emotion_cnn_best.keras` (`fer2013_cnn_20261228_125339`, 4-block CNN + GAP, `1,242,919` params, input `(48, 48, 1)` normalized float32).
- **Saved Evaluation**: Val accuracy **60.53%**, Test accuracy **60.11%**, Macro F1 **55.65%**, Weighted F1 **59.58%**.
- **Retraining (optional)**:
  ```powershell
  .\.venv\Scripts\python.exe -m ml.inspect_dataset
  .\.venv\Scripts\python.exe -m ml.create_splits --val-ratio 0.15 --seed 42 --weight-strategy balanced
  .\.venv\Scripts\python.exe -m ml.train --epochs 50 --batch-size 64 --weight-strategy balanced
  ```

---

## Database Setup (MySQL & SQLite)

See [docs/database_setup.md](docs/database_setup.md) for all 10 normalized tables and 2 compatibility views.

- **Local SQLite (active out-of-the-box)**: `DB_ENGINE=sqlite` pointing to `database/app.db`.
- **Switching to MySQL 8.0**:
  1. Ensure the `MySQL80` Windows service is running.
  2. Set matching `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` in `.env` (run `fix_mysql.bat` if your root password needs resetting).
  3. Set `DB_ENGINE=mysql` in `.env`.
  4. Initialize schema safely:
     ```powershell
     .\.venv\Scripts\python.exe -m database.init_db
     ```

---

## Installation & Startup (Windows PowerShell)

```powershell
cd "C:\Surendhar\Emotion based selfie analyzer"
.\.venv\Scripts\python.exe app.py
```
- Open `http://127.0.0.1:5000` in your browser.
- Health endpoint: `http://127.0.0.1:5000/api/health`.
- To view **all website logins** on `/activity`, add `ADMIN_USERNAMES=your_username` (or `ADMIN_EMAILS=you@example.com`) to `.env` and restart.
- Run automated tests:
  ```powershell
  .\.venv\Scripts\python.exe -m unittest discover -s tests -v
  ```
