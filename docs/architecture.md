# System Architecture — Emotion-Based Selfie Analyzer

## 1. High-Level Flow

```mermaid
flowchart LR
    U["User Browser<br/>(HTML5 / CSS3 / Vanilla JS + Chart.js)"] -->|Upload selfie| API["Flask Backend<br/>(backend/)"]
    API -->|Save validated file| UP["uploads/"]
    API -->|Face detect & 48x48 grayscale| CV["OpenCV Preprocessing<br/>(ml/preprocessing.py)"]
    CV -->|Tensor| ML["TensorFlow / Keras CNN<br/>(models/)"]
    ML -->|7-class probabilities| API
    API -->|Store record & scores| DB[("MySQL Database<br/>(database/schema.sql)")]
    API -->|Generate PDF| PDF["ReportLab Service"]
    PDF -->|Persist PDF| RP["reports/"]
    API -->|JSON probabilities| U
```

## 2. Folder Responsibilities

| Folder | Purpose |
| --- | --- |
| `frontend/templates/` | HTML5 Jinja2 page templates (upload page, analysis dashboard, history view). |
| `frontend/static/css/` | CSS3 stylesheets for responsive, accessible UI. |
| `frontend/static/js/` | Vanilla JavaScript modules (file upload, API calls, Chart.js visualizations). |
| `frontend/static/images/` | Static UI assets (logo, icons, empty-state graphics). |
| `backend/` | Python Flask application factory (`create_app`). |
| `backend/routes/` | Flask Blueprints exposing web views and REST API endpoints. |
| `backend/services/` | Core services: MySQL repository, OpenCV preprocessing, Keras inference, ReportLab PDF builder. |
| `backend/utils/` | File extension/size validators, error handlers, secure filename utilities. |
| `ml/` | Dataset inspection, stratified split generation, class imbalance weighting, preprocessing, and future training/evaluation scripts. |
| `ml/evaluation/` | Output directory for real confusion matrices, ROC/PR curves, classification reports, and training curves. |
| `dataset/raw/` | Original FER-2013 ZIP archive or extracted `train/` & `test/` folders (read-only; NEVER modified or deleted). |
| `dataset/splits/` | Reproducible CSV manifests (`train_split.csv`, `val_split.csv`, `test_split.csv`), `class_indices.json`, `class_weights.json`, and `split_summary.json`. |
| `dataset/inspection/` | Real dataset verification outputs: `inspection_report.json` and `class_distribution.png`. |
| `models/` | Trained TensorFlow/Keras models (`.keras`), label mappings, and model metadata. |
| `uploads/` | Runtime storage for uploaded user selfies (gitignored for privacy). |
| `reports/` | Generated ReportLab PDF analysis reports (gitignored). |
| `database/` | MySQL DDL (`schema.sql`) and initialization helper (`init_db.py`). |
| `docs/` | Technical architecture and dataset inspection status documentation. |

## 3. Non-Destructive Dataset & Split Strategy

1. **Preserve Original Data**: `ml/inspect_dataset.py` and `ml/create_splits.py` open the raw dataset strictly read-only—supporting either the original `.zip` archive or an extracted directory containing `train/` and `test/`. No original image is ever edited, moved, renamed, or deleted.
2. **Stratified Validation Split**: A deterministic stratified split (`VALIDATION_SPLIT_RATIO=0.15`, `RANDOM_SEED=42`) is created **from `train/` only**, written as CSV manifests in `dataset/splits/`.
3. **Isolated Test Set**: 100% of the original `test/` folder is written to `test_split.csv` and strictly reserved for final model evaluation (never used for training, hyperparameter tuning, early stopping, or class weight computation).

## 4. Class Imbalance Strategy (Addressing `disgust`)

In FER-2013, `disgust` is severely underrepresented compared to majority classes such as `happy` and `neutral`. To prevent the model from ignoring minority emotions without inflating accuracy artificially:

1. **Training-Only Class Weights** (`ml/class_imbalance.py`):
   - Computes weights strictly from `train_split.csv` (zero validation/test leakage).
   - Supports three strategies:
     - `balanced` — standard inverse-frequency weighting via `sklearn.utils.class_weight.compute_class_weight`.
     - `sqrt_balanced` — softened square-root inverse frequency for more stable gradient updates.
     - `effective_number` — Cui et al. (2019) effective-number weighting.
2. **Label-Preserving Augmentation (Train Split Only)**:
   - Random horizontal flip, mild rotation (`±10°`), slight zoom/translation (`±10%`), and subtle brightness/contrast adjustments applied only during training batches—never to validation or test splits.
3. **Metric Selection**:
   - Track **macro-averaged F1-score**, **per-class precision/recall**, and a **normalized confusion matrix** alongside overall accuracy so `disgust` performance is transparently evaluated.
