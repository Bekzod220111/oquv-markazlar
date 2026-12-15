from pathlib import Path

from django import forms
from django.core.exceptions import ValidationError
from django.forms.widgets import ClearableFileInput

from .import_service import MAX_IMAGE_BYTES

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_IMAGES = 50


class MultipleFileInput(ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        clean_file = super().clean
        if data in self.empty_values:
            return clean_file(data, initial) if self.required else []
        if isinstance(data, (list, tuple)):
            return [clean_file(file, initial) for file in data]
        return [clean_file(data, initial)]


class CSVImportForm(forms.Form):
    csv_file = forms.FileField(label="CSV fayli")
    images = MultipleFileField(required=False, label="Rasmlar")
    dry_run = forms.BooleanField(
        initial=True,
        label="Faqat tekshirish (hech narsa saqlanmasin)",
        required=False,
    )

    def clean_csv_file(self):
        csv_file = self.cleaned_data["csv_file"]
        if Path(csv_file.name).suffix.lower() != ".csv":
            raise ValidationError("Fayl kengaytmasi .csv bo'lishi kerak.")
        if csv_file.size > MAX_CSV_BYTES:
            raise ValidationError("CSV fayl hajmi 2 MB dan oshmasligi kerak.")
        return csv_file

    def clean_images(self):
        images = self.cleaned_data["images"]
        if len(images) > MAX_IMAGES:
            raise ValidationError("Eng ko'pi bilan 50 ta rasm yuklash mumkin.")
        for image in images:
            name = Path(image.name).name
            if name in {"", ".", ".."}:
                raise ValidationError("Rasm faylining nomi bo'sh bo'lishi mumkin emas.")
            if image.size > MAX_IMAGE_BYTES:
                raise ValidationError("Har bir rasm hajmi 5 MB dan oshmasligi kerak.")
        return images
