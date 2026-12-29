"""
Real evaluation & visualization suite for the trained FER-2013 CNN model.

Generates genuine artifacts strictly from model predictions and recorded
Keras training history (never fabricates metrics or curves):
  - `ml/evaluation/training_curves.png`       (train vs val accuracy & loss)
  - `ml/evaluation/confusion_matrix.png`      (raw counts + row-normalized %)
  - `ml/evaluation/per_class_metrics.png`     (precision, recall, F1 per class)
  - `ml/evaluation/classification_report.txt` (human-readable sklearn report)
  - `ml/evaluation/classification_report.json`(structured per-class metrics)
  - `ml/evaluation/metrics_summary.json`      (train/val/test accuracy & loss)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)


def plot_training_curves(history_dict: dict[str, list[float]], output_path: Path) -> None:
    """Plot genuine training vs validation accuracy and loss curves."""
    epochs = list(range(1, len(history_dict["loss"]) + 1))

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5))

    # Accuracy subplot
    axes[0].plot(epochs, history_dict["accuracy"], label="Training Accuracy", color="#2563eb", linewidth=2)
    axes[0].plot(epochs, history_dict["val_accuracy"], label="Validation Accuracy", color="#10b981", linewidth=2)
    axes[0].set_title("Training vs Validation Accuracy", fontsize=12.5, fontweight="bold")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("Accuracy")
    axes[0].set_ylim(0.0, 1.0)
    axes[0].legend()
    axes[0].grid(True, linestyle="--", alpha=0.4)

    # Loss subplot
    axes[1].plot(epochs, history_dict["loss"], label="Training Loss", color="#dc2626", linewidth=2)
    axes[1].plot(epochs, history_dict["val_loss"], label="Validation Loss", color="#f59e0b", linewidth=2)
    axes[1].set_title("Training vs Validation Loss", fontsize=12.5, fontweight="bold")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("Loss")
    axes[1].legend()
    axes[1].grid(True, linestyle="--", alpha=0.4)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def _draw_heatmap(ax, matrix: np.ndarray, labels: list[str], fmt: str, cmap: str, vmin=None, vmax=None, show_colorbar: bool = False) -> None:
    """Render an annotated confusion matrix heatmap using pure Matplotlib."""
    im = ax.imshow(matrix, interpolation="nearest", cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    if show_colorbar:
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=20, ha="right")
    ax.set_yticklabels(labels)
    thresh = (np.max(matrix) + np.min(matrix)) / 2.0 if matrix.size else 0.0
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            val = matrix[i, j]
            color = "white" if val > thresh else "#0f172a"
            ax.text(j, i, format(val, fmt), ha="center", va="center", color=color, fontsize=8.5, fontweight="bold")


def plot_confusion_matrix(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_names: list[str],
    output_path: Path,
) -> np.ndarray:
    """Save side-by-side raw count and row-normalized confusion matrices."""
    cm = confusion_matrix(y_true, y_pred, labels=list(range(len(class_names))))
    row_sums = cm.sum(axis=1, keepdims=True)
    cm_norm = np.divide(cm, row_sums, out=np.zeros_like(cm, dtype=float), where=row_sums != 0)
    display_labels = [c.capitalize() for c in class_names]

    fig, axes = plt.subplots(1, 2, figsize=(15, 6.2))

    _draw_heatmap(axes[0], cm, display_labels, fmt="d", cmap="Blues", show_colorbar=False)
    axes[0].set_title("Test Confusion Matrix (Counts)", fontsize=12.5, fontweight="bold")
    axes[0].set_xlabel("Predicted Emotion")
    axes[0].set_ylabel("True Emotion")

    _draw_heatmap(axes[1], cm_norm * 100.0, display_labels, fmt=".1f", cmap="YlGnBu", vmin=0.0, vmax=100.0, show_colorbar=True)
    axes[1].set_title("Test Confusion Matrix (Row-Normalized %)", fontsize=12.5, fontweight="bold")
    axes[1].set_xlabel("Predicted Emotion")
    axes[1].set_ylabel("True Emotion")

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return cm


def plot_per_class_metrics(
    class_names: list[str],
    precision: np.ndarray,
    recall: np.ndarray,
    f1: np.ndarray,
    output_path: Path,
) -> None:
    """Save grouped bar chart of test precision, recall, and F1-score per emotion."""
    x = np.arange(len(class_names))
    width = 0.26

    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.bar(x - width, precision, width, label="Precision", color="#4f46e5")
    ax.bar(x, recall, width, label="Recall", color="#06b6d4")
    ax.bar(x + width, f1, width, label="F1-Score", color="#10b981")

    ax.set_title("FER-2013 Test Set — Per-Class Precision, Recall & F1-Score", fontsize=12.5, fontweight="bold")
    ax.set_xlabel("Emotion Class")
    ax.set_ylabel("Score")
    ax.set_ylim(0.0, 1.0)
    ax.set_xticks(x)
    ax.set_xticklabels([c.capitalize() for c in class_names], rotation=15)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def evaluate_and_save_reports(
    model,
    train_ds,
    val_ds,
    test_ds,
    y_test: np.ndarray,
    class_names: list[str],
    history_dict: dict[str, list[float]] | None,
    output_dir: Path,
) -> dict:
    """
    Evaluate trained model strictly on real train, validation, and isolated test
    splits and persist all evaluation metrics and plots.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    train_loss, train_acc = model.evaluate(train_ds, verbose=0)
    val_loss, val_acc = model.evaluate(val_ds, verbose=0)
    test_loss, test_acc = model.evaluate(test_ds, verbose=0)

    test_probs = model.predict(test_ds, verbose=0)
    y_pred = np.argmax(test_probs, axis=1)
    test_acc_check = float(accuracy_score(y_test, y_pred))

    label_indices = list(range(len(class_names)))
    precision, recall, f1, support = precision_recall_fscore_support(
        y_test,
        y_pred,
        labels=label_indices,
        zero_division=0,
    )

    report_text = classification_report(
        y_test,
        y_pred,
        labels=label_indices,
        target_names=class_names,
        digits=4,
        zero_division=0,
    )
    report_dict = classification_report(
        y_test,
        y_pred,
        labels=label_indices,
        target_names=class_names,
        output_dict=True,
        zero_division=0,
    )

    (output_dir / "classification_report.txt").write_text(report_text, encoding="utf-8")
    (output_dir / "classification_report.json").write_text(
        json.dumps(report_dict, indent=2),
        encoding="utf-8",
    )

    if history_dict:
        plot_training_curves(history_dict, output_dir / "training_curves.png")

    plot_confusion_matrix(y_test, y_pred, class_names, output_dir / "confusion_matrix.png")
    plot_per_class_metrics(class_names, precision, recall, f1, output_dir / "per_class_metrics.png")

    per_class = {
        cls: {
            "precision": round(float(p), 6),
            "recall": round(float(r), 6),
            "f1_score": round(float(f), 6),
            "support": int(s),
        }
        for cls, p, r, f, s in zip(class_names, precision, recall, f1, support)
    }

    summary = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "class_order": class_names,
        "train": {"loss": round(float(train_loss), 6), "accuracy": round(float(train_acc), 6)},
        "validation": {"loss": round(float(val_loss), 6), "accuracy": round(float(val_acc), 6)},
        "test": {
            "loss": round(float(test_loss), 6),
            "accuracy": round(float(test_acc), 6),
            "accuracy_sklearn": round(test_acc_check, 6),
            "macro_precision": round(float(report_dict["macro avg"]["precision"]), 6),
            "macro_recall": round(float(report_dict["macro avg"]["recall"]), 6),
            "macro_f1": round(float(report_dict["macro avg"]["f1-score"]), 6),
            "weighted_f1": round(float(report_dict["weighted avg"]["f1-score"]), 6),
            "total_test_samples": int(len(y_test)),
        },
        "per_class_test_metrics": per_class,
        "artifacts": {
            "training_curves": "training_curves.png" if history_dict else None,
            "confusion_matrix": "confusion_matrix.png",
            "per_class_metrics": "per_class_metrics.png",
            "classification_report_txt": "classification_report.txt",
            "classification_report_json": "classification_report.json",
        },
    }

    (output_dir / "metrics_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== Real Evaluation Results (Held-Out Splits) ===")
    print(f"Training Accuracy:   {train_acc * 100:.2f}% (loss={train_loss:.4f})")
    print(f"Validation Accuracy: {val_acc * 100:.2f}% (loss={val_loss:.4f})")
    print(f"Testing Accuracy:    {test_acc * 100:.2f}% (loss={test_loss:.4f})")
    print(f"Test Macro F1-Score: {report_dict['macro avg']['f1-score']:.4f}")
    print("\n" + report_text)
    print(f"Saved evaluation artifacts to: {output_dir}")
    return summary
