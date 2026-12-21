"""Exercise scene changes with the same held pose on both sides."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
import pygame
from test_kit0244 import LandmarkCamera, points
from ke_san_alien_contra import Game, GROUND_Y


class SceneHands(unittest.TestCase):
    def setUp(self):
        pygame.init()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cam = LandmarkCamera()
        self.g = Game(pygame.display.set_mode((960,540)), self.cam, v41_mode=True,
                      save_path=Path(folder.name)/'test.json')

    def pose(self, right, n=8, left='open'):
        self.cam.lm, self.cam.rm = points(left, 'left'), points(right)
        with patch('ke_san_alien_contra.time.monotonic',new=lambda: self.cam.t/1000):
            for _ in range(n):
                self.cam.t += 50
                state = self.g.poll_controls([])
                self.g.update(.05, state)
                self.g.draw(state)

    def test_pinch_at_pod_never_chooses_for_player(self):
        from ke_san_alien_contra import CREW_X
        g = self.g
        g.mode, g.v41_screen, g.p.x = 'play', 'hud', CREW_X[0]
        self.pose('pinch', 28)
        self.assertEqual(g.story_prompt['key'], 'linh')
        self.assertIsNone(g.repair)
        self.pose('open')
        self.pose('ok')
        self.assertIsNotNone(g.repair)

    def test_power_cannot_be_activated_from_pit(self):
        g = self.g
        g.mode, g.v41_screen = 'play', 'hud'
        for x, y in [(2360, 512), (2360, GROUND_Y), (2400, GROUND_Y+1)]:
            g.p.x, g.p.y = x, y
            self.assertFalse(g.at_power_panel())
            action = g.nearby_action()
            self.assertFalse(action and action[1] == 'Chọn nguồn điện')
        g.p.x, g.p.y = 2400, GROUND_Y
        self.assertTrue(g.at_power_panel())

    def test_title_lobby_and_exit_without_mouse(self):
        self.pose('open')
        self.pose('ok', 22)
        self.assertEqual(self.g.v41_screen, 'lobby')
        self.pose('open')
        self.pose('open', left='one')
        self.pose('open')
        self.pose('ok')
        self.assertTrue(self.g.quit_requested)

    def test_practice_menu_hold_does_not_close_or_run(self):
        g = self.g
        g._apply_ui_action({'id':'open_practice'})
        self.pose('open', 17, 'hi')
        self.assertTrue(g.hands_practice)
        start = g.t
        self.pose('open', 20, 'hi')
        self.assertTrue(g.hands_practice)
        self.assertEqual(start, g.t)
        self.pose('open')
        self.pose('down_thumb', 17)
        self.assertFalse(g.hands_practice or g.paused)
