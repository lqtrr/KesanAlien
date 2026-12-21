"""Q4-01, Q4-02, Q4-03: V4.1 Player Journey, Practice Isolation, and 15-Screen Dual-Resolution QA."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
for p in (str(ROOT), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pygame
import ke_san_alien_contra as game
import story_v41 as sv
import v41_ui


class V41JourneyTests(unittest.TestCase):
    """Q4-01..03: 3 endings, late return Linh, intro skip, defeat hints, practice isolation, 15 screens."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.save_path = Path(self.tmpdir.name) / "campaign_save.json"

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_q401_all_three_endings_3of3_1of3_0of3(self):
        """Q4-01: Completing campaign with 3/3, 1/3, and 0/3 crew produces all 3 distinct endings."""
        cases = [
            ("all", (True, True, True), "3/3"),
            ("some", (True, False, False), "1/3"),
            ("alone", (False, False, False), "0/3"),
        ]
        for label, mask, expected_tag in cases:
            with self.subTest(ending=label, crew=mask):
                sp = Path(self.tmpdir.name) / f"save_{label}.json"
                g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=sp)
                g.mode = "play"
                g.v41_screen = "hud"
                for i, saved in enumerate(mask):
                    g.open_story_prompt(sv.PODS[i])
                    g.commit_story_choice(0 if saved else 1)
                g.open_story_prompt("arena")
                g.commit_story_choice(0 if all(mask) else 1)
                self.assertTrue(g.level.boss_active)
                g.damage_enemy(g.boss, 999, heavy=True)
                self.assertTrue(g.victory)

                # The victory signal plays the rescue/reunion epilogue first.
                g.open_story_prompt("signal")
                g.commit_story_choice(0)
                self.assertEqual(g.mode, "ending")
                self.assertEqual(g.v41_screen, "ending")
                for _ in range(5):
                    g.ending_scene.advance()
                g.update(1 / 60, g.inp.poll([]))
                self.assertEqual((g.mode, g.v41_screen), ("win", "result"))
                ending_text = "\n".join(g.story.ending())
                self.assertIn(expected_tag, ending_text)

    def test_q401_late_return_for_linh_and_intro_skip(self):
        """Q4-01: Intro skip + defer Linh -> power(fan) -> arena warp(0) -> rescue Linh activates both systems."""
        g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.save_path)
        g.open_story_prompt("intro")
        g.commit_story_choice(0, skip=True)
        self.assertEqual(g.story.opening, "skip")
        self.assertIn(sv.TEXT["journal"]["intro_skip"], g.story.journal)

        g.mode = "play"
        g.v41_screen = "hud"
        # Defer Linh, choose fan -> fan=True, scan=False
        g.open_story_prompt("linh")
        g.commit_story_choice(1)
        g.open_story_prompt("power")
        g.commit_story_choice(0)
        self.assertTrue(g.story.fan)
        self.assertFalse(g.story.scan)

        # Rescue Minh & An so Linh (0) is the only missing crew member
        g.open_story_prompt("minh")
        g.commit_story_choice(0)
        g.open_story_prompt("an")
        g.commit_story_choice(0)

        # Arena warp returns to Linh (index 0)
        g.open_story_prompt("arena")
        res = g.commit_story_choice(0)
        self.assertEqual(res["warp"], 0)
        self.assertEqual(g.story.return_to, 0)

        # Rescue Linh late -> BOTH fan & scan activate!
        g.open_story_prompt("linh")
        g.commit_story_choice(0)
        self.assertTrue(g.story.crew[0])
        self.assertTrue(g.story.fan)
        self.assertTrue(g.story.scan)

    def test_q401_defeat_hints_gas_and_fall(self):
        """Q4-01: Gas and pit/fall defeats set matching story_v41 failure hints."""
        g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.save_path)
        g.mode = "play"
        g.v41_screen = "hud"
        idle = g.inp.poll([])

        # Gas defeat
        g.p.x, g.p.y = 2600.0, float(game.GROUND_Y)
        g.p.hp = 0.05
        g.mask_t = 0.0
        g.update(0.1, idle)
        self.assertEqual(g.mode, "lose")
        self.assertEqual(g.last_damage_cause, "gas")
        self.assertEqual(sv.Story.failure(g.last_damage_cause), sv.TEXT["failures"]["gas"])

        # Fall defeat: falling below H + 200 must map to story_v41's "fall" hint (not fallback "contact")
        g.reset()
        g.mode = "play"
        g.p.x, g.p.y = 500.0, float(game.H + 250)
        g.p.hp = 10.0
        g.update(1 / 60, idle)
        self.assertEqual(g.mode, "lose")
        self.assertEqual(
            sv.Story.failure(g.last_damage_cause),
            sv.TEXT["failures"]["fall"],
            f"Pit fall set last_damage_cause={g.last_damage_cause!r} instead of 'fall'",
        )

    def test_q402_practice_mode_strictly_isolates_campaign_save(self):
        """Q4-02: Practice mode never modifies, overwrites, or pollutes campaign save on disk."""
        # 1. Create a real campaign save with checkpoint
        g_camp = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.save_path)
        g_camp.mode = "play"
        g_camp.chapter = 1
        g_camp.checkpoint = game.CHECKPOINTS[1]
        g_camp.score = 1200
        g_camp.kills = 4
        g_camp.open_story_prompt("linh")
        g_camp.commit_story_choice(0)
        self.assertTrue(self.save_path.exists())
        before_bytes = self.save_path.read_bytes()

        # 2. Launch Practice Mode pointing to the exact same save_path
        g_prac = game.Game(self.screen, game.MouseInput(), v41_mode=True, practice_mode=True, save_path=self.save_path)
        g_prac.mode = "play"
        g_prac.v41_screen = "practice"
        g_prac.score = 99999
        g_prac.kills = 50
        self.assertFalse(g_prac.save_current_checkpoint())
        self.assertFalse(g_prac.save_mgr.unlock_chapter(2))
        self.assertFalse(
            g_prac.save_mgr.record_completion(
                ending="all",
                score=99999,
                clear_time_s=10.0,
                crew_saved=3,
                kills=50,
            )
        )
        # Even killing practice enemy and updating frames must not touch campaign save
        if g_prac.enemies:
            g_prac.damage_enemy(g_prac.enemies[0], 999, heavy=True)
        g_prac.update(1 / 60, g_prac.inp.poll([]))

        # 3. Campaign save file on disk must be byte-for-byte identical
        after_bytes = self.save_path.read_bytes()
        self.assertEqual(before_bytes, after_bytes)

        # 4. Reloading campaign confirms original checkpoint intact
        g_reload = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.save_path)
        self.assertTrue(g_reload.load_saved_checkpoint())
        self.assertEqual(g_reload.chapter, 1)
        self.assertEqual(g_reload.score, 1700)  # 1200 + 500 from Linh rescue
        self.assertEqual(g_reload.kills, 4)
        self.assertTrue(g_reload.story.crew[0])

    def test_linh_defense_checkpoint_reloads_and_survives_all_difficulties(self):
        """Resume the real defense encounter and verify a viable tactic per difficulty."""
        strategies = {"easy": "OPEN", "normal": "OPEN", "hard": "GUN"}
        for difficulty, tactic in strategies.items():
            with self.subTest(difficulty=difficulty):
                sp = Path(self.tmpdir.name) / f"save_linh_{difficulty}.json"
                first = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=sp)
                first.save_mgr.update_settings(difficulty=difficulty)
                # Keep this encounter isolated from the campaign's earlier waves.
                # The checkpoint records those already-cleared spawn IDs in the test fixture.
                first.enemies.clear()
                first.p.x, first.p.y = float(game.Repair.x), float(game.GROUND_Y)
                first.open_story_prompt("linh")
                first.commit_story_choice(0)
                self.assertIsNotNone(first.repair)
                saved = first.save_mgr.load_checkpoint()
                self.assertTrue(saved["defend_linh"])
                self.assertTrue(saved["story"]["crew"][0])

                resumed = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=sp)
                self.assertTrue(resumed.load_saved_checkpoint())
                self.assertIsNotNone(resumed.repair)
                self.assertTrue(resumed.story.crew[0])
                directions = set()
                for _ in range(9 * 60 + 12):
                    state = dict(resumed.inp.poll([]), rg=tactic, has_R=True,
                                 move=0, jump=False, r_swipe=False,
                                 aim_vec=None, aim_mouse=None)
                    resumed.update(1 / 60, state)
                    directions.update(
                        "left" if enemy.x < game.Repair.x else "right"
                        for enemy in resumed.enemies
                        if getattr(enemy, "raider", False)
                    )
                    self.assertNotEqual(resumed.mode, "lose", "The Linh defense must remain winnable")
                self.assertIsNone(resumed.repair, "All nine seconds of the repair must complete")
                self.assertEqual(directions, {"left", "right"}, "Waves must approach from both sides")

    def test_q403_all_15_v41_screens_render_at_960x540_and_1280x720(self):
        """Q4-03: All 15 V4.1 UI screens render cleanly at both 960x540 and 1280x720."""
        self.assertEqual(len(v41_ui.SCREEN_NAMES), 15)
        g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.save_path)
        idle = g.inp.poll([])
        g.open_story_prompt("intro")
        ui_state = g.build_v41_ui_state(idle)
        # Enrich state with victory/result & prompt fields so every screen exercises real content
        ui_state["victory"] = True
        ui_state["rescued_count"] = 3
        ui_state["elapsed_s"] = 125.0

        for res in ((960, 540), (1280, 720)):
            surf = pygame.Surface(res)
            for scr_name in v41_ui.SCREEN_NAMES:
                with self.subTest(resolution=res, screen=scr_name):
                    surf.fill((0, 0, 0))
                    g.ui.draw_screen(surf, scr_name, ui_state, time_s=1.25, mouse_pos=(200, 200), sprite_engine=g.sprites)
                    # Verify non-blank render
                    px_bytes = pygame.image.tostring(surf, "RGB")
                    self.assertTrue(any(b != 0 for b in px_bytes[:4096]) or any(b != 0 for b in px_bytes[::257]))
                    # Verify all generated buttons stay inside 960x540 virtual UI bounds
                    for btn in g.ui.buttons:
                        self.assertGreaterEqual(btn.rect.left, 0)
                        self.assertGreaterEqual(btn.rect.top, 0)
                        self.assertLessEqual(btn.rect.right, v41_ui.BASE_W)
                        self.assertLessEqual(btn.rect.bottom, v41_ui.BASE_H)


if __name__ == "__main__":
    unittest.main()
