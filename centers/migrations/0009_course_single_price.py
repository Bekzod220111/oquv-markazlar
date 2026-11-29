from django.db import migrations, models


def copy_price(apps, schema_editor):
    Course = apps.get_model("centers", "Course")
    for course in Course.objects.all():
        course.price = course.price_min if course.price_min is not None else course.price_max
        course.save(update_fields=["price"])


class Migration(migrations.Migration):

    dependencies = [
        ("centers", "0008_remove_center_subjects_remove_course_category_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="course",
            name="price",
            field=models.PositiveIntegerField(blank=True, help_text="Kurs narxi (so'm)", null=True),
        ),
        migrations.RunPython(copy_price, migrations.RunPython.noop),
        migrations.RemoveField(model_name="course", name="price_min"),
        migrations.RemoveField(model_name="course", name="price_max"),
    ]
