from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.core.management.base import CommandError
from django.template.response import TemplateResponse
from django.urls import path

from .forms import CSVImportForm
from .import_service import run_import
from .importing import read_rows
from .models import Center, Course, CenterImage, Review


class CenterImageInline(admin.TabularInline):
    model = CenterImage
    extra = 3


class ReviewInline(admin.TabularInline):
    model = Review
    extra = 1


@admin.register(Center)
class CenterAdmin(admin.ModelAdmin):
    change_form_template = "admin/centers/center/change_form.html"
    change_list_template = "admin/centers/center/change_list.html"
    import_template = "admin/centers/center/import_csv.html"
    inlines = [CenterImageInline, ReviewInline]
    list_display = ("name", "address", "rating", "price_min", "price_max", "is_active")
    list_editable = ("is_active",)
    search_fields = ("name", "alternative_names", "address")
    fields = (
        "name", "alternative_names", "description", "address",
        "latitude", "longitude", "phone", "email", "website", "instagram", "telegram",
        "working_hours", "rating", "price_monthly", "price_min", "price_max",
        "image_url", "is_active",
    )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "import-csv/",
                self.admin_site.admin_view(self.import_csv_view),
                name="centers_center_import_csv",
            ),
        ]
        return custom_urls + urls

    def import_csv_view(self, request):
        if not request.user.has_perm("centers.add_center"):
            raise PermissionDenied

        form = CSVImportForm(request.POST or None, request.FILES or None)
        result = None
        if request.method == "POST" and form.is_valid():
            temporary_directory = TemporaryDirectory()
            try:
                root = Path(temporary_directory.name)
                csv_path = root / "upload.csv"
                with csv_path.open("wb") as target:
                    for chunk in form.cleaned_data["csv_file"].chunks():
                        target.write(chunk)

                images_dir = root / "images"
                images_dir.mkdir()
                for image in form.cleaned_data["images"]:
                    image_name = Path(image.name).name
                    if image_name in {"", ".", ".."}:
                        form.add_error("images", "Rasm faylining nomi bo'sh bo'lishi mumkin emas.")
                        break
                    with (images_dir / image_name).open("wb") as target:
                        for chunk in image.chunks():
                            target.write(chunk)

                if not form.errors:
                    try:
                        row_count = sum(1 for _ in read_rows(csv_path))
                    except (OSError, UnicodeDecodeError) as exc:
                        form.add_error("csv_file", f"CSV faylni o'qib bo'lmadi: {exc}")
                    else:
                        if row_count > 1000:
                            form.add_error("csv_file", "CSV faylda 1000 tadan ortiq qator bo'lishi mumkin emas.")
                        else:
                            try:
                                result = run_import(
                                    str(csv_path),
                                    str(images_dir),
                                    form.cleaned_data["dry_run"],
                                )
                            except CommandError as exc:
                                form.add_error("csv_file", str(exc))
            finally:
                temporary_directory.cleanup()

        context = {
            **self.admin_site.each_context(request),
            "title": "CSV import qilish",
            "opts": self.model._meta,
            "form": form,
            "result": result,
        }
        return TemplateResponse(request, self.import_template, context)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("name", "price")
    search_fields = ("name", "alternative_names")
    filter_horizontal = ("centers",)
