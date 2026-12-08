"""Error Level Analysis (ELA).

Idea: re-save the image as JPEG at a known quality and subtract it from the
input. Regions that were already compressed change very little. A region that
was pasted or redrawn later has a different compression history, so it changes
more and shows up brighter in the difference image.

ELA is an indicator, not proof. It only makes sense for JPEG inputs.
"""
import io
import os

import numpy as np
from PIL import Image, ImageChops, ImageFilter

ELA_QUALITY = 90        # quality used for the re-save
ELA_GAIN = 18           # brightness multiplier for the saved ELA picture
BLOCK = 16              # block size for the hotspot search (2 x the JPEG 8x8 block)
ACTIVE_LEVEL = 0.5      # blocks below this mean error are treated as flat background
HOTSPOT_THRESHOLD = 2.0  # tuned on the synthetic invoices; re-tune for other data


def compute_ela(image_path, quality=ELA_QUALITY):
    """Return the per-pixel error map as a float array of shape (H, W)."""
    original = Image.open(image_path).convert("RGB")
    buffer = io.BytesIO()
    original.save(buffer, "JPEG", quality=quality)
    buffer.seek(0)
    resaved = Image.open(buffer)
    diff = ImageChops.difference(original, resaved)
    return np.asarray(diff).astype(np.float32).max(axis=2)


def ela_to_image(error_map, gain=ELA_GAIN):
    """Brighten the error map so the differences are visible.

    A fixed gain (not a per-image stretch) keeps two images comparable:
    the same brightness always means the same error level.
    """
    bright = np.clip(error_map * gain, 0, 255).astype(np.uint8)
    return Image.fromarray(bright).filter(ImageFilter.MaxFilter(5))


def _block_errors(error_map):
    """Mean error per BLOCK x BLOCK cell, and the median over the non-flat cells."""
    h, w = error_map.shape
    blocks = error_map[: h // BLOCK * BLOCK, : w // BLOCK * BLOCK]
    blocks = blocks.reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK).mean(axis=(1, 3))
    active = blocks[blocks > ACTIVE_LEVEL]
    baseline = float(np.median(active)) if active.size else 0.0
    return blocks, baseline


def find_hot_blocks(image_path, quality=ELA_QUALITY, threshold=HOTSPOT_THRESHOLD):
    """Return every block whose error is at least `threshold` times the baseline.

    Each block is {x, y, width, height} in image pixels. Used to draw the
    suspicious area on top of the original image.
    """
    blocks, baseline = _block_errors(compute_ela(image_path, quality))
    if baseline <= 0:
        return []
    rows, cols = np.where(blocks >= threshold * baseline)
    return [{"x": int(c * BLOCK), "y": int(r * BLOCK), "width": BLOCK, "height": BLOCK}
            for r, c in zip(rows, cols)]


def analyze_ela(image_path, output_dir=None, quality=ELA_QUALITY):
    """Run ELA and summarise it. Returns a JSON-safe dict.

    hotspot_ratio = (mean error of the worst block) / (median error of all
    non-flat blocks). A value near 1 means the error is spread evenly. A high
    value means one area was compressed differently from the rest.
    """
    with Image.open(image_path) as img:
        is_jpeg = img.format == "JPEG"

    error = compute_ela(image_path, quality)
    blocks, baseline = _block_errors(error)
    row, col = np.unravel_index(int(blocks.argmax()), blocks.shape)
    ratio = float(blocks.max() / baseline) if baseline > 0 else 0.0

    if not is_jpeg:
        verdict = "Not Reliable (input is not JPEG)"
    elif ratio >= HOTSPOT_THRESHOLD:
        verdict = "Possible Editing"
    else:
        verdict = "No Strong Evidence"

    ela_path = None
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(image_path))[0]
        ela_path = os.path.join(output_dir, f"{stem}_ela.png")
        ela_to_image(error).save(ela_path)

    return {
        "verdict": verdict,
        "hotspot_ratio": round(ratio, 2),
        "mean_error": round(float(error.mean()), 4),
        "max_error": int(error.max()),
        "hotspot_box": {"x": int(col * BLOCK), "y": int(row * BLOCK),
                        "width": BLOCK, "height": BLOCK},
        "reliable": is_jpeg,
        "ela_image_path": ela_path,
    }
