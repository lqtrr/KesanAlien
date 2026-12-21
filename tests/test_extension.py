"""Post-Queen mission, memory, exit and autosave regression tests."""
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
from v41_zones import EXITS


class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='post_queen_')
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'campaign.json'
        g = self.g = self.fresh()
        g.save_mgr.update_settings(difficulty='easy')
        g.mode, g.v41_screen = 'play', 'hud'
        g.chapter, g.checkpoint = 2, 4420
        g.story.gate_open = g.level.gate_open = True
        g.victory = g.story.arena = True
        g.story.seen.extend(['memory_0', 'memory_1', 'memory_2'])
        g.enemies.clear()
        self.stand(EXITS[2])
        g.zones.finish(g, 2)
        self.simulate(2)
        self.simulate(36, held=True)
        self.assertIsNone(g.story_prompt)
        self.assertEqual(g.extension.index, 3)

    def fresh(self):
        return game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.path)

    def stand(self, x):
        p = self.g.p
        p.x, p.y, p.vx, p.vy = float(x), float(game.GROUND_Y), 0., 0.
        p.on_ground = True
        p.inv = 30.

    def simulate(self, frames, held=False):
        g = self.g
        cmd = dict(g.inp.poll([]), rg='PINCH' if held else 'NONE', has_R=True, move=0)
        for _ in range(frames):
            g.update(1 / 60, cmd)

    def interact(self):
        g = self.g
        self.stand(g.extension.target_x)
        self.simulate(2)
        self.assertEqual(g.nearby_action()[0], g.extension.target_x)
        self.simulate(36, held=True)

    def test_partial_hold_release_and_wrong_station(self):
        g = self.g
        start = g.extension.target_x
        self.assertIsNone(g.portal)
        self.stand(start + 95)
        self.simulate(2)
        self.simulate(48, held=True)
        self.assertEqual(g.extension.step, 0)
        self.stand(start)
        for _ in range(2):
            self.simulate(1)
            self.simulate(24, held=True)
            self.assertEqual(g.extension.step, 0)
        self.simulate(14, held=True)
        self.assertEqual(g.extension.step, 1)
        self.stand(g.extension.target_x)
        self.simulate(48, held=True)
        self.assertEqual(g.extension.step, 1)
        self.interact()
        self.assertEqual(g.extension.step, 2)

    def test_reload_each_region_without_restarting_queen(self):
        for index in (3, 4):
            if index == 4:
                self.g.enter_extension(index)
            self.interact()
            self.assertEqual(self.g.extension.step, 1)
            target = self.g.extension.target_x
            restored = self.fresh()
            self.assertTrue(restored.load_saved_checkpoint())
            self.assertEqual(restored.extension.index, index)
            self.assertEqual(restored.extension.step, 1)
            self.assertEqual(restored.extension.target_x, target)
            self.assertIsNone(restored.boss)
            self.assertIsNone(restored.story_prompt)
            self.assertIsNone(restored.portal)
            restored.draw(restored.inp.poll([]))
            self.g = restored
            self.interact()
            self.assertEqual(restored.extension.step, 2)

    def test_replaying_first_chapter_preserves_fifth_chapter_station(self):
        g = self.g
        g.enter_extension(4)
        self.interact()
        self.interact()
        target = g.extension.target_x
        saved = self.fresh().save_mgr.data['campaign']
        self.assertEqual((saved['chapter'], saved['extension_step']), (4, 2))
        self.assertEqual(saved['checkpoint_x'], g.extension.route[1][0])

        for action in ('open_pause', 'pause_chapters', 'chapter_0'):
            g._apply_ui_action({'id': action})
        self.simulate(12)
        self.assertIsNone(g.extension)
        self.assertEqual(g.chapter, 0)
        enemy = next(e for e in g.enemies if e.spawn_key == 'walker@700')
        enemy.hp = 0
        g.check_dead(enemy)
        g.save_current_checkpoint()
        for action in ('open_pause', 'pause_lobby', 'continue_campaign'):
            g._apply_ui_action({'id': action})
        self.assertEqual(g.chapter, 4)
        self.assertEqual(g.p.x, saved['checkpoint_x'])
        self.assertEqual((g.extension.index, g.extension.step, g.extension.target_x), (4, 2, target))
        self.assertIsNone(g.boss)
        restored = self.fresh().save_mgr.data['campaign']
        for field in ('chapter', 'extension_step', 'checkpoint_x', 'defeated_enemies',
                      'respawn_timers', 'story', 'score', 'kills', 'player'):
            self.assertEqual(restored[field], saved[field], field)

    def test_both_routes_memories_and_final_signal(self):
        g = self.g
        routes, scripts = [], []
        for index in (3, 4):
            self.assertEqual(g.extension.index, index)
            self.assertIsNone(g.story_prompt)
            route = []
            for step in range(3):
                self.assertEqual(g.extension.step, step)
                self.assertIsNone(g.portal)
                self.assertIsNone(g.memory)
                route.append(g.extension.target_x)
                g.draw(g.inp.poll([]))
                self.interact()
            self.assertEqual(len(set(route)), 3)
            routes.append(route)
            self.assertEqual(g.memory.index, index)
            scripts.append(tuple(g.memory.lines))
            g.draw(g.inp.poll([]))
            self.simulate(42)
            g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
            self.assertIsNone(g.memory)
            self.assertIn(f'memory_{index}', g.story.seen)
            self.assertIsNotNone(g.portal)
            self.assertEqual(g.portal, g.extension.target_x)
            self.simulate(5)
            g.draw(g.inp.poll([]))
            self.assertIsNone(g.story_prompt)
            self.interact()
        self.assertNotEqual(routes[0], routes[1])
        self.assertNotEqual(scripts[0], scripts[1])
        self.assertEqual(g.story_prompt['key'], 'signal')
        self.assertIsNone(g.story.signal)
