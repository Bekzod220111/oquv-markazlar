from django.test import TestCase

from .models import Center, Course


class CourseGroupingTests(TestCase):
    """Bir xil nomli kurslar (har markazda alohida qator) bitta taklifga birlashadi."""

    @classmethod
    def setUpTestData(cls):
        cls.x = Center.objects.create(name="X Center", address="A", latitude=41.30, longitude=69.20)
        cls.y = Center.objects.create(name="Y Center", address="B", latitude=41.31, longitude=69.21)
        cls.gone = Center.objects.create(name="Gone", address="C", latitude=41.32, longitude=69.22, is_active=False)
        for center, price in ((cls.x, 400000), (cls.y, 600000), (cls.gone, 100000)):
            Course.objects.create(name="Ingliz tili", price=price).centers.add(center)

    def ids(self, **params):
        r = self.client.get("/api/centers/", params)
        self.assertEqual(r.status_code, 200, r.content)
        return {c["id"] for c in r.json()}

    def test_suggest_returns_one_item_per_course_name(self):
        d = self.client.get("/api/suggest/", {"q": "ingliz"}).json()
        self.assertEqual(len(d["courses"]), 1)
        self.assertEqual(d["courses"][0]["name"], "Ingliz tili")
        self.assertEqual(d["courses"][0]["center_count"], 2)  # faol bo'lmagan markaz sanalmaydi
        self.assertNotIn("id", d["courses"][0])

    def test_course_filter_by_key_returns_all_centers_with_own_prices(self):
        key = self.client.get("/api/suggest/", {"q": "ingliz"}).json()["courses"][0]["key"]
        self.assertEqual(self.ids(course=key), {self.x.id, self.y.id})
        data = {c["id"]: c for c in self.client.get("/api/centers/", {"course": key}).json()}
        self.assertEqual((data[self.x.id]["price_min"], data[self.x.id]["price_max"]), (400000, 400000))
        self.assertEqual((data[self.y.id]["price_min"], data[self.y.id]["price_max"]), (600000, 600000))

    def test_unknown_key_returns_nothing(self):
        self.assertEqual(self.ids(course="mavjud-emas"), set())
