"""CSV import helpers (no Django imports, so they are easy to test)."""
import csv
import re

LAT_RANGE = (37.0, 46.0)      # Uzbekistan, with a safety margin
LON_RANGE = (55.5, 73.5)
DEFAULT_CATEGORY = "Boshqa"


def read_rows(path):
    """Yield (line_number, {column: text}) from a CSV saved by Excel / Google Sheets."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        for line, row in enumerate(csv.DictReader(f, dialect=dialect), start=2):
            yield line, {
                k.strip().lower(): (v or "").strip()
                for k, v in row.items() if isinstance(k, str) and not isinstance(v, list)
            }


def parse_int(value):
    digits = re.sub(r"\D", "", value or "")
    return int(digits) if digits else None


def parse_images(value):
    """'a.jpg; b.png' -> ['a.jpg', 'b.png'] (separators: ; or new line)."""
    return [p.strip() for p in re.split(r"[;\n]+", value or "") if p.strip()]


def parse_coords(row):
    """Return (lat, lon) from 'latitude'+'longitude' or one 'coordinates' cell like '41.31, 69.27'."""
    lat, lon = row.get("latitude", ""), row.get("longitude", "")
    if lat and lon:
        nums = [lat, lon]
    else:
        nums = re.findall(r"-?\d+(?:[.,]\d+)?", row.get("coordinates", ""))
    if len(nums) != 2:
        return None, None
    try:
        return tuple(float(n.replace(",", ".")) for n in nums)
    except ValueError:
        return None, None


def validate_row(row):
    """Return (clean_data, errors). Rows with errors are skipped by the command."""
    errors = []
    name, address = row.get("name", ""), row.get("address", "")
    if not name:
        errors.append("name is empty")
    if not address:
        errors.append("address is empty")

    lat, lon = parse_coords(row)
    if lat is None:
        errors.append("coordinates missing (use latitude+longitude or 'coordinates')")
    elif not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]):
        errors.append(f"coordinates {lat}, {lon} are outside Uzbekistan (lat/lon swapped?)")

    pmin, pmax = parse_int(row.get("price_min")), parse_int(row.get("price_max"))
    if pmin is None and pmax is not None:
        pmin = pmax
    if pmax is None and pmin is not None:
        pmax = pmin
    if pmin is not None and pmax is not None and pmin > pmax:
        errors.append("price_min is greater than price_max")

    website = row.get("website", "")
    if website and not re.match(r"^https?://", website, re.IGNORECASE):
        website = "https://" + website

    course = row.get("course", "")
    data = {
        "name": name, "address": address, "latitude": lat, "longitude": lon,
        "phone": row.get("phone", ""), "website": website,
        "instagram": row.get("instagram", ""), "telegram": row.get("telegram", ""),
        "working_hours": row.get("working_hours", ""), "description": row.get("description", ""),
        "course": course, "category": row.get("category", "") or DEFAULT_CATEGORY,
        "price_min": pmin, "price_max": pmax, "duration": row.get("duration", ""),
        "images": parse_images(row.get("images", "")),
    }
    return data, errors
