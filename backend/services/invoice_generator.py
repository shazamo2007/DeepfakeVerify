"""Synthetic invoice generator: clean originals plus tampered copies for testing.

All company names and numbers are made up. No real documents are used.
"""
import csv
import os
import random

from PIL import Image, ImageDraw, ImageFont

PAGE_W, PAGE_H = 1240, 1754          # A4 at 150 DPI
TAX_RATE = 0.14
ORIGINAL_QUALITY = 90                # JPEG quality of the "scanned" original
TAMPERED_QUALITY = 95                # quality used when the edited copy is re-saved

COMPANIES = [
    "Nile Tech Supplies", "Delta Office Solutions", "Cairo Digital Systems",
    "Pyramid Hardware Co", "Red Sea Trading",
]
CATALOG = [
    ("Wireless Mouse", 350), ("Mechanical Keyboard", 1200), ("USB-C Hub", 650),
    ("Laptop Stand", 480), ("HDMI Cable", 150), ("Webcam HD", 900),
    ("External SSD 1TB", 2750), ("Monitor 24 inch", 4200), ("Office Chair", 3100),
    ("Desk Lamp", 420), ("Printer Paper Box", 260), ("Network Switch", 1850),
]

# x positions of the table columns
COL_DESC, COL_QTY, COL_PRICE, COL_AMOUNT = 100, 640, 800, 1000
LABEL_X, VALUE_X = 100, 330
TOTALS_LABEL_X = 700


def _font(size, bold=False):
    """Find a TrueType font that exists on Colab, Linux or Windows."""
    try:
        from matplotlib import font_manager
        weight = "bold" if bold else "normal"
        path = font_manager.findfont(
            font_manager.FontProperties(family="DejaVu Sans", weight=weight))
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default(size)


def make_invoice_data(index, rng):
    """Build one consistent invoice (the arithmetic is always correct)."""
    items = []
    for desc, price in rng.sample(CATALOG, rng.randint(3, 5)):
        qty = rng.randint(1, 6)
        items.append({"description": desc, "qty": qty,
                      "unit_price": float(price), "amount": float(qty * price)})
    subtotal = sum(i["amount"] for i in items)
    tax = round(subtotal * TAX_RATE, 2)
    return {
        "company": COMPANIES[(index - 1) % len(COMPANIES)],
        "invoice_number": f"INV-{index:03d}",
        "date": f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
        "items": items,
        "subtotal": subtotal,
        "tax": tax,
        "total": round(subtotal + tax, 2),
    }


def layout(data):
    """Return {field_name: (x, y)} for every value we may want to edit later."""
    pos = {"company": (100, 90), "invoice_number": (VALUE_X, 250), "date": (VALUE_X, 310)}
    y = 480
    for n, _ in enumerate(data["items"]):
        pos[f"item_{n}"] = (COL_DESC, y)
        y += 60
    y += 40
    pos["subtotal"] = (COL_AMOUNT, y)
    pos["tax"] = (COL_AMOUNT, y + 60)
    pos["total"] = (COL_AMOUNT, y + 120)
    return pos


def render_invoice(data):
    """Draw the invoice on a white A4 page and return a PIL image."""
    img = Image.new("RGB", (PAGE_W, PAGE_H), "white")
    d = ImageDraw.Draw(img)
    big, head, body = _font(52, True), _font(30, True), _font(30)
    pos = layout(data)

    d.text(pos["company"], data["company"], font=big, fill="black")
    d.text((960, 100), "INVOICE", font=head, fill=(60, 60, 60))
    d.line((100, 190, PAGE_W - 100, 190), fill="black", width=3)

    d.text((LABEL_X, 250), "Invoice No:", font=head, fill="black")
    d.text(pos["invoice_number"], data["invoice_number"], font=body, fill="black")
    d.text((LABEL_X, 310), "Date:", font=head, fill="black")
    d.text(pos["date"], data["date"], font=body, fill="black")

    for x, title in [(COL_DESC, "Description"), (COL_QTY, "Qty"),
                     (COL_PRICE, "Price"), (COL_AMOUNT, "Amount")]:
        d.text((x, 410), title, font=head, fill="black")
    d.line((100, 460, PAGE_W - 100, 460), fill="black", width=2)

    for n, item in enumerate(data["items"]):
        _, y = pos[f"item_{n}"]
        d.text((COL_DESC, y), item["description"], font=body, fill="black")
        d.text((COL_QTY, y), f"{item['qty']:02d}", font=body, fill="black")
        d.text((COL_PRICE, y), f"{item['unit_price']:.2f}", font=body, fill="black")
        d.text((COL_AMOUNT, y), f"{item['amount']:.2f}", font=body, fill="black")

    y = pos["subtotal"][1]
    d.line((TOTALS_LABEL_X, y - 20, PAGE_W - 100, y - 20), fill="black", width=2)
    d.text((TOTALS_LABEL_X, y), "Subtotal:", font=head, fill="black")
    d.text(pos["subtotal"], f"{data['subtotal']:.2f}", font=body, fill="black")
    d.text((TOTALS_LABEL_X, y + 60), "Tax (14%):", font=head, fill="black")
    d.text(pos["tax"], f"{data['tax']:.2f}", font=body, fill="black")
    d.text((TOTALS_LABEL_X, y + 120), "Total:", font=head, fill="black")
    d.text(pos["total"], f"{data['total']:.2f}", font=body, fill="black")

    d.text((100, PAGE_H - 120), "Thank you for your business.", font=body, fill=(90, 90, 90))
    return img


