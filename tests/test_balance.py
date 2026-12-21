"""Balance, one-shot effects and real UI transitions. Uses only temporary saves."""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
import ke_san_alien_contra as game
from v41_save import SaveManager
from v41_sprites import SKILL_ACTIONS


class BalanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((game.W, game.H))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "save.json"
        self.g = game.Game(self.screen, game.MouseInput(), v41_mode=True, save_path=self.path)
        self.idle = self.g.inp.poll([])

    def click(self, name):
        self.g.draw(self.idle)
        buttons = {b.id: b.rect.center for b in self.g.ui.buttons if b.enabled}
        self.assertIn(name, list(buttons))
        pos = buttons[name]
        self.assertEqual(self.g.ui.hit_test(pos).id, name)
        self.assertTrue(self.g.handle_v41_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=pos)))
        self.g.handle_v41_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))

    def test_all_35_skill_effects_expire_within_two_seconds(self):
        sprites = self.g.sprites
        for form in game.FORMS:
            for key in SKILL_ACTIONS:
                self.assertIsNotNone(sprites.spawn_skill_fx(form, key, 160, game.GROUND_Y), (form, key))
        self.assertEqual(len(sprites.effects), 35)
        for _ in range(120):
            sprites.update_fx(1 / 60)
        self.assertEqual([fx.anim.key for fx in sprites.effects], [])

    def test_every_form_has_a_limited_primary_range(self):
        g = self.g
        g.mode = "play"
        g.enemies.clear()
        for form in game.FORMS:
            with self.subTest(form=form):
                g.pshots.clear()
                g.p.form = form
                g.p.aim = (1, 0)
                g.do_fire()
                self.assertEqual(len(g.pshots), 1)
                shot = g.pshots[0]
                x, y = shot["x"], shot["y"]
                distances = []
                for _ in range(120):
                    g.update_world(1 / 60, self.idle)
                    if not g.pshots:
                        break
                    distances.append(math.hypot(shot["x"] - x, shot["y"] - y))
                self.assertFalse(g.pshots)
                self.assertTrue(distances)
                self.assertGreater(max(distances), 0)
                self.assertLessEqual(max(distances), 450.0 + 1e-6)

    def test_auto_aim_corrects_horizontal_shot_toward_elevated_target(self):
        g = self.g
        g.mode = "play"
        g.save_mgr.update_settings(auto_aim=True)
        enemy = game.Enemy("flyer", g.p.x + 210)
        enemy.y = g.p.y - 100
        g.enemies = [enemy]
        g.p.aim = (1, 0)
        g.do_fire()
        shot = g.pshots[0]
        self.assertGreater(shot["vx"], 0)
        self.assertLess(shot["vy"], 0)

    def test_practice_boss_button_selects_boss_without_starting_story(self):
        self.click("enter_lobby")
        self.click("practice")
        self.click("practice_boss")
        self.g.update(1 / 60, self.idle)
        self.assertEqual(self.g.practice_enemy_kind, "boss")
        self.assertTrue(any(e.kind == "boss" and e.hp > 0 for e in self.g.enemies))
        self.assertFalse(self.g.story.arena or self.g.story_prompt)
        self.assertFalse(self.path.exists())

    def test_intro_advances_without_starting_the_world(self):
        self.click("enter_lobby")
        self.click("campaign")
        g = self.g
        before = g.intro_elapsed
        x = g.p.x
        for _ in range(30):
            g.update(1 / 60, dict(self.idle, move=1))
        self.assertGreater(g.intro_elapsed, before)
        self.assertEqual(g.p.x, x)
        self.assertIsNone(g.story.opening)

    def test_settings_from_pause_change_and_return_to_pause(self):
        self.click("enter_lobby")
        self.click("campaign")
        self.click("intro_skip")
        g = self.g
        g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        before = g.save_mgr.get_settings()
        self.click("pause_settings")
        self.click("setting_aim")
        self.click("setting_diff")
        self.click("back")
        g.draw(self.idle)
        self.assertTrue(g.paused)
        self.assertIn("pause_resume", [btn.id for btn in g.ui.buttons])
        after = SaveManager(path=self.path).get_settings()
        self.assertEqual(after["auto_aim"], not before["auto_aim"])
        self.assertNotEqual(after["difficulty"], before["difficulty"])

    def test_camera_and_gameplay_settings_survive_reload(self):
        settings = dict(camera_id=1, camera_preview=False, difficulty="hard", auto_aim=False)
        self.g.save_mgr.update_settings(**settings)
        restored = SaveManager(path=self.path).get_settings()
        for key, value in settings.items():
            with self.subTest(key=key):
                self.assertIn(key, restored)
                self.assertEqual(restored[key], value)


    def test_camera_open_failure_disconnect_and_switch(self):
        from unittest.mock import patch
        import time
        g = self.g
        class Device(game.MouseInput):
            name = "WEBCAM"
            failed_reason = ""
            closed = False
            def close(self):
                self.closed = True
        def open_mock():
            g.change_setting("setting_webcam")
            end = time.monotonic() + 2
            while g.camera_result is None and time.monotonic() < end:
                time.sleep(.002)
            self.assertIsNotNone(g.camera_result)
            g.poll_controls([])
        with patch.object(game, "CameraInput", side_effect=RuntimeError("no device")):
            open_mock()
            self.assertIn("Không mở", g.control_status)
            self.assertIs(type(g.inp), game.MouseInput)
        device = Device()
        with patch.object(game, "CameraInput", return_value=device):
            open_mock()
            self.assertIs(g.inp, device)
            device.failed_reason = "lost"
            g.poll_controls([])
            self.assertTrue(device.closed)
            self.assertIs(type(g.inp), game.MouseInput)
        g.change_setting('setting_keyboard')
        with patch.object(pygame.mouse, 'get_pressed', return_value=(True,False,False)):
            frame = g.poll_controls([])
            self.assertIsNone(frame['aim_mouse'])
            self.assertEqual(frame['rg'], 'NONE')
        self.assertEqual(SaveManager(path=self.path).get_settings()['control_mode'], 'keyboard')

    def test_no_snap_to_hidden_dead_distant_offscreen_or_gated_target(self):
        g = self.g
        g.p.x = game.GATE_X - 100
        g.cam = g.p.x - 400
        e = game.Enemy('walker', game.GATE_X + 100)
        g.enemies = [e]
        self.assertIsNone(g.aim_target())
        g.level.gate_open = True
        self.assertIs(g.aim_target(), e)
        e.kind = 'stealth'
        self.assertIsNone(g.aim_target())
        g.reveal_until = 1
        self.assertIs(g.aim_target(), e)
        e.hp = 0
        self.assertIsNone(g.aim_target())
        e.hp, e.x = 1, g.p.x + 390
        self.assertIsNone(g.aim_target())
        e.x = g.p.x + 250
        g.cam = g.p.x - 780
        self.assertIsNone(g.aim_target())
        g.cam = g.p.x - 400
        g.save_mgr.update_settings(auto_aim=False)
        self.assertIsNone(g.aim_target())

    def test_every_form_hits_elevated_stationary_target_at_three_frame_rates(self):
        g = self.g
        g.practice_mode = True
        for fps in (20, 30, 60):
            for form in game.FORMS:
                with self.subTest(form=form, fps=fps):
                    g.p.form = form
                    e = game.Enemy('flyer', g.p.x + 205)
                    e.y = g.p.y - 95
                    g.enemies = [e]
                    g.pshots.clear()
                    g.do_fire()
                    for _ in range(fps):
                        g.update_world(1/fps, self.idle)
                    self.assertLess(e.hp, e.max)

    def test_campaign_skill_bar_obeys_cooldowns(self):
        self.click('enter_lobby')
        self.click('campaign')
        self.click('intro_skip')
        self.click('skill_shoot')
        self.click('skill_shoot')
        self.assertEqual(len(self.g.pshots), 1)

    def test_training_preferences_leave_checkpoint_intact(self):
        g = self.g
        self.click('enter_lobby')
        self.click('campaign')
        self.click('intro_reply')
        g.open_story_prompt('linh')
        self.click('choice_0')
        original = SaveManager(path=self.path).data['campaign']
        self.click('open_pause')
        self.click('pause_lobby')
        self.click('practice')
        g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.click('pause_settings')
        self.click('setting_aim')
        self.click('back')
        self.click('pause_resume')
        self.assertTrue(g.practice_mode)
        restored = SaveManager(path=self.path)
        self.assertFalse(restored.get_settings()['auto_aim'])
        self.assertEqual(restored.data['campaign'], original)

    def test_difficulty_changes_damage_taken(self):
        for difficulty, damage in [('easy',6),('normal',8),('hard',11.5)]:
            g = self.g
            g.save_mgr.update_settings(difficulty=difficulty)
            g.p.hp, g.p.inv = 100, 0
            g.hurt_player(10)
            self.assertAlmostEqual(g.p.hp, 100 - damage)
