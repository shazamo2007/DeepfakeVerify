"""The two functions handed to the backend (member 3).

    analyze_image(image_path)   -> metadata + ELA
    analyze_invoice(image_path) -> OCR + extracted fields + validation

Both take a file path and return a plain dict that converts to JSON as is.

Neither function raises on a bad upload. Every result has:
    "status": "ok" or "error"
    "error":  None, or a short message that can be shown to the user
Check "status" first. When it is "error" the analysis keys are None or empty.
"""
import os
import time

from ela import analyze_ela
from image_io import check_upload
from invoice_validation import extract_fields, validate_invoice
from metadata import extract_metadata
from ocr import extract_text

NOT_AN_INVOICE = ("This file does not look like an invoice in the supported layout, "
                  "so the invoice rules were not applied.")


def _file_name(image_path):
    try:
        return os.path.basename(os.fspath(image_path))
    except TypeError:
        return str(image_path)


def _finish(result, started):
    result["processing_seconds"] = round(time.time() - started, 2)
    return result


def analyze_image(image_path, output_dir="outputs"):
    """Image forensics for any image: metadata + Error Level Analysis."""
    started = time.time()
    result = {"file_name": _file_name(image_path), "status": "ok", "error": None,
              "metadata": None, "ela": None, "flags": []}

    problem = check_upload(image_path)
    if problem:
        result.update(status="error", error=problem)
        return _finish(result, started)

    try:
        metadata = extract_metadata(image_path)
        ela = analyze_ela(image_path, output_dir=output_dir)
    except Exception as error:
        result.update(status="error", error=f"Image analysis failed ({type(error).__name__}).")
        return _finish(result, started)

    flags = list(metadata["flags"])
    if ela["verdict"] == "Possible Editing":
        box = ela["hotspot_box"]
        flags.append(f"ELA hotspot near x={box['x']}, y={box['y']} "
                     f"(ratio {ela['hotspot_ratio']})")
    result.update(metadata=metadata, ela=ela, flags=flags)
    return _finish(result, started)


def analyze_invoice(image_path):
    """Document analysis for an invoice image: OCR + fields + validation rules.

    validation["status"] is "Passed", "Failed", or "Not Applicable" when the file
    is readable but is not an invoice in the supported layout.
    """
    started = time.time()
    result = {"file_name": _file_name(image_path), "status": "ok", "error": None,
              "fields": None, "validation": None, "ocr_confidence": None,
              "raw_text": [], "text_boxes": [], "flags": []}

    problem = check_upload(image_path)
    if problem:
        result.update(status="error", error=problem)
        return _finish(result, started)

    try:
        text = extract_text(image_path)
        fields = extract_fields(text["lines"])
        validation = validate_invoice(fields)
    except Exception as error:
        result.update(status="error", error=f"Document analysis failed ({type(error).__name__}).")
        return _finish(result, started)

    # A photo or an unrelated document has almost none of the invoice fields.
    # Reporting "validation failed" for it would be misleading.
    found = sum(bool(fields.get(name)) for name in
                ("invoice_number", "date", "items", "subtotal", "total"))
    if found < 2:
        validation = {"status": "Not Applicable", "failed_checks": [], "checks": [],
                      "note": NOT_AN_INVOICE}

    result.update(
        fields=fields,
        validation=validation,
        ocr_confidence=text["mean_confidence"],
        raw_text=text["lines"],
        text_boxes=text["line_boxes"],          # one rectangle per raw_text line
        flags=[f"Validation failed: {name}" for name in validation["failed_checks"]],
    )
    return _finish(result, started)
