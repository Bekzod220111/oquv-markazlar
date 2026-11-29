"""Import centers and their courses from a CSV file.

    python manage.py import_centers centers.csv --dry-run   # check only, saves nothing
    python manage.py import_centers centers.csv             # really import

One row = one center + (optionally) one course. Put several rows with the same
name + address to give a center several courses.

Photos: put the files in a folder, list their names in the "images" column
(separated by ;) and pass the folder:

    python manage.py import_centers centers.csv --images-dir import_images
"""
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify
from PIL import Image

from centers.importing import read_rows, validate_row
from centers.models import Center, CenterImage, Course, Subject

MAX_IMAGE_BYTES = 5 * 1024 * 1024

CENTER_TEXT_FIELDS = ("phone", "website", "instagram", "telegram", "working_hours", "description")


def get_subject(name):
    subject = Subject.objects.filter(name__iexact=name).first()
    if subject:
        return subject
    base = slugify(name) or "subject"
    slug, n = base, 2
    while Subject.objects.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return Subject.objects.create(name=name, slug=slug)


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


def save_row(d, images_dir=None, dry_run=False):
    """Create or update one center (+ course). Returns ('created'|'updated', warnings)."""
    center = Center.objects.filter(name__iexact=d["name"], address__iexact=d["address"]).first()
    status = "updated"
    if center is None:
        center, status = Center(name=d["name"], address=d["address"], is_active=True), "created"
    center.latitude, center.longitude = d["latitude"], d["longitude"]
    for field in CENTER_TEXT_FIELDS:
        if d[field]:                      # never overwrite existing data with an empty cell
            setattr(center, field, d[field])
    center.save()

    if d["course"]:
        subject = get_subject(d["category"])
        center.subjects.add(subject)
        # Prices live on Course in this project, so each center gets its own Course row.
        course = Course.objects.filter(centers=center, name__iexact=d["course"], category=subject).first()
        if course is None:
            course = Course.objects.create(name=d["course"], category=subject)
            course.centers.add(center)
        if d["price_min"] is not None:
            course.price_min, course.price_max = d["price_min"], d["price_max"]
        if d["duration"]:
            course.duration = d["duration"]
        course.save()
    return status, attach_images(center, d["images"], images_dir, dry_run)


class Command(BaseCommand):
    help = "Import centers and courses from a CSV file (see docs)."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--dry-run", action="store_true", help="Validate and report, but save nothing.")
        parser.add_argument("--images-dir", default=None, help="Folder with the photo files named in the 'images' column.")

    def handle(self, *args, **opts):
        counts, errors, warnings = {"created": 0, "updated": 0}, [], []
        images_dir = opts["images_dir"]
        if images_dir and not Path(images_dir).is_dir():
            raise CommandError(f"Images folder not found: {images_dir}")
        try:
            rows = list(read_rows(opts["path"]))
        except (OSError, UnicodeDecodeError) as exc:
            raise CommandError(f"Cannot read {opts['path']}: {exc}")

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
                        status, warns = save_row(data, images_dir, opts["dry_run"])
                        counts[status] += 1
                        warnings += warns
                except Exception as exc:  # one bad row must not stop the others
                    errors.append((line, str(exc)))
            if opts["dry_run"]:
                transaction.set_rollback(True)

        for line, msg in errors:
            self.stderr.write(f"Line {line}: {msg}")
        for msg in warnings:
            self.stderr.write(f"Warning: {msg}")
        prefix = "DRY RUN (nothing saved): " if opts["dry_run"] else ""
        self.stdout.write(self.style.SUCCESS(
            f"{prefix}{counts['created']} created, {counts['updated']} updated, {len(errors)} rows skipped."
        ))
