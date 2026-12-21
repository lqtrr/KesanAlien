"""Multi-step webcam gesture flows using the game's real poll and update logic."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_cam_v3 import camera, frame, game, pygame


class GestureFlows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        self.cam = camera()
        self.g = game.Game(self.screen, self.cam)

    def tick(self, count=1, *, update=True, **changes):
        """Feed fresh camera states through CameraInput.poll, then the game."""
        for _ in range(count):
            self.cam.state = frame(**changes)
            state = self.cam.poll([])
            if update:
                self.g.update(1 / 60, state)
            else:
                self.g.handle_player(1 / 60, state)
        return state

    def test_menu_start_needs_sustained_two_fists_and_resets_hold(self):
        self.tick(45, lg="FIST", rg="FIST", both_fists=True)
        self.assertEqual(self.g.mode, "menu")
        self.tick(1, lg="OPEN", rg="FIST", both_fists=False)
        self.assertEqual(self.g.hold_start, 0)
        self.tick(61, lg="FIST", rg="FIST", both_fists=True)
        self.assertEqual(self.g.mode, "play")
        self.assertEqual(self.g.hold_start, 0)
        self.assertEqual(self.g.p.energy, 0)

    def test_selector_requires_arm_release_then_same_finger_right_pinch(self):
        self.g.mode = "play"
        self.g.p.energy = 100
        self.tick(30, update=False, lg="PINCH")
        self.assertAlmostEqual(self.g.select_t, 4)
        self.assertTrue(self.g.wait_release)

        # The left PINCH must be released before right-hand confirmation counts.
        self.tick(1, update=False, lg="OPEN", rg="PINCH", fingers=3)
        self.assertFalse(self.g.wait_release)
        self.tick(25, update=False, lg="OPEN", rg="PINCH", fingers=1)
        self.assertIsNone(self.g.trans)
        self.tick(40, update=False, lg="OPEN", rg="PINCH", fingers=3)
        self.assertIsNone(self.g.trans)
        self.tick(3, update=False, lg="OPEN", rg="PINCH", fingers=3)
        self.assertIsNotNone(self.g.trans)
        self.assertEqual(self.g.trans["form"], "bigchill")
        self.assertEqual(self.g.p.energy, 0)

    def test_pinches_at_oxygen_station_and_gate_without_yolo(self):
        self.g.mode = "play"
        self.g.p.energy = 0
        self.g.p.x = sum(game.OXY_STATION) / 2
        self.tick(36, update=False, rg="PINCH")
        self.assertGreater(self.g.mask_t, 7.3)
        self.assertEqual(self.cam.yolo, None)
        self.assertFalse(self.g.level.gate_open)

        self.g.p.x = game.GATE_X - 80
        # A fresh PINCH interaction is required after using the oxygen station.
        self.tick(1, update=False, rg="NONE")
        self.tick(59, update=False, rg="PINCH")
        self.assertFalse(self.g.level.gate_open)
        self.tick(2, update=False, rg="PINCH")
        self.assertTrue(self.g.level.gate_open)

    def test_tracking_loss_cancels_in_progress_gate_pinch(self):
        self.g.mode = "play"
        self.g.p.energy = 0
        self.g.p.x = game.GATE_X - 80
        self.tick(40, update=False, rg="PINCH")
        self.assertGreater(self.g.gate_hold, .6)
        self.tick(1, update=False, rg="PINCH", has_R=False)
        self.assertEqual(self.g.gate_hold, 0)
        self.assertTrue(self.cam.poll([])["warning"])
        self.tick(30, update=False, rg="PINCH")
        self.assertFalse(self.g.level.gate_open)
        self.tick(31, update=False, rg="PINCH")
        self.assertTrue(self.g.level.gate_open)

    def test_complete_selection_flow_from_menu_into_form(self):
        # Start from the title screen, fill energy in the test setup as if the
        # player had earned it, then run the exact webcam selector gestures.
        self.tick(61, lg="FIST", rg="FIST", both_fists=True)
        self.assertEqual(self.g.mode, "play")
        self.g.p.energy = 100
        self.tick(30, update=False, lg="PINCH")
        self.tick(1, update=False, lg="OPEN")
        self.tick(42, update=False, lg="OPEN", rg="PINCH", fingers=4)
        self.assertIsNotNone(self.g.trans)
        self.assertEqual(self.g.trans["form"], "feedback")


if __name__ == "__main__":
    unittest.main()
