"""
Non-destructive FER-2013 dataset inspection script.

Supports inspecting EITHER:
  1. An extracted directory containing `train/<class>/` and `test/<class>/`
  2. A ZIP archive containing `train/<class>/` and `test/<class>/` (read-only)

The original dataset is NEVER modified, moved, renamed, or deleted.

Outputs written to `dataset/inspection/`:
  - `inspection_report.json`   (verified counts, dimensions, modes, integrity)
  - `class_distribution.png`   (bar chart of real train vs test counts)

Usage:
    python -m ml.inspect_dataset
    python -m ml.inspect_dataset --source "path/to/fer2013.zip"
    python -m ml.inspect_dataset --source "path/to/extracted_fer2013_dir"
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, UnidentifiedImageError

from config import Config

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _auto_detect_source(raw_dir: Path | None = None) -> Path:
    """
    Locate the FER-2013 dataset without moving or modifying any original files.

    Search order:
      1. Directly inside `dataset/` (`dataset/train` and `dataset/test`)
      2. Inside `dataset/raw/` (`raw/train` & `raw/test`, nested subfolder, or `.zip`)
      3. Single `.zip` inside `dataset/`
    """
    dataset_root = Config.DATASET_DIR
    if (dataset_root / "train").is_dir() and (dataset_root / "test").is_dir():
        return dataset_root

    search_raw = raw_dir or Config.DATASET_RAW_DIR
    if search_raw.exists():
        # 1. Extracted directly in dataset/raw/train & test
        if (search_raw / "train").is_dir() and (search_raw / "test").is_dir():
            return search_raw

        # 2. Nested one level deep (e.g., dataset/raw/fer2013/train & test)
        for child in sorted(search_raw.iterdir()):
            if child.is_dir() and (child / "train").is_dir() and (child / "test").is_dir():
                return child

        # 3. Single ZIP archive inside dataset/raw/
        zip_candidates = sorted(p for p in search_raw.glob("*.zip") if p.is_file())
        if zip_candidates:
            return zip_candidates[0]

    root_zips = sorted(p for p in dataset_root.glob("*.zip") if p.is_file()) if dataset_root.exists() else []
    if root_zips:
        return root_zips[0]

    raise FileNotFoundError(
        f"No FER-2013 dataset found in `{dataset_root}` or `{search_raw}`. "
        "Ensure `dataset/train/` and `dataset/test/` exist, or pass `--source <path>`."
    )


def _normalize_zip_split_prefix(names: Iterable[str]) -> str:
    """Detect optional root prefix inside a ZIP containing `train/` and `test/`."""
    prefixes: Counter[str] = Counter()
    for name in names:
        normalized = name.replace("\\", "/").lstrip("/")
        parts = normalized.split("/")
        for idx, part in enumerate(parts):
            if part in {"train", "test"} and idx + 2 < len(parts):
                prefix = "/".join(parts[:idx])
                prefixes[prefix] += 1
                break
    if not prefixes:
        raise ValueError(
            "Could not locate `train/<class>/<image>` and `test/<class>/<image>` "
            "structure inside the ZIP archive."
        )
    return prefixes.most_common(1)[0][0]


def _inspect_image_bytes(data: bytes) -> tuple[bool, tuple[int, int] | None, str | None, str | None, str | None]:
    """Verify image readability, dimensions, format, mode, and SHA-256 hash."""
    sha256 = hashlib.sha256(data).hexdigest()
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            return True, img.size, img.format, img.mode, sha256
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        return False, None, None, None, sha256


def _finalize_split_stats(
    class_counts: dict[str, int],
    corrupted_files: list[str],
    dimensions: Counter[str],
    formats: Counter[str],
    modes: Counter[str],
    hashes: dict[str, list[str]],
) -> dict:
    total = sum(class_counts.values())
    sorted_classes = dict(sorted(class_counts.items()))
    min_class = min(sorted_classes, key=sorted_classes.get) if sorted_classes else None
    max_class = max(sorted_classes, key=sorted_classes.get) if sorted_classes else None
    imbalance_ratio = (
        round(sorted_classes[max_class] / sorted_classes[min_class], 2)
        if min_class and max_class and sorted_classes[min_class] > 0
        else None
    )
    duplicate_groups = sum(1 for paths in hashes.values() if len(paths) > 1)
    duplicate_extra_files = sum(len(paths) - 1 for paths in hashes.values() if len(paths) > 1)

    return {
        "total_images": total,
        "num_classes": len(sorted_classes),
        "classes": list(sorted_classes.keys()),
        "class_counts": sorted_classes,
        "class_percentages": {
            cls: round((count / total) * 100, 2) if total else 0.0
            for cls, count in sorted_classes.items()
        },
        "majority_class": {"name": max_class, "count": sorted_classes.get(max_class, 0)} if max_class else None,
        "minority_class": {"name": min_class, "count": sorted_classes.get(min_class, 0)} if min_class else None,
        "imbalance_ratio_max_to_min": imbalance_ratio,
        "corrupted_count": len(corrupted_files),
        "corrupted_samples": corrupted_files[:25],
        "dimensions": dict(dimensions.most_common()),
        "formats": dict(formats.most_common()),
        "color_modes": dict(modes.most_common()),
        "exact_duplicate_groups": duplicate_groups,
        "exact_duplicate_extra_images": duplicate_extra_files,
    }


def inspect_directory(dataset_dir: Path) -> dict:
    """Inspect an extracted FER-2013 directory read-only."""
    splits_result = {}
    for split_name in ("train", "test"):
        split_dir = dataset_dir / split_name
        if not split_dir.is_dir():
            raise FileNotFoundError(f"Expected split directory not found: {split_dir}")

        class_counts: dict[str, int] = {}
        corrupted_files: list[str] = []
        dimensions: Counter[str] = Counter()
        formats: Counter[str] = Counter()
        modes: Counter[str] = Counter()
        hashes: dict[str, list[str]] = defaultdict(list)

        for class_dir in sorted(p for p in split_dir.iterdir() if p.is_dir()):
            class_name = class_dir.name
            count = 0
            for file_path in sorted(class_dir.rglob("*")):
                if not file_path.is_file() or file_path.suffix.lower() not in IMAGE_EXTENSIONS:
                    continue
                data = file_path.read_bytes()
                ok, size, fmt, mode, sha256 = _inspect_image_bytes(data)
                rel = str(file_path.relative_to(dataset_dir))
                if not ok:
                    corrupted_files.append(rel)
                    continue
                count += 1
                dimensions[f"{size[0]}x{size[1]}"] += 1
                formats[str(fmt)] += 1
                modes[str(mode)] += 1
                if sha256:
                    hashes[sha256].append(rel)
            class_counts[class_name] = count

        splits_result[split_name] = _finalize_split_stats(
            class_counts, corrupted_files, dimensions, formats, modes, hashes
        )
    return splits_result


def inspect_zip(zip_path: Path) -> dict:
    """Inspect a FER-2013 ZIP archive directly without extracting or altering it."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        all_names = [n for n in zf.namelist() if not n.endswith("/")]
        prefix = _normalize_zip_split_prefix(all_names)

        buckets = {
            "train": {
                "counts": defaultdict(int),
                "corrupted": [],
                "dimensions": Counter(),
                "formats": Counter(),
                "modes": Counter(),
                "hashes": defaultdict(list),
            },
            "test": {
                "counts": defaultdict(int),
                "corrupted": [],
                "dimensions": Counter(),
                "formats": Counter(),
                "modes": Counter(),
                "hashes": defaultdict(list),
            },
        }

        for member in sorted(all_names):
            norm = member.replace("\\", "/").lstrip("/")
            if prefix:
                expected_prefix = prefix.rstrip("/") + "/"
                if not norm.startswith(expected_prefix):
                    continue
                rel = norm[len(expected_prefix) :]
            else:
                rel = norm

            parts = rel.split("/")
            if len(parts) < 3:
                continue
            split_name, class_name = parts[0], parts[1]
            if split_name not in buckets:
                continue
            if Path(parts[-1]).suffix.lower() not in IMAGE_EXTENSIONS:
                continue

            data = zf.read(member)
            ok, size, fmt, mode, sha256 = _inspect_image_bytes(data)
            b = buckets[split_name]
            if not ok:
                b["corrupted"].append(rel)
                continue
            b["counts"][class_name] += 1
            b["dimensions"][f"{size[0]}x{size[1]}"] += 1
            b["formats"][str(fmt)] += 1
            b["modes"][str(mode)] += 1
            if sha256:
                b["hashes"][sha256].append(rel)

    return {
        split_name: _finalize_split_stats(
            dict(b["counts"]),
            b["corrupted"],
            b["dimensions"],
            b["formats"],
            b["modes"],
            b["hashes"],
        )
        for split_name, b in buckets.items()
    }


