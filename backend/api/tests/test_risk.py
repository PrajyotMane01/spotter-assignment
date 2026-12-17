from django.test import SimpleTestCase

from api.risk import (
    RiskLevel,
    classify_checkpoint,
    classify_rain,
    classify_snow,
    classify_wind,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
LIGHT_LOAD = 10_000


class WindTests(SimpleTestCase):
    def test_thresholds_light_load(self):
        cases = [
            (0, L), (24.9, L),
            (25, M), (34.9, M),
            (35, H), (44.9, H),
            (45, S), (54.9, S),
            (55, N), (80, N),
        ]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph, LIGHT_LOAD), expected)

    def test_55_mph_is_no_travel_for_any_load(self):
        for load in (0, 10_000, 30_000, 80_000):
            with self.subTest(load=load):
                self.assertEqual(classify_wind(55, load), N)

    def test_45_to_54_mph_over_30000_lb_is_no_travel(self):
        for mph in (45, 50, 54.9):
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph, 30_001), N)

    def test_30000_lb_exactly_is_not_over(self):
        self.assertEqual(classify_wind(50, 30_000), S)

    def test_35_to_44_mph_over_40000_lb_is_severe(self):
        for mph in (35, 40, 44.9):
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph, 40_001), S)

    def test_40000_lb_exactly_is_not_over(self):
        self.assertEqual(classify_wind(40, 40_000), H)

    def test_heavy_load_does_not_change_other_bands(self):
        self.assertEqual(classify_wind(20, 80_000), L)
        self.assertEqual(classify_wind(30, 80_000), M)

    def test_30001_lb_at_35_to_44_mph_stays_high(self):
        self.assertEqual(classify_wind(40, 35_000), H)


class RainTests(SimpleTestCase):
    def test_thresholds(self):
        cases = [
            (0, L), (0.099, L),
            (0.10, M), (0.249, M),
            (0.25, H), (0.499, H),
            (0.50, S), (1.00, S),
            (1.001, N), (3, N),
        ]
        for rate, expected in cases:
            with self.subTest(rate=rate):
                self.assertEqual(classify_rain(rate), expected)


class SnowTests(SimpleTestCase):
    def test_thresholds(self):
        cases = [
            (0, L), (0.499, L),
            (0.5, M), (0.999, M),
            (1.0, H), (1.999, H),
            (2.0, S), (3.0, S),
            (3.001, N), (6, N),
        ]
        for rate, expected in cases:
            with self.subTest(rate=rate):
                self.assertEqual(classify_snow(rate), expected)


class CheckpointTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        self.assertEqual(classify_checkpoint(10, 0.3, 0.2, LIGHT_LOAD), H)
        self.assertEqual(classify_checkpoint(10, 0.0, 2.5, LIGHT_LOAD), S)
        self.assertEqual(classify_checkpoint(30, 0.0, 0.0, LIGHT_LOAD), M)

    def test_all_clear_is_low(self):
        self.assertEqual(classify_checkpoint(5, 0, 0, 40_000), L)

    def test_load_override_feeds_overall_risk(self):
        # wind 38 mph is High; with a 45,000 lb load it becomes Severe
        self.assertEqual(classify_checkpoint(38, 0.3, 0.2, 45_000), S)
        self.assertEqual(classify_checkpoint(38, 0.3, 0.2, 20_000), H)

    def test_no_travel_from_any_condition(self):
        self.assertEqual(classify_checkpoint(0, 1.5, 0, LIGHT_LOAD), N)
        self.assertEqual(classify_checkpoint(0, 0, 4, LIGHT_LOAD), N)
        self.assertEqual(classify_checkpoint(56, 0, 0, 0), N)

    def test_negative_inputs_rejected(self):
        with self.assertRaises(ValueError):
            classify_checkpoint(-1, 0, 0, 1000)
        with self.assertRaises(ValueError):
            classify_checkpoint(0, -0.1, 0, 1000)

    def test_level_ordering_and_label(self):
        self.assertLess(L, M)
        self.assertLess(S, N)
        self.assertEqual(N.label, "No Travel")


class RiskScoreTests(SimpleTestCase):
    def test_equals_level_at_each_lower_bound(self):
        from api.risk import risk_score

        cases = [
            ((25, 0, 0), 1.0), ((35, 0, 0), 2.0), ((45, 0, 0), 3.0), ((55, 0, 0), 4.0),
            ((0, 0.10, 0), 1.0), ((0, 0.25, 0), 2.0), ((0, 0.50, 0), 3.0), ((0, 1.01, 0), 4.0),
            ((0, 0, 0.5), 1.0), ((0, 0, 1.0), 2.0), ((0, 0, 2.0), 3.0), ((0, 0, 3.01), 4.0),
        ]
        for (wind, rain, snow), expected in cases:
            with self.subTest(wind=wind, rain=rain, snow=snow):
                self.assertEqual(risk_score(wind, rain, snow, LIGHT_LOAD), expected)

    def test_calm_is_low_but_not_zero_when_windy_ish(self):
        from api.risk import risk_score

        self.assertEqual(risk_score(0, 0, 0, LIGHT_LOAD), 0)
        self.assertAlmostEqual(risk_score(10, 0, 0, LIGHT_LOAD), 0.4)

    def test_increases_within_a_band(self):
        from api.risk import risk_score

        self.assertAlmostEqual(risk_score(30, 0, 0, LIGHT_LOAD), 1.5)
        self.assertAlmostEqual(risk_score(0, 0.75, 0, LIGHT_LOAD), 3.5)

    def test_load_overrides_raise_the_score(self):
        from api.risk import risk_score

        self.assertEqual(risk_score(36, 0, 0, 10_000), 2.0 + 1 / 10)  # High, light load
        self.assertGreaterEqual(risk_score(36, 0, 0, 45_000), 3.0)  # Severe
        self.assertGreaterEqual(risk_score(46, 0, 0, 35_000), 4.0)  # No Travel

    def test_score_never_below_level(self):
        from api.risk import classify_checkpoint, risk_score

        for wind in range(0, 70, 3):
            for load in (10_000, 35_000, 45_000):
                with self.subTest(wind=wind, load=load):
                    self.assertGreaterEqual(
                        risk_score(wind, 0, 0, load), float(classify_checkpoint(wind, 0, 0, load))
                    )

    def test_negative_rejected(self):
        from api.risk import risk_score

        with self.assertRaises(ValueError):
            risk_score(-1, 0, 0, 0)
