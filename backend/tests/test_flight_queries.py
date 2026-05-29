import unittest

from app.flight_queries import parse_trip_intent


class ParseTripIntentTests(unittest.TestCase):
    def test_respects_explicit_from_and_to_when_sentence_ends_with_punctuation(self) -> None:
        intent = parse_trip_intent("I am looking for a flight to Paris from New York.")

        self.assertIsNotNone(intent)
        assert intent is not None
        self.assertEqual(intent.origin, "JFK")
        self.assertEqual(intent.destination, "CDG")
        self.assertEqual(intent.origin_label, "New York")
        self.assertEqual(intent.destination_label, "Paris")

    def test_respects_explicit_from_and_to_with_supported_route(self) -> None:
        intent = parse_trip_intent("Find me a trip from Boston to Los Angeles.")

        self.assertIsNotNone(intent)
        assert intent is not None
        self.assertEqual(intent.origin, "BOS")
        self.assertEqual(intent.destination, "LAX")
        self.assertEqual(intent.origin_label, "Boston")
        self.assertEqual(intent.destination_label, "Los Angeles")


if __name__ == "__main__":
    unittest.main()
