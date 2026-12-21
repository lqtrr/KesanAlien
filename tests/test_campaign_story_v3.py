from __future__ import annotations

import os
import sys
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
import ke_san_alien_contra as game
from test_cam_v3 import camera, frame


class CampaignStoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        self.cam = camera()
        self.g = game.Game(self.screen, self.cam)
        self.g.mode = 'play'
        self.g.enemies = []

    def step_right(self, frames=8):
        for _ in range(frames):
            self.cam.state = frame(move=1)
            self.g.update(1 / 60, self.cam.poll([]))

    def step_gesture(self, **changes):
        self.cam.state = frame(**changes)
        self.g.handle_player(1 / 60, self.cam.poll([]))

    def test_chapters_set_checkpoints_and_start_boss_at_arena(self):
        g, p = self.g, self.g.p
        p.y, p.on_ground, p.vy = float(game.GROUND_Y), True, 0
        p.x, p.vx, g.chapter = game.CHAPTER_X[1] - 2, 0, 0
        self.step_right()
        self.assertGreaterEqual(p.x, game.CHAPTER_X[1])
        self.assertEqual((g.chapter, g.checkpoint), (1, game.CHECKPOINTS[1]))

        p.x, p.vx, g.chapter = game.CHAPTER_X[2] - 2, 0, 1
        self.step_right()
        self.assertGreaterEqual(p.x, game.CHAPTER_X[2])
        self.assertEqual((g.chapter, g.checkpoint), (2, game.CHECKPOINTS[2]))

        p.x, p.vx = game.BOSS_X - 2, 0
        self.step_right()
        self.assertTrue(g.level.boss_active)
        self.assertIsNotNone(g.boss)
        self.assertEqual(g.boss.kind, 'boss')
        self.assertIn(g.boss, g.enemies)

    def test_defeat_screen_restart_resets_campaign(self):
        g = self.g
        g.chapter, g.checkpoint = 2, game.CHECKPOINTS[2]
        g.level.gate_open = True
        g.crew = [True, False, True]
        g.score, g.kills = 2500, 8
        g.p.hp = 0
        self.cam.state = frame()
        g.update(1 / 60, self.cam.poll([]))
        self.assertEqual(g.mode, 'lose')

        keys = defaultdict(bool, {pygame.K_RETURN: True})
        with patch.object(pygame.key, 'get_pressed', return_value=keys):
            g.update(1 / 60, self.cam.poll([]))

        self.assertEqual(g.mode, 'play')
        self.assertEqual((g.p.hp, g.p.energy, g.p.form), (100, 0, 'human'))
        self.assertEqual((g.chapter, g.checkpoint), (-1, 0))
        self.assertFalse(g.level.gate_open)
        self.assertEqual(g.crew, [False, False, False])
        self.assertEqual((g.score, g.kills), (0, 0))
        self.assertIsNone(g.boss)

    def test_each_rescue_is_optional_for_victory_and_changes_epilogue(self):
        g = self.g
        idle = self.cam.poll([])
        for count in range(4):
            with self.subTest(rescued=count):
                g.reset()
                g.mode = "play"
                g.crew = [i < count for i in range(3)]
                g.level.boss_active = True
                g.chapter = 2
                boss = game.Enemy("boss", game.BOSS_X + 200)
                boss.hp, boss.phase = 1, 1
                g.boss, g.enemies = boss, [boss]

                g.damage_enemy(boss, 10, heavy=True)
                self.assertTrue(g.victory)
                self.assertEqual((g.score, g.kills), (2000, 1))
                for _ in range(152):
                    g.update(1 / 60, idle)
                self.assertEqual(g.mode, "win")

                displayed = []
                with patch.object(g, "txt", side_effect=lambda text, *args, **kwargs: displayed.append(text)):
                    g.draw_end()
                epilogue = displayed[2]
                self.assertIn(f"{count}/3", displayed[1])
                if count == 3:
                    self.assertIn("Toàn bộ phi hành đoàn", epilogue)
                else:
                    self.assertIn(f"còn {3 - count} thành viên", epilogue)

    def test_rescue_stations_award_once_and_followers_match_crew(self):
        g = self.g
        g.p.hp, g.p.energy = 70, 0
        for i, cx in enumerate(game.CREW_X):
            g.p.x, g.p.y = float(cx), float(game.GROUND_Y)
            self.step_gesture(rg="PINCH")
            self.assertTrue(g.crew[i])
            self.assertEqual((g.score, len(g.followers)), (500 * (i + 1), i + 1))

            # Releasing and pinching again at an already-open pod grants nothing.
            self.step_gesture(rg="NONE")
            self.step_gesture(rg="PINCH")
            self.assertEqual((g.score, len(g.followers)), (500 * (i + 1), i + 1))


if __name__ == '__main__':
    unittest.main()
