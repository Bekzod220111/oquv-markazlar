from django.db import migrations


def copy_subject_names_to_courses(apps, schema_editor):
    Course = apps.get_model("centers", "Course")
    database = schema_editor.connection.alias

    courses = Course.objects.using(database).select_related("category").iterator()
    for course in courses:
        existing_names = course.alternative_names or ""
        names = []
        seen = set()
        for value in (existing_names, course.category.name, course.category.alternative_names):
            for name in (value or "").split(","):
                name = name.strip()
                key = name.casefold()
                if name and key not in seen:
                    names.append(name)
                    seen.add(key)

        updated_names = ", ".join(names)
        if updated_names != existing_names:
            Course.objects.using(database).filter(pk=course.pk).update(alternative_names=updated_names)


class Migration(migrations.Migration):

    dependencies = [
        ("centers", "0006_remove_discoveredcenter_unique_discovered_center_source_id_and_more"),
    ]

    operations = [
        migrations.RunPython(copy_subject_names_to_courses, migrations.RunPython.noop),
    ]
