"""Fungsi kecil speed rata-rata pukulan -> mantul (tanpa model)."""

import unittest

from app.vision.hit_speed import (avg_speed_kmh, ball_window, choose_hit, feet_point, hit_candidates,
                                  pick_hitter, rank_by_score, speed_for_pair)


class HitCandidateTests(unittest.TestCase):
    def test_hits_between_bounces(self):
        # pukulan 10 & 40, mantul 30 & 60 (30 fps) -> 30<-10, 60<-40
        self.assertEqual(hit_candidates([10, 40], [30, 60], 30, 0.25, 2.5), {30: [10], 60: [40]})

    def test_hit_must_come_after_previous_bounce(self):
        # pukulan 10 terjadi sebelum mantul 30, jadi bukan pasangan mantul 60 (mantul kedua -> null)
        self.assertEqual(hit_candidates([10], [30, 60], 30, 0.25, 2.5), {30: [10]})

    def test_flight_time_limits_and_newest_first(self):
        self.assertEqual(hit_candidates([25], [30], 30, 0.25, 2.5), {})   # 0,17 s: terlalu cepat
        self.assertEqual(hit_candidates([0], [100], 30, 0.25, 2.5), {})   # 3,3 s: terlalu lama
        self.assertEqual(hit_candidates([0, 20], [40], 30, 0.25, 2.5), {40: [20, 0]})

    def test_no_hits(self):
        self.assertEqual(hit_candidates([], [30], 30, 0.25, 2.5), {})

    def test_rank_by_score(self):
        self.assertEqual(rank_by_score([20, 5], {20: 0.3, 5: 0.9}), [5, 20])  # skor tertinggi dulu
        self.assertEqual(rank_by_score([5, 20], {}), [20, 5])                  # tanpa skor -> paling baru dulu
        self.assertEqual(rank_by_score([5, 20, 12], {5: 0.5, 20: 0.5}), [20, 5, 12])

    def test_choose_skips_hit_without_player(self):
        box = (100.0, 100.0, 140.0, 200.0)
        persons = {20: [], 5: [box]}            # pukulan 20 palsu (nggak ada orang), pukulan 5 asli
        balls = {20: [(500.0, 50.0)], 5: [(150.0, 120.0)]}
        self.assertEqual(choose_hit([20, 5], persons.get, balls.get), (5, box))
        self.assertIsNone(choose_hit([20], persons.get, balls.get))


class PickHitterTests(unittest.TestCase):
    BOX = (100.0, 100.0, 140.0, 200.0)  # tinggi 100 px

    def test_ball_within_racket_reach(self):
        self.assertEqual(pick_hitter([self.BOX], [(200.0, 90.0)]), self.BOX)  # 60 px di samping, dekat kepala
        self.assertEqual(feet_point(self.BOX), (120.0, 200.0))

    def test_ball_far_from_everyone(self):
        self.assertIsNone(pick_hitter([self.BOX], [(400.0, 50.0)]))

    def test_any_frame_in_window_counts(self):
        # frame pukulan meleset: bola sudah jauh, tapi 2 frame sebelumnya masih di raket
        self.assertEqual(pick_hitter([self.BOX], [(150.0, 120.0), (400.0, 50.0)]), self.BOX)

    def test_nearest_of_two_players(self):
        a, b = self.BOX, (150.0, 100.0, 190.0, 200.0)
        self.assertEqual(pick_hitter([a, b], [(185.0, 150.0)]), b)

    def test_ball_window(self):
        track = [None, (1.0, 1.0), None, (3.0, 3.0), (4.0, 4.0), None, (6.0, 6.0)]
        self.assertEqual(ball_window(track, 3), [(1.0, 1.0), (3.0, 3.0), (4.0, 4.0)])
        self.assertEqual(ball_window(track, 0), [(1.0, 1.0)])


class SpeedTests(unittest.TestCase):
    @staticmethod
    def to_court(px, py):  # 1 px = 1 m, net di x = 0
        return float(px), float(py)

    def test_speed_formula(self):
        # 10 m dalam 15 frame @30 fps (0,5 s) = 20 m/s = 72 km/jam
        self.assertAlmostEqual(avg_speed_kmh((0.0, 0.0), (6.0, 8.0), 15, 30.0), 72.0)
        self.assertIsNone(avg_speed_kmh((0, 0), (1, 1), 0, 30.0))

    def test_speed_for_pair_ok(self):
        self.assertEqual(speed_for_pair(self.to_court, (-6.0, 0.0), (4.0, 0.0), 15, 30.0, 5, 260), (72.0, "ok"))

    def test_must_cross_net(self):
        self.assertEqual(speed_for_pair(self.to_court, (2.0, 0.0), (12.0, 0.0), 15, 30.0, 5, 260),
                         (None, "nggak_nyebrang_net"))

    def test_out_of_range(self):
        # 2 m dalam 1 s = 7,2 km/jam -> di bawah batas 10
        self.assertEqual(speed_for_pair(self.to_court, (-1.0, 0.0), (1.0, 0.0), 30, 30.0, 10, 260),
                         (None, "di_luar_rentang"))
        # 40 m dalam 0,1 s = 1440 km/jam -> di atas batas 260
        self.assertEqual(speed_for_pair(self.to_court, (-20.0, 0.0), (20.0, 0.0), 3, 30.0, 10, 260),
                         (None, "di_luar_rentang"))


if __name__ == "__main__":
    unittest.main()
