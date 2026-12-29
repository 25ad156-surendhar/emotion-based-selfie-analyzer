"""
Grad-CAM (Gradient-weighted Class Activation Mapping) Explainability Engine.

Generates a genuine visual heatmap showing which facial regions (eyes, brows,
mouth, nose) most strongly influenced the trained CNN's predicted expression.
Works directly on the saved `emotion_cnn_best.keras` model — NO retraining needed.
"""

from __future__ import annotations

import cv2
import numpy as np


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


def compute_gradcam_overlay(
    model,
    model_input: np.ndarray,
    class_index: int,
    face_gray_48: np.ndarray,
    output_size: tuple[int, int] = (240, 240),
    alpha: float = 0.45,
) -> np.ndarray | None:
    """
    Compute a BGR Grad-CAM heatmap overlay for `class_index`.

    Parameters
    ----------
    model:
        Loaded TensorFlow/Keras CNN model.
    model_input:
        Normalized grayscale tensor of shape `(1, 48, 48, 1)` in `[0, 1]`.
    class_index:
        Integer index of the predicted emotion class to explain.
    face_gray_48:
        2D uint8 grayscale face crop (48x48) used as the clean underlay image.
    output_size:
        Output `(width, height)` for a smooth, crisp overlay PNG.
    alpha:
        Heatmap blend opacity in `[0, 1]`.
    """
    try:
        import tensorflow as tf

        target_layer_name = _find_last_conv_layer_name(model)
        if not target_layer_name:
            return None

        # Use logits before softmax when possible? Using the model's output
        # probability directly is clean and compatible with sequential/functional models.
        grad_model = tf.keras.Model(
            inputs=model.inputs,
            outputs=[model.get_layer(target_layer_name).output, model.output],
        )

        input_tensor = tf.convert_to_tensor(model_input, dtype=tf.float32)
        with tf.GradientTape() as tape:
            conv_outputs, predictions = grad_model(input_tensor, training=False)
            if isinstance(predictions, (list, tuple)):
                predictions = predictions[0]
            target_score = predictions[:, int(class_index)]

        grads = tape.gradient(target_score, conv_outputs)
        if grads is None:
            return None

        # Channel-wise global average of gradients
        pooled_grads = tf.reduce_mean(grads, axis=(0, 1, 2))
        conv_map = conv_outputs[0]
        heatmap = tf.reduce_sum(conv_map * pooled_grads, axis=-1)
        heatmap = tf.nn.relu(heatmap).numpy()

        max_val = float(np.max(heatmap))
        if max_val > 1e-8:
            heatmap = heatmap / max_val
        else:
            heatmap = np.zeros_like(heatmap, dtype=np.float32)

        # Upscale both face underlay and activation map smoothly
        heatmap_resized = cv2.resize(heatmap, output_size, interpolation=cv2.INTER_CUBIC)
        heatmap_u8 = np.uint8(np.clip(heatmap_resized * 255.0, 0, 255))

        colormap_id = getattr(cv2, "COLORMAP_TURBO", cv2.COLORMAP_JET)
        heatmap_color = cv2.applyColorMap(heatmap_u8, colormap_id)

        base_gray = cv2.resize(face_gray_48, output_size, interpolation=cv2.INTER_CUBIC)
        base_bgr = cv2.cvtColor(base_gray, cv2.COLOR_GRAY2BGR)

        overlay = cv2.addWeighted(base_bgr, 1.0 - alpha, heatmap_color, alpha, 0.0)
        return overlay
    except Exception:
        return None
