"""Import centers and their courses from a CSV file.

    python manage.py import_centers centers.csv --dry-run   # check only, saves nothing
    python manage.py import_centers centers.csv             # really import

One row = one center + (optionally) one course. Put several rows with the same
name + address to give a center several courses.

Photos: put the files in a folder, list their names in the "images" column
(separated by ;) and pass the folder:

    python manage.py import_centers centers.csv --images-dir import_images
"""
from django.core.management.base import BaseCommand

from centers.import_service import attach_images, run_import, save_row

__all__ = ["attach_images", "save_row"]


class Command(BaseCommand):
    help = "Import centers and courses from a CSV file (see docs)."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--dry-run", action="store_true", help="Validate and report, but save nothing.")
        parser.add_argument("--images-dir", default=None, help="Folder with the photo files named in the 'images' column.")

    def handle(self, *args, **opts):
        result = run_import(opts["path"], opts["images_dir"], opts["dry_run"])
        for line, msg in result["errors"]:
            self.stderr.write(f"Line {line}: {msg}")
        for msg in result["warnings"]:
            self.stderr.write(f"Warning: {msg}")
        prefix = "DRY RUN (nothing saved): " if opts["dry_run"] else ""
        self.stdout.write(self.style.SUCCESS(
            f"{prefix}{result['created']} created, {result['updated']} updated, {len(result['errors'])} rows skipped."
        ))
