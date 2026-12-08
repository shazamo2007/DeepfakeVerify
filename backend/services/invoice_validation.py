"""Turn OCR lines into invoice fields, then check the fields with simple rules."""
import re
from datetime import datetime

TAX_RATE = 0.14
TOLERANCE = 0.01                 # allowed rounding difference in money checks
REQUIRED_FIELDS = ["invoice_number", "company_name", "date", "items", "total"]

MONEY = r"\d+[.,]\d{2}"
LOOSE_MONEY = r"\d+(?:[.,]\d{2})?"      # decimals optional, for the totals lines
ITEM_PATTERN = re.compile(
    rf"^(?P<description>.+?)\s+(?P<qty>\d+)\s+(?P<price>{MONEY})\s+(?P<amount>{MONEY})$")


def to_number(text):
    """'1200,00' or '1200.00' -> 1200.0"""
    return float(text.replace(",", "."))


def _find_money(lines, label):
    """Return the amount on the first line that starts with `label`."""
    for line in lines:
        if re.match(label, line, re.IGNORECASE):
            # Totals may be written without decimals ("Total: 1233"), so accept both.
            amounts = re.findall(LOOSE_MONEY, line)
            if amounts:
                return to_number(amounts[-1])
    return None


def extract_fields(lines):
    """Pull the invoice fields out of the OCR lines. Missing fields stay None."""
    fields = {"company_name": None, "invoice_number": None, "date": None,
              "items": [], "subtotal": None, "tax": None, "total": None}

    # The company name is the first line, next to the word INVOICE.
    if lines:
        name = re.sub(r"\bINVOICE\b", "", lines[0]).strip()
        fields["company_name"] = name or None

    for line in lines:
        match = re.match(r"Invoice\s*No\W*(\w.*)$", line, re.IGNORECASE)
        if match:
            fields["invoice_number"] = match.group(1).strip()
        match = re.match(r"Date\W*(\w.*)$", line, re.IGNORECASE)
        if match:
            fields["date"] = match.group(1).strip().replace(" ", "")

    # Item rows sit between the table header and the Subtotal line.
    in_table = False
    for line in lines:
        if re.match(r"Description", line, re.IGNORECASE):
            in_table = True
            continue
        if re.match(r"Sub\s*total", line, re.IGNORECASE):
            break
        if in_table:
            match = ITEM_PATTERN.match(line)
            if match:
                fields["items"].append({
                    "description": match.group("description").strip(),
                    "qty": int(match.group("qty")),
                    "unit_price": to_number(match.group("price")),
                    "amount": to_number(match.group("amount")),
                })

    fields["subtotal"] = _find_money(lines, r"Sub\s*total")
    fields["tax"] = _find_money(lines, r"Tax")
    fields["total"] = _find_money(lines, r"Total")
    return fields


def _check(name, passed, detail):
    status = "Skipped" if passed is None else ("Passed" if passed else "Failed")
    return {"check": name, "status": status, "detail": detail}


def _close(a, b):
    return abs(a - b) <= TOLERANCE


def validate_invoice(fields):
    """Run every rule. Returns {status, checks} where status is Passed or Failed."""
    checks = []

    # 1. Required fields exist
    missing = [name for name in REQUIRED_FIELDS if not fields.get(name)]
    checks.append(_check("required_fields", not missing,
                         f"Missing: {', '.join(missing)}" if missing else "All present"))

    # 2. Date is a real calendar date in YYYY-MM-DD
    date = fields.get("date")
    if date is None:
        checks.append(_check("date_format", None, "No date found"))
    else:
        try:
            datetime.strptime(date, "%Y-%m-%d")
            checks.append(_check("date_format", True, date))
        except ValueError:
            checks.append(_check("date_format", False, f"Invalid date: {date}"))

    # 3. Each row: qty x unit price = amount
    items = fields.get("items") or []
    if not items:
        checks.append(_check("line_item_math", None, "No items found"))
    else:
        wrong = [i["description"] for i in items
                 if not _close(i["qty"] * i["unit_price"], i["amount"])]
        checks.append(_check("line_item_math", not wrong,
                             f"Wrong amount on: {', '.join(wrong)}" if wrong
                             else f"{len(items)} rows correct"))

    # 4. Sum of the rows = subtotal
    subtotal, tax, total = fields.get("subtotal"), fields.get("tax"), fields.get("total")
    if not items or subtotal is None:
        checks.append(_check("subtotal_matches_items", None, "Items or subtotal missing"))
    else:
        items_sum = sum(i["amount"] for i in items)
        checks.append(_check("subtotal_matches_items", _close(items_sum, subtotal),
                             f"Items sum {items_sum:.2f}, subtotal {subtotal:.2f}"))

    # 5. Tax = 14% of subtotal
    if subtotal is None or tax is None:
        checks.append(_check("tax_matches_rate", None, "Subtotal or tax missing"))
    else:
        expected = round(subtotal * TAX_RATE, 2)
        checks.append(_check("tax_matches_rate", _close(expected, tax),
                             f"Expected {expected:.2f}, found {tax:.2f}"))

    # 6. Subtotal + tax = total
    if None in (subtotal, tax, total):
        checks.append(_check("total_matches", None, "Subtotal, tax or total missing"))
    else:
        checks.append(_check("total_matches", _close(subtotal + tax, total),
                             f"Expected {subtotal + tax:.2f}, found {total:.2f}"))

    failed = [c["check"] for c in checks if c["status"] != "Passed"]
    return {"status": "Failed" if failed else "Passed",
            "failed_checks": failed, "checks": checks}
