"""
Create a reproducible, stratified validation split from the FER-2013 training set
while preserving the original dataset untouched and keeping the test set strictly
isolated for final evaluation.

NO original files are modified, moved, or deleted. Instead, deterministic CSV
manifests are generated inside `dataset/splits/`:
  - `train_split.csv`    (relative_path, class_name, class_index, split)
  - `val_split.csv`      (stratified hold-out from original train/)
  - `test_split.csv`     (100% of original test/, untouched for final evaluation)
  - `class_indices.json` (deterministic class_name -> integer mapping)
  - `class_weights.json` (computed strictly from train_split ONLY)
  - `split_summary.json` (verified counts per split and class)

Usage:
    python -m ml.create_splits
    python -m ml.create_splits --val-ratio 0.15 --seed 42 --weight-strategy balanced
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sklearn.model_selection import train_test_split

from config import Config
from ml.class_imbalance import compute_balanced_class_weights, save_class_weights
from ml.inspect_dataset import IMAGE_EXTENSIONS, _auto_detect_source, _normalize_zip_split_prefix


def _collect_records_from_dir(dataset_dir: Path) -> tuple[list[dict], list[dict]]:
    train_records: list[dict] = []
    test_records: list[dict] = []

    for split_name, target in (("train", train_records), ("test", test_records)):
        split_dir = dataset_dir / split_name
        if not split_dir.is_dir():
            raise FileNotFoundError(f"Expected split directory not found: {split_dir}")
        for class_dir in sorted(p for p in split_dir.iterdir() if p.is_dir()):
            class_name = class_dir.name
            for img_path in sorted(class_dir.rglob("*")):
                if img_path.is_file() and img_path.suffix.lower() in IMAGE_EXTENSIONS:
                    target.append(
                        {
                            "relative_path": img_path.relative_to(dataset_dir).as_posix(),
                            "class_name": class_name,
                        }
                    )
    return train_records, test_records


def _collect_records_from_zip(zip_path: Path) -> tuple[list[dict], list[dict]]:
    train_records: list[dict] = []
    test_records: list[dict] = []

    with zipfile.ZipFile(zip_path, "r") as zf:
        all_names = [n for n in zf.namelist() if not n.endswith("/")]
        prefix = _normalize_zip_split_prefix(all_names)
        expected_prefix = prefix.rstrip("/") + "/" if prefix else ""

        for member in sorted(all_names):
            norm = member.replace("\\", "/").lstrip("/")
            if expected_prefix and not norm.startswith(expected_prefix):
                continue
            rel = norm[len(expected_prefix) :] if expected_prefix else norm
            parts = rel.split("/")
            if len(parts) < 3:
                continue
            split_name, class_name = parts[0], parts[1]
            if Path(parts[-1]).suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            record = {"relative_path": rel, "class_name": class_name}
            if split_name == "train":
                train_records.append(record)
            elif split_name == "test":
                test_records.append(record)
    return train_records, test_records


def _write_csv(path: Path, rows: list[dict], class_to_index: dict[str, int], split_label: str) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["relative_path", "class_name", "class_index", "split"])
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "relative_path": row["relative_path"],
                    "class_name": row["class_name"],
                    "class_index": class_to_index[row["class_name"]],
                    "split": split_label,
                }
            )


def create_stratified_splits(
    source: Path | None = None,
    output_dir: Path | None = None,
    val_ratio: float | None = None,
    seed: int | None = None,
    weight_strategy: str = "balanced",
) -> dict:
    """Generate stratified train/val manifests and keep test set strictly untouched."""
    target_source = source or _auto_detect_source(Config.DATASET_RAW_DIR)
    out_dir = output_dir or Config.DATASET_SPLITS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    ratio = val_ratio if val_ratio is not None else Config.VALIDATION_SPLIT_RATIO
    random_seed = seed if seed is not None else Config.RANDOM_SEED

    if not (0.05 <= ratio <= 0.4):
        raise ValueError(f"Validation split ratio must be between 0.05 and 0.40, got {ratio}")

    if target_source.is_file() and target_source.suffix.lower() == ".zip":
        source_type = "zip"
        all_train, test_records = _collect_records_from_zip(target_source)
    elif target_source.is_dir():
        source_type = "directory"
        all_train, test_records = _collect_records_from_dir(target_source)
    else:
        raise ValueError(f"Unsupported dataset source: {target_source}")

    if not all_train or not test_records:
        raise ValueError("Dataset must contain non-empty `train` and `test` splits.")

    classes = sorted({r["class_name"] for r in all_train})
    test_classes = sorted({r["class_name"] for r in test_records})
    if classes != test_classes:
        raise ValueError(f"Train classes {classes} do not match test classes {test_classes}.")

    class_to_index = {cls: idx for idx, cls in enumerate(classes)}
    stratify_labels = [r["class_name"] for r in all_train]

    train_split, val_split = train_test_split(
        all_train,
        test_size=ratio,
        random_state=random_seed,
        shuffle=True,
        stratify=stratify_labels,
    )

    _write_csv(out_dir / "train_split.csv", train_split, class_to_index, "train")
    _write_csv(out_dir / "val_split.csv", val_split, class_to_index, "val")
    _write_csv(out_dir / "test_split.csv", test_records, class_to_index, "test")

    # Save deterministic class index mapping (also referenced by model inference later)
    class_indices_path = out_dir / "class_indices.json"
    class_indices_path.write_text(json.dumps(class_to_index, indent=2), encoding="utf-8")

    train_counts = dict(sorted(Counter(r["class_name"] for r in train_split).items()))
    val_counts = dict(sorted(Counter(r["class_name"] for r in val_split).items()))
    test_counts = dict(sorted(Counter(r["class_name"] for r in test_records).items()))

    # Compute class weights strictly from the TRAINING split ONLY
    weights_payload = compute_balanced_class_weights(
        label_counts=train_counts,
        class_to_index=class_to_index,
        strategy=weight_strategy,
    )
    save_class_weights(weights_payload, out_dir / "class_weights.json")

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_path": str(target_source),
        "source_type": source_type,
        "original_dataset_modified": False,
        "test_set_preserved_untouched": True,
        "validation_split_ratio": ratio,
        "random_seed": random_seed,
        "class_to_index": class_to_index,
        "totals": {
            "original_train": len(all_train),
            "train_split": len(train_split),
            "val_split": len(val_split),
            "test_split": len(test_records),
            "grand_total": len(all_train) + len(test_records),
        },
        "class_counts": {
            "train_split": train_counts,
            "val_split": val_counts,
            "test_split": test_counts,
        },
        "class_weight_strategy": weight_strategy,
        "class_weights_file": "class_weights.json",
    }
    summary_path = out_dir / "split_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=== Stratified Split Generation Complete ===")
    print(f"Original train: {len(all_train):,} -> train_split={len(train_split):,}, val_split={len(val_split):,}")
    print(f"Preserved test: {len(test_records):,} (untouched for final evaluation)")
    print(f"\nClass weights ({weight_strategy}, computed from train_split ONLY):")
    for cls in classes:
        w = weights_payload["class_weights_by_name"][cls]
        print(
            f"  - {cls:<10}: train={train_counts[cls]:>5,} | val={val_counts[cls]:>4,} "
            f"| test={test_counts[cls]:>4,} | weight={w:.4f}"
        )
    print(f"\nSaved manifests in: {out_dir}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Create stratified train/val manifests without modifying raw data.")
    parser.add_argument("--source", type=Path, default=None, help="Path to FER-2013 ZIP or extracted directory.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for generated split CSVs.")
    parser.add_argument("--val-ratio", type=float, default=None, help="Validation fraction of train set (default 0.15).")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility (default 42).")
    parser.add_argument(
        "--weight-strategy",
        choices=("balanced", "sqrt_balanced", "effective_number"),
        default="balanced",
        help="Class imbalance weighting strategy computed from train_split only.",
    )
    args = parser.parse_args()
    try:
        create_stratified_splits(
            source=args.source,
            output_dir=args.output_dir,
            val_ratio=args.val_ratio,
            seed=args.seed,
            weight_strategy=args.weight_strategy,
        )
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
