"""CSV template upload parsing (TB.2). PDF and Excel are not accepted in this release."""
import csv
import io

REQUIRED_COLUMNS = ["code", "name", "debit", "credit"]
OPTIONAL_COLUMNS = ["prior_year"]


class UploadError(Exception):
    pass


def parse_csv(file_obj, filename=""):
    if not filename.lower().endswith(".csv"):
        raise UploadError("Only the application's CSV template is accepted. PDF and Excel files are not supported.")
    raw = file_obj.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadError("The file is not valid UTF-8 text. Save the template as CSV (UTF-8).")
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    extra = [h for h in headers if h not in REQUIRED_COLUMNS + OPTIONAL_COLUMNS]
    if missing:
        raise UploadError(f"Missing column(s): {', '.join(missing)}. Use the downloaded template.")
    if extra:
        raise UploadError(f"Unexpected column(s): {', '.join(extra)}. Use the downloaded template.")
    rows = []
    for rec in reader:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in rec.items()}
        if not any(row.values()):
            continue  # skip fully blank lines
        rows.append(row)
    if not rows:
        raise UploadError("The file has no trial balance rows.")
    return rows
