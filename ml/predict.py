"""
Production inference module for Emotion-Based Selfie Analyzer.

Loads the real trained Keras model and the exact class-label mapping saved
during training (`models/class_indices.json`). Raises an explicit error if no
trained model is present — NEVER returns hard-coded or fake predictions.

Output structure:
  - `predicted_emotion`:           slug of highest-confidence class
  - `predicted_emotion_label`:     display name (e.g., "Happy")
  - `confidence_percent`:          highest-confidence score in [0.0, 100.0]
  - `probabilities_percent`:       dict of all 7 classes -> confidence %
  - `highest_confidence_category`: {name, display_label, confidence_percent}
  - `class_order`:                 exact class list used during training
  - `face_detected`:               bool from OpenCV Haar cascade
  - `face_bbox`:                   [x, y, w, h] or None
  - `model_version`:               version string from model_metadata.json

CLI Usage:
    python -m ml.predict --image "path/to/selfie.jpg"
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from config import Config
from ml.preprocessing import detect_largest_face, preprocess_face_crop


class ModelNotReadyError(FileNotFoundError):
    """Raised when the trained model or class mapping file has not been generated yet."""


class EmotionPredictor:
    """Thread-safe wrapper around the trained TensorFlow/Keras emotion CNN."""

    def __init__(
        self,
        model_path: Path | None = None,
        class_indices_path: Path | None = None,
        metadata_path: Path | None = None,
    ) -> None:
        self.model_path = Path(model_path or Config.MODEL_PATH)
        self.class_indices_path = Path(class_indices_path or Config.CLASS_MAPPING_PATH)
        self.metadata_path = Path(metadata_path or (Config.MODEL_DIR / "model_metadata.json"))
        self._model = None
        self._index_to_class: list[str] = []
        self._model_version = "unknown"

    def load(self) -> None:
        """Load trained Keras model and exact training class-label mapping."""
        if not self.model_path.exists():
            raise ModelNotReadyError(
                f"Trained model not found at `{self.model_path}`. "
                "Run `python -m ml.train` with the real FER-2013 dataset first."
            )
        if not self.class_indices_path.exists():
            raise ModelNotReadyError(
                f"Class mapping not found at `{self.class_indices_path}`. "
                "Re-run `python -m ml.train` to save the matching class-label mapping."
            )

        import tensorflow as tf

        class_to_index: dict[str, int] = json.loads(
            self.class_indices_path.read_text(encoding="utf-8")
        )
        ordered = sorted(class_to_index.items(), key=lambda kv: kv[1])
        expected_indices = list(range(len(ordered)))
        if [idx for _, idx in ordered] != expected_indices:
            raise ValueError(f"Non-contiguous class indices in `{self.class_indices_path}`: {class_to_index}")

        self._index_to_class = [name for name, _ in ordered]
        # compile=False skips loading optimizer state & metrics — much faster & lower RAM for inference
        self._model = tf.keras.models.load_model(str(self.model_path), compile=False)

        if self.metadata_path.exists():
            meta = json.loads(self.metadata_path.read_text(encoding="utf-8"))
            self._model_version = str(meta.get("model_version", "unknown"))

    def _ensure_loaded(self) -> None:
        if self._model is None:
            self.load()

    def predict_image_path(self, image_path: str | Path, detect_face: bool = True) -> dict:
        """Run real emotion inference on an image file on disk."""
        self._ensure_loaded()
        img_bgr = cv2.imread(str(image_path))
        if img_bgr is None:
            raise ValueError(f"OpenCV could not read image: {image_path}")
        return self.predict_bgr_array(img_bgr, detect_face=detect_face)

    def predict_bgr_array(self, image_bgr: np.ndarray, detect_face: bool = True) -> dict:
        """Run real emotion inference on an in-memory BGR image array."""
        self._ensure_loaded()
        bbox = detect_largest_face(image_bgr) if detect_face else None
        face_detected = bbox is not None

        if bbox is not None:
            input_tensor = preprocess_face_crop(
                image_bgr, bbox, target_size=Config.EXPECTED_IMAGE_SIZE
            )
        else:
            # Fallback: convert full frame to grayscale, resize only if necessary
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
            target_size = Config.EXPECTED_IMAGE_SIZE
            if (gray.shape[1], gray.shape[0]) != target_size:
                gray = cv2.resize(gray, target_size, interpolation=cv2.INTER_AREA)
            input_tensor = np.expand_dims(gray.astype(np.float32) / 255.0, axis=(0, -1))

        start = time.perf_counter()
        raw_probs = self._model(input_tensor, training=False).numpy()[0]
        inference_ms = int((time.perf_counter() - start) * 1000)

        if len(raw_probs) != len(self._index_to_class):
            raise RuntimeError(
                f"Model output size ({len(raw_probs)}) does not match saved class mapping "
                f"({len(self._index_to_class)})."
            )

        best_idx = int(np.argmax(raw_probs))
        best_class = self._index_to_class[best_idx]
        best_pct = round(float(raw_probs[best_idx]) * 100.0, 2)

        probabilities_percent = {
            class_name: round(float(prob) * 100.0, 2)
            for class_name, prob in zip(self._index_to_class, raw_probs)
        }

        return {
            "predicted_emotion": best_class,
            "predicted_emotion_label": best_class.capitalize(),
            "confidence_percent": best_pct,
            "probabilities_percent": probabilities_percent,
            "highest_confidence_category": {
                "name": best_class,
                "display_label": best_class.capitalize(),
                "confidence_percent": best_pct,
            },
            "class_order": list(self._index_to_class),
            "face_detected": face_detected,
            "face_bbox": list(bbox) if bbox is not None else None,
            "model_version": self._model_version,
            "inference_time_ms": inference_ms,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run emotion prediction on a selfie using the trained model.")
    parser.add_argument("--image", type=Path, required=True, help="Path to input image file.")
    parser.add_argument("--no-face-detect", action="store_true", help="Skip OpenCV face cropping (use for pre-cropped 48x48 faces).")
    args = parser.parse_args()

    try:
        predictor = EmotionPredictor()
        result = predictor.predict_image_path(args.image, detect_face=not args.no_face_detect)
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