def _software_exif(name):
    exif = Image.Exif()
    exif[0x0131] = name          # 0x0131 = Software tag
    return exif


def save_original(data, path):
    render_invoice(data).save(
        path, "JPEG", quality=ORIGINAL_QUALITY,
        exif=_software_exif("DeepfakeVerify Invoice Generator 1.0"))


def _overwrite(img, xy, new_text, width, font, height=44):
    """Cover a value with a white box and write a new value on top of it."""
    d = ImageDraw.Draw(img)
    x, y = xy
    d.rectangle((x - 6, y - 6, x + width, y + height), fill="white")
    if new_text:
        d.text((x, y), new_text, font=font, fill="black")


def tamper(original_path, data, kind, out_path):
    """Open the saved original JPEG, edit one field, and re-save it.

    This copies what a real forger does: edit an already-compressed image
    in an image editor and export it again.
    """
    img = Image.open(original_path).convert("RGB")
    pos = layout(data)
    body, big = _font(30), _font(52, True)

    if kind == "total_changed":
        change = f"total {data['total']:.2f} -> {data['total'] + 1000:.2f}"
        _overwrite(img, pos["total"], f"{data['total'] + 1000:.2f}", 180, body)
    elif kind == "date_changed":
        change = f"date {data['date']} -> 2026-02-31 (impossible date)"
        _overwrite(img, pos["date"], "2026-02-31", 260, body)
    elif kind == "item_amount_changed":
        item = data["items"][0]
        new_amount = item["amount"] + 500
        change = f"first item amount {item['amount']:.2f} -> {new_amount:.2f}"
        _overwrite(img, (COL_AMOUNT, pos["item_0"][1]), f"{new_amount:.2f}", 180, body)
    elif kind == "invoice_number_removed":
        change = f"invoice number {data['invoice_number']} erased"
        _overwrite(img, pos["invoice_number"], "", 260, body)
    elif kind == "company_changed":
        change = f"company {data['company']} -> Global Imports LLC"
        _overwrite(img, pos["company"], "Global Imports LLC", 820, big, height=70)
    else:
        raise ValueError(f"Unknown tamper kind: {kind}")

    img.save(out_path, "JPEG", quality=TAMPERED_QUALITY,
             exif=_software_exif("Adobe Photoshop 25.0 (simulated)"))
    return change


TAMPER_KINDS = ["total_changed", "date_changed", "item_amount_changed",
                "invoice_number_removed", "company_changed"]


def generate_dataset(out_dir, count=5, seed=42):
    """Create `count` original invoices, one tampered copy of each, and a CSV manifest."""
    os.makedirs(out_dir, exist_ok=True)
    rng = random.Random(seed)
    rows = []
    for i in range(1, count + 1):
        data = make_invoice_data(i, rng)
        kind = TAMPER_KINDS[(i - 1) % len(TAMPER_KINDS)]
        original = os.path.join(out_dir, f"invoice_{i:03d}_original.jpg")
        modified = os.path.join(out_dir, f"invoice_{i:03d}_{kind}.jpg")
        save_original(data, original)
        change = tamper(original, data, kind, modified)
        rows.append({
            "original_file": os.path.basename(original),
            "modified_file": os.path.basename(modified),
            "modification_label": kind,
            "change": change,
        })
    with open(os.path.join(out_dir, "manifest.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return rows
