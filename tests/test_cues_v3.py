"""Run standalone with the dummy audio driver, no webcam or display needed."""
import os
from pathlib import Path
import sys
import unittest

os.environ['SDL_AUDIODRIVER'] = 'dummy'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
import form_cues as cues

FORMS = ('human', 'swampfire', 'humungousaur', 'bigchill', 'feedback', 'waybig', 'alienx')


class FormCues(unittest.TestCase):
    def test_badges(self):
        shapes = set()
        for form in FORMS:
            image = pygame.Surface((40, 40), pygame.SRCALPHA)
            cues.draw_badge(image, form, (20, 20))
            self.assertEqual(image.get_bounding_rect(), pygame.Rect(9, 9, 22, 22))
            # Compare the glyphs with color removed, ignoring the common rim.
            shapes.add(tuple(image.get_at((x, y)).r > 50
                             for x in range(13, 28) for y in range(13, 28)))
        self.assertEqual(len(shapes), 7)

    def test_sounds(self):
        for channels in (1, 2):
            pygame.mixer.quit()
            pygame.mixer.init(44100, -16, channels)
            samples = set()
            for form in FORMS:
                channel = cues.play_form(form)
                self.assertIsNotNone(channel)
                sound = channel.get_sound()
                self.assertTrue(0 < sound.get_length() < .3)
                self.assertTrue(any(sound.get_raw()))
                samples.add(sound.get_raw())
                channel.stop()
                again = cues.play_form(form)
                self.assertIs(again.get_sound(), sound)
                again.stop()
            self.assertEqual(len(samples), 7)

    def test_silent(self):
        pygame.mixer.quit()
        for form in FORMS:
            self.assertIsNone(cues.play_form(form))
        self.assertIsNone(pygame.mixer.get_init())

    def tearDown(self):
        pygame.mixer.quit()


if __name__ == '__main__':
    unittest.main()
