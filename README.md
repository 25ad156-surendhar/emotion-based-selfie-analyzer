# Emotion-Based Selfie Analyzer

A full-stack web application and machine learning pipeline that captures or accepts selfies, detects faces using **OpenCV**, classifies facial expressions across the 7 **FER-2013** categories using **TensorFlow & Keras**, stores user-scoped history in **MySQL**, visualizes analytics with **Chart.js** and HTML5 Canvas, provides a session-aware **Emotion AI Assistant**, and exports professional **ReportLab** PDF reports.

> **Integrity Guarantee**: Zero fake predictions, zero fabricated accuracy numbers, zero placeholder datasets, and zero mock analytics. Every chart, card, assistant reply, and PDF report reads strictly from real MySQL records and real model outputs.

---

## Project Features (All 20 Modules Implemented)
1. Landing page (`/`) with overview, workflow, features, Login/Register
2. User registration (`/register`) with live & server validation and duplicate prevention
3. User login (`/login`), logout (`POST /logout`), forgot & reset password flow
4. Secure authentication (salted `scrypt` hashing, `HttpOnly`/`SameSite=Lax` sessions, constant-time CSRF tokens, open-redirect & path-traversal protection)
5. User dashboard (`/dashboard`) with 6 live MySQL KPI cards & 4 interactive Canvas charts
6. Profile management (`/profile` — view info, edit profile, change password, logout)
7. Selfie upload (`/analyze` — JPG/JPEG/PNG drag-and-drop, preview, format/size checks)
8. Live camera capture (`/analyze?mode=camera` — webcam permissions, mirrored preview, snapshot, retake)
9. OpenCV face detection (Haar cascade + equalized fallback, bounding-box annotation, `48×48` grayscale crop)
10. Real TensorFlow/Keras CNN prediction (`ml/train.py`, `ml/model.py`, `ml/evaluate.py`, `ml/predict.py`)
11. Seven emotion categories (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`)
12. Confidence percentages across all 7 softmax outputs
13. Analysis result page (`/results/<id>`) with original selfie, detected face, `48×48` input, chart, timestamp & disclaimer
14. MySQL database storage (`database/schema.sql`, 7 normalized InnoDB tables)
15. Analysis history (`/history` — thumbnails, search, emotion/date filters, View Details, Delete + disk cleanup)
16. Emotion analytics (`/analytics` — total, most/least frequent, avg confidence, daily/weekly/monthly stats)
17. Chart visualizations (Canvas suite on `/dashboard` & `/results/<id>`, **Chart.js** on `/analytics`)
18. Emotion AI Assistant (`/assistant` — session-persisted, timestamped, MySQL-grounded Q&A with guardrails)
19. PDF report generation (ReportLab full 9-section report & individual analysis report with embedded Matplotlib charts)
20. Ownership-protected download functionality (`/reports/generate-full`, `/reports/generate/<id>`, `/reports/download/<id>`)

---

## Documentation Index
- [Installation Guide](docs/installation_guide.md)
- [Database Setup Instructions](docs/database_setup.md)
- [Dataset Information & Model Training Guide](docs/dataset_and_training.md)
- [System Architecture & Imbalance Strategy](docs/architecture.md)
- [Verification & Testing Report](docs/testing_report.md)
- [Dataset Inspection Status](docs/dataset_status.md)

---

## Exact Commands to Run Locally (Windows PowerShell)

### 1. Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```
*(Edit `.env` with your `SECRET_KEY` and MySQL credentials.)*

### 2. Create the MySQL Database
```powershell
python -m database.init_db
```

### 3. Inspect, Split & Train the Model on FER-2013
Place your FER-2013 ZIP (or extracted `train/` & `test/` folders) in `dataset/raw/`, then run:
```powershell
python -m ml.inspect_dataset
python -m ml.create_splits --val-ratio 0.15 --seed 42 --weight-strategy balanced
python -m ml.train --epochs 50 --batch-size 64 --weight-strategy balanced
```

### 4. Run Automated Unit & Security Tests
```powershell
python -m unittest discover -s tests -v
```

### 5. Start the Application
```powershell
python app.py
```
Open `http://127.0.0.1:5000` in your browser. Health check: `http://127.0.0.1:5000/api/health`.

---

## Folder Structure

```text
emotion-based-selfie-analyzer/
├── app.py                        # Root Flask entrypoint
├── config.py                     # App, MySQL, session & ML configuration
├── requirements.txt              # Minimal pinned Python dependencies
├── .env.example                  # Environment variable template
├── .gitignore                    # Ignores secrets, raw data, models, uploads, PDFs
├── README.md                     # Project overview & quickstart
│
├── frontend/
│   ├── templates/                # 17 HTML5 Jinja2 templates & partials
│   └── static/
│       ├── css/styles.css        # Complete pure CSS3 design system
│       ├── js/                   # app.js, analyzer.js, charts.js, analytics_charts.js, assistant.js
│       └── images/               # Local icons.svg (33 icons) & hero-visual.svg
│
├── backend/
│   ├── __init__.py               # Flask app factory, security headers & error handlers
│   ├── routes/                   # main.py, auth.py, dashboard.py, analyzer.py, assistant.py
│   ├── services/                 # db.py, auth_service.py, dashboard_service.py, image_service.py, analysis_service.py, assistant_service.py, report_service.py
│   └── utils/                    # security.py & validators.py
│
├── ml/                           # inspect_dataset.py, create_splits.py, class_imbalance.py, preprocessing.py, data_loader.py, model.py, train.py, evaluate.py, predict.py
│   └── evaluation/               # Generated real training curves, confusion matrix & report
├── dataset/                      # raw/ (untouched original), splits/, inspection/
├── models/                       # Trained .keras model, class mappings & metadata
├── uploads/                      # Private user selfie uploads (gitignored)
├── reports/                      # Private generated PDF reports (gitignored)
├── database/                     # schema.sql & init_db.py
├── tests/                        # test_core.py (unittest suite)
└── docs/                         # Installation, DB, dataset/training, architecture & testing report
```
