from django.test import SimpleTestCase

from api.geo import cumulative_miles, haversine_miles, sample_checkpoints

# One degree of longitude on the equator
DEG_MILES = haversine_miles((0, 0), (1, 0))
LINE = [(0, 0), (1, 0)]  # about 69 miles, due east


class HaversineTests(SimpleTestCase):
    def test_one_degree_on_equator(self):
        self.assertAlmostEqual(DEG_MILES, 69.09, places=1)

    def test_zero_distance(self):
        self.assertEqual(haversine_miles((-88, 41), (-88, 41)), 0)

    def test_cumulative_is_monotonic(self):
        cum = cumulative_miles([(0, 0), (0.5, 0), (1, 0)])
        self.assertEqual(cum[0], 0)
        self.assertAlmostEqual(cum[-1], DEG_MILES, places=6)


class SampleCheckpointTests(SimpleTestCase):
    def test_marks_at_interval_plus_start_and_end(self):
        cps = sample_checkpoints(LINE, 4000, 25)
        miles = [round(c.mile, 2) for c in cps]
        self.assertEqual(miles, [0, 25, 50, round(DEG_MILES, 2)])

    def test_segments_tile_the_route(self):
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                cps = sample_checkpoints(LINE, 4000, interval)
                self.assertAlmostEqual(sum(c.segment_miles for c in cps), DEG_MILES, places=6)

    def test_first_and_last_eta(self):
        cps = sample_checkpoints(LINE, 4000, 25)
        self.assertEqual(cps[0].eta_offset_s, 0)
        self.assertAlmostEqual(cps[-1].eta_offset_s, 4000)

    def test_eta_proportional_to_distance(self):
        cps = sample_checkpoints(LINE, DEG_MILES * 60, 25)  # 1 minute per mile
        self.assertAlmostEqual(cps[1].eta_offset_s, 25 * 60)

    def test_positions_follow_path(self):
        cps = sample_checkpoints(LINE, 4000, 25)
        self.assertAlmostEqual(cps[1].lng, 25 / DEG_MILES, places=4)
        self.assertAlmostEqual(cps[1].lat, 0, places=6)

    def test_follows_bends(self):
        # east then north: the 25 mile mark is on the second leg
        path = [(0, 0), (0.5, 0), (0.5, 0.5)]
        leg1 = haversine_miles(path[0], path[1])
        cps = sample_checkpoints(path, 3600, 10)
        on_leg2 = next(c for c in cps if c.mile > leg1 + 5)
        self.assertAlmostEqual(on_leg2.lng, 0.5, places=6)
        self.assertGreater(on_leg2.lat, 0)

    def test_route_shorter_than_interval(self):
        cps = sample_checkpoints([(0, 0), (0.1, 0)], 600, 50)
        self.assertEqual(len(cps), 2)
        self.assertAlmostEqual(cps[0].segment_miles + cps[1].segment_miles, 0.1 * DEG_MILES, places=6)

    def test_exact_multiple_has_no_duplicate_end(self):
        # land the end exactly on a mark by using a route of 2 * 50 miles
        end = 100 / DEG_MILES
        cps = sample_checkpoints([(0, 0), (end, 0)], 3600, 50)
        miles = [round(c.mile, 3) for c in cps]
        self.assertEqual(miles, [0, 50, 100])

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            sample_checkpoints(LINE, 100, 15)
        with self.assertRaises(ValueError):
            sample_checkpoints([(0, 0)], 100, 10)
        with self.assertRaises(ValueError):
            sample_checkpoints(LINE, -1, 10)

    def test_zero_length_route(self):
        cps = sample_checkpoints([(0, 0), (0, 0)], 0, 10)
        self.assertEqual(len(cps), 1)
        self.assertEqual(cps[0].segment_miles, 0)


class SlicePathTests(SimpleTestCase):
    def test_slice_between_vertices(self):
        from api.geo import slice_path

        path = [(0, 0), (0.5, 0), (1, 0)]
        cum = cumulative_miles(path)
        part = slice_path(path, cum, cum[1] / 2, cum[1] + 10)
        self.assertEqual(part[1], (0.5, 0))  # keeps the vertex in between
        self.assertAlmostEqual(part[0][0], 0.25, places=4)
        self.assertAlmostEqual(
            cumulative_miles(part)[-1], cum[1] / 2 + 10, places=4
        )

    def test_full_slice_matches_path(self):
        from api.geo import slice_path

        path = [(0, 0), (0.5, 0), (1, 0)]
        cum = cumulative_miles(path)
        self.assertEqual(slice_path(path, cum, 0, cum[-1]), path)
