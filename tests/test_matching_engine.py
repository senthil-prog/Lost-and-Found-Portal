import unittest

try:
    from tests.stub_deps import ensure_test_dependencies
except ImportError:
    from stub_deps import ensure_test_dependencies

ensure_test_dependencies()

from models.matching_engine import MatchingEngine


class TestMatchingEngine(unittest.TestCase):
    """Unit tests for AI-powered lost and found similarity scoring."""

    def test_strong_match_returns_high_score_and_breakdown(self):
        lost_item = {
            "id": 1,
            "user_id": 10,
            "title": "Black Dell Inspiron Laptop",
            "category": "Laptop",
            "description": "15 inch black Dell laptop with a silver sticker inside a grey sleeve",
            "location_name": "Central Library 2nd Floor",
            "latitude": 12.971600,
            "longitude": 77.594600,
        }
        found_item = {
            "id": 2,
            "user_id": 20,
            "title": "Dell Laptop Black",
            "category": "Laptop",
            "description": "Found black Dell Inspiron notebook with silver sticker in gray sleeve",
            "location_name": "Library 2nd Flr Reading Area",
            "latitude": 12.971650,
            "longitude": 77.594620,
        }

        result = MatchingEngine.compare_items(lost_item, found_item)

        self.assertGreaterEqual(result["match_score"], MatchingEngine.STRONG_MATCH_THRESHOLD)
        self.assertTrue(result["is_strong"])
        self.assertEqual(result["confidence_label"], "Strong Match")
        self.assertGreaterEqual(result["name_score"], 75)
        self.assertGreaterEqual(result["description_score"], 60)
        self.assertEqual(result["category_score"], 100)
        self.assertGreaterEqual(result["location_score"], 60)
        self.assertTrue(len(result["reasons"]) >= 2)

    def test_synonym_item_names_and_abbreviated_locations_match(self):
        name_score = MatchingEngine.score_name(
            "Apple AirPods Pro",
            "Wireless Earbuds White",
        )
        self.assertGreaterEqual(name_score, 30)

        loc_score = MatchingEngine.score_location(
            "CS Dept 3rd Flr Lab",
            "CSE Department 3rd Floor Laboratory",
        )
        self.assertGreaterEqual(loc_score, 75)

    def test_different_items_same_category_and_location_do_not_false_positive(self):
        lost_phone = {
            "id": 3,
            "user_id": 11,
            "title": "Apple iPhone 14 Pro",
            "category": "Mobile",
            "description": "Space black iPhone with cracked screen protector",
            "location_name": "Main Canteen",
        }
        found_phone = {
            "id": 4,
            "user_id": 22,
            "title": "Samsung Galaxy S23",
            "category": "Mobile",
            "description": "Blue Samsung android device found near billing counter",
            "location_name": "Main Canteen",
        }

        result = MatchingEngine.compare_items(lost_phone, found_phone)

        self.assertFalse(result["is_strong"])
        self.assertLess(result["match_score"], MatchingEngine.MIN_MATCH_SCORE)

    def test_category_scoring_handles_exact_related_and_other(self):
        self.assertEqual(MatchingEngine.score_category("Wallet", "Wallet"), 100)
        self.assertGreater(MatchingEngine.score_category("Wallet", "ID Card"), 0)
        self.assertEqual(MatchingEngine.score_category("Keys", "Books"), 0)
        self.assertEqual(
            MatchingEngine.score_category(
                "Other",
                "Keys",
                text_a="Silver bike keychain with blue tag",
                text_b="Keys",
            ),
            65,
        )

    def test_location_gps_proximity_boosts_nearby_coordinates(self):
        near_score = MatchingEngine.score_location(
            "Block A",
            "Main Auditorium",
            lat_a=12.9716,
            lng_a=77.5946,
            lat_b=12.9717,
            lng_b=77.5947,
        )
        far_score = MatchingEngine.score_location(
            "Block A",
            "Main Auditorium",
            lat_a=12.9716,
            lng_a=77.5946,
            lat_b=12.9850,
            lng_b=77.6100,
        )
        self.assertGreater(near_score, far_score)

    def test_scores_always_bounded_between_0_and_100(self):
        empty_a = {"title": "", "description": "", "category": "", "location_name": ""}
        empty_b = {"title": "", "description": "", "category": "", "location_name": ""}
        res_empty = MatchingEngine.compare_items(empty_a, empty_b)
        self.assertEqual(res_empty["match_score"], 0)

        identical = {
            "title": "Casio Scientific Calculator fx-991EX",
            "description": "Black scientific calculator with initials ST on back",
            "category": "Other",
            "location_name": "Exam Hall B",
        }
        res_same = MatchingEngine.compare_items(identical, identical)
        self.assertLessEqual(res_same["match_score"], 100)
        self.assertGreaterEqual(res_same["match_score"], 95)


if __name__ == "__main__":
    unittest.main()
