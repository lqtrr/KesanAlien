"""Chapter boundaries and portal input on temporary campaign profiles."""
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
import pygame

import ke_san_alien_contra as game
from v41_zones import EXITS, BACK, HOLD


class ZoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='zones_')
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'campaign.json'
        self.g = self.fresh()
        self.z = self.g.zones
        self.press = dict(rg='PINCH', has_R=True)

    def fresh(self):
        g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.path)
        g.mode, g.v41_screen = 'play', 'hud'
        g.chapter = 0
        return g

    def test_boundaries_hold_dash_until_the_gate(self):
        g, z = self.g, self.z
        for i, left, right in [(0, 2200, 2280), (1, 4340, 4378)]:
            g.chapter, g.p.x = i, left
            z.tick(g, .01, {})
            g.p.x += 250
            z.constrain(g)
            self.assertEqual(g.p.x, right)
            self.assertIsNone(z.portal(g))
            self.assertFalse(z.contains(g, (2420, 4650)[i]))
            self.assertEqual(z.camera(g, 8000), (1440, 3440)[i])
        g.p.x = 4620
        self.assertEqual(z.camera(g, 0), 4400)

    def test_first_gate_needs_air_then_a_new_confirmation(self):
        g, z = self.g, self.z
        g.checkpoint, g.p.x = 2080, EXITS[0]
        g.story.seen.append('memory_0')
        self.assertIsNone(z.nearby(g))
        self.assertIn('oxy', z.mission(g))
        g.mask_t, g.pinch_used = 8., True
        self.assertEqual(z.nearby(g)[2], HOLD)
        self.assertFalse(z.tick(g, .7, self.press))
        z.tick(g, .01, {})
        self.assertTrue(z.tick(g, .3, self.press))
        self.assertGreater(z.progress, .5)
        z.tick(g, .05, dict(self.press, has_R=False))
        self.assertEqual(z.progress, 0)
        for _ in range(33):
            z.tick(g, 1/60, self.press)
        self.assertEqual(g.p.x, 2210)
        self.assertIn('portal_0', g.story.seen)
        self.assertIsNone(z.portal(g))
        g.p.x = 2360
        z.constrain(g)
        self.assertEqual(g.p.x, 2360)
        self.assertTrue(g.pinch_used)

    def test_crew_and_exit_are_distinct(self):
        g, z = self.g, self.z
        g.chapter, g.p.x = 1, 4290
        g.story.seen.extend(['an', 'memory_1'])
        self.assertIsNone(z.nearby(g))
        g.p.x = EXITS[1]
        self.assertEqual(z.nearby(g)[0], EXITS[1])
        g.ebullets.append({})
        g.pshots.append({})
        z.tick(g, HOLD, self.press)
        self.assertEqual(g.p.x, 4420)
        self.assertIn('portal_1', g.story.seen)
        self.assertFalse(g.ebullets or g.pshots)
        self.assertEqual(g.cam, 4400)

    def test_missing_crew_return_before_arena_only(self):
        g, z = self.g, self.z
        g.chapter, g.p.x, g.checkpoint = 2, BACK[2], 4420
        g.story.arena = True
        self.assertIsNone(z.nearby(g))
        g.story.arena = False
        self.assertIn('An', z.nearby(g)[1])
        z.tick(g, HOLD, self.press)
        self.assertEqual(g.story.return_to, 2)
        self.assertEqual(g.checkpoint, 4420)
        self.assertLess(g.p.x, 4250)
        self.assertEqual(z.portal(g), EXITS[1])
        g.story.power = 'fan'
        g.p.x = BACK[1]
        self.assertIn('Linh', z.nearby(g)[1])
        g.crew[:] = [True] * 3
        self.assertIsNone(z.nearby(g))

    def test_console_remains_playable_after_finisher(self):
        g, z = self.g, self.z
        g.chapter, g.p.x, g.p.y = 2, 4700., 250.
        g.victory = g.story.arena = True
        g.story.seen.append('memory_2')
        z.finish(g, 2)
        self.assertIsNone(g.story_prompt)
        for _ in range(74):
            self.assertTrue(z.tick(g, 1/30, dict(move=1)))
        self.assertEqual(z.nearby(g)[0], EXITS[2])
        z.tick(g, HOLD, self.press)
        self.assertEqual(g.extension.index, 3)
        self.assertEqual(g.extension.step, 0)
        self.assertIsNone(g.story_prompt)
        self.assertIsNone(g.story.signal)

    def test_training_and_legacy_keep_free_camera(self):
        g, z = self.g, self.z
        g.p.x = EXITS[0]
        g.story.seen.append('memory_0')
        for g.v41_mode, g.practice_mode in ((False, False), (True, True)):
            self.assertIsNone(z.mission(g))
            self.assertIsNone(z.portal(g))
            self.assertEqual(z.camera(g, 3000), 3000)
            self.assertFalse(z.tick(g, HOLD, self.press))
            self.assertTrue(z.contains(g, 5300))

    def test_completion_banner_and_ring_draw_in_both_modes(self):
        g, z = self.g, self.z
        for i, x in enumerate(EXITS):
            g.chapter, g.p.x, g.victory = i, x, i == 2
            g.story.seen.append(f'memory_{i}')
            g.t = 0
            z.finish(g, i)
            for reduced in (True, False):
                g.save_mgr.update_settings(reduced_flash=reduced)
                for g.t in (.15, .6, 2.):
                    g.screen.fill((0, 0, 0))
                    z.draw(g, x - 600, 0)
                    self.assertNotEqual(tuple(g.screen.get_at((530 if i == 1 else 548, 408)))[:3], (0, 0, 0))
                    self.assertIsNotNone(z._banner)
            g.t = 2.5
            z.draw(g, x - 600, 0)
            self.assertIsNone(z._banner)

    def simulate(self, g, frames, **changes):
        idle = g.inp.poll([])
        for _ in range(frames):
            g.update(1/60, dict(idle, **changes))

    def test_oxygen_hold_reload_fall_jump_and_power(self):
        g = self.g
        g.enemies.clear()
        g.p.x = g.checkpoint = 2240
        g.story.seen.append('memory_0')
        self.simulate(g, 70, **self.press)
        self.assertGreater(g.mask_t, 0)
        self.assertEqual(g.portal, EXITS[0])
        self.assertEqual(g.zones.progress, 0.)
        self.simulate(g, 1)
        self.simulate(g, 40, **self.press)
        self.assertIsNone(g.portal)
        restored = self.fresh()
        self.assertTrue(restored.load_saved_checkpoint())
        self.assertIn('portal_0', restored.story.seen)
        self.assertEqual(restored.p.x, 2240)
        restored.p.x, restored.p.y = 2340, 745
        self.simulate(restored, 1)
        self.assertEqual(restored.p.x, 2240)
        self.assertIsNone(restored.portal)
        self.simulate(restored, 1, move=1, jump=True)
        self.simulate(restored, 60, move=1)
        self.assertEqual(restored.story_prompt['key'], 'power')

    def test_pass_deferred_an_and_return_without_losing_checkpoint(self):
        g = self.g
        g.enemies.clear()
        g.chapter, g.p.x, g.checkpoint = 1, 4355, 4190
        g.story.seen.extend(['an', 'memory_1'])
        self.assertEqual(g.nearby_action()[0], EXITS[1])
        self.simulate(g, 45, **self.press)
        self.assertEqual(g.checkpoint, 4420)
        self.assertEqual(g.chapter, 2)
        self.assertEqual(g.p.x, 4420)
        g.p.x = BACK[2]
        self.simulate(g, 45, **self.press)
        self.assertEqual(g.p.x, BACK[2])
        self.simulate(g, 1)
        self.simulate(g, 35, **self.press)
        self.assertEqual(g.story.return_to, 2)
        self.assertEqual(g.checkpoint, 4420)
        self.assertIsNone(g.story_prompt)
        self.simulate(g, 1)
        self.simulate(g, 1, **self.press)
        self.assertEqual(g.story_prompt['key'], 'an')
        g.commit_story_choice(0)
        self.assertTrue(g.crew[2])
        restored = self.fresh()
        self.assertTrue(restored.load_saved_checkpoint())
        self.assertEqual(restored.p.x, 4420)
        self.assertIn('portal_1', restored.story.seen)
        self.assertTrue(restored.crew[2])
