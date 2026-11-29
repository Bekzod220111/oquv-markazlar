from django.contrib import admin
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


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("name", "price_min", "price_max")
    search_fields = ("name", "alternative_names")
    filter_horizontal = ("centers",)
