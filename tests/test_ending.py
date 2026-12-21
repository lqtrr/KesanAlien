import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame

from v41_ending import RescueEnding
from v41_ui import UIManager


class RescueEndingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((960, 540))
        cls.ui = UIManager()

    def test_campaign_art_and_vietnamese_unicode_render_for_each_beat(self):
        ending = RescueEnding()
        for _ in range(5):
            ending.draw(self.screen, 3.0, self.ui)
            ending.advance()
        self.assertTrue(ending.done)

    def test_unrescued_people_are_not_shown_as_aboard(self):
        ending = RescueEnding((True, False, True))
        self.assertIn("Linh, An lên tàu cùng Ben.", ending.beats[3][1])
        self.assertNotIn("Minh", ending.beats[3][1].split("Tọa độ")[0])


if __name__ == "__main__":
    unittest.main()
