"""Optional MobileNetV2 CIFAKE inference.

The trained .keras model is intentionally not bundled. Add it under models/ to enable.
"""
import os
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent / "models" / "deepfake_mobilenetv2.keras"
_model = None
_load_error = None

def model_status():
    if not MODEL_PATH.is_file():
        return {
            "available": False,
            "reason": "Model weights not found. Add backend/models/deepfake_mobilenetv2.keras."
        }
    try:
        _load()
        return {"available": True, "reason": None}
    except Exception as exc:
        return {"available": False, "reason": f"Could not load model ({type(exc).__name__}). Check the optional TensorFlow dependency and model file."}

def _load():
    global _model, _load_error
    if _model is None:
        try:
            import tensorflow as tf
            _model = tf.keras.models.load_model(str(MODEL_PATH), compile=False)
        except Exception as exc:
            _load_error = exc
            raise
    return _model

def predict_ai_image(image_path):
    """Return AI_GENERATED/REAL prediction using the notebook's 96x96, 0.5 setup."""
    import numpy as np
    import tensorflow as tf
    model = _load()
    image = tf.keras.utils.load_img(
        image_path, target_size=(96, 96), interpolation="bilinear"
    )
    array = tf.keras.utils.img_to_array(image)
    array = np.expand_dims(array, axis=0)
    score = float(model.predict(array, verbose=0).reshape(-1)[0])
    if score >= 0.5:
        label, confidence = "REAL", score
    else:
        label, confidence = "AI_GENERATED", 1.0 - score
    return {
        "status": "ok",
        "label": label,
        "confidence": round(confidence, 4),
        "real_score": round(score, 4),
        "ai_generated_score": round(1.0 - score, 4),
        "threshold": 0.5,
        "model": "MobileNetV2 trained on CIFAKE",
        "caveat": "This model is dataset-dependent and can be wrong on images from generators or sources unlike CIFAKE."
    }
