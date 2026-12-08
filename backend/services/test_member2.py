"""Self-test for the member 2 modules.

Run it from the folder that holds the modules:

    python test_member2.py           # everything (the OCR part takes a minute)
    python test_member2.py --fast    # skip the OCR tests

It builds its own test files in a temporary folder, so it needs no data.
Exit code 0 means every test passed. It also works with pytest.
"""
import json
import os
import random
import sys
import tempfile

from PIL import Image

from evidence import create_evidence_image
from invoice_generator import make_invoice_data, save_original, tamper
from invoice_validation import extract_fields, validate_invoice
from pipeline import analyze_image, analyze_invoice

WORK = tempfile.mkdtemp(prefix="member2_test_")
OUT = os.path.join(WORK, "outputs")


def _path(name):
    return os.path.join(WORK, name)


def _make_files():
    """Create one good invoice, one tampered copy, and a set of awkward uploads."""
    data = make_invoice_data(1, random.Random(42))
    save_original(data, _path("invoice.jpg"))
    tamper(_path("invoice.jpg"), data, "total_changed", _path("tampered.jpg"))

    page = Image.open(_path("invoice.jpg"))
    page.save(_path("invoice.png"))                                   # not JPEG
    page.convert("L").save(_path("gray.jpg"), quality=90)             # 1 channel
    page.convert("RGBA").save(_path("alpha.png"))                     # 4 channels
    page.convert("P").save(_path("palette.png"))                      # palette mode
    page.resize((3720, 5262)).save(_path("large.jpg"), quality=85)    # 19.6 megapixels
    Image.new("RGB", (20, 20), "white").save(_path("tiny.jpg"))       # too small

    # Photo stored sideways with an EXIF "rotate" note, like many phone cameras
    exif = Image.Exif()
    exif[0x0112] = 6
    page.rotate(90, expand=True).save(_path("rotated.jpg"), quality=90, exif=exif)

    # A picture that is not an invoice
    rng = random.Random(7)
    noise = Image.new("RGB", (64, 48))
    noise.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256))
                   for _ in range(64 * 48)])
    noise.resize((640, 480), Image.BICUBIC).save(_path("photo.jpg"), quality=85)

    open(_path("empty.jpg"), "wb").close()                            # 0 bytes
    with open(_path("text.jpg"), "w") as f:                           # wrong content
        f.write("this is not an image")
    with open(_path("fake.pdf"), "wb") as f:
        f.write(b"%PDF-1.4 not really a pdf")
    with open(_path("invoice.jpg"), "rb") as f:                       # cut in half
        half = f.read()
    with open(_path("truncated.jpg"), "wb") as f:
        f.write(half[: len(half) // 2])
    return data


# ---------------------------------------------------------------- tests
def test_good_invoice_image():
    result = analyze_image(_path("invoice.jpg"), OUT)
    assert result["status"] == "ok" and result["error"] is None
    assert result["ela"]["verdict"] == "No Strong Evidence", result["ela"]
    assert result["flags"] == []
    assert os.path.isfile(result["ela"]["ela_image_path"])
    json.dumps(result)                                   # must be JSON-safe


def test_tampered_invoice_image():
    result = analyze_image(_path("tampered.jpg"), OUT)
    assert result["status"] == "ok"
    assert result["ela"]["verdict"] == "Possible Editing", result["ela"]
    assert len(result["flags"]) == 2                     # editing software + ELA


def test_other_image_modes_do_not_crash():
    for name in ["invoice.png", "gray.jpg", "alpha.png", "palette.png", "large.jpg",
                 "rotated.jpg", "photo.jpg"]:
        result = analyze_image(_path(name), OUT)
        assert result["status"] == "ok", (name, result["error"])
        json.dumps(result)


def test_png_is_marked_not_reliable():
    result = analyze_image(_path("invoice.png"), OUT)
    assert result["ela"]["reliable"] is False
    assert result["ela"]["verdict"].startswith("Not Reliable")


def test_bad_uploads_return_an_error_instead_of_raising():
    bad = ["missing.jpg", "empty.jpg", "text.jpg", "fake.pdf", "truncated.jpg", "tiny.jpg"]
    for name in bad:
        for function in (analyze_image, analyze_invoice):
            result = function(_path(name))
            assert result["status"] == "error", (name, function.__name__)
            assert isinstance(result["error"], str) and result["error"]
            assert result["flags"] == []
            json.dumps(result)
    for value in (None, 123, ""):
        assert analyze_image(value)["status"] == "error"
        assert analyze_invoice(value)["status"] == "error"


def test_validation_rules_without_ocr():
    lines = ["Nile Tech INVOICE", "Invoice No: INV-001", "Date: 2026-09-03",
             "Description Qty Price Amount", "Mouse 02 350.00 700.00",
             "Subtotal: 700.00", "Tax (14%): 98.00", "Total: 798.00"]
    assert validate_invoice(extract_fields(lines))["status"] == "Passed"

    def failed(changed_line, index):
        edited = list(lines)
        edited[index] = changed_line
        return validate_invoice(extract_fields(edited))["failed_checks"]

    assert failed("Total: 1798.00", 7) == ["total_matches"]
    assert failed("Total: 1233", 7) == ["total_matches"]              # no decimals
    assert failed("Date: 2026-02-31", 2) == ["date_format"]
    assert "line_item_math" in failed("Mouse 02 350.00 900.00", 4)
    assert "required_fields" in failed("Invoice No:", 1)
    assert failed("Tax (14%): 50.00", 6) == ["tax_matches_rate", "total_matches"]


def test_invoice_ocr_good_and_tampered():
    good = analyze_invoice(_path("invoice.jpg"))
    assert good["status"] == "ok"
    assert good["validation"]["status"] == "Passed", good["validation"]
    assert len(good["raw_text"]) == len(good["text_boxes"])
    json.dumps(good)

    bad = analyze_invoice(_path("tampered.jpg"))
    assert bad["validation"]["failed_checks"] == ["total_matches"], bad["validation"]


def test_invoice_ocr_on_awkward_files():
    for name in ["large.jpg", "rotated.jpg", "gray.jpg", "invoice.png"]:
        result = analyze_invoice(_path(name))
        assert result["status"] == "ok", (name, result["error"])
        assert result["validation"]["status"] == "Passed", (name, result["validation"])


def test_non_invoice_is_not_applicable():
    result = analyze_invoice(_path("photo.jpg"))
    assert result["status"] == "ok"
    assert result["validation"]["status"] == "Not Applicable"
    assert result["flags"] == []


def test_evidence_image():
    for name in ["invoice.jpg", "tampered.jpg", "rotated.jpg", "photo.jpg"]:
        image_result = analyze_image(_path(name), OUT)
        path = create_evidence_image(_path(name), image_result,
                                     analyze_invoice(_path(name)), OUT)
        assert path and os.path.isfile(path), name
    assert create_evidence_image(_path("empty.jpg"), analyze_image(_path("empty.jpg"))) is None


FAST_TESTS = [test_good_invoice_image, test_tampered_invoice_image,
              test_other_image_modes_do_not_crash, test_png_is_marked_not_reliable,
              test_validation_rules_without_ocr]
OCR_TESTS = [test_bad_uploads_return_an_error_instead_of_raising,
             test_invoice_ocr_good_and_tampered, test_invoice_ocr_on_awkward_files,
             test_non_invoice_is_not_applicable, test_evidence_image]

_make_files()

if __name__ == "__main__":
    tests = FAST_TESTS if "--fast" in sys.argv else FAST_TESTS + OCR_TESTS
    failures = 0
    for test in tests:
        try:
            test()
            print(f"PASS  {test.__name__}")
        except Exception as error:
            failures += 1
            print(f"FAIL  {test.__name__}: {type(error).__name__}: {error}")
    print()
    print(f"{len(tests) - failures} of {len(tests)} tests passed.")
    sys.exit(1 if failures else 0)
