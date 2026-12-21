"""Q1-02 & Q1-03: End-to-end V4.1 integration tests for Game(..., v41_mode=True)."""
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
from test_cam_v3 import camera, frame


def _click_ui_button(g: game.Game, s: dict, btn_id: str) -> bool:
    """Render current V4.1 screen to populate buttons, then dispatch a real left click on btn_id."""
    g.draw(s)
    btn = next((b for b in g.ui.buttons if b.id == btn_id), None)
    if btn is None:
        return False
    pos = btn.rect.center
    ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": 1})
    return bool(g.handle_v41_event(ev))


class V41IntegrationTests(unittest.TestCase):
    """Q1-02 / Q1-03: Full V4.1 campaign flow, Pause/Story freeze, and Save/Reload integrity."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.save_path = Path(self.tmpdir.name) / "save_v41.json"

    def tearDown(self):
        self.tmpdir.cleanup()

    def _make_game(self, *, inp=None) -> game.Game:
        return game.Game(self.screen, inp or game.MouseInput(), v41_mode=True, save_path=self.save_path)

    def test_start_to_lobby_to_intro_ui_navigation_via_events(self):
        """Q1-02: Real UI button clicks transition Start -> Lobby -> Intro -> Gameplay."""
        g = self._make_game()
        idle = g.inp.poll([])
        self.assertEqual(g.mode, "menu")
        self.assertEqual(g.v41_screen, "start")

        # Click primary button on Start screen to enter Lobby
        g.draw(idle)
        self.assertGreater(len(g.ui.buttons), 0)
        start_btn = g.ui.buttons[0]
        ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": start_btn.rect.center, "button": 1})
        g.handle_v41_event(ev)
        self.assertEqual(g.v41_screen, "lobby", "Clicking Start screen button must transition to Lobby")

        # From Lobby, click Campaign / Play button to open Intro
        g.draw(idle)
        play_btn = next((b for b in g.ui.buttons if "play" in b.id or "campaign" in b.id or "start" in b.id), g.ui.buttons[0])
        ev2 = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": play_btn.rect.center, "button": 1})
        g.handle_v41_event(ev2)
        self.assertEqual(g.v41_screen, "intro", "Clicking Campaign on Lobby must open Intro")
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "intro")

    def test_full_v41_campaign_start_to_victory_end_to_end(self):
        """Q1-02: Full campaign route Ch1 -> Linh -> Oxy -> Power -> Ch2 -> Minh -> Gate -> An -> Arena -> Boss -> Signal -> Win."""
        cam = camera()
        g = self._make_game(inp=cam)
        idle = cam.poll([])

        # 1. Intro (reply) -> enter Ch1 Hangar
        g.open_story_prompt("intro")
        res_intro = g.commit_story_choice(0)
        self.assertTrue(res_intro["changed"])
        self.assertEqual(g.story.opening, "reply")
        g.mode = "play"
        g.v41_screen = "hud"
        g.enemies = []

        # 2. Ch1 Hangar Walker fight
        walker = game.Enemy("walker", 500)
        walker.hp = 2
        g.enemies = [walker]
        g.p.x, g.p.y = 420.0, float(game.GROUND_Y)
        g.damage_enemy(walker, 5, heavy=True)
        self.assertEqual(g.kills, 1)
        self.assertGreaterEqual(g.score, 100)
        g.enemies = []

        # 3. Linh rescue at x=1050
        g.p.x, g.p.y = 1050.0, float(game.GROUND_Y)
        cam.state = frame(rg="PINCH")
        g.handle_player(1 / 60, cam.poll([]))
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "linh")
        g.commit_story_choice(0)
        self.assertTrue(g.story.crew[0])
        self.assertTrue(g.crew[0])
        # 3b. Linh must finish the nine-second power repair before the route
        # can continue. This deliberately exercises the real escort loop,
        # including waves, the guard zone, and the repair checkpoint.
        self.assertIsNotNone(g.repair)
        raider_sides = set()
        for _ in range(9 * 60 + 12):
            cam.state = frame(rg="OPEN")
            g.update(1 / 60, cam.poll([]))
            raider_sides.update(
                "left" if enemy.x < game.Repair.x else "right"
                for enemy in g.enemies if getattr(enemy, "raider", False)
            )
            self.assertNotEqual(g.mode, "lose", "Linh must survive the simulated escort")
        self.assertIsNone(g.repair)
        self.assertGreaterEqual(g.t, 9.0)
        self.assertEqual(raider_sides, {"left", "right"})

        # 4. Oxygen station at x=2250
        g.p.x, g.p.y = 2250.0, float(game.GROUND_Y)
        for _ in range(40):
            cam.state = frame(rg="PINCH")
            g.handle_player(1 / 60, cam.poll([]))
        self.assertGreater(g.mask_t, 0.0)
        cam.state = frame(rg="NONE")
        g.handle_player(1 / 60, cam.poll([]))

        # 5. Power panel at x=2400 -> choose scan, Linh backup activates BOTH fan & scan
        g.p.x, g.p.y = 2400.0, float(game.GROUND_Y)
        cam.state = frame(rg="PINCH")
        g.handle_player(1 / 60, cam.poll([]))
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "power")
        g.commit_story_choice(1)  # scan
        self.assertEqual(g.story.power, "scan")
        self.assertTrue(g.story.fan)
        self.assertTrue(g.story.scan)
        cam.state = frame(rg="NONE")
        g.handle_player(1 / 60, cam.poll([]))

        # 6. Ch2 Minh rescue at x=2750
        g.p.x, g.p.y = 2750.0, float(game.GROUND_Y)
        cam.state = frame(rg="PINCH")
        g.handle_player(1 / 60, cam.poll([]))
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "minh")
        g.commit_story_choice(0)
        self.assertTrue(g.story.crew[1])
        cam.state = frame(rg="NONE")
        g.handle_player(1 / 60, cam.poll([]))

        # 7. Gate at x=3300 -> check-log (choice 0)
        g.p.x, g.p.y = 3300.0, float(game.GROUND_Y)
        for _ in range(65):
            cam.state = frame(rg="PINCH")
            g.handle_player(1 / 60, cam.poll([]))
            if g.story_prompt is not None:
                break
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "gate")
        g.commit_story_choice(0)
        self.assertTrue(g.story.gate_open)
        self.assertTrue(g.level.gate_open)
        self.assertTrue(g.story.ambush)
        cam.state = frame(rg="NONE")
        g.handle_player(1 / 60, cam.poll([]))

        # 8. Arena warp-return BEFORE rescuing An (An is missing -> warp to pod 2)
        g.p.x, g.p.y = float(game.BOSS_X + 20), float(game.GROUND_Y)
        g.handle_player(1 / 60, cam.poll([]))
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "arena")
        res_warp = g.commit_story_choice(0)  # return to rescue An
        self.assertEqual(res_warp["warp"], 2)
        self.assertFalse(g.level.boss_active)
        self.assertLess(g.p.x, 4250.0)

        # 9. An rescue at x=4250
        g.p.x, g.p.y = 4250.0, float(game.GROUND_Y)
        cam.state = frame(rg="PINCH")
        g.handle_player(1 / 60, cam.poll([]))
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "an")
        g.commit_story_choice(0)
        self.assertTrue(g.story.crew[2])
        cam.state = frame(rg="NONE")
        g.handle_player(1 / 60, cam.poll([]))

        # 10. Re-enter Arena threshold x=4620 with 3/3 crew -> enters boss fight directly on choice 0
        g.p.x, g.p.y = float(game.BOSS_X + 20), float(game.GROUND_Y)
        g.handle_player(1 / 60, cam.poll([]))
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "arena")
        g.commit_story_choice(0)
        self.assertTrue(g.story.arena)
        self.assertTrue(g.level.boss_active)
        self.assertIsNotNone(g.boss)

        # 11. Boss phase 2 + Jammer at x=4720 + Minh emergency heal + An summon block
        g.boss.hp = g.boss.max * 0.4
        g.boss.update(1 / 60, g)
        self.assertEqual(g.boss.phase, 2)

        # Jammer panel at x=4720
        g.p.x, g.p.y = float(game.JAMMER_X), float(game.GROUND_Y)
        cam.state = frame(rg="PINCH")
        g.handle_player(1 / 60, cam.poll([]))
        self.assertGreater(g.jammer_cd, 0.0)
        self.assertGreater(g.reveal_until, g.t)
        cam.state = frame(rg="NONE")
        g.handle_player(1 / 60, cam.poll([]))

        # Minh emergency heal triggers when player drops to <= 30 HP in arena
        g.p.hp = 35
        g.p.inv = 0.0
        g.hurt_player(10)  # drops to 25 -> Minh heals +35 -> 60
        self.assertTrue(g.story.heal_used)
        self.assertEqual(g.p.hp, 60)

        # An summon block triggers on first boss summon
        g.boss.sumt = 0.0
        walkers_before = sum(1 for e in g.enemies if e.kind == "walker")
        g.boss.update(0.1, g)
        self.assertTrue(g.story.block_used)
        self.assertEqual(sum(1 for e in g.enemies if e.kind == "walker"), walkers_before)

        # 12. The Queen's memory and portal lead to the two final decks.
        g.damage_enemy(g.boss, 999, heavy=True)
        self.assertTrue(g.victory)
        for _ in range(160):
            g.update(1 / 60, idle)
            if g.memory is not None:
                break
        self.assertEqual(g.memory.index, 2)
        self.assertIsNone(g.story_prompt)
        for _ in range(840):
            g.update(1 / 60, idle)
        self.assertIsNone(g.memory)
        self.assertIsNone(g.story_prompt)
        self.assertEqual(g.portal, 5320)
        for _ in range(240):
            if g.extension:
                break
            g.update(1 / 60, dict(idle, move=1, rg='PINCH' if g.nearby_action() else 'NONE'))
        memories = set()
        for _ in range(60 * 70):
            if g.story_prompt or g.mode != 'play':
                break
            if g.memory:
                memories.add(g.memory.index)
                g.update(1 / 60, idle)
                continue
            target = g.extension.target_x
            near = g.nearby_action() is not None
            move = 0 if near else (1 if g.p.x < target else -1)
            action = ('NONE' if g.pinch_used else 'PINCH') if near else 'GUN'
            g.update(1 / 60, dict(idle, move=move, rg=action, has_R=True))
        self.assertEqual(memories, {3, 4})
        self.assertIsNotNone(g.story_prompt)
        self.assertEqual(g.story_prompt["key"], "signal")

        g.commit_story_choice(0)
        self.assertEqual(g.story.signal, "sent")
        self.assertEqual(g.mode, "ending")
        self.assertEqual(g.v41_screen, "ending")
        self.assertIsNotNone(g.ending_scene)
        for _ in range(5):
            g.ending_scene.advance()
        g.update(1 / 60, idle)
        self.assertEqual((g.mode, g.v41_screen), ("win", "result"))

    def test_pause_and_story_prompt_freeze_world_gas_ai_and_timers(self):
        """Q1-03: Pause and story_prompt must freeze world time, gas damage, AI, cooldowns, and mask_t."""
        cam = camera()
        g = self._make_game(inp=cam)
        g.mode = "play"
        g.v41_screen = "hud"
        g.p.x, g.p.y = 2600.0, float(game.GROUND_Y)  # inside gas zone 2430..3060
        g.p.hp = 80.0
        g.mask_t = 0.0
        g.p.cd["shoot"] = 1.5
        g.jammer_cd = 5.0
        walker = game.Enemy("walker", 2700.0)
        g.enemies = [walker]
        idle = cam.poll([])

        # Freeze under Pause
        g.paused = True
        snap_before = (g.t, g.p.hp, g.p.x, g.p.cd["shoot"], g.jammer_cd, walker.x)
        for _ in range(30):
            g.update(1 / 60, idle)
        snap_after_pause = (g.t, g.p.hp, g.p.x, g.p.cd["shoot"], g.jammer_cd, walker.x)
        self.assertEqual(snap_before, snap_after_pause)

        # Freeze under Story Prompt
        g.paused = False
        g.open_story_prompt("minh")
        for _ in range(30):
            g.update(1 / 60, idle)
        snap_after_prompt = (g.t, g.p.hp, g.p.x, g.p.cd["shoot"], g.jammer_cd, walker.x)
        self.assertEqual(snap_before, snap_after_prompt)

    def test_save_reload_preserves_state_without_duplicating_rewards(self):
        """Q1-03: Save/Reload via v41_save.SaveManager preserves state and never duplicates rescue rewards."""
        g1 = self._make_game()
        g1.mode = "play"
        g1.v41_screen = "hud"
        g1.chapter = 1
        g1.checkpoint = game.CHECKPOINTS[1]
        g1.p.hp = 70
        g1.p.energy = 20

        # Rescue Linh and open Gate -> auto-saves checkpoint
        g1.open_story_prompt("linh")
        g1.commit_story_choice(0)
        score_after_linh = g1.score
        self.assertEqual(score_after_linh, 500)
        g1.open_story_prompt("gate")
        g1.commit_story_choice(0)
        g1.save_mgr.unlock_chapter(2)

        # Reload into a brand-new Game instance using the same save_path
        g2 = self._make_game()
        self.assertTrue(g2.load_saved_checkpoint())
        self.assertEqual(g2.chapter, 1)
        self.assertEqual(g2.score, score_after_linh)
        self.assertTrue(g2.story.crew[0])
        self.assertTrue(g2.story.gate_open)
        self.assertTrue(g2.level.gate_open)

        # Claiming already-claimed Linh reward must NOT duplicate
        self.assertFalse(g2.save_mgr.claim_reward("rescue_0"))
        self.assertEqual(g2.score, score_after_linh)

        # UI state must reflect unlocked chapters accurately (chapters 0, 1, 2 -> 3 unlocked)
        ui_state = g2.build_v41_ui_state(g2.inp.poll([]))
        self.assertEqual(ui_state["unlocked_chapters"], 3)


if __name__ == "__main__":
    unittest.main()
