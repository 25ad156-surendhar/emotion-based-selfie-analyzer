# Dataset Inspection Status

## Current Status: **VERIFIED (Non-Destructive Inspection & Split Complete)**

Verified on **2026-12-28** using the project's existing `.venv` (**Python 3.13.14**) against `dataset/train/` and `dataset/test/`. No original image was modified, moved, renamed, or deleted.

## Verified Dataset Summary

| Property | Train | Test | Total |
| --- | ---: | ---: | ---: |
| Valid images | 28,709 | 7,178 | **35,887** |
| Corrupted / unreadable images | 0 | 0 | **0** |
| Dimensions | 100% `48×48` | 100% `48×48` | **100% `48×48`** |
| File format | 100% `JPEG` | 100% `JPEG` | **100% `JPEG`** |
| Color mode | 100% `L` (grayscale) | 100% `L` (grayscale) | **100% `L` (grayscale)** |
| Classes (matching train & test) | 7 | 7 | **7** |
| Imbalance ratio (max : min) | `16.55:1` | `15.98:1` | — |
| Exact duplicate groups (SHA-256) | 1,035 (1,236 extra) | 81 (86 extra) | — |

## Verified Class Counts, Stratified Split (`val_ratio=0.15`, `seed=42`) & Training-Only Class Weights

| Class (index) | Original Train | `train_split.csv` | `val_split.csv` | `test_split.csv` (Untouched) | Balanced Weight |
| --- | ---: | ---: | ---: | ---: | ---: |
| `angry` (0) | 3,995 (13.92%) | 3,396 | 599 | 958 (13.35%) | `1.0265` |
| `disgust` (1) | 436 (1.52%) | 371 | 65 | 111 (1.55%) | **`9.3962`** |
| `fear` (2) | 4,097 (14.27%) | 3,482 | 615 | 1,024 (14.27%) | `1.0011` |
| `happy` (3) | 7,215 (25.13%) | 6,133 | 1,082 | 1,774 (24.71%) | `0.5684` |
| `neutral` (4) | 4,965 (17.29%) | 4,220 | 745 | 1,233 (17.18%) | `0.8261` |
| `sad` (5) | 4,830 (16.82%) | 4,105 | 725 | 1,247 (17.37%) | `0.8492` |
| `surprise` (6) | 3,171 (11.05%) | 2,695 | 476 | 831 (11.58%) | `1.2935` |
| **Total** | **28,709** | **24,402** | **4,307** | **7,178** | — |

## Generated Artifacts
- `dataset/inspection/inspection_report.json`
- `dataset/inspection/class_distribution.png`
- `dataset/splits/train_split.csv`, `val_split.csv`, `test_split.csv`
- `dataset/splits/class_indices.json`, `class_weights.json`, `split_summary.json`

## Duplicate Note Before Training
SHA-256 inspection found `1,035` duplicate groups (`1,236` extra identical files) inside `train/` and `81` groups (`86` extra) inside `test/`. Original files were left untouched. Before training, consider whether you want to keep the standard stratified split or switch to a **hash-grouped split** (preventing identical train images from appearing in both `train_split` and `val_split`).
