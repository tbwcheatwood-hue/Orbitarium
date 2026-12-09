import unittest

from core.state import TIME_PRESETS, AppState, rate_label_for
from sim import ephemeris as eph


class StateTests(unittest.TestCase):
    def test_time_advance_and_clamping(self):
        state = AppState(paused=False, rate_label="1 day/s")
        self.assertTrue(state.advance(2.0, eph.FIRST, eph.LAST))
        self.assertAlmostEqual(state.days, 2.0)
        state.days = eph.LAST - 0.5
        state.advance(10.0, eph.FIRST, eph.LAST)
        self.assertEqual(state.days, eph.LAST)
        state.paused = True
        self.assertFalse(state.advance(10.0, eph.FIRST, eph.LAST))

    def test_reverse_flips_the_rate(self):
        state = AppState(rate_label="30 days/s")
        self.assertEqual(state.rate_days, 30.0)
        state.reverse = True
        self.assertEqual(state.rate_days, -30.0)
        state.reverse = False
        state.set_rate("100 years/s")
        self.assertAlmostEqual(state.rate_days, 36525.0)

    def test_rate_presets(self):
        self.assertGreaterEqual(len(TIME_PRESETS), 7)
        self.assertEqual(rate_label_for(1.0), "1 day/s")
        self.assertEqual(rate_label_for(36525.0), "100 years/s")
        with self.assertRaises(ValueError):
            AppState().set_rate("warp 11")

    def test_selection_and_focus_revision(self):
        state = AppState()
        before = state.focus_revision
        state.select("mars")
        self.assertEqual(state.selected, "mars")
        self.assertEqual(state.focus_revision, before + 1)
        scale = state.scale_mode
        state.toggle_scale()
        self.assertNotEqual(state.scale_mode, scale)
        self.assertEqual(state.scale_blend, 1.0 if state.scale_mode == "true" else 0.0)

    def test_toggles_are_reversible(self):
        state = AppState()
        for attribute, method in (("sandbox", state.toggle_sandbox),
                                  ("free_fly", state.toggle_free_fly),
                                  ("compare", state.toggle_compare),
                                  ("overlays", state.toggle_overlays),
                                  ("muted", state.toggle_mute)):
            value = getattr(state, attribute)
            method()
            self.assertNotEqual(getattr(state, attribute), value)


if __name__ == "__main__":
    unittest.main()
