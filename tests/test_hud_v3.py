"""Regression checks for the 960 x 540 HUD, including actual rendered text bounds."""
import itertools
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
import ke_san_alien_contra as game
import hud_v3


class HudLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    def setUp(self):
        self.g = game.Game(pygame.Surface((960, 540)), SimpleNamespace(name='WEBCAM', yolo=True))
        self.s = dict(lg='PINCH', rg='PINCH', has_L=True, has_R=True, fps=30,
                      objects={'book', 'remote', 'bottle', 'cup', 'cell phone'})

    def draw(self):
        bounds = hud_v3.draw_hud(self.g, self.s)
        for name, rect in bounds.items():
            self.assertTrue(self.g.screen.get_rect().contains(rect), (name, rect))
        for (a, x), (b, y) in itertools.combinations(bounds.items(), 2):
            self.assertFalse(x.colliderect(y), (a, x, b, y))
        return bounds

    def test_v2_overlap_reproduction(self):
        self.assertEqual(pygame.Rect(180, 80, 600, 120).clip((738, 10, 210, 158)).size, (42, 88))
        box = lambda y, text: pygame.Rect((738, y), self.g.f_s.size(text))
        self.assertTrue(box(282, 'CHUM NGON = CỨU | OMNITRIX: 1-5 NGÓN').colliderect(box(286, 'Vật thể: bottle')))

    def test_preview_selection_gate_and_warning(self):
        import numpy as np
        self.s['preview'] = np.full((158, 210, 3), 127, dtype=np.uint8)
        g = self.g
        g.p.x, g.p.energy, g.select_t, g.sel_hold, g.sel_form = 3283, 100, 3, .34, 2
        g.say('CHƯƠNG 2: Phòng thí nghiệm', 1, True)
        for release in (True, False):
            g.wait_release = release
            self.assertTrue({'preview', 'selection', 'objects', 'message'} <= self.draw().keys())
        g.select_t = 0
        self.assertIn('gate', self.draw())
        self.s.update(warning='Mất tín hiệu webcam', yolo_warning='Lỗi nhận diện')
        boxes = self.draw()
        self.assertIn('warning', boxes)
        self.assertNotIn('ready', boxes)
        self.assertIn('yolo', boxes)

    def test_all_forms_and_modes(self):
        g = self.g
        g.p.energy = 100
        g.p.cd.update(dash=2.3, special=12.3)
        g.say('Đã cứu phi hành đoàn!', 1)
        for mode, form, ch in itertools.product(('WEBCAM', 'CHUỘT/PHÍM'), game.FORMS, range(3)):
            with self.subTest(mode=mode, form=form, chapter=ch):
                g.inp.name, g.p.form, g.chapter = mode, form, ch
                g.p.x = [100, 2600, 4700][ch]
                g.boss = game.Enemy('boss', 5100) if ch == 2 else None
                boxes = self.draw()
                self.assertEqual('hands' in boxes, mode == 'WEBCAM')
                self.assertEqual('boss' in boxes, ch == 2)
                self.assertEqual('gas' in boxes, ch == 1)
                self.assertEqual('flight' in boxes, form == 'bigchill')
                self.assertEqual('charge' in boxes, form == 'feedback')
                self.assertEqual('selection' in boxes, mode != 'WEBCAM' and form == 'human')


if __name__ == '__main__':
    unittest.main()
