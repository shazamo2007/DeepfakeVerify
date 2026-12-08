"""Evaluate the ELA score on a labelled dataset such as IMD2020.

The score needs no training, so the dataset is used for two things only:
  1. picking a threshold on one half of the sample (the tuning half),
  2. measuring accuracy on the other half (the test half).
"""
import os
import random

import numpy as np
from PIL import Image

from ela import analyze_ela
from metadata import extract_metadata

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff")
ORIGINAL_FOLDERS = {"authentic", "real", "original", "originals", "au"}


def find_images(root):
    """Walk `root` and split image paths into originals and manipulated.

    Handles the two layouts IMD2020 is distributed in:
      - official zip:  <group>/<name>_orig.jpg, edited files, <name>_mask.png
      - Kaggle copy:   Authentic/<files>  and  img/<files>
    Mask files are skipped. Anything that is not an original is treated as manipulated.
    """
    originals, manipulated = [], []
    for folder, _, files in os.walk(root):
        parts = {p.lower() for p in os.path.relpath(folder, root).split(os.sep)}
        for name in sorted(files):
            lower = name.lower()
            if not lower.endswith(IMAGE_EXTENSIONS) or "mask" in lower:
                continue
            if "mask" in parts or "masks" in parts:
                continue
            path = os.path.join(folder, name)
            stem = os.path.splitext(lower)[0]
            if stem.endswith("_orig") or parts & ORIGINAL_FOLDERS:
                originals.append(path)
            else:
                manipulated.append(path)
    return sorted(originals), sorted(manipulated)


def _is_jpeg(path):
    try:
        with Image.open(path) as img:
            return img.format == "JPEG"
    except Exception:
        return False


def sample_jpegs(paths, count, seed=42):
    """Pick up to `count` JPEG files at random (ELA is only valid for JPEG)."""
    shuffled = list(paths)
    random.Random(seed).shuffle(shuffled)
    picked = []
    for path in shuffled:
        if _is_jpeg(path):
            picked.append(path)
        if len(picked) == count:
            break
    return picked


def score_images(paths, label):
    """Run ELA and metadata on each image. label: 1 = manipulated, 0 = original."""
    rows = []
    for path in paths:
        try:
            ela = analyze_ela(path)
            meta = extract_metadata(path)
        except Exception as error:               # corrupt or unreadable file
            print("skipped", os.path.basename(path), "-", error)
            continue
        rows.append({
            "file": os.path.basename(path),
            "label": label,
            "hotspot_ratio": ela["hotspot_ratio"],
            "mean_error": ela["mean_error"],
            "has_exif": meta["has_exif"],
            "editing_software": any("editing software" in f for f in meta["flags"]),
        })
    return rows


def metrics_at(scores, labels, threshold):
    """Confusion matrix and the usual metrics when score >= threshold means 'manipulated'."""
    scores, labels = np.asarray(scores, float), np.asarray(labels, int)
    predicted = (scores >= threshold).astype(int)
    tp = int(((predicted == 1) & (labels == 1)).sum())
    tn = int(((predicted == 0) & (labels == 0)).sum())
    fp = int(((predicted == 1) & (labels == 0)).sum())
    fn = int(((predicted == 0) & (labels == 1)).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "threshold": round(float(threshold), 3),
        "accuracy": round((tp + tn) / max(len(labels), 1), 3),
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
    }


def best_threshold(scores, labels):
    """Threshold with the highest accuracy on the given (tuning) data."""
    candidates = np.unique(np.asarray(scores, float))
    results = [metrics_at(scores, labels, t) for t in candidates]
    return max(results, key=lambda r: r["accuracy"])["threshold"]


def roc_auc(scores, labels):
    """Probability that a random manipulated image scores above a random original.

    0.5 means the score is no better than a coin flip. 1.0 means perfect separation.
    """
    scores, labels = np.asarray(scores, float), np.asarray(labels, int)
    positive, negative = scores[labels == 1], scores[labels == 0]
    if not len(positive) or not len(negative):
        return float("nan")
    wins = (positive[:, None] > negative[None, :]).sum()
    ties = (positive[:, None] == negative[None, :]).sum()
    return round(float((wins + 0.5 * ties) / (len(positive) * len(negative))), 3)


def split_half(rows, seed=42):
    """Shuffle and split rows into a tuning half and a test half, balanced by label."""
    rng = random.Random(seed)
    tune, test = [], []
    for label in (0, 1):
        group = [r for r in rows if r["label"] == label]
        rng.shuffle(group)
        middle = len(group) // 2
        tune += group[:middle]
        test += group[middle:]
    return tune, test
