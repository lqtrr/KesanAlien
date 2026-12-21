"""Verify actual Game animation selection, including subpixel physics at 60 Hz."""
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
import v41_save


class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.g = g = game.Game(self.screen, game.MouseInput(), v41_mode=True,
                               save_path=Path(folder.name) / 'motion.json')
        g.mode, g.v41_screen, g.chapter = 'play', 'hud', 0
        self.cmd = dict(g.inp.poll([]), move=0, jump=False, aim_mouse=None, aim_vec=None, rg='NONE')

    def test_no_false_airborne_frames_on_flat_ground(self):
        g = self.g
        g.enemies.clear()
        for move in (0, 1):
            frames = set()
            for i in range(120):
                dt = (1/60, .016, .017, .009, .025)[i % 5]
                g.update(dt, dict(self.cmd, move=move))
                state = g.sprites.actors['player']
                self.assertEqual((g.p.y, g.p.vy, g.p.on_ground), (game.GROUND_Y, 0, True))
                self.assertEqual(state.action, 'run' if move else 'idle')
                frames.add(state.anim.frame)
            self.assertGreater(len(frames), 1)

    def test_short_step_is_still_motion(self):
        g = self.g
        g.enemies.clear()
        g.p.vx = 24.
        for dt in (.01, .026) * 8:
            g.update(dt, dict(self.cmd, move=24 / game.FORMS['human']['spd']))
            self.assertEqual(g.sprites.actors['player'].action, 'run')

    def test_real_jump_lands_and_gap_still_allows_falling(self):
        g = self.g
        g.enemies.clear()
        g.update(1/60, dict(self.cmd, jump=True))
        self.assertLess(g.p.y, game.GROUND_Y)
        self.assertEqual(g.sprites.actors['player'].action, 'jump')
        for _ in range(80):
            g.update(1/60, self.cmd)
        self.assertEqual((g.p.y, g.p.on_ground), (game.GROUND_Y, True))
        g.p.x = sum((game.GROUND_SEGS[0][1], game.GROUND_SEGS[1][0])) / 2
        for _ in range(4):
            g.update(1/60, self.cmd)
        self.assertGreater(g.p.y, game.GROUND_Y)
        self.assertFalse(g.p.on_ground)

    def test_multiple_defeats_in_one_update_write_once(self):
        g = self.g
        victims = g.enemies[:4]
        g.save_current_checkpoint()

        def hit(*args):
            for e in victims:
                e.hp = 0
                g.check_dead(e)

        with patch.object(g, 'update_world', side_effect=hit), patch.object(
                v41_save, 'atomic_write_json', wraps=v41_save.atomic_write_json) as write:
            g.update(1/60, self.cmd)
            self.assertEqual(write.call_count, 1)
        saved = v41_save.SaveManager(g.save_mgr.path).load_checkpoint()
        self.assertEqual((saved['kills'], saved['score']), (4, 400))
        self.assertEqual(set(saved['respawn_timers']), {e.spawn_key for e in victims})
