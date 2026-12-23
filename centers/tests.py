from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image as PILImage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

# Create your tests here.
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Center, CenterImage


class ExistingCenterFunctionalityTests(TestCase):
    def setUp(self):
        self.center = Center.objects.create(
            name="Manual Center",
            address="Tashkent",
            latitude=41.311,
            longitude=69.279,
        )
        Center.objects.create(
            name="Inactive Center",
            address="Tashkent",
            latitude=41.312,
            longitude=69.280,
            is_active=False,
        )

    def test_public_centers_api_returns_active_centers(self):
        response = self.client.get("/api/centers/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["name"] for item in response.json()], ["Manual Center"])

    def test_map_page_still_renders_map_and_frontend_script(self):
        response = self.client.get(reverse("map"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="map"')
        self.assertContains(response, 'id="center-sheet"')
        self.assertContains(response, 'id="center-sheet-drag"')
        self.assertContains(response, 'aria-modal="true"')
        self.assertContains(response, "js/map.js")

    def test_admin_can_access_manually_managed_center_forms(self):
        user = get_user_model().objects.create_superuser(
            username="center-admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(user)

        changelist = self.client.get(reverse("admin:centers_center_changelist"))
        change_form = self.client.get(
            reverse("admin:centers_center_change", args=(self.center.pk,))
        )

        self.assertEqual(changelist.status_code, 200)
        self.assertContains(changelist, "Manual Center")
        self.assertEqual(change_form.status_code, 200)
        self.assertNotContains(changelist, "Discover centers")

    def test_admin_lists_courses(self):
        user = get_user_model().objects.create_superuser(
            username="course-admin",
            email="courses@example.com",
            password="test-password",
        )
        self.client.force_login(user)

        courses = self.client.get(reverse("admin:centers_course_changelist"))

        self.assertEqual(courses.status_code, 200)

    def test_subjects_api_route_is_removed(self):
        self.assertEqual(self.client.get("/api/subjects/").status_code, 404)


class CSVAdminImportTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username="csv-admin",
            email="csv-admin@example.com",
            password="test-password",
        )
        self.client.force_login(self.user)
        self.url = reverse("admin:centers_center_import_csv")

    @staticmethod
    def csv_upload(contents, name="centers.csv"):
        return SimpleUploadedFile(name, contents.encode("utf-8"), content_type="text/csv")

    def valid_csv(self, center_name="CSV Import Center"):
        return (
            "name,address,coordinates,course,price,images\n"
            f'{center_name},Tashkent,"41.3, 69.2",IELTS,500000,\n'
        )

    def test_superuser_can_open_import_page_and_changelist_shows_button(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

        changelist = self.client.get(reverse("admin:centers_center_changelist"))
        self.assertEqual(changelist.status_code, 200)
        self.assertContains(changelist, "CSV fayldan import qilish")
        self.assertContains(changelist, f'href="{self.url}"')

    def test_staff_without_add_permission_gets_forbidden(self):
        staff_user = get_user_model().objects.create_user(
            username="csv-staff",
            email="csv-staff@example.com",
            password="test-password",
            is_staff=True,
        )
        self.client.force_login(staff_user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_anonymous_user_is_redirected_to_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])

    def test_dry_run_shows_counts_without_saving(self):
        response = self.client.post(
            self.url,
            {"csv_file": self.csv_upload(self.valid_csv()), "dry_run": "on"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result"]["created"], 1)
        self.assertEqual(response.context["result"]["updated"], 0)
        self.assertEqual(
            Center.objects.filter(name="CSV Import Center").count(),
            0,
        )

    def test_import_saves_centers_when_dry_run_is_disabled(self):
        response = self.client.post(
            self.url,
            {"csv_file": self.csv_upload(self.valid_csv("Saved CSV Center"))},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result"]["created"], 1)
        self.assertTrue(Center.objects.filter(name="Saved CSV Center").exists())

    def test_bad_row_is_reported_and_other_rows_are_imported(self):
        content = (
            "name,address,coordinates,course,price,images\n"
            ',Invalid address,"41.3, 69.2",,,\n'
            'Valid CSV Center,Tashkent,"41.3, 69.2",IELTS,500000,\n'
        )
        response = self.client.post(
            self.url,
            {"csv_file": self.csv_upload(content)},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result"]["errors"], [(2, "name is empty")])
        self.assertTrue(Center.objects.filter(name="Valid CSV Center").exists())

    def test_csv_extension_and_size_are_validated(self):
        wrong_extension = self.client.post(
            self.url,
            {"csv_file": self.csv_upload(self.valid_csv(), "centers.txt")},
        )
        self.assertIn("csv_file", wrong_extension.context["form"].errors)

        too_large = SimpleUploadedFile(
            "large.csv",
            b"x" * (2 * 1024 * 1024 + 1),
            content_type="text/csv",
        )
        oversized = self.client.post(self.url, {"csv_file": too_large})
        self.assertIn("csv_file", oversized.context["form"].errors)

    def test_csv_row_limit_is_validated(self):
        rows = ["name,address,coordinates,course,price,images"]
        rows.extend(f"Center {i},Address,41.3 69.2,IELTS,500000," for i in range(1001))
        response = self.client.post(
            self.url,
            {"csv_file": self.csv_upload("\n".join(rows))},
        )
        self.assertIn("1000 tadan ortiq", response.context["form"].errors["csv_file"][0])

    def test_image_count_and_size_limits_are_validated(self):
        from .forms import CSVImportForm

        too_many_images = [
            SimpleUploadedFile(f"photo-{i}.jpg", b"x", content_type="image/jpeg")
            for i in range(51)
        ]
        count_form = CSVImportForm(
            data={},
            files={
                "csv_file": self.csv_upload(self.valid_csv()),
                "images": too_many_images,
            },
        )
        self.assertFalse(count_form.is_valid())
        self.assertIn("images", count_form.errors)

        oversized_image = SimpleUploadedFile(
            "large.jpg",
            b"x" * (5 * 1024 * 1024 + 1),
            content_type="image/jpeg",
        )
        size_form = CSVImportForm(
            data={},
            files={
                "csv_file": self.csv_upload(self.valid_csv()),
                "images": [oversized_image],
            },
        )
        self.assertFalse(size_form.is_valid())
        self.assertIn("images", size_form.errors)

    def test_image_path_is_reduced_to_a_filename(self):
        csv_text = (
            "name,address,coordinates,course,price,images\n"
            'Safe Image Center,Tashkent,"41.3, 69.2",IELTS,500000,x.jpg\n'
        )
        image_buffer = BytesIO()
        PILImage.new("RGB", (1, 1)).save(image_buffer, format="JPEG")
        image = SimpleUploadedFile("x.jpg", image_buffer.getvalue(), content_type="image/jpeg")
        image.name = "../x.jpg"

        with TemporaryDirectory() as outside_dir:
            with patch(
                "centers.admin.TemporaryDirectory",
                side_effect=lambda: TemporaryDirectory(dir=outside_dir),
            ):
                response = self.client.post(
                    self.url,
                    {
                        "csv_file": self.csv_upload(csv_text),
                        "images": [image],
                        "dry_run": "on",
                    },
                )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["result"]["warnings"], [])
            self.assertFalse((Path(outside_dir) / "x.jpg").exists())

    def test_uploaded_photo_is_persisted_before_temporary_files_are_removed(self):
        from .models import CenterImage

        csv_text = (
            "name,address,coordinates,course,price,images\n"
            'Persisted Image Center,Tashkent,"41.3, 69.2",IELTS,500000,x.jpg\n'
        )
        image_buffer = BytesIO()
        PILImage.new("RGB", (1, 1)).save(image_buffer, format="JPEG")
        image = SimpleUploadedFile("x.jpg", image_buffer.getvalue(), content_type="image/jpeg")

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    self.url,
                    {"csv_file": self.csv_upload(csv_text), "images": [image]},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["result"]["warnings"], [])
                center_image = CenterImage.objects.get(center__name="Persisted Image Center")
                self.assertTrue((Path(media_root) / center_image.image.name).is_file())

    def test_management_command_keeps_its_output(self):
        with TemporaryDirectory() as directory:
            csv_path = Path(directory) / "centers.csv"
            csv_path.write_text(self.valid_csv("Command CSV Center"), encoding="utf-8")
            output = StringIO()
            call_command("import_centers", str(csv_path), "--dry-run", stdout=output, no_color=True)

        self.assertEqual(
            output.getvalue().strip(),
            "DRY RUN (nothing saved): 1 created, 0 updated, 0 rows skipped.",
        )
        self.assertFalse(Center.objects.filter(name="Command CSV Center").exists())


class SearchAndBoundsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .models import Center, Course, Review
        cls.a = Center.objects.create(name="Najot Ta'lim", address="Toshkent", latitude=41.31, longitude=69.28)
        cls.b = Center.objects.create(name="Alpha School", address="Toshkent", latitude=41.35, longitude=69.30)
        cls.off = Center.objects.create(name="Hidden SAT", address="X", latitude=41.33, longitude=69.29, is_active=False)
        cls.far = Center.objects.create(name="Samarqand Edu", address="Samarqand", latitude=39.65, longitude=66.96)
        c1 = Course.objects.create(name="SAT preparation", alternative_names="Imtihonga tayyorlov",
                                   price=450000)
        c1.centers.add(cls.b, cls.off)
        c2 = Course.objects.create(name="Python Backend", alternative_names="Dasturlash",
                                   price=700000)
        c2.centers.add(cls.a)
        c3 = Course.objects.create(
            name="General English",
            price=300000,
            alternative_names="Ingliz tili kursi, Ingliz tili, English, Английский, Chet tillari",
        )
        c3.centers.add(cls.a, cls.far)
        Review.objects.create(center=cls.a, author="A", rating=5)
        Review.objects.create(center=cls.a, author="B", rating=4)

    def ids(self, **params):
        r = self.client.get("/api/centers/", params)
        self.assertEqual(r.status_code, 200, r.content)
        return {c["id"] for c in r.json()}

    def test_sat_variants_find_center_by_course_not_name(self):
        for q in ["SAT", "sat", "SAT preparation", "Подготовка к SAT", "podgotovka k sat"]:
            self.assertEqual(self.ids(q=q), {self.b.id}, q)

    def test_inactive_never_returned(self):
        self.assertNotIn(self.off.id, self.ids())

    def test_language_and_typos(self):
        want = {self.a.id, self.far.id}
        for q in ["Ingliz tili", "english", "Английский", "ingliz", "inglis", "Ingliz tili kursi", "chet tillari"]:
            self.assertEqual(self.ids(q=q), want, q)
        self.assertEqual(self.ids(q="Python"), {self.a.id})
        self.assertEqual(self.ids(q="pyton"), {self.a.id})
        self.assertEqual(self.ids(q="najot"), {self.a.id})
        self.assertEqual(self.ids(q="Najot Talim"), {self.a.id})
        self.assertEqual(self.ids(q="zzzzzz"), set())

    def test_bbox(self):
        got = self.ids(north=41.4, south=41.2, east=69.4, west=69.1)
        self.assertEqual(got, {self.a.id, self.b.id})
        self.assertEqual(self.client.get("/api/centers/", {"north": "x", "south": 1, "east": 1, "west": 1}).status_code, 400)

    def test_new_center_appears_immediately_and_search_cache_refreshes(self):
        from .models import Center
        self.assertEqual(self.ids(q="Brand New"), set())
        n = Center.objects.create(name="Brand New", address="Y", latitude=41.32, longitude=69.2)
        self.assertEqual(self.ids(q="brand new"), {n.id})
        n.is_active = False
        n.save()
        self.assertEqual(self.ids(q="brand new"), set())

    def test_price_range_and_rating(self):
        data = {c["id"]: c for c in self.client.get("/api/centers/").json()}
        self.assertEqual((data[self.a.id]["price_min"], data[self.a.id]["price_max"]), (300000, 700000))
        self.assertEqual(data[self.a.id]["rating"], 4.5)
        self.assertNotIn("courses", data[self.a.id])

    def test_detail_full(self):
        d = self.client.get(f"/api/centers/{self.a.id}/").json()
        self.assertEqual(len(d["courses"]), 2)
        self.assertEqual(len(d["reviews"]), 2)
        self.assertEqual(d["review_count"], 2)
        self.assertIsNone(d["image_url"])
        self.assertEqual(self.client.get(f"/api/centers/{self.off.id}/").status_code, 404)

    def test_detail_image_url_uses_first_center_image(self):
        CenterImage.objects.create(center=self.a, image="centers/first.jpg")
        CenterImage.objects.create(center=self.a, image="centers/second.jpg")

        data = self.client.get(f"/api/centers/{self.a.id}/").json()

        self.assertEqual(data["image_url"], "http://testserver/media/centers/first.jpg")

    def test_home_uses_computed_rating_prices_and_cover_image(self):
        CenterImage.objects.create(center=self.a, image="centers/cover.jpg")

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        center = next(item for item in response.context["centers"] if item.pk == self.a.pk)
        self.assertEqual(center.rating, 4.5)
        self.assertEqual((center.price_min, center.price_max), (300000, 700000))
        self.assertEqual(center.cover_image.image.name, "centers/cover.jpg")
        self.assertEqual(next(item for item in response.context["centers"] if item.pk == self.b.pk).rating, 0)

    def test_about_page_uses_computed_rating_prices_and_center_images(self):
        CenterImage.objects.create(center=self.a, image="centers/cover.jpg")

        response = self.client.get(reverse("about", args=(self.a.pk,)))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "4.5")
        self.assertContains(response, "300000")
        self.assertContains(response, "700000")
        self.assertContains(response, "/media/centers/cover.jpg")

    def test_query_count_is_flat(self):
        self.ids(q="sat")  # cache'ni isitadi
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as ctx:
            self.client.get("/api/centers/", {"q": "sat", "north": 42, "south": 40, "east": 70, "west": 68})
        self.assertLessEqual(len(ctx), 2)

    def test_suggest_and_course_filter(self):
        d = self.client.get("/api/suggest/", {"q": "Подготовка к SAT"}).json()
        self.assertEqual([c["name"] for c in d["courses"]], ["SAT preparation"])
        self.assertEqual(d["courses"][0]["center_count"], 1)  # faol bo'lmagan markaz sanalmaydi
        self.assertEqual([c["id"] for c in d["centers"]], [self.b.id])
        d = self.client.get("/api/suggest/", {"q": "ingliz"}).json()
        self.assertEqual([c["name"] for c in d["courses"]], ["General English"])
        self.assertEqual(
            set(self.client.get("/api/suggest/", {"q": ""}).json()),
            {"courses", "centers"},
        )
        from .models import Course
        cid = Course.objects.get(name="SAT preparation").id
        self.assertEqual(self.ids(course=cid), {self.b.id})
