import unittest

from centers.importing import parse_coords, parse_images, parse_int, validate_row


class ImportHelperTests(unittest.TestCase):
    def test_parse_int(self):
        self.assertEqual(parse_int("1 200 000 so'm"), 1200000)
        self.assertEqual(parse_int("450.000"), 450000)
        self.assertIsNone(parse_int(""))

    def test_images(self):
        self.assertEqual(parse_images("a.jpg; b.png"), ["a.jpg", "b.png"])
        self.assertEqual(parse_images(""), [])

    def test_coords(self):
        self.assertEqual(parse_coords({"coordinates": "41.3111, 69.2797"}), (41.3111, 69.2797))
        self.assertEqual(parse_coords({"coordinates": "41,3111 69,2797"}), (41.3111, 69.2797))
        self.assertEqual(parse_coords({"latitude": "41.3", "longitude": "69.2"}), (41.3, 69.2))
        self.assertEqual(parse_coords({}), (None, None))

    def test_valid_row(self):
        row = {"name": "A", "address": "B", "coordinates": "41.3, 69.2", "website": "a.uz",
               "course": "IELTS", "price_min": "500000"}
        data, errors = validate_row(row)
        self.assertEqual(errors, [])
        self.assertEqual(data["website"], "https://a.uz")
        self.assertEqual((data["price_min"], data["price_max"]), (500000, 500000))
        self.assertEqual(data["category"], "Boshqa")

    def test_errors(self):
        _, e = validate_row({"name": "", "address": "", "coordinates": ""})
        self.assertEqual(len(e), 3)
        _, e = validate_row({"name": "A", "address": "B", "coordinates": "69.2, 41.3"})  # swapped
        self.assertTrue(any("outside Uzbekistan" in x for x in e))
        _, e = validate_row({"name": "A", "address": "B", "coordinates": "41.3, 69.2",
                             "price_min": "900", "price_max": "100"})
        self.assertTrue(any("greater" in x for x in e))


if __name__ == "__main__":
    unittest.main()
