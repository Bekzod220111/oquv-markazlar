from pathlib import Path

from django.core.files import File
from django.core.management.base import CommandError
from django.db import transaction
from PIL import Image

from centers.importing import read_rows, validate_row
from centers.models import Center, CenterImage, Course

MAX_IMAGE_BYTES = 5 * 1024 * 1024

CENTER_TEXT_FIELDS = ("phone", "website", "instagram", "telegram", "working_hours", "description")


def attach_images(center, names, images_dir, dry_run):
    """Attach photos from images_dir. Returns a list of warnings (a bad photo never stops the import)."""
    warnings = []
    if not names:
        return warnings
    if images_dir is None:
        return [f"{center.name}: 'images' column ignored (add --images-dir FOLDER)"]
    for name in names:
        path = Path(images_dir) / name
        try:
            if Path(name).name != name:
                raise ValueError("use plain file names, no folders")
            if not path.is_file():
                raise ValueError("file not found")
            if path.stat().st_size > MAX_IMAGE_BYTES:
                raise ValueError("larger than 5 MB")
            with Image.open(path) as im:
                im.verify()
            if CenterImage.objects.filter(center=center, alt=name).exists():
                continue                      # already imported earlier
            if not dry_run:
                with path.open("rb") as fh:
                    CenterImage(center=center, alt=name).image.save(name, File(fh), save=True)
        except Exception as exc:
            warnings.append(f"{center.name}: photo '{name}' skipped ({exc})")
    return warnings


def save_row(data, images_dir=None, dry_run=False):
    """Create or update one center (+ course). Returns ('created'|'updated', warnings)."""
    center = Center.objects.filter(name__iexact=data["name"], address__iexact=data["address"]).first()
    status = "updated"
    if center is None:
        center, status = Center(name=data["name"], address=data["address"], is_active=True), "created"
    center.latitude, center.longitude = data["latitude"], data["longitude"]
    for field in CENTER_TEXT_FIELDS:
        if data[field]:                      # never overwrite existing data with an empty cell
            setattr(center, field, data[field])
    center.save()

    if data["course"]:
        # Prices live on Course in this project, so each center gets its own Course row.
        course = Course.objects.filter(centers=center, name__iexact=data["course"]).first()
        if course is None:
            course = Course.objects.create(name=data["course"])
            course.centers.add(center)
        if data["price"] is not None:
            course.price = data["price"]
        if data["duration"]:
            course.duration = data["duration"]
        course.save()
    return status, attach_images(center, data["images"], images_dir, dry_run)


def run_import(csv_path, images_dir=None, dry_run=False):
    counts, errors, warnings = {"created": 0, "updated": 0}, [], []
    if images_dir and not Path(images_dir).is_dir():
        raise CommandError(f"Images folder not found: {images_dir}")
    try:
        rows = list(read_rows(csv_path))
    except (OSError, UnicodeDecodeError) as exc:
        raise CommandError(f"Cannot read {csv_path}: {exc}")

    with transaction.atomic():
        for line, row in rows:
            if not any(row.values()):
                continue
            data, problems = validate_row(row)
            if problems:
                errors.append((line, "; ".join(problems)))
                continue
            try:
                with transaction.atomic():
                    status, row_warnings = save_row(data, images_dir, dry_run)
                    counts[status] += 1
                    warnings += row_warnings
            except Exception as exc:  # one bad row must not stop the others
                errors.append((line, str(exc)))
        if dry_run:
            transaction.set_rollback(True)

    return {
        "created": counts["created"],
        "updated": counts["updated"],
        "errors": errors,
        "warnings": warnings,
    }
