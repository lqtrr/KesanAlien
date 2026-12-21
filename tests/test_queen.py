"""Tests for the actual Queen arena, using isolated temporary saves."""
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
from v41_queen import QueenPatterns


class QueenArena(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        g = self.g = game.Game(self.screen, game.MouseInput(), v41_mode=True,
                               save_path=Path(folder.name)/'arena.json')
        g.mode, g.v41_screen = 'play', 'hud'
        g.save_mgr.update_settings(difficulty='normal')
        g.enemies.clear()
        g.p.x, g.p.y = 4800., float(game.GROUND_Y)
        g.p.inv = 0
        g._activate_boss()
        self.q = g.queen

    def arm(self, index=0):
        q = self.q
        q.wait, q.index = 0, index
        q.update(self.g, .01)
        self.assertEqual(q.kind, q.attacks[index])
        q.draw(self.g, 4540, -3)
        q.update(self.g, q.warning-.01)
        self.assertEqual(self.g.p.hp, 100)
        self.assertFalse(q.zones)

    def resolve(self, fps=30):
        for _ in range(fps*3):
            self.q.update(self.g, 1/fps)
            self.q.draw(self.g, 4540, 2)
            if self.q.kind is None:
                break
        self.assertIsNone(self.q.kind)
        self.assertFalse(self.q.zones)

    def test_campaign_only_hp_and_cadence(self):
        hp = [QueenPatterns(d).max_hp for d in ('easy','normal','hard')]
        self.assertTrue(75 < hp[0] < hp[1] < hp[2])
        self.assertEqual(self.g.boss.max, hp[1])
        self.assertEqual(game.Enemy('boss', 550).max, 75)
        self.assertEqual((self.q.floor, self.q.left, self.q.right), (game.GROUND_Y, game.ARENA_L, game.LEVEL_W))
        self.g.update_world(.7, self.g.inp.poll([]))
        self.assertEqual(self.q.kind, 'wave')
        self.g.reset()
        self.assertIsNone(self.g.queen)

    def test_telegraph_then_one_hit_at_all_frame_rates(self):
        g = self.g
        with patch.object(g,'hurt_player', wraps=g.hurt_player) as hurt:
            for i, name in enumerate(self.q.attacks):
                for fps in (20,30,60):
                    g.p.hp, g.p.inv = 100, 0
                    self.arm(i)
                    self.resolve(fps)
                    hurt.assert_called_once_with(self.q.damage[name])
                    self.assertEqual(g.p.hp, 100-self.q.damage[name])
                    hurt.reset_mock()

    def test_jump_sidestep_and_fixed_targets(self):
        for i in range(3):
            self.g.p.y, self.g.p.x = 440, 4800
            self.arm(i)
            if i == 1:
                self.g.p.x -= 115
            else:
                self.g.p.y -= 125
            self.resolve()
            self.assertFalse(self.q.hit)
            self.assertEqual(self.g.p.hp, 100)

    def test_guard_invulnerability_and_dash(self):
        for i, field in enumerate(('guard','inv','dash_t')):
            old = getattr(self.g.p,field)
            setattr(self.g.p,field, 'shield' if field=='guard' else 1.)
            self.arm(i)
            self.resolve()
            self.assertTrue(self.q.hit)
            self.assertEqual(self.g.p.hp, 100)
            setattr(self.g.p,field,old)

    def test_time_stop_freeze_victory(self):
        self.arm()
        elapsed = self.q.elapsed
        self.g.boss.freeze = 1
        self.q.update(self.g, .5)
        self.g.boss.freeze, self.g.timestop = 0, 1
        self.q.update(self.g, .5)
        self.assertEqual(self.q.elapsed, elapsed)
        self.g.timestop, self.g.victory = 0, True
        self.q.update(self.g, .5)
        self.assertIsNone(self.q.kind)

    def test_no_overlap_with_lunge_and_stronger_second_phase(self):
        g = self.g
        g.boss.telegraph = .5
        self.q.update(g, .8)
        self.assertIsNone(self.q.kind)
        g.boss.telegraph, g.boss.phase = 0, 2
        self.arm(1)
        self.assertEqual(len(self.q.centers), 3)
        self.assertGreaterEqual(g.boss.cd2, self.q.warning+self.q.duration)
        self.resolve()
        self.assertGreaterEqual(g.reveal_until, g.t+2.25)
        self.assertGreaterEqual(g.boss.recovery, .6)
