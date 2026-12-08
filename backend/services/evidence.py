"""Evidence image: the uploaded file with every finding drawn on top of it.

    create_evidence_image(image_path, image_result, invoice_result=None)

- Orange areas: regions that ELA found compressed differently from the rest.
- Red boxes: invoice lines that failed a validation rule.
- Numbered badges link each mark to its explanation in the list under the image.
- Top banner: overall status.

The function only reads the results of analyze_image() and analyze_invoice().
It does not change them.
"""
import os
import re

from PIL import Image, ImageDraw, ImageFont

from ela import find_hot_blocks
from image_io import load_upright
from invoice_validation import ITEM_PATTERN, to_number

RED = (200, 30, 45)
ORANGE = (255, 140, 0)
GREEN = (25, 135, 84)
DARK = (33, 37, 41)

# Which text line each validation rule points at.
LINE_FOR_CHECK = {
    "total_matches": r"Total",
    "tax_matches_rate": r"Tax",
    "subtotal_matches_items": r"Sub\s*total",
    "date_format": r"Date",
}
LINE_FOR_MISSING_FIELD = {
    "invoice_number": r"Invoice\s*No",
    "date": r"Date",
    "total": r"Total",
    "items": r"Description",
}


def _font(size, bold=False):
    try:
        from matplotlib import font_manager
        weight = "bold" if bold else "normal"
        path = font_manager.findfont(
            font_manager.FontProperties(family="DejaVu Sans", weight=weight))
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default(size)