def _save_distribution_chart(report: dict, output_path: Path) -> None:
    """Save a side-by-side bar chart comparing actual train and test class counts."""
    train_counts = report["splits"]["train"]["class_counts"]
    test_counts = report["splits"]["test"]["class_counts"]
    classes = sorted(set(train_counts) | set(test_counts))

    train_vals = [train_counts.get(c, 0) for c in classes]
    test_vals = [test_counts.get(c, 0) for c in classes]

    x = list(range(len(classes)))
    width = 0.38

    fig, ax = plt.subplots(figsize=(10, 5.5))
    bars_train = ax.bar([i - width / 2 for i in x], train_vals, width, label="Train", color="#2563eb")
    bars_test = ax.bar([i + width / 2 for i in x], test_vals, width, label="Test", color="#10b981")

    ax.set_title("FER-2013 Actual Class Distribution (Train vs Test)", fontsize=13, fontweight="bold")
    ax.set_xlabel("Emotion Class")
    ax.set_ylabel("Number of Images")
    ax.set_xticks(x)
    ax.set_xticklabels([c.capitalize() for c in classes], rotation=15)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    for bars in (bars_train, bars_test):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{int(h):,}",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8,
            )

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def run_inspection(source: Path | None = None, output_dir: Path | None = None) -> dict:
    """Execute full non-destructive dataset inspection and persist outputs."""
    target_source = source or _auto_detect_source(Config.DATASET_RAW_DIR)
    out_dir = output_dir or Config.DATASET_INSPECTION_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    if target_source.is_file() and target_source.suffix.lower() == ".zip":
        source_type = "zip"
        splits = inspect_zip(target_source)
    elif target_source.is_dir():
        source_type = "directory"
        splits = inspect_directory(target_source)
    else:
        raise ValueError(f"Unsupported dataset source: {target_source}")

    train_total = splits["train"]["total_images"]
    test_total = splits["test"]["total_images"]
    total_corrupted = splits["train"]["corrupted_count"] + splits["test"]["corrupted_count"]
    class_mismatch = splits["train"]["classes"] != splits["test"]["classes"]

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_path": str(target_source),
        "source_type": source_type,
        "original_dataset_modified": False,
        "summary": {
            "total_images": train_total + test_total,
            "train_images": train_total,
            "test_images": test_total,
            "total_corrupted_images": total_corrupted,
            "train_test_classes_match": not class_mismatch,
            "verified_classes": splits["train"]["classes"],
            "expected_classes": list(Config.EXPECTED_CLASSES),
            "matches_expected_class_names": (
                set(splits["train"]["classes"]) == set(Config.EXPECTED_CLASSES)
                and set(splits["test"]["classes"]) == set(Config.EXPECTED_CLASSES)
            ),
        },
        "splits": splits,
    }

    json_path = out_dir / "inspection_report.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    chart_path = out_dir / "class_distribution.png"
    _save_distribution_chart(report, chart_path)

    print("=== FER-2013 Dataset Inspection Complete ===")
    print(f"Source ({source_type}): {target_source}")
    print(f"Total valid images: {train_total + test_total:,} (train={train_total:,}, test={test_total:,})")
    print(f"Corrupted images:   {total_corrupted}")
    print(f"Verified classes:   {', '.join(splits['train']['classes'])}")
    print(f"Classes match expected: {report['summary']['matches_expected_class_names']}")
    for split_name in ("train", "test"):
        s = splits[split_name]
        print(f"\n[{split_name.upper()}] total={s['total_images']:,} | imbalance_ratio={s['imbalance_ratio_max_to_min']}:1")
        for cls, cnt in s["class_counts"].items():
            pct = s["class_percentages"][cls]
            print(f"  - {cls:<10}: {cnt:>6,} ({pct:>5.2f}%)")
    print(f"\nSaved report: {json_path}")
    print(f"Saved chart:  {chart_path}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-destructively inspect the FER-2013 dataset.")
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Path to FER-2013 ZIP file or extracted directory containing train/ and test/.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to write inspection_report.json and class_distribution.png.",
    )
    args = parser.parse_args()
    try:
        run_inspection(source=args.source, output_dir=args.output_dir)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
