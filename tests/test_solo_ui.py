"""Exercise the live menu, gesture editor and practice loop with one palm."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import pygame
from test_kit0244 import LandmarkCamera, points
from ke_san_alien_contra import Game
from v41_hand_profile import HandProfile, HandTracker


class SoloCamera(LandmarkCamera):
    def __init__(self):
        super().__init__()
        self.hand_mode = 'auto'
        self.tracker = HandTracker()
        self.palm = None

    def poll(self, events):
        self.lm, self.rm, solo, changed = self.tracker.select(None, self.palm, self.t/1000, self.hand_mode)
        if changed:
            self.stick.reset()
            self.left.reset()
            self.right.reset()
        return dict(super().poll(events), solo=solo)


class SoloUI(unittest.TestCase):
    def setUp(self):
        pygame.init()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cam = SoloCamera()
        self.g = Game(pygame.display.set_mode((960, 540)), self.cam, v41_mode=True,
                      save_path=Path(folder.name)/'test.json')
        self.g.hand_profile = HandProfile(Path(folder.name)/'profile.json')

    def hold(self, pose, count=10, dx=0., dy=0.):
        self.cam.palm = points(pose, dx=dx, dy=dy) if pose else None
        with patch('ke_san_alien_contra.time.monotonic', new=lambda: self.cam.t/1000):
            for _ in range(count):
                self.cam.t += 50
                s = self.g.poll_controls([])
                self.g.update(.05, s)
                self.g.draw(s)
        return s

    def test_one_hand_walk_release_jump_and_choose(self):
        g = self.g
        g._apply_ui_action({'id': 'open_practice'})
        self.hold('fist')
        x = g.p.x
        read = self.hold('fist', 6, .2)
        self.assertGreater(g.p.x, x)
        self.assertEqual(read['rg'], 'GUN')
        self.hold('fist', 4, .2, -.27)
        self.assertFalse(g.p.on_ground)
        lost = self.hold(None, 1)
        self.assertEqual((lost['move'], lost['rg']), (0, 'NONE'))
        self.hold('ell', 21)
        self.assertTrue(g.input_ctrl.wheel_open)
        self.hold('open')
        self.hold('one')
        self.hold('open')
        self.hold('ok', 26)
        self.assertNotEqual(g.p.form, 'human')
        self.assertFalse(g.input_ctrl.wheel_open)

    def test_one_hand_editor_and_persistence(self):
        g = self.g
        self.hold('open')
        self.hold('ok')
        self.assertEqual(g.v41_screen, 'lobby')
        self.hold('open')
        self.hold('ell')
        self.assertEqual(g.v41_screen, 'settings')
        g.ui.focus_idx = next(i for i, b in enumerate(g.ui.buttons) if b.id == 'open_hand_menu')
        self.hold('open')
        self.hold('ok', 16)
        self.assertTrue(g.hand_editor)
        self.assertEqual(g.hand_profile.mode, 'auto')
        self.hold('open')
        self.hold('ok')
        self.assertEqual(g.hand_profile.mode, 'one')
        self.assertEqual(g.hand_profile.active_mode, 'auto')
        self.hold('open')
        self.hold('one')
        self.assertEqual(g.ui.focus_idx, 1)
        self.hold('open')
        self.hold('thumb')
        self.assertEqual(g.ui.focus_idx, 0)
        g._apply_ui_action({'id':'hand_save'})
        self.assertEqual(HandProfile(g.hand_profile.path).active_mode, 'one')
        g._apply_ui_action({'id':'open_hand_menu'})
        g._apply_ui_action({'id':'hand_reset'})
        g._apply_ui_action({'id':'back'})
        self.assertEqual(g.hand_profile.mode, 'one')
