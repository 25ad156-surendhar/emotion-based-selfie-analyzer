"""
Convolutional Neural Network (CNN) architecture for FER-2013 emotion classification.

Input:  (48, 48, 1) normalized grayscale tensor in [0.0, 1.0]
Output: 7-class softmax probability vector ordered identically to `class_indices.json`
"""

from __future__ import annotations

import tensorflow as tf
from tensorflow.keras import layers, models, regularizers


def build_emotion_cnn(
    input_shape: tuple[int, int, int] = (48, 48, 1),
    num_classes: int = 7,
    learning_rate: float = 1e-3,
    weight_decay: float = 1e-4,
) -> tf.keras.Model:
    """
    Build and compile a regularized 4-block CNN tailored for 48x48 grayscale faces.

    Uses Batch Normalization after convolutions to stabilize training, progressive
    Dropout for regularization, and Global Average Pooling to keep parameter count
    compact and reduce overfitting on FER-2013.
    """
    reg = regularizers.l2(weight_decay)

    inputs = layers.Input(shape=input_shape, name="grayscale_face_input")

    # Block 1: 48x48 -> 24x24
    x = layers.Conv2D(32, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b1_conv1")(inputs)
    x = layers.BatchNormalization(name="b1_bn1")(x)
    x = layers.Activation("relu", name="b1_relu1")(x)
    x = layers.Conv2D(32, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b1_conv2")(x)
    x = layers.BatchNormalization(name="b1_bn2")(x)
    x = layers.Activation("relu", name="b1_relu2")(x)
    x = layers.MaxPooling2D((2, 2), name="b1_pool")(x)
    x = layers.Dropout(0.20, name="b1_drop")(x)

    # Block 2: 24x24 -> 12x12
    x = layers.Conv2D(64, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b2_conv1")(x)
    x = layers.BatchNormalization(name="b2_bn1")(x)
    x = layers.Activation("relu", name="b2_relu1")(x)
    x = layers.Conv2D(64, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b2_conv2")(x)
    x = layers.BatchNormalization(name="b2_bn2")(x)
    x = layers.Activation("relu", name="b2_relu2")(x)
    x = layers.MaxPooling2D((2, 2), name="b2_pool")(x)
    x = layers.Dropout(0.25, name="b2_drop")(x)

    # Block 3: 12x12 -> 6x6
    x = layers.Conv2D(128, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b3_conv1")(x)
    x = layers.BatchNormalization(name="b3_bn1")(x)
    x = layers.Activation("relu", name="b3_relu1")(x)
    x = layers.Conv2D(128, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b3_conv2")(x)
    x = layers.BatchNormalization(name="b3_bn2")(x)
    x = layers.Activation("relu", name="b3_relu2")(x)
    x = layers.MaxPooling2D((2, 2), name="b3_pool")(x)
    x = layers.Dropout(0.30, name="b3_drop")(x)

    # Block 4: 6x6 feature extraction -> Global Average Pooling
    x = layers.Conv2D(256, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b4_conv1")(x)
    x = layers.BatchNormalization(name="b4_bn1")(x)
    x = layers.Activation("relu", name="b4_relu1")(x)
    x = layers.Conv2D(256, (3, 3), padding="same", use_bias=False, kernel_regularizer=reg, name="b4_conv2")(x)
    x = layers.BatchNormalization(name="b4_bn2")(x)
    x = layers.Activation("relu", name="b4_relu2")(x)
    x = layers.GlobalAveragePooling2D(name="global_avg_pool")(x)
    x = layers.Dropout(0.40, name="b4_drop")(x)

    # Classification head
    x = layers.Dense(256, use_bias=False, kernel_regularizer=reg, name="head_dense")(x)
    x = layers.BatchNormalization(name="head_bn")(x)
    x = layers.Activation("relu", name="head_relu")(x)
    x = layers.Dropout(0.45, name="head_drop")(x)

    outputs = layers.Dense(num_classes, activation="softmax", name="emotion_probabilities")(x)

    model = models.Model(inputs=inputs, outputs=outputs, name="fer2013_emotion_cnn")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=learning_rate),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=[tf.keras.metrics.SparseCategoricalAccuracy(name="accuracy")],
    )
    return model
