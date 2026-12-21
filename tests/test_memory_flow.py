"""Transitions must not spend player resources or confirm the next decision."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
import pygame
import ke_san_alien_contra as game
from test_kit0244 import LandmarkCamera, points


class MemoryFlow(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.screen = pygame.display.set_mode((game.W, game.H))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'campaign.json'
        self.g = self.fresh()

    def fresh(self, cam=None):
        g = game.Game(self.screen, cam or game.MouseInput(), v41_mode=True, save_path=self.path)
        g.mode, g.v41_screen = 'play', 'hud'
        return g

    def test_final_ok_is_one_action(self):
        cam = LandmarkCamera()
        g = self.fresh(cam)
        g.story.arena = g.victory = True
        g.p.x = 4900
        g._start_memory(2)
        g.update(.7, {})
        def hold(right, frames):
            cam.lm, cam.rm = points('open', 'left'), points(right)
            for _ in range(frames):
                cam.t += 50
                with patch('ke_san_alien_contra.time.monotonic',return_value=cam.t/1000):
                    reading = g.poll_controls([])
                    if g.memory is None and not g.story_prompt:
                        g.update(1/30, reading)
        hold('ok', 20)
        self.assertIsNone(g.memory)
        self.assertIsNone(g.story.signal)
        self.assertIsNone(g.story_prompt)
        self.assertEqual(g.portal, 5320)
        g.p.x = g.portal
        hold('open', 8)
        hold('pinch', 24)
        self.assertIsNone(g.story_prompt)
        for index in (3, 4):
            self.assertEqual(g.extension.index, index)
            for step in range(3):
                g.p.x, g.p.inv = g.extension.target_x, 5.
                hold('open', 8)
                hold('pinch', 24)
                self.assertEqual(g.extension.step, step + 1)
            self.assertEqual(g.memory.index, index)
            g.update(.7, {})
            hold('open', 8)
            hold('ok', 20)
            self.assertIsNone(g.memory)
            self.assertIsNone(g.story_prompt)
            g.p.x = g.portal
            hold('open', 8)
            hold('pinch', 24)
        self.assertEqual(g.story_prompt['key'], 'signal')
        hold('open', 8)
        hold('ok', 8)
        self.assertEqual(g.mode, 'ending')
        self.assertIsNotNone(g.ending_scene)
        for _ in range(5):
            g.ending_scene.advance()
        g.update(1 / 60, g.inp.poll([]))
        self.assertEqual(g.mode, 'win')

    def test_no_clock_or_damage_and_no_repeat_on_resume(self):
        g = self.g
        g.checkpoint = g.p.x = 2080
        g.chapter = 0
        g.story.seen.extend(f'relay_0_{n}' for n in range(4))
        g._update_route(.01)
        self.assertEqual(g.memory.index, 0)
        idle = g.inp.poll([])
        before = g.p.hp, g.t, g.p.x, g.p.form_t
        for _ in range(90):
            g.update(1/60,dict(idle,move=1,rg='GUN'))
        self.assertEqual((g.p.hp,g.t,g.p.x,g.p.form_t),before)
        g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        self.assertIsNone(g.memory)
        h = self.fresh()
        self.assertTrue(h.load_saved_checkpoint())
        h._update_route(.1)
        self.assertIsNone(h.memory)
        self.assertIn('memory_0', h.story.seen)
        self.assertEqual(h.p.x, 2080)
        self.assertTrue(any('vách' in s for s in h.story.journal))

    def test_second_memory_after_an_and_mouse_skip(self):
        g = self.g
        g.chapter = 1
        g.story.seen.extend(f'relay_1_{n}' for n in range(4))
        g.p.x = 4060
        g._update_route(.1)
        self.assertIsNone(g.memory)
        g.open_story_prompt('an')
        g.commit_story_choice(0)
        g.p.x = 4350
        g._update_route(.1)
        self.assertEqual(g.memory.index, 1)
        self.assertTrue(g.memory.crew[2])
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,pos=(20, 20))
        g.handle_v41_event(click)
        self.assertIsNotNone(g.memory)
        g.update(.6, {})
        g.handle_v41_event(click)
        self.assertIsNone(g.memory)
        self.assertEqual(g.mode, 'play')
        self.assertIn('memory_1', g.story.seen)
