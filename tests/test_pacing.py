"""Balance rules and integration with live campaign combat. Temporary saves only."""
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
import ke_san_alien_contra as game
from v41_pacing import incoming_damage, outgoing_damage


class PacingTests(unittest.TestCase):
    def test_incoming_damage_is_more_forgiving_on_normal_and_still_ordered(self):
        easy, normal, hard = [incoming_damage(10, d) for d in ('easy', 'normal', 'hard')]
        self.assertEqual((easy, normal, hard), (6, 8, 11.5))
        self.assertEqual(incoming_damage(-1, 'normal'), 0)

    def test_keep_fractional_damage_in_all_forms(self):
        for data in game.PRIMARY.values():
            raw = data['dmg']
            for kind in ('walker','brute','boss'):
                easy, normal, hard = [outgoing_damage(raw,d,kind) for d in ('easy','normal','hard')]
                self.assertTrue(0 < hard < normal < easy < raw)
        self.assertAlmostEqual(outgoing_damage(.1,'hard','walker'),.065)
        self.assertEqual(outgoing_damage(-1,'normal','walker'),0)
        self.assertEqual(outgoing_damage(7,'unknown','boss'),outgoing_damage(7,'normal','boss'))

    def test_guard_still_intercepts_every_raider(self):
        for hp in (1,2,3,4,5):
            for diff in ('easy','normal','hard'):
                self.assertGreaterEqual(outgoing_damage(hp+1,diff,'walker',True),hp)

    def fresh(self):
        pygame.init()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        g = game.Game(pygame.display.set_mode((game.W, game.H)), game.MouseInput(),
                      v41_mode=True, save_path=Path(directory.name)/'pacing.json')
        g.save_mgr.update_settings(difficulty='normal')
        g.mode, g.v41_screen = 'play','hud'
        return g

    def test_live_shot_and_chain_apply_each_scale_only_once(self):
        g = self.fresh()
        enemy, other = game.Enemy('brute',400),game.Enemy('walker',460)
        g.enemies = [enemy,other]
        g.damage_enemy(enemy,2,chain=True)
        self.assertAlmostEqual(enemy.hp,enemy.max - outgoing_damage(2,'normal','brute'))
        self.assertAlmostEqual(other.hp,other.max - outgoing_damage(1.2,'normal','walker'))

    def test_queen_armour_and_campaign_bonus_remain_separate(self):
        g = self.fresh()
        queen=game.Enemy('boss',game.LEVEL_W-250)
        queen.phase=2
        g.t=20
        g.damage_enemy(queen,4)
        self.assertAlmostEqual(queen.hp,queen.max-outgoing_damage(4,'normal','boss')*.25)
        g.damage_enemy(queen,4,heavy=True)
        self.assertAlmostEqual(queen.hp,queen.max-outgoing_damage(4,'normal','boss')*1.25)

    def test_legacy_and_practice_keep_initial_attack_values(self):
        for v41,practice in ((True,True),(False,False)):
            g=self.fresh()
            g.v41_mode,g.practice_mode=v41,practice
            e=game.Enemy('walker',400)
            g.damage_enemy(e,1.5)
            self.assertEqual(e.hp,e.max-1.5)

