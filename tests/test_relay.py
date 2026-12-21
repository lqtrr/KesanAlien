"""Deterministic route tests. Every Game uses a temporary save."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
import ke_san_alien_contra as game
from v41_relay import Relay


class RelayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'scratch.json'
        self.g = self.fresh()
        self.g.mode = 'play'
        self.g.v41_screen = 'hud'
        self.g.enemies.clear()
        self.g.p.y = game.GROUND_Y

    def fresh(self):
        return game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.path)

    def test_six_stations_and_three_difficulties_require_charge_and_guards(self):
        g = self.g
        for level in ('easy', 'normal', 'hard'):
            g.save_mgr.update_settings(difficulty=level)
            ids = set()
            for route in range(2):
                for step in range(3):
                    with self.subTest(level=level, route=route, step=step):
                        r = Relay(route, step)
                        g.enemies.clear()
                        g.p.x = r.target_x
                        self.assertFalse(r.tick(g, .5, game.Enemy))
                        self.assertIn('Địch từ', r.mission())
                        self.assertFalse(g.enemies)
                        r.draw(g, r.target_x-400, 0)
                        for _ in range(360):
                            self.assertFalse(r.tick(g, 1 / 60, game.Enemy))
                        self.assertEqual(r.elapsed, r.duration)
                        count = 1 + int(level == 'hard' or (level == 'normal' and step == 2))
                        self.assertEqual(len(g.enemies), count)
                        if route == step == 1:
                            self.assertEqual(g.enemies[0].kind, 'brute')
                        r.draw(g, r.target_x-400, 0)
                        for e in g.enemies:
                            self.assertNotIn(e.relay_id, ids)
                            ids.add(e.relay_id)
                            self.assertFalse(hasattr(e, 'spawn_key'))
                            e.x += 2000
                            self.assertFalse(r.tick(g, .1, game.Enemy))
                            self.assertLessEqual(abs(e.x - r.target_x), 192)
                            e.hp = 0
                        self.assertTrue(r.tick(g, .1, game.Enemy))
                        self.assertFalse(r.tick(g, .1, game.Enemy))
                        self.assertEqual(len(g.enemies), count)

    def test_progress_pauses_outside_and_linh_and_scan_help(self):
        g = self.g
        for rescued, power, speed in ((False, None, 1.), (True, None, 1.2), (False, 'scan', 1.2)):
            g.story.crew[0], g.story.power = rescued, power
            r = Relay(0)
            g.p.x = r.target_x - 82
            r.tick(g, 1., game.Enemy)
            g.p.x -= 1
            r.tick(g, 10., game.Enemy)
            self.assertAlmostEqual(r.elapsed, speed)
            g.p.x += 1
            r.tick(g, 1., game.Enemy)
            self.assertAlmostEqual(r.elapsed, 2 * speed)

    def test_pulse_jump_guard_or_miss_no_damage(self):
        g = self.g
        for tactic in ('jump', 'guard', 'miss'):
            r = Relay(1)
            g.p.x, g.p.y, g.p.guard = r.target_x, game.GROUND_Y, False
            hp = g.p.hp
            r.tick(g, 1.2, game.Enemy)
            self.assertIn('Sóng giả', r.mission())
            r.draw(g, r.target_x-400, 0)
            g.p.guard = tactic == 'guard'
            if tactic == 'jump':
                g.p.y -= 50
            r.tick(g, 1., game.Enemy)
            r.draw(g, r.target_x-400, 0)
            self.assertEqual(r.pulse_bonus, tactic != 'miss')
            self.assertAlmostEqual(r.elapsed, 2.2 if tactic == 'miss' else 3.1)
            self.assertEqual(g.p.hp, hp)
            r.tick(g, .1, game.Enemy)
            self.assertLessEqual(r.elapsed, 3.21)

    def test_resume_mid_station_skips_defeated_guard_and_unlocks_next_step(self):
        g = self.g
        g.p.x, g.chapter = 1500, 0
        g._update_route(.1)
        self.assertEqual(g.relay.target_x, 1950)
        g.p.x = g.relay.target_x
        g._update_route(1.3)
        self.assertEqual(len(g.enemies), 1)
        guard = g.enemies[0]
        g.damage_enemy(guard, 1000)
        g = self.fresh()
        self.assertTrue(g.load_saved_checkpoint())
        self.assertEqual(g.relay.step, 0)
        self.assertIn(guard.relay_id, g.save_mgr.load_checkpoint()['defeated_enemies'])
        g.p.x = g.relay.target_x
        g._update_route(4.9)
        self.assertFalse(g.enemies)
        self.assertEqual(g.relay.step, 0)
        g._update_route(.1)
        self.assertEqual(g.relay.step, 1)
        g = self.fresh()
        self.assertTrue(g.load_saved_checkpoint())
        self.assertEqual(g.relay.target_x, 1580)
