import unittest

import tours


class TourDirectorTests(unittest.TestCase):
    def test_tours_have_valid_stops(self):
        self.assertGreaterEqual(len(tours.TOURS), 3)
        for tour in tours.TOURS:
            self.assertTrue(tour.name)
            self.assertTrue(tour.stops)
            for stop in tour.stops:
                self.assertTrue(stop.group)
                self.assertTrue(stop.object_id)
                self.assertTrue(stop.caption)

    def test_stepping_wraps_and_reports_progress(self):
        tour = tours.TOURS[0]
        director = tours.TourDirector(tour)
        self.assertEqual(director.progress(), (1, len(tour.stops)))
        stop = director.next()
        self.assertIs(stop, tour.stops[1])
        director.previous()
        self.assertIs(director.current(), tour.stops[0])
        director.previous()
        self.assertIs(director.current(), tour.stops[-1])
        self.assertIn(tour.stops[-1].title, director.caption())
        self.assertEqual(director.narration_hook(), director.caption())

    def test_invalid_tour_is_rejected(self):
        with self.assertRaises(tours.TourError):
            tours.TourDirector(tours.GuidedTour("empty", "no stops", ()))


if __name__ == "__main__":
    unittest.main()
