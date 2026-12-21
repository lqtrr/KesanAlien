"""Camera state and gameplay regression tests without capture hardware."""
import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
import ke_san_alien_contra as game


def frame(**changes):
    state = dict(has_L=True, has_R=True, move=0, fly=0, jump=False,
                 aim_vec=None, rg="NONE", lg="NONE", fingers=-1,
                 r_swipe=False, both_fists=False, preview=None, fps=30,
                 calib=False, camera_error="", yolo_warning="", warning="",
                 captured_at=time.monotonic())
    state.update(changes)
    return state


def camera():
    # Skip only capture setup. Use the game's actual poll and player logic.
    cam = game.CameraInput.__new__(game.CameraInput)
    cam.lock = threading.Lock()
    cam.seen = {}
    cam.yolo = None
    cam.failed_reason = cam.yolo_warning = ""
    cam.state = frame()
    return cam


class YoloStabilityTests(unittest.TestCase):
    def test_single_frame_false_positive_is_rejected_but_repeated_item_is_kept(self):
        history = {}
        self.assertNotIn("cell phone", game.stable_yolo_labels({"cell phone"}, history))
        self.assertIn("cell phone", game.stable_yolo_labels({"cell phone"}, history))

        history = {}
        self.assertFalse(game.stable_yolo_labels({"cell phone"}, history))
        self.assertFalse(game.stable_yolo_labels(set(), history))
        self.assertFalse(game.stable_yolo_labels(set(), history))

    def test_confidence_thresholds_are_stricter_for_ambiguous_coco_classes(self):
        self.assertGreater(game.YOLO_MIN_CONFIDENCE["cell phone"], .30)
        self.assertGreater(game.YOLO_MIN_CONFIDENCE["cup"], game.YOLO_MIN_CONFIDENCE["bottle"])


class CameraSafety(unittest.TestCase):
    def test_missing_hand_or_stale_frame_clears_actions_and_warns(self):
        for problem in ({"has_L": False}, {"has_R": False}, {"captured_at": 9.799}):
            with self.subTest(problem=problem), patch.object(time, "monotonic", return_value=10):
                cam = camera()
                cam.state = frame(move=1, fly=-1, lg="GUN", rg="GUN", fingers=1,
                                  jump=True, r_swipe=True, both_fists=True,
                                  aim_vec=(1, 0), **problem)
                cam.seen["book"] = time.time()
                result = cam.poll([])
                for key in ("move", "fly", "jump", "r_swipe", "both_fists", "aim_vec"):
                    self.assertFalse(result[key], key)
                self.assertEqual(result["objects"], {"book"})
                self.assertEqual((result["lg"], result["rg"], result["fingers"]),
                                 ("NONE", "NONE", -1))
                self.assertTrue(result["warning"].strip())

    def test_fresh_frame_preserves_input_and_consumes_events_once(self):
        with patch.object(time, "monotonic", return_value=10):
            cam = camera()
            cam.state = frame(captured_at=9.81, move=1, jump=True, r_swipe=True)
            first, second = cam.poll([]), cam.poll([])
            self.assertTrue(first["jump"] and first["r_swipe"])
            self.assertFalse(second["jump"] or second["r_swipe"])
            self.assertEqual(second["move"], 1)
            self.assertFalse(second["warning"])

    def test_object_detection_survives_hand_warning_while_item_is_held_up(self):
        with patch.object(time, "monotonic", return_value=10):
            cam = camera()
            cam.hand_mode = "two"
            cam.state = frame(captured_at=9.95, has_R=False)
            cam.seen["cell phone"] = time.time()
            result = cam.poll([])
            self.assertTrue(result["warning"])
            self.assertEqual(result["objects"], {"cell phone"})


class CameraGameplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        self.cam = camera()
        self.g = game.Game(self.screen, self.cam)
        self.g.mode = "play"
        self.g.p.energy = 100

    def test_phone_heals_and_bottle_waits_until_oxygen_is_needed(self):
        g = self.g
        g.enemies.clear()
        state = frame(objects={"cell phone"}, aim_mouse=None, kb_active=True,
                      managed_wheel=True, warning="")
        g.p.hp = 50
        g.handle_player(1 / 60, state)
        self.assertEqual(g.p.hp, 75)

        state["objects"] = {"bottle"}
        g.mask_t = 4.0
        g.handle_player(1 / 60, state)
        self.assertGreater(g.mask_t, 3.9)
        self.assertNotIn("bottle", g.object_latches)

        g.mask_t = 0.0
        g.handle_player(1 / 60, state)
        self.assertGreater(g.mask_t, 7.9)
        self.assertIn("bottle", g.object_latches)

    def hold(self, ticks, **changes):
        for _ in range(ticks):
            self.cam.state = frame(**changes)
            self.g.handle_player(1 / 60, self.cam.poll([]))
            if self.g.trans is not None:
                break

    def test_gate_requires_one_second_nearby_without_yolo(self):
        self.hold(65, rg="PINCH")
        self.assertFalse(self.g.level.gate_open)
        self.g.p.x = game.GATE_X - 80
        self.hold(59, rg="PINCH")
        self.assertFalse(self.g.level.gate_open)
        self.hold(2, rg="PINCH")
        self.assertTrue(self.g.level.gate_open)

    def test_gate_progress_resets_after_losing_a_hand(self):
        self.g.p.x = game.GATE_X - 80
        self.hold(45, rg="PINCH")
        self.hold(1, has_L=False, rg="PINCH")
        self.hold(20, rg="PINCH")
        self.assertFalse(self.g.level.gate_open)
        self.hold(42, rg="PINCH")
        self.assertTrue(self.g.level.gate_open)

    def test_movement_does_not_transform_at_full_energy(self):
        for pose, fingers in (("OPEN", 5), ("GUN", 1), ("V", 2)):
            with self.subTest(pose=pose):
                self.g.reset()
                self.g.mode = "play"
                self.g.p.energy = 100
                self.hold(120, lg=pose, fingers=fingers, move=int(pose == "GUN"))
                self.assertIsNone(self.g.trans)
                self.assertEqual(self.g.p.energy, 100)

    def test_short_left_pinch_cannot_arm_selector(self):
        self.hold(29, lg="PINCH")
        self.hold(2)
        self.hold(50, fingers=3, rg="PINCH")
        self.assertIsNone(self.g.trans)

    def test_explicit_selection_requires_right_pinch_and_hold(self):
        for fingers in range(1, 6):
            with self.subTest(fingers=fingers):
                self.g.reset()
                self.g.mode = "play"
                self.g.p.energy = 100
                self.hold(32, lg="PINCH")
                self.hold(2)
                self.hold(48, fingers=fingers)
                self.assertIsNone(self.g.trans)
                self.hold(41, fingers=fingers, rg="PINCH")
                self.assertIsNone(self.g.trans)
                self.hold(3, fingers=fingers, rg="PINCH")
                self.assertIsNotNone(self.g.trans)
                self.assertEqual(self.g.trans["form"], game.FINGER_FORM[fingers])
                self.assertEqual(self.g.p.energy, 0)


if __name__ == "__main__":
    unittest.main()
