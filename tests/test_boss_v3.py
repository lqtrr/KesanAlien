"""GAME-06: boss defeat must settle combat before the victory animation."""
import os
import sys
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
import ke_san_alien_contra as game


class BossEndingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        g = self.g = game.Game(self.screen, game.MouseInput())
        self.idle = g.inp.poll([])
        g.mode = "play"
        g.level.boss_active = True
        g.chapter = 2
        g.p.x, g.p.y = game.BOSS_X + 100, game.GROUND_Y
        g.p.hp, g.p.inv = 1, 0
        g.boss = game.Enemy("boss", g.p.x + 70)
        g.boss.hp, g.boss.phase = 0.1, 2
        g.enemies = [g.boss]

    def incoming_bullet(self):
        p = self.g.p
        # Outside the punch on its left, then inside the player after one tick.
        self.g.ebullets.append(dict(x=p.x - 30, y=p.y - 30, vx=900, vy=0,
                                    r=5, dmg=10, life=1, col=(255, 0, 0)))

    def test_bullet_is_lethal_before_victory(self):
        self.incoming_bullet()
        self.g.update(1 / 60, self.idle)
        self.assertEqual(self.g.mode, "lose")

    def test_melee_kill_precedes_enemy_bullet_in_same_tick(self):
        g = self.g
        # The human punch lands at 0.17 s, on tick 11 at 60 Hz.
        g.boss.x = g.p.x + 105
        self.assertFalse(g.boss.rect().colliderect(g.p.rect()))
        g.do_melee()
        for _ in range(10):
            g.update(1 / 60, self.idle)
        self.assertGreater(g.boss.hp, 0)
        self.assertEqual(g.p.hp, 1)
        self.assertEqual(g.mode, "play")
        g.boss.x = g.p.x + 70
        self.incoming_bullet()
        g.update(1 / 60, dict(self.idle, rg="FIST", aim_vec=(1, 0)))
        self.assertLessEqual(g.boss.hp, 0)
        self.assertEqual(g.p.hp, 1)
        self.assertNotEqual(g.mode, "lose")
        self.assertEqual((g.score, g.kills), (2000, 1))

    def test_effects_continue_while_combat_is_locked(self):
        g = self.g
        g.damage_enemy(g.boss, 10, heavy=True)
        self.assertTrue(g.parts)
        initial_life = g.parts[0]["life"]
        self.incoming_bullet()
        g.enemies.append(game.Enemy("walker", g.p.x))
        g.update(1 / 60, dict(self.idle, rg="GUN", aim_vec=(1, 0)))
        self.assertLess(g.parts[0]["life"], initial_life)
        self.assertEqual(g.p.hp, 1)
        self.assertFalse(g.pshots)
        self.assertEqual((g.score, g.kills), (2000, 1))

    def test_win_after_delay_and_restart(self):
        g = self.g
        g.crew = [True, True, False]
        g.damage_enemy(g.boss, 10, heavy=True)
        g.check_dead(g.boss)
        for _ in range(149):
            g.update(1 / 60, self.idle)
            self.assertNotIn(g.mode, ("win", "lose"))
        for _ in range(2):  # allow one frame of floating-point rounding
            g.update(1 / 60, self.idle)
        self.assertEqual(g.mode, "win")
        self.assertEqual((g.score, g.kills, sum(g.crew)), (2000, 1, 2))
        keys = defaultdict(bool, {pygame.K_RETURN: True})
        with patch.object(pygame.key, "get_pressed", return_value=keys):
            g.update(1 / 60, self.idle)
        self.assertEqual(g.mode, "play")
        self.assertIsNone(g.boss)
        self.assertFalse(g.level.boss_active)
        self.assertEqual((g.end_t, g.score, g.kills, sum(g.crew)), (0, 0, 0, 0))
        self.assertTrue(g.hurt_player(1))


if __name__ == "__main__":
    unittest.main()
