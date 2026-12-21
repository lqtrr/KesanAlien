"""Guard against invalid arena measurements, stale HP and broken campaigns."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pygame
import ke_san_alien_contra as game
import simulate_balance as lab


class BalanceLab(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.screen = pygame.display.set_mode((game.W, game.H))
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.index = 0

    def fresh(self):
        self.index += 1
        lab.random.seed(17)
        path = Path(self.temp.name) / f'trial_{self.index}.json'
        return game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=path)

    def test_boss_has_two_phases_and_takes_damage(self):
        row = lab.encounter(game,self.fresh(),'normal','regular',17,'boss')
        self.assertTrue(row['phase2'])
        self.assertTrue(row['won'])
        self.assertGreater(row['damage_taken'],0)

    def test_guard_or_fire_matters_and_actual_hp_is_read(self):
        for diff in lab.DIFFICULTIES:
            fail = lab.defense(game,self.fresh(),diff,'NONE')
            self.assertFalse(fail['success'])
            self.assertEqual(fail['linh_hp_remaining'],0)
            success = lab.defense(game,self.fresh(),diff,'MIX')
            self.assertTrue(success['success'])
            self.assertEqual(success['directions'],['left','right'])
            self.assertGreater(success['fired_ticks'],0)
            self.assertGreater(success['guarded_ticks'],0)
            if diff == 'easy':
                self.assertEqual(success['linh_hp_remaining'],4)

    def test_full_campaign_lobby_to_signal_all_levels(self):
        for diff in lab.DIFFICULTIES:
            row = lab.campaign(game, self.fresh(), diff, 'regular', 17)
            self.assertTrue(row['won'], row)
            self.assertEqual(row['prompts'][0], 'intro')
            self.assertEqual(row['prompts'][-1], 'signal')
            self.assertTrue({'linh','boss1','boss2'} <= row['segments'].keys())
            self.assertGreater(row['linh_hp'], 0)
            self.assertGreater(len(row['forms']), 1)

