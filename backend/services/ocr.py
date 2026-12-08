"""OCR with EasyOCR: read the text boxes and rebuild them into text lines."""
import numpy as np

from image_io import load_upright

MAX_OCR_SIDE = 2400        # longer images are shrunk before OCR to keep it fast

_reader = None


def get_reader():
    """Create the EasyOCR reader once and reuse it (loading the model is slow)."""
    global _reader
    if _reader is None:
        import easyocr
        import torch
        _reader = easyocr.Reader(["en"], gpu=torch.cuda.is_available(), verbose=False)
    return _reader


def run_ocr(image_path):
    """Return a list of {text, confidence, x, y, height, ...} for every text box.

    The image is turned upright first (EXIF rotation). Very large images are
    shrunk for speed and the coordinates are scaled back to the upright image.
    """
    image, _ = load_upright(image_path)
    scale = 1.0
    if max(image.size) > MAX_OCR_SIDE:
        scale = MAX_OCR_SIDE / max(image.size)
        image = image.resize((round(image.width * scale), round(image.height * scale)))
    pixels = np.asarray(image)[:, :, ::-1]            # EasyOCR expects BGR arrays

    boxes = []
    for corners, text, confidence in get_reader().readtext(pixels):
        xs = [point[0] / scale for point in corners]
        ys = [point[1] / scale for point in corners]
        boxes.append({
            "text": text.strip(),
            "confidence": round(float(confidence), 3),
            "x": float(min(xs)),
            "y": float((min(ys) + max(ys)) / 2),     # vertical centre
            "height": float(max(ys) - min(ys)),
            "right": float(max(xs)),
            "top": float(min(ys)),
            "bottom": float(max(ys)),
        })
    return boxes


def group_into_rows(boxes):
    """Put boxes that sit on the same row together, each row sorted left to right.

    EasyOCR returns separate boxes for each table cell. A table row only makes
    sense once its cells are back on one line.
    """
    rows = []
    for box in sorted(boxes, key=lambda b: b["y"]):
        if rows and abs(box["y"] - rows[-1]["y"]) < 0.6 * box["height"]:
            rows[-1]["boxes"].append(box)
        else:
            rows.append({"y": box["y"], "boxes": [box]})
    return [sorted(row["boxes"], key=lambda b: b["x"]) for row in rows]


def group_into_lines(boxes):
    """Join the boxes of each row into one text line."""
    return [" ".join(b["text"] for b in row) for row in group_into_rows(boxes)]


def extract_text(image_path):
    """Run OCR and return {lines, line_boxes, mean_confidence}.

    line_boxes[i] is the rectangle around lines[i]: {x, y, width, height}.
    """
    boxes = run_ocr(image_path)
    rows = group_into_rows(boxes)
    line_boxes = []
    for row in rows:
        left, top = min(b["x"] for b in row), min(b["top"] for b in row)
        right, bottom = max(b["right"] for b in row), max(b["bottom"] for b in row)
        line_boxes.append({"x": int(left), "y": int(top),
                           "width": int(right - left), "height": int(bottom - top)})
    confidence = sum(b["confidence"] for b in boxes) / len(boxes) if boxes else 0.0
    return {
        "lines": [" ".join(b["text"] for b in row) for row in rows],
        "line_boxes": line_boxes,
        "mean_confidence": round(confidence, 3),
    }
