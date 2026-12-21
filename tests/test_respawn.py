"""Campaign patrols in the real Game with a private save per test."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
import ke_san_alien_contra as game


class PatrolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.g = game.Game(self.screen, game.MouseInput(), v41_mode=True,
                           save_path=Path(tmp.name) / 'patrol.json')
        self.g.mode, self.g.v41_screen = 'play', 'hud'

    def first_kill(self, level='normal'):
        g = self.g
        g.save_mgr.update_settings(difficulty=level)
        g.reset()
        g.chapter, g.checkpoint = 0, 120
        g.p.x = 350.
        e = next(e for e in g.enemies if e.spawn_key == 'walker@700')
        e.hp = 0
        g.check_dead(e)
        g.enemies.remove(e)
        return e.spawn_key

    def advance(self, frames):
        for _ in range(frames):
            self.g.patrols.update(self.g, 1 / 30, game.Enemy)

    def test_density_in_each_patrol_region(self):
        enemies = [e for e in self.g.enemies if getattr(e, 'spawn_key', None)]
        self.assertEqual(len({e.spawn_key for e in enemies}), len(enemies))
        for start, end, old in [(0, 2380, 7), (2380, 4400, 10)]:
            count = sum(start <= e.x < end for e in enemies)
            self.assertGreaterEqual(count / old, 1.3)
            self.assertLessEqual(count / old, 1.5)

    def test_full_warning_and_respawn_on_exact_frame(self):
        g = self.g
        for level, delay in [('easy', 10), ('normal', 9), ('hard', 8)]:
            with self.subTest(level=level):
                key = self.first_kill(level)
                g.enemies.clear()
                with patch.object(g.audio, 'play_sfx') as sound:
                    self.advance((delay - 3) * 30 - 1)
                    self.assertIsNone(g.patrols.pending)
                    sound.assert_not_called()
                    self.advance(1)
                    self.assertEqual(g.patrols.pending, key)
                    self.assertEqual(g.patrols.snapshot()[key], 3.)
                    g.patrols.draw(g, g.cam, 0)
                    self.advance(89)
                    self.assertFalse(g.enemies)
                    self.advance(1)
                    sound.assert_called_once()
                self.assertEqual([e.spawn_key for e in g.enemies], [key])
                self.assertTrue(g.enemies[0].respawned)
                self.assertNotIn(key, g.patrols.snapshot())

    def test_checkpoint_then_repeat_kill_cannot_farm_rewards(self):
        g = self.g
        key = self.first_kill()
        self.advance(60)
        self.assertTrue(g.save_current_checkpoint())
        self.assertTrue(g.load_saved_checkpoint())
        self.assertNotIn(key, [e.spawn_key for e in g.enemies])
        self.assertEqual(g.patrols.snapshot()[key], 7.)
        g.p.x = 350.
        g.enemies.clear()
        self.advance(210)
        self.assertEqual(len(g.enemies), 1)
        e = g.enemies[0]
        g.p.energy = 0
        rewards = (g.kills, g.score, len(g.orbs))
        e.hp = 0
        with patch.object(game.random, 'random', return_value=0.):
            g.check_dead(e)
            g.check_dead(e)
        self.assertEqual((g.kills, g.score, len(g.orbs)), rewards)
        self.assertEqual(g.p.energy, 0)
        saved = g.save_mgr.load_checkpoint()
        self.assertEqual(saved['defeated_enemies'].count(key), 1)
        self.assertEqual(saved['respawn_timers'][key], 9.)

    def test_no_boss_raider_relay_or_summon(self):
        g = self.g
        for kind, tag in [('boss', {}), ('walker', {'raider': True}),
                          ('walker', {'relay_id': 'relay_1'})]:
            e = game.Enemy(kind, 700)
            e.spawn_key = 'walker@700'
            for name, value in tag.items():
                setattr(e, name, value)
            g.patrols.defeated(e)
        g.patrols.defeated(game.Enemy('walker', 700))
        self.assertFalse(g.patrols.snapshot())

    def test_paused_time_and_occupied_spawn_are_safe(self):
        key = self.first_kill()
        g = self.g
        g.enemies.clear()
        for attr in ('paused', 'memory', 'practice_mode', 'repair', 'show_journal'):
            with patch.object(g, attr, True):
                self.advance(300)
                self.assertEqual(g.patrols.snapshot()[key], 9.)
        self.advance(260)
        g.p.x = 700.
        self.advance(120)
        self.assertFalse(g.enemies)
        self.assertIsNone(g.patrols.pending)
        g.p.x = 350.
        self.advance(89)
        self.assertFalse(g.enemies)
        self.advance(2)
        self.assertEqual([e.spawn_key for e in g.enemies], [key])

    def test_old_checkpoint_no_immediate_spawn(self):
        g = self.g
        g.save_mgr.update_settings(difficulty='normal')
        g.reset()
        g.patrols.restore({'defeated_enemies': ['walker@700', 'relay_2', 'boss@5250']})
        self.assertEqual(g.patrols.snapshot(), {'walker@700': 9.})

