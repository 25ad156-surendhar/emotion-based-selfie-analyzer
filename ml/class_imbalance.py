"""
Class imbalance analysis and weighting utilities for FER-2013.

Specifically addresses severe minority classes such as `disgust` (~1.5% of
FER-2013 training images) without leaking validation or test counts into
training weights.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Mapping

import numpy as np
from sklearn.utils.class_weight import compute_class_weight


def compute_balanced_class_weights(
    label_counts: Mapping[str, int],
    class_to_index: Mapping[str, int],
    strategy: str = "balanced",
    effective_num_beta: float = 0.9999,
) -> dict[str, object]:
    """
    Compute class weights strictly from the training split counts.

    Parameters
    ----------
    label_counts:
        Mapping of class name -> image count in the **training** split only.
    class_to_index:
        Mapping of class name -> integer class index used by Keras.
    strategy:
        - `"balanced"`: scikit-learn inverse frequency weighting
          `total / (num_classes * count_c)`
        - `"sqrt_balanced"`: softened square-root inverse frequency weighting
          to avoid over-penalizing majority classes
        - `"effective_number"`: Cui et al. (2019) effective number of samples
          `(1 - beta) / (1 - beta^n_c)` normalized to mean 1.0
    """
    classes = sorted(class_to_index.keys(), key=lambda c: class_to_index[c])
    counts = np.array([int(label_counts[c]) for c in classes], dtype=np.float64)

    if np.any(counts <= 0):
        zero_classes = [c for c in classes if label_counts.get(c, 0) <= 0]
        raise ValueError(f"Cannot compute class weights for empty classes: {zero_classes}")

    if strategy == "balanced":
        labels_expanded = np.concatenate(
            [np.full(int(label_counts[c]), class_to_index[c], dtype=np.int64) for c in classes]
        )
        raw_weights = compute_class_weight(
            class_weight="balanced",
            classes=np.arange(len(classes)),
            y=labels_expanded,
        )
    elif strategy == "sqrt_balanced":
        inv_freq = np.sum(counts) / (len(classes) * counts)
        sqrt_w = np.sqrt(inv_freq)
        raw_weights = sqrt_w / np.mean(sqrt_w)
    elif strategy == "effective_number":
        eff = 1.0 - np.power(effective_num_beta, counts)
        weights = (1.0 - effective_num_beta) / eff
        raw_weights = weights / np.mean(weights)
    else:
        raise ValueError(
            f"Unsupported strategy `{strategy}`. "
            "Choose from: 'balanced', 'sqrt_balanced', 'effective_number'."
        )

    weights_by_name = {cls: round(float(w), 6) for cls, w in zip(classes, raw_weights)}
    weights_by_index = {str(class_to_index[cls]): round(float(w), 6) for cls, w in zip(classes, raw_weights)}

    max_count = int(np.max(counts))
    min_count = int(np.min(counts))
    majority_class = classes[int(np.argmax(counts))]
    minority_class = classes[int(np.argmin(counts))]

    return {
        "strategy": strategy,
        "computed_from_split": "train_only",
        "total_training_samples": int(np.sum(counts)),
        "num_classes": len(classes),
        "imbalance_ratio_max_to_min": round(max_count / min_count, 2),
        "majority_class": {"name": majority_class, "count": max_count},
        "minority_class": {"name": minority_class, "count": min_count},
        "train_class_counts": {cls: int(label_counts[cls]) for cls in classes},
        "class_weights_by_name": weights_by_name,
        "class_weights_by_index": weights_by_index,
        "minority_augmentation_recommendation": {
            "target_class": minority_class,
            "note": (
                "Apply moderate label-preserving augmentation only to the training split "
                "(random horizontal flip, small rotation ±10 deg, slight zoom ±10%, "
                "mild brightness/contrast jitter). Never augment validation or test splits."
            ),
        },
    }


def summarize_labels(labels: list[str]) -> dict[str, int]:
    """Return sorted count dictionary from a list of string class labels."""
    return dict(sorted(Counter(labels).items()))


def save_class_weights(payload: dict[str, object], output_path: Path) -> None:
    """Persist computed class weights JSON cleanly."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
