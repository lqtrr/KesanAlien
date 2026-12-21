"""Exercise real checkpoint actions against disposable campaign files."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
import ke_san_alien_contra as game


class CheckpointReturnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'scratch.json'

    def fresh(self):
        return game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.path)

    def choose(self, g, key, choice=0):
        g.open_story_prompt(key)
        return g.commit_story_choice(choice)

    def click(self, g, name):
        g.draw(g.inp.poll([]))
        buttons = {b.id: b.rect.center for b in g.ui.buttons}
        self.assertIn(name, buttons)
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            g.handle_v41_event(pygame.event.Event(kind, pos=buttons[name], button=1))

    def defend(self, g):
        self.assertIsNotNone(g.repair)
        inp = dict(g.inp.poll([]), rg='OPEN', move=0, aim_mouse=None, has_R=True)
        for _ in range(545):
            g.update(1 / 60, inp.copy())
        self.assertIsNone(g.repair)
        self.assertEqual(g.mode, 'play')

    def test_save_return_from_chapter_three_after_losing_linh(self):
        g = self.fresh()
        self.choose(g, 'intro')
        g.enemies.clear()
        self.choose(g, 'linh', 1)
        for key in ('power', 'minh', 'gate', 'an'):
            self.choose(g, key)
        g.chapter, g.checkpoint = 2, 4420
        self.assertTrue(g.save_current_checkpoint())
        self.assertEqual(self.choose(g, 'arena')['warp'], 0)
        self.choose(g, 'linh')
        g.repair.hp = 0
        g.update(1 / 60, g.inp.poll([]))
        self.assertEqual(g.mode, 'lose')
        self.click(g, 'result_retry')
        self.assertEqual(g.p.x, 990)
        self.assertIsNotNone(g.repair)
        g = self.fresh()
        self.assertTrue(g.load_saved_checkpoint())
        self.assertEqual(g.p.x, 990)
        self.assertTrue(g.story.fan and g.story.scan)
        self.defend(g)
        g = self.fresh()
        self.assertTrue(g.load_saved_checkpoint())
        self.assertEqual((g.chapter, g.p.x), (2, 4420))
        self.assertIsNone(g.repair)
        self.assertTrue(all(g.crew))

    def test_linh_safe_checkpoint_lobby_name_and_pause_retry(self):
        g = self.fresh()
        self.choose(g, 'intro')
        g.enemies.clear()
        g.p.x = game.Repair.x
        self.choose(g, 'linh')
        self.defend(g)
        self.assertIn('Đã lưu mốc', g.checkpoint_note)
        g = self.fresh()
        g.v41_screen = 'lobby'
        self.assertIn(1200, game.STATIONS)
        self.assertEqual(g.build_v41_ui_state(g.inp.poll([]))['checkpoint_name'], game.STATIONS[1200])
        self.click(g, 'continue_campaign')
        self.assertEqual(g.p.x, 1200)
        g.p.x, g.paused = 1250, True
        self.click(g, 'retry_checkpoint')
        self.assertEqual(g.p.x, 1200)
        self.assertFalse(g.paused)
        self.assertIsNone(g.repair)

    def test_kill_loot_and_rescue_reward_do_not_repeat_after_exit_or_death(self):
        g = self.fresh()
        self.choose(g, 'intro')
        self.choose(g, 'minh')
        victim = g.enemies[0]
        g.p.x = victim.x
        with patch.object(game.random, 'random', return_value=0):
            g.damage_enemy(victim, 1000)
        self.assertTrue(g.orbs)
        energy = g.p.energy
        g.update_world(1 / 60, g.inp.poll([]))
        self.assertGreater(g.p.energy, energy)
        self.assertFalse(g.orbs)
        saved_score = g.score
        g = self.fresh()
        self.assertTrue(g.load_saved_checkpoint())
        for attempt in range(2):
            self.assertNotIn(victim.spawn_key, [e.spawn_key for e in g.enemies])
            self.assertFalse(g.orbs)
            self.assertEqual(g.score, saved_score)
            self.assertFalse(g.save_mgr.claim_reward('rescue_1'))
            if attempt == 0:
                g.p.hp = 0
                g.update(1 / 60, g.inp.poll([]))
                self.assertEqual(g.mode, 'lose')
                self.click(g, 'result_retry')

    def test_boss_phase_transition_saved_by_world_update(self):
        g = self.fresh()
        self.choose(g, 'intro')
        g.p.x = 4640
        self.choose(g, 'arena', 1)
        self.assertEqual(g.boss.phase, 1)
        g.boss.hp = g.boss.max // 2 - 1
        g.update_world(1 / 60, g.inp.poll([]))
        self.assertEqual(g.boss.phase, 2)
        resumed = self.fresh()
        self.assertTrue(resumed.load_saved_checkpoint())
        self.assertEqual((resumed.boss.phase, resumed.boss.hp), (2, g.boss.hp))
        self.assertEqual(resumed.p.x, 4640)

    def test_old_partial_story_and_practice_isolation(self):
        old = {'version': '3', 'chapter': 0, 'checkpoint': 120,
               'story': {'crew': [True, False, False], 'seen': ['linh']}, 'kills': 3}
        self.path.write_text(json.dumps(old), encoding='utf-8')
        g = self.fresh()
        self.assertTrue(g.load_saved_checkpoint())
        self.assertTrue(g.crew[0])
        self.assertEqual(g.p.x, 1200)
        self.assertEqual(g.save_mgr.load_checkpoint()['defeated_enemies'], [])
        before = self.path.read_bytes()
        g.practice_mode = g.save_mgr.practice_mode = True
        g.reset()
        g.practice_switch('bigchill')
        g.damage_enemy(g.enemies[0], 1000)
        self.assertFalse(g.save_current_checkpoint())
        self.assertEqual(before, self.path.read_bytes())
