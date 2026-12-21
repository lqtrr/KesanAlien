"""Exercise the live V4.1 combat loop with a private, disposable save."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
import ke_san_alien_contra as game


class EncounterBalance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.g = game.Game(self.screen, game.MouseInput(), v41_mode=True,
                           save_path=Path(directory.name) / 'save.json')
        self.g.mode = 'play'
        self.g.enemies = []
        self.idle = self.g.inp.poll([])

    def test_sustained_fire_across_frame_rates(self):
        g = self.g
        fire = dict(self.idle, rg='GUN', has_R=True, aim_mouse=None, aim_vec=(1, 0))
        for form in game.FORMS:
            times = []
            for fps in (20, 30, 60):
                g.reset()
                g.mode = 'play'
                g.practice_mode = True
                g.p.x, g.p.form = 300, form
                dummy = game.Enemy('boss', 500)
                g.enemies = [dummy]
                g.reveal_until = 30
                for i in range(12 * fps):
                    g.t += 1 / fps
                    g.handle_player(1 / fps, fire)
                    g.update_world(1 / fps, fire)
                    if dummy.hp <= 0:
                        break
                self.assertLessEqual(dummy.hp, 0, (form, fps))
                times.append((i + 1) / fps)
            self.assertGreater(min(times), 6.5, form)
            self.assertLess(max(times), 10.5, form)
            self.assertLess(max(times) - min(times), .06, (form, times))

    def test_alienx_invulnerability_requires_active_guard(self):
        g = self.g
        g.p.form = 'alienx'
        self.assertTrue(g.hurt_player(10))
        self.assertAlmostEqual(g.p.hp, 93.5)
        g.p.inv = 0
        g.p.guard = game.GUARD['alienx']
        self.assertFalse(g.hurt_player(10))
        self.assertAlmostEqual(g.p.hp, 93.5)

    def test_brute_slam_only_on_contact_frame_and_can_be_dodged(self):
        g = self.g
        for dodge in (True, False):
            g.p.x, g.p.hp, g.p.inv = 200, 100, 0
            brute = game.Enemy('brute', 230)
            brute.cd = 0
            g.enemies = [brute]
            for _ in range(23):
                g.update_world(1 / 60, self.idle)
                self.assertEqual(g.p.hp, 100)
            if dodge:
                g.p.x = 290
            g.update_world(1 / 60, self.idle)
            self.assertEqual(g.p.hp, 100 if dodge else 86)
            g.p.inv = 0
            for _ in range(24):
                g.update_world(1 / 60, self.idle)
            self.assertEqual(g.p.hp, 100 if dodge else 86)

    def test_practice_attack_matches_campaign(self):
        g = self.g
        g.practice_mode = True
        for kind, count in [('brute', 0), ('boss', 3), ('walker', 1), ('stealth', 1), ('flyer', 1)]:
            g.ebullets.clear()
            g.practice_enemy_kind = kind
            e = game.Enemy(kind, 430)
            g.enemies = [e]
            g.practice_action('enemy_attack')
            self.assertEqual(g.ebullets, [])
            self.assertEqual(e.anim_state, 'attack')
            for _ in range(25):
                e.update(1 / 60, g)
            self.assertEqual(len(g.ebullets), count, kind)

    def test_frozen_enemy_cancels_pending_shot(self):
        e = game.Enemy('walker', 350)
        e.cd = 0
        e.update(.05, self.g)
        self.assertEqual(self.g.ebullets, [])
        e.freeze = .3
        for _ in range(15):
            e.update(.05, self.g)
        self.assertEqual(self.g.ebullets, [])

    def test_boss_volley_is_one_synchronized_release(self):
        g = self.g
        g.p.x = 4800
        boss = game.Enemy('boss', 5050)
        boss.cd = 0
        for _ in range(17):
            boss.update(1 / 60, g)
        self.assertEqual(g.ebullets, [])
        boss.update(1 / 60, g)
        self.assertEqual(len(g.ebullets), 3)
        for _ in range(30):
            boss.update(1 / 60, g)
        self.assertEqual(len(g.ebullets), 3)

    def test_boss_telegraphs_locks_direction_and_exposes_armor(self):
        g = self.g
        g.p.x = 4800
        boss = game.Enemy('boss', 5000)
        boss.hp = boss.max / 2
        boss.cd2 = -5
        for _ in range(100):
            boss.update(1 / 60, g)
            if boss.telegraph:
                break
            self.assertFalse(boss.lunge)
        self.assertAlmostEqual(boss.telegraph, .8)
        g.p.x = 5200
        for _ in range(47):
            boss.update(1 / 60, g)
            self.assertLess(boss.face, 0)
            self.assertEqual(boss.lunge, 0)
        boss.update(1 / 60, g)
        x = boss.x
        for _ in range(30):
            boss.update(1 / 60, g)
            self.assertLess(boss.face, 0)
        self.assertAlmostEqual(x - boss.x, 215)
        self.assertFalse(boss.lunge)
        self.assertEqual(g.ebullets, [])
        self.assertGreaterEqual(g.reveal_until - g.t, 1.49)

    def test_bigchill_cannot_permanently_freeze_boss(self):
        g = self.g
        g.p.x = 4800
        boss = game.Enemy('boss', 5050)
        boss.cd = 0
        for i in range(120):
            g.t = i / 60
            if i % 12 == 0:
                g.damage_enemy(boss, 1.4, freeze=1.2)
            boss.update(1 / 60, g)
        self.assertEqual(len(g.ebullets), 3)
        self.assertEqual(boss.freeze, 0)
