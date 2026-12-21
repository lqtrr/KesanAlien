"""Replay flight input and selector timing without a physical webcam."""
from collections import defaultdict
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cam_v3 import camera, frame, game, pygame


class FlightAndSelector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        self.cam = camera()
        self.g = game.Game(self.screen, self.cam)
        self.g.mode = "play"
        self.g.p.energy = 100

    def tick(self, count, **changes):
        for _ in range(count):
            self.cam.state = frame(**changes)
            self.g.handle_player(1 / 60, self.cam.poll([]))

    def test_wrist_thresholds_and_neutral_zone(self):
        for y, expected in ((.399, -1), (.40, 0), (.50, 0), (.60, 0), (.601, 1)):
            with self.subTest(y=y):
                self.cam.state = frame(wrist_y=y)
                self.assertEqual(self.cam.poll([])["fly"], expected)

    def test_bigchill_rises_hovers_and_descends(self):
        player = self.g.p
        player.form, player.form_t = "bigchill", 10
        player.y = 320
        self.tick(18, wrist_y=.2)
        self.assertLess(player.y, 320)
        self.tick(45, wrist_y=.5)
        hover_y = player.y
        self.tick(15, wrist_y=.5)
        self.assertAlmostEqual(player.y, hover_y, delta=1)
        self.tick(18, wrist_y=.8)
        self.assertGreater(player.y, hover_y)

    def test_missing_hand_cancels_flight(self):
        for missing in ("has_L", "has_R"):
            with self.subTest(missing=missing):
                self.cam.state = frame(wrist_y=.2, fly=-1, **{missing: False})
                self.assertEqual(self.cam.poll([])["fly"], 0)

    def test_mouse_mode_preserves_w_and_s(self):
        controls = game.MouseInput()
        for key, expected in ((pygame.K_w, -1), (pygame.K_s, 1), (None, 0)):
            keys = defaultdict(bool, {key: True})
            with self.subTest(key=key), patch.object(pygame.key, "get_pressed", return_value=keys):
                self.assertEqual(controls.poll([])["fly"], expected)

    def test_four_second_timeout_then_one_second_cooldown(self):
        self.tick(30, lg="PINCH")
        self.assertAlmostEqual(self.g.select_t, 4)
        self.tick(239)
        self.assertGreater(self.g.select_t, 0)
        self.tick(2)  # Allow one simulation tick for floating-point rounding.
        self.assertEqual(self.g.select_t, 0)
        self.assertAlmostEqual(self.g.select_cd, 1, delta=.017)
        self.tick(58, lg="PINCH")
        self.assertEqual(self.g.select_t, 0)
        self.assertEqual(self.g.arm_t, 0)
        self.tick(2)
        self.assertAlmostEqual(self.g.select_cd, 0)
        self.tick(30, lg="PINCH")
        self.assertAlmostEqual(self.g.select_t, 4)

    def test_two_fists_select_alienx_only_inside_selector(self):
        fists = dict(lg="FIST", rg="FIST", both_fists=True, move=-1, fingers=0)
        self.tick(60, **fists)
        self.assertIsNone(self.g.trans)
        self.tick(30, lg="PINCH")
        self.tick(1)
        self.tick(53, **fists)
        self.assertIsNone(self.g.trans)
        self.tick(1, **fists)
        self.assertIsNotNone(self.g.trans)
        self.assertEqual(self.g.trans["form"], "alienx")
        self.assertEqual(self.g.p.energy, 0)


if __name__ == "__main__":
    unittest.main()
