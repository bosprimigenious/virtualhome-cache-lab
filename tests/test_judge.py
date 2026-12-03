"""Positive and negative unit tests for versioned deterministic judge rules."""
import unittest

from cachelab.judge import VERSION, correct, normalize_term


class JudgeTests(unittest.TestCase):
    def test_version_tag_is_explicit(self):
        self.assertEqual(VERSION, "structured-v3-normalized-aliases")

    def test_location_positive_normalizations(self):
        gold = {"object": "plate", "container": "fridge", "room": "livingroom"}
        variants = [
            {"object": "The Plate", "container": "refrigerator", "room": "living room"},
            {"object": "a plates", "container": "the icebox", "room": "living_room"},
            {"object": "PLATE.", "container": "Fridges", "room": "the living room"},
        ]
        for ans in variants:
            with self.subTest(ans=ans):
                self.assertTrue(correct(ans, gold, "location"))

    def test_location_negative_cases_never_pass(self):
        gold = {"object": "plate", "container": "cabinet", "room": "kitchen"}
        wrong_cases = [
            {"object": "plate", "container": "cabinet", "room": "bedroom"},
            {"object": "plate", "container": "fridge", "room": "kitchen"},
            {"object": "plate", "container": None, "room": "kitchen"},
            {"object": "mug", "container": "cabinet", "room": "kitchen"},
            {"object": "plate", "room": "kitchen"},  # missing key
            {},
            None,
        ]
        for ans in wrong_cases:
            with self.subTest(ans=ans):
                self.assertFalse(correct(ans, gold, "location"))

    def test_summary_positive_and_negative_cases(self):
        gold = {
            "microwave": "OFF CLOSED in kitchen",
            "tv": "OFF in livingroom",
            "book": "IDLE in bedroom",
        }
        self.assertTrue(
            correct(
                {
                    "microwave": "closed off in the kitchen",
                    "tv": "off in living room",
                    "book": "idle in bed_room",
                },
                gold,
                "summary",
            )
        )
        # Wrong state must fail
        self.assertFalse(
            correct(
                {
                    "microwave": "ON OPEN in kitchen",
                    "tv": "OFF in livingroom",
                    "book": "IDLE in bedroom",
                },
                gold,
                "summary",
            )
        )
        # Wrong room must fail
        self.assertFalse(
            correct(
                {
                    "microwave": "OFF CLOSED in kitchen",
                    "tv": "OFF in bedroom",
                    "book": "IDLE in bedroom",
                },
                gold,
                "summary",
            )
        )
        # Missing key must fail
        self.assertFalse(
            correct(
                {"microwave": "OFF CLOSED in kitchen", "tv": "OFF in livingroom"},
                gold,
                "summary",
            )
        )

    def test_normalize_term_preserves_none_and_short_words(self):
        self.assertIsNone(normalize_term(None))
        self.assertEqual(normalize_term("tv"), "tv")
        self.assertEqual(normalize_term("television"), "tv")
        self.assertEqual(normalize_term("glass"), "glass")


if __name__ == "__main__":
    unittest.main()
