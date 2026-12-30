"""
Grad-CAM (Gradient-weighted Class Activation Mapping) Explainability Engine.

Generates a genuine visual heatmap showing which facial regions (eyes, brows,
mouth, nose) most strongly influenced the trained CNN's predicted expression.
Caches the submodel per loaded Keras model so repeat analyses are fast and
avoid per-request memory growth on low-RAM cloud hosts (e.g., Render Free).
"""

from __future__ import annotations

import threading

import cv2
import numpy as np

_grad_model_lock = threading.Lock()
_cached_model_id: int | None = None
_cached_grad_model = None


def _find_last_conv_layer_name(model) -> str | None:
    """Locate the target convolutional feature layer (prefers `b4_conv2`)."""
    layer_names = [layer.name for layer in model.layers]
    if "b4_conv2" in layer_names:
        return "b4_conv2"
    for layer in reversed(model.layers):
        class_name = layer.__class__.__name__.lower()
        if "conv2d" in class_name:
            return layer.name
    return None


def _get_cached_grad_model(model):
    """Build and cache the dual-output Grad-CAM submodel once per loaded model."""
    global _cached_model_id, _cached_grad_model
    mid = id(model)
    if _cached_grad_model is not None and _cached_model_id == mid:
        return _cached_grad_model

    with _grad_model_lock:
        if _cached_grad_model is not None and _cached_model_id == mid:
            return _cached_grad_model

        import tensorflow as tf

        target_layer_name = _find_last_conv_layer_name(model)
        if not target_layer_name:
            return None

        _cached_grad_model = tf.keras.Model(
            inputs=model.inputs,
            outputs=[model.get_layer(target_layer_name).output, model.output],
        )
        _cached_model_id = mid
        return _cached_grad_model


def _render_overlay_from_heatmap(
    heatmap: np.ndarray,
    face_gray_48: np.ndarray,
    output_size: tuple[int, int],
    alpha: float,
) -> np.ndarray:
    max_val = float(np.max(heatmap))
    if max_val > 1e-8:
        heatmap = heatmap / max_val
    else:
        heatmap = np.zeros_like(heatmap, dtype=np.float32)

    heatmap_resized = cv2.resize(heatmap, output_size, interpolation=cv2.INTER_CUBIC)
    heatmap_u8 = np.uint8(np.clip(heatmap_resized * 255.0, 0, 255))

    colormap_id = getattr(cv2, "COLORMAP_TURBO", cv2.COLORMAP_JET)
    heatmap_color = cv2.applyColorMap(heatmap_u8, colormap_id)

    base_gray = cv2.resize(face_gray_48, output_size, interpolation=cv2.INTER_CUBIC)
    base_bgr = cv2.cvtColor(base_gray, cv2.COLOR_GRAY2BGR)

    return cv2.addWeighted(base_bgr, 1.0 - alpha, heatmap_color, alpha, 0.0)


def predict_and_gradcam(
    model,
    model_input: np.ndarray,
    face_gray_48: np.ndarray,
    output_size: tuple[int, int] = (240, 240),
    alpha: float = 0.45,
    enable_gradcam: bool = True,
) -> tuple[np.ndarray, np.ndarray | None]:
    """
    Single-pass CNN prediction + optional Grad-CAM heatmap overlay.
    Avoids running two separate forward passes and avoids Keras `predict()` overhead.
    """
    if not enable_gradcam:
        preds = model(model_input, training=False)
        if isinstance(preds, (list, tuple)):
            preds = preds[0]
        return np.asarray(preds[0], dtype=np.float32), None

    try:
        import tensorflow as tf

        grad_model = _get_cached_grad_model(model)
        if grad_model is None:
            preds = model(model_input, training=False)
            if isinstance(preds, (list, tuple)):
                preds = preds[0]
            return np.asarray(preds[0], dtype=np.float32), None

        input_tensor = tf.convert_to_tensor(model_input, dtype=tf.float32)
        with tf.GradientTape() as tape:
            conv_outputs, predictions = grad_model(input_tensor, training=False)
            if isinstance(predictions, (list, tuple)):
                predictions = predictions[0]
            raw_probs_tensor = predictions[0]
            best_idx = tf.argmax(raw_probs_tensor)
            target_score = predictions[:, best_idx]

        grads = tape.gradient(target_score, conv_outputs)
        raw_probs = np.asarray(raw_probs_tensor.numpy(), dtype=np.float32)

        if grads is None:
            return raw_probs, None

        pooled_grads = tf.reduce_mean(grads, axis=(0, 1, 2))
        heatmap = tf.nn.relu(tf.reduce_sum(conv_outputs[0] * pooled_grads, axis=-1)).numpy()
        overlay = _render_overlay_from_heatmap(heatmap, face_gray_48, output_size, alpha)
        return raw_probs, overlay
    except Exception:
        preds = model(model_input, training=False)
        if isinstance(preds, (list, tuple)):
            preds = preds[0]
        return np.asarray(preds[0], dtype=np.float32), None


def compute_gradcam_overlay(
    model,
    model_input: np.ndarray,
    class_index: int,
    face_gray_48: np.ndarray,
    output_size: tuple[int, int] = (240, 240),
    alpha: float = 0.45,
) -> np.ndarray | None:
    """Compute a BGR Grad-CAM heatmap overlay for an explicit `class_index`."""
    try:
        import tensorflow as tf

        grad_model = _get_cached_grad_model(model)
        if grad_model is None:
            return None

        input_tensor = tf.convert_to_tensor(model_input, dtype=tf.float32)
        with tf.GradientTape() as tape:
            conv_outputs, predictions = grad_model(input_tensor, training=False)
            if isinstance(predictions, (list, tuple)):
                predictions = predictions[0]
            target_score = predictions[:, int(class_index)]

        grads = tape.gradient(target_score, conv_outputs)
        if grads is None:
            return None

        pooled_grads = tf.reduce_mean(grads, axis=(0, 1, 2))
        heatmap = tf.nn.relu(tf.reduce_sum(conv_outputs[0] * pooled_grads, axis=-1)).numpy()
        return _render_overlay_from_heatmap(heatmap, face_gray_48, output_size, alpha)
    except Exception:
        return None
