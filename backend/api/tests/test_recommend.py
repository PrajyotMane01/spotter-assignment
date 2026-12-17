from django.test import SimpleTestCase

from api.recommend import rank_routes, summarize_route
from api.risk import RiskLevel

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


class SummarizeTests(SimpleTestCase):
    def test_miles_per_level(self):
        s = summarize_route([(L, 40), (H, 10), (S, 5), (N, 5)], 3600)
        self.assertEqual(s.distance_miles, 60)
        self.assertEqual(s.high_miles, 10)
        self.assertEqual(s.severe_miles, 5)
        self.assertEqual(s.no_travel_miles, 5)

    def test_average_is_mile_weighted(self):
        # 30 miles Low (0) + 10 miles High (2) -> 20 / 40 = 0.5
        self.assertAlmostEqual(summarize_route([(L, 30), (H, 10)], 1).avg_risk, 0.5)

    def test_empty_route(self):
        s = summarize_route([], 0)
        self.assertEqual(s.avg_risk, 0)
        self.assertEqual(s.distance_miles, 0)


def route(segments, duration_s=3600):
    return summarize_route(segments, duration_s)


class RankTests(SimpleTestCase):
    def test_fewest_severe_miles_first(self):
        a = route([(S, 10), (L, 90)], duration_s=1000)  # faster, but more Severe
        b = route([(S, 5), (H, 95)], duration_s=9000)
        self.assertEqual(rank_routes([a, b]), [1, 0])

    def test_high_miles_break_severe_tie(self):
        a = route([(H, 30), (L, 70)])
        b = route([(H, 10), (L, 90)])
        self.assertEqual(rank_routes([a, b]), [1, 0])

    def test_average_risk_breaks_high_tie(self):
        a = route([(M, 50), (L, 50)])
        b = route([(M, 10), (L, 90)])
        self.assertEqual(rank_routes([a, b]), [1, 0])

    def test_travel_time_is_last_tiebreak(self):
        a = route([(L, 100)], duration_s=5000)
        b = route([(L, 100)], duration_s=4000)
        self.assertEqual(rank_routes([a, b]), [1, 0])

    def test_no_travel_beats_nothing(self):
        blocked = route([(N, 2), (L, 98)], duration_s=100)  # no Severe miles at all
        passable = route([(S, 20), (L, 80)], duration_s=9000)
        self.assertEqual(rank_routes([blocked, passable]), [1, 0])

    def test_ties_keep_input_order(self):
        a = route([(L, 100)])
        self.assertEqual(rank_routes([a, a, a]), [0, 1, 2])


class ExplainTests(SimpleTestCase):
    def test_reason_names_first_deciding_criterion(self):
        from api.recommend import explain

        cases = [
            (route([(L, 100)]), route([(N, 5), (L, 95)]), "No Travel"),
            (route([(L, 100)]), route([(S, 5), (L, 95)]), "Severe"),
            (route([(L, 100)]), route([(H, 5), (L, 95)]), "High-risk"),
            (route([(L, 100)]), route([(M, 5), (L, 95)]), "average risk"),
            (route([(L, 100)], 3000), route([(L, 100)], 3600), "10 min faster"),
        ]
        for best, other, expected in cases:
            with self.subTest(expected=expected):
                self.assertIn(expected, explain(best, other))

    def test_single_route(self):
        from api.recommend import explain

        self.assertIn("Only one", explain(route([(L, 10)]), None))
