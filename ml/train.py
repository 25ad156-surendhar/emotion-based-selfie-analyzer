"""
Standalone FER-2013 CNN training & evaluation script.

Retrain the model anytime using:
    python -m ml.train
    python -m ml.train --source "path/to/fer2013.zip" --epochs 50 --batch-size 64
    python -m ml.train --weight-strategy sqrt_balanced --lr 0.0008

Guarantees:
  - Never modifies or deletes the original dataset.
  - Creates stratified validation split from `train/` if manifests don't exist yet.
  - Preserves original `test/` strictly isolated until final evaluation.
  - Computes class weights strictly from the training split only.
  - Saves the trained model AND authoritative class-label mapping in `models/`.
  - Computes and saves genuine metrics, graphs, confusion matrix, and report only.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import tensorflow as tf

from config import Config
from ml.create_splits import create_stratified_splits
from ml.data_loader import build_tf_dataset, load_split_arrays
from ml.evaluate import evaluate_and_save_reports
from ml.inspect_dataset import _auto_detect_source, run_inspection
from ml.model import build_emotion_cnn


def _set_seeds(seed: int) -> None:
    np.random.seed(seed)
    tf.keras.utils.set_random_seed(seed)


def _ensure_inspection_and_splits(
    source: Path,
    val_ratio: float,
    seed: int,
    weight_strategy: str,
) -> tuple[Path, Path]:
    inspection_file = Config.DATASET_INSPECTION_DIR / "inspection_report.json"
    if not inspection_file.exists():
        print("Inspection report not found — running non-destructive dataset inspection...")
        run_inspection(source=source, output_dir=Config.DATASET_INSPECTION_DIR)

    splits_dir = Config.DATASET_SPLITS_DIR
    required_files = [
        splits_dir / "train_split.csv",
        splits_dir / "val_split.csv",
        splits_dir / "test_split.csv",
        splits_dir / "class_indices.json",
        splits_dir / "class_weights.json",
    ]
    if not all(p.exists() for p in required_files):
        print("Generating stratified train/val split manifests (keeping test/ untouched)...")
        create_stratified_splits(
            source=source,
            output_dir=splits_dir,
            val_ratio=val_ratio,
            seed=seed,
            weight_strategy=weight_strategy if weight_strategy != "none" else "balanced",
        )
    return inspection_file, splits_dir


def train_model(
    source: Path | None = None,
    epochs: int = 50,
    batch_size: int = 64,
    learning_rate: float = 1e-3,
    val_ratio: float = Config.VALIDATION_SPLIT_RATIO,
    weight_strategy: str = "balanced",
    use_augmentation: bool = True,
    seed: int = Config.RANDOM_SEED,
    model_filename: str = Config.MODEL_FILENAME,
) -> dict:
    _set_seeds(seed)
    target_source = source or _auto_detect_source(Config.DATASET_RAW_DIR)

    _, splits_dir = _ensure_inspection_and_splits(
        source=target_source,
        val_ratio=val_ratio,
        seed=seed,
        weight_strategy=weight_strategy,
    )

    class_to_index: dict[str, int] = json.loads(
        (splits_dir / "class_indices.json").read_text(encoding="utf-8")
    )
    index_to_class: dict[int, str] = {idx: name for name, idx in class_to_index.items()}
    class_names = [index_to_class[i] for i in range(len(index_to_class))]

    # Optional class weighting strictly from training split
    class_weight_arg: dict[int, float] | None = None
    if weight_strategy != "none":
        weights_json = json.loads((splits_dir / "class_weights.json").read_text(encoding="utf-8"))
        if weights_json.get("strategy") != weight_strategy:
            # Recompute cleanly if user requested a different weighting strategy
            create_stratified_splits(
                source=target_source,
                output_dir=splits_dir,
                val_ratio=val_ratio,
                seed=seed,
                weight_strategy=weight_strategy,
            )
            weights_json = json.loads((splits_dir / "class_weights.json").read_text(encoding="utf-8"))
        class_weight_arg = {
            int(k): float(v) for k, v in weights_json["class_weights_by_index"].items()
        }

    print("\n=== Loading Dataset Splits (48x48 Grayscale, Normalized [0, 1]) ===")
    X_train, y_train, train_resized = load_split_arrays(target_source, splits_dir / "train_split.csv")
    X_val, y_val, val_resized = load_split_arrays(target_source, splits_dir / "val_split.csv")
    X_test, y_test, test_resized = load_split_arrays(target_source, splits_dir / "test_split.csv")

    print(f"Train samples:      {len(X_train):,} (resized: {train_resized})")
    print(f"Validation samples: {len(X_val):,} (resized: {val_resized})")
    print(f"Test samples:       {len(X_test):,} (resized: {test_resized}, isolated for final eval)")
    print(f"Class order ({len(class_names)}):  {class_to_index}")
    if class_weight_arg:
        print(f"Class weights ({weight_strategy}): {class_weight_arg}")
    else:
        print("Class weights: disabled")

    # Build tf.data pipelines (augmentation applied strictly to train_ds only)
    train_ds_aug = build_tf_dataset(
        X_train, y_train, batch_size=batch_size, shuffle=True, augment=use_augmentation, seed=seed
    )
    train_ds_eval = build_tf_dataset(
        X_train, y_train, batch_size=batch_size, shuffle=False, augment=False
    )
    val_ds = build_tf_dataset(
        X_val, y_val, batch_size=batch_size, shuffle=False, augment=False
    )
    test_ds = build_tf_dataset(
        X_test, y_test, batch_size=batch_size, shuffle=False, augment=False
    )

    model = build_emotion_cnn(
        input_shape=(Config.EXPECTED_IMAGE_SIZE[1], Config.EXPECTED_IMAGE_SIZE[0], 1),
        num_classes=len(class_names),
        learning_rate=learning_rate,
    )
    model.summary()

    # Prepare output directories
    Config.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    Config.ML_EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    model_path = Config.MODEL_DIR / model_filename
    history_csv = Config.ML_EVALUATION_DIR / "training_history.csv"

    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(model_path),
            monitor="val_loss",
            save_best_only=True,
            verbose=1,
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss",
            patience=10,
            restore_best_weights=True,
            verbose=1,
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss",
            factor=0.5,
            patience=4,
            min_lr=1e-6,
            verbose=1,
        ),
        tf.keras.callbacks.CSVLogger(str(history_csv)),
    ]

    print(f"\n=== Training CNN (max epochs={epochs}, batch_size={batch_size}, augment={use_augmentation}) ===")
    history = model.fit(
        train_ds_aug,
        validation_data=val_ds,
        epochs=epochs,
        class_weight=class_weight_arg,
        callbacks=callbacks,
        verbose=1,
    )

    # Load best checkpoint strictly from disk so metadata matches the saved model file
    best_model = tf.keras.models.load_model(str(model_path))

    # Persist authoritative class-label mapping alongside the model
    (Config.MODEL_DIR / "class_indices.json").write_text(
        json.dumps(class_to_index, indent=2), encoding="utf-8"
    )
    (Config.MODEL_DIR / "index_to_class.json").write_text(
        json.dumps({str(i): name for i, name in enumerate(class_names)}, indent=2), encoding="utf-8"
    )

    # Evaluate honestly on train, validation, and isolated test splits
    eval_summary = evaluate_and_save_reports(
        model=best_model,
        train_ds=train_ds_eval,
        val_ds=val_ds,
        test_ds=test_ds,
        y_test=y_test,
        class_names=class_names,
        history_dict=history.history,
        output_dir=Config.ML_EVALUATION_DIR,
    )

    metadata = {
        "model_version": datetime.now(timezone.utc).strftime("fer2013_cnn_%Y%m%d_%H%M%S"),
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "architecture": "fer2013_emotion_cnn_4block_gap",
        "model_file": model_filename,
        "input_shape": [Config.EXPECTED_IMAGE_SIZE[1], Config.EXPECTED_IMAGE_SIZE[0], 1],
        "normalization": "pixel / 255.0 (float32 in [0.0, 1.0])",
        "color_mode": "grayscale",
        "class_order": class_names,
        "class_to_index": class_to_index,
        "training_config": {
            "source": str(target_source),
            "epochs_requested": epochs,
            "epochs_completed": len(history.history.get("loss", [])),
            "batch_size": batch_size,
            "learning_rate": learning_rate,
            "val_ratio": val_ratio,
            "weight_strategy": weight_strategy,
            "class_weights": class_weight_arg,
            "data_augmentation_train_only": use_augmentation,
            "random_seed": seed,
            "train_samples": int(len(X_train)),
            "val_samples": int(len(X_val)),
            "test_samples": int(len(X_test)),
        },
        "metrics": eval_summary,
    }
    metadata_path = Config.MODEL_DIR / "model_metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"\nSaved trained model:     {model_path}")
    print(f"Saved class mapping:     {Config.MODEL_DIR / 'class_indices.json'}")
    print(f"Saved model metadata:    {metadata_path}")
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description="Train the FER-2013 emotion classification CNN.")
    parser.add_argument("--source", type=Path, default=None, help="Path to FER-2013 ZIP or folder with train/ and test/.")
    parser.add_argument("--epochs", type=int, default=50, help="Maximum number of training epochs (default: 50).")
    parser.add_argument("--batch-size", type=int, default=64, help="Training batch size (default: 64).")
    parser.add_argument("--lr", type=float, default=1e-3, help="Initial Adam learning rate (default: 0.001).")
    parser.add_argument("--val-ratio", type=float, default=Config.VALIDATION_SPLIT_RATIO, help="Validation split fraction (default: 0.15).")
    parser.add_argument(
        "--weight-strategy",
        choices=("balanced", "sqrt_balanced", "effective_number", "none"),
        default="balanced",
        help="Class imbalance weighting strategy computed from train_split only.",
    )
    parser.add_argument("--no-augment", action="store_true", help="Disable training-time data augmentation.")
    parser.add_argument("--seed", type=int, default=Config.RANDOM_SEED, help="Random seed for reproducibility.")
    parser.add_argument("--model-filename", type=str, default=Config.MODEL_FILENAME, help="Saved Keras model filename inside models/.")
    args = parser.parse_args()

    try:
        train_model(
            source=args.source,
            epochs=args.epochs,
            batch_size=args.batch_size,
            learning_rate=args.lr,
            val_ratio=args.val_ratio,
            weight_strategy=args.weight_strategy,
            use_augmentation=not args.no_augment,
            seed=args.seed,
            model_filename=args.model_filename,
        )
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