def _merge_blocks(blocks, gap=120):
    """Merge nearby hot blocks into a few larger rectangles (x1, y1, x2, y2)."""
    rects = [[b["x"], b["y"], b["x"] + b["width"], b["y"] + b["height"]] for b in blocks]
    merged = True
    while merged:
        merged = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                a, b = rects[i], rects[j]
                if (a[0] - gap <= b[2] and b[0] - gap <= a[2]
                        and a[1] - gap <= b[3] and b[1] - gap <= a[3]):
                    rects[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del rects[j]
                    merged = True
                    break
            if merged:
                break
    return rects


def _failed_lines(invoice_result):
    """Return [(line_index, reason)] for every line that a failed rule points at."""
    lines = invoice_result.get("raw_text", [])
    found = []

    def first_line(pattern):
        for index, line in enumerate(lines):
            if re.match(pattern, line, re.IGNORECASE):
                return index
        return None

    for check in invoice_result["validation"]["checks"]:
        if check["status"] != "Failed":
            continue
        name, detail = check["check"], check["detail"]
        if name == "line_item_math":
            for index, line in enumerate(lines):
                match = ITEM_PATTERN.match(line)
                if not match:
                    continue
                expected = int(match.group("qty")) * to_number(match.group("price"))
                amount = to_number(match.group("amount"))
                if abs(expected - amount) > 0.01:
                    found.append((index, f"qty x price = {expected:.2f}, written {amount:.2f}"))
        elif name == "required_fields":
            for field, pattern in LINE_FOR_MISSING_FIELD.items():
                if field in detail:
                    index = first_line(pattern)
                    if index is not None:
                        found.append((index, f"Missing: {field}"))
        elif name in LINE_FOR_CHECK:
            index = first_line(LINE_FOR_CHECK[name])
            if index is not None:
                found.append((index, detail))
    return found


def _badge(draw, centre, number, font, color, size):
    """Numbered circle. The number refers to the list under the image."""
    x, y = centre
    r = size // 2
    draw.ellipse((x - r, y - r, x + r, y + r), fill=color, outline="white", width=2)
    left, top, right, bottom = draw.textbbox((0, 0), str(number), font=font)
    draw.text((x - (right - left) / 2 - left, y - (bottom - top) / 2 - top), str(number),
              font=font, fill="white")


def create_evidence_image(image_path, image_result, invoice_result=None, output_dir="outputs"):
    """Draw all findings on the image and save it.

    Returns the saved file path, or None when image_result has status "error".

    Findings are marked with numbered badges so nothing on the page is covered.
    The numbered list under the image explains each badge.
    """
    if image_result.get("status") == "error":
        return None                               # nothing to draw on
    if invoice_result and invoice_result.get("status") == "error":
        invoice_result = None
    page, rotated = load_upright(image_path)
    width, height = page.size
    scale = width / 1240
    small, normal, big = _font(int(22 * scale)), _font(int(24 * scale), True), _font(int(34 * scale), True)
    line_width = max(3, int(4 * scale))
    badge = int(40 * scale)
    findings = []                     # (colour, text) in badge order

    # 1. Validation: red box around each failed line
    red_marks = []
    if invoice_result:
        boxes = invoice_result.get("text_boxes", [])
        lines = invoice_result.get("raw_text", [])
        for index, reason in _failed_lines(invoice_result):
            if index < len(boxes):
                red_marks.append((boxes[index], f'Line "{lines[index]}": {reason}'))

    # 2. ELA: orange wash over the hot blocks, outline around each cluster
    ela = image_result["ela"]
    clusters = []
    # ELA works on the stored pixels. For a photo stored sideways its coordinates
    # do not match the upright view, so the area is listed but not drawn.
    if ela["verdict"] == "Possible Editing" and rotated:
        findings.append((ORANGE, f"ELA: an area was compressed differently from the rest "
                                 f"(ratio {ela['hotspot_ratio']}); not drawn on rotated photos"))
    elif ela["verdict"] == "Possible Editing":
        clusters = sorted(_merge_blocks(find_hot_blocks(image_path)),
                          key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), reverse=True)[:3]
        pad = int(14 * scale)
        clusters = [(x1 - pad, y1 - pad, x2 + pad, y2 + pad) for x1, y1, x2, y2 in clusters]
        wash = Image.new("RGBA", page.size, (0, 0, 0, 0))
        wash_draw = ImageDraw.Draw(wash)
        for rect in clusters:
            wash_draw.rectangle(rect, fill=ORANGE + (70,))
        page = Image.alpha_composite(page.convert("RGBA"), wash).convert("RGB")

    draw = ImageDraw.Draw(page)
    for box, text in red_marks:
        pad = int(10 * scale)
        x1, y1 = box["x"] - pad, box["y"] - pad
        x2, y2 = box["x"] + box["width"] + pad, box["y"] + box["height"] + pad
        draw.rectangle((x1, y1, x2, y2), outline=RED, width=line_width)
        findings.append((RED, text))
        centre = (max(badge // 2 + 2, x1 - badge // 2 - 4), (y1 + y2) // 2)
        _badge(draw, centre, len(findings), normal, RED, badge)
    for x1, y1, x2, y2 in clusters:
        draw.rectangle((x1, y1, x2, y2), outline=ORANGE, width=line_width)
        findings.append((ORANGE, f"ELA: this area was compressed differently from the rest "
                                 f"(ratio {ela['hotspot_ratio']})"))
        centre = (min(width - badge // 2 - 2, x2 + badge // 2 + 4), (y1 + y2) // 2)
        _badge(draw, centre, len(findings), normal, ORANGE, badge)

    # 3. Banner on top, findings and other indicators underneath
    flags = list(image_result.get("flags", []))
    if invoice_result:
        flags += invoice_result.get("flags", [])
    other = [flag for flag in image_result["metadata"]["flags"]]
    status = "Manual review recommended" if flags else "No indicators found"
    banner_color = RED if flags else GREEN
    banner_h, row_h = int(70 * scale), int(44 * scale)
    rows = len(findings) + len(other)
    footer_h = int(30 * scale) + row_h * (rows + 1) if rows else 0

    canvas = Image.new("RGB", (width, banner_h + height + footer_h), "white")
    canvas.paste(page, (0, banner_h))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, width, banner_h), fill=banner_color)
    count = f"  ({len(flags)} indicator{'s' if len(flags) != 1 else ''})" if flags else ""
    draw.text((int(24 * scale), int(14 * scale)), status + count, font=big, fill="white")

    if rows:
        top = banner_h + height
        left = int(24 * scale)
        draw.rectangle((0, top, width, top + footer_h), fill=(245, 245, 245))
        draw.text((left, top + int(12 * scale)), "Findings", font=normal, fill=DARK)
        y = top + int(12 * scale) + row_h
        for number, (color, text) in enumerate(findings, start=1):
            _badge(draw, (left + badge // 2, y + int(14 * scale)), number, normal, color, badge)
            draw.text((left + badge + int(12 * scale), y), text, font=small, fill=DARK)
            y += row_h
        for text in other:
            draw.text((left + badge + int(12 * scale), y), "File metadata: " + text, font=small, fill=DARK)
            y += row_h

    os.makedirs(output_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(image_path))[0]
    out_path = os.path.join(output_dir, f"{stem}_evidence.png")
    canvas.save(out_path)
    return out_path
