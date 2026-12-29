# Dataset Information & Model Training Guide

## FER-2013 Dataset Expectations
- **Classes (7)**: `angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`
- **Expected counts**: 35,887 total (28,709 `train/`, 7,178 `test/`)
- **Image specs**: `48×48`, JPG, grayscale
- **Original data rule**: The raw dataset placed in `dataset/raw/` is **never** modified, moved, renamed, or deleted.

## 1. Place Dataset
Copy your original FER-2013 `.zip` file (or extracted `train/` & `test/` folders) into:
```text
dataset/raw/
```
*(Or pass `--source "C:\path\to\fer2013.zip"` to the scripts below.)*

## 2. Inspect Actual Dataset (Non-Destructive)
```powershell
python -m ml.inspect_dataset
```
Generates verified outputs in `dataset/inspection/`:
- `inspection_report.json` (real class names, counts, formats, dimensions, color modes, corruption check, exact duplicates, imbalance ratio)
- `class_distribution.png` (train vs test bar chart)

## 3. Create Stratified Validation Split & Class Weights
```powershell
python -m ml.create_splits --val-ratio 0.15 --seed 42 --weight-strategy balanced
```
- Splits `train/` deterministically (`seed=42`, `val_ratio=0.15`) into `train_split.csv` and `val_split.csv`.
- Preserves **100% of `test/`** untouched in `test_split.csv` for final evaluation only.
- Computes training-only class weights (`balanced`, `sqrt_balanced`, or `effective_number`) addressing minority-class imbalance (especially `disgust`).

## 4. Train & Evaluate the CNN Model (Retrain Anytime)
```powershell
python -m ml.train --epochs 50 --batch-size 64 --weight-strategy balanced
```
Optional flags: `--source`, `--epochs`, `--batch-size`, `--lr`, `--val-ratio`, `--weight-strategy`, `--no-augment`, `--seed`, `--model-filename`.

### Artifacts Saved in `models/`
- `emotion_cnn_best.keras` — best checkpoint (`val_loss`)
- `class_indices.json` & `index_to_class.json` — authoritative class-label order
- `model_metadata.json` — config, class order, and real train/val/test metrics

### Real Evaluation Outputs Saved in `ml/evaluation/`
- `training_history.csv`
- `training_curves.png` (real training vs validation accuracy & loss)
- `confusion_matrix.png` (raw counts & row-normalized percentages)
- `per_class_metrics.png` (precision, recall, F1 per class)
- `classification_report.txt` & `classification_report.json`
- `metrics_summary.json`

## 5. Run Standalone CLI Prediction
```powershell
python -m ml.predict --image "path\to\selfie.jpg"
```
Returns predicted emotion category, confidence %, all 7 class scores, highest-confidence category, face detection flag, and model version.
