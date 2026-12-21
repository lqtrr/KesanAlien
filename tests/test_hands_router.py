"""Two-hand gestures tested with synthetic camera updates only."""
import unittest

from v41_input import FINGER_FORM, InputController


class HandsRouterTests(unittest.TestCase):
    def setUp(self):
        self.ctrl = InputController()
        self.time = 1.

    def frame(self, left='none', right='none', ctx='COMBAT', story=False, **extra):
        self.time += .05
        raw = dict(captured_at=self.time, has_L=True, has_R=True,
                   left_gesture=left, right_gesture=right, gesture_context=ctx, **extra)
        return self.ctrl.update_webcam(raw, now=self.time, omnitrix_ready=True, story_prompt=story)

    def test_jump_while_running_with_each_right_action(self):
        for ctx in ('COMBAT', 'INTERACTION'):
            for pose, action in [('gun', 'shoot'), ('open', 'guard'), ('rock', 'special'),
                                 ('fist', 'melee'), ('thumb', 'dash')]:
                with self.subTest(ctx=ctx, pose=pose):
                    self.frame()
                    f = self.frame('fist', pose, ctx, stick=dict(engaged=True, x=.72, y=-.62, jump=True))
                    self.assertTrue(f.jump_pressed)
                    self.assertEqual(f.move_x, .72)
                    self.assertTrue(getattr(f, action + '_pressed'))
                    self.assertFalse(self.frame('fist', pose, ctx).jump_pressed)

    def arm(self, right='none', left='ell'):
        self.frame()
        for _ in range(16):
            f = self.frame(left, right)
        self.assertTrue(f.wheel_open)
        self.assertTrue(f.wheel_wait_release)
        self.assertFalse(self.frame().wheel_wait_release)

    def test_wheel_steps_wrap_both_ways_and_confirm_all_six(self):
        for idx, form in FINGER_FORM.items():
            self.arm()
            self.assertEqual(self.frame('one').wheel_focus_form, 'alienx')
            self.assertEqual(self.frame('one').choice_dir, 0)
            self.frame()
            for _ in range(idx):
                f = self.frame(right='one')
                self.assertEqual(f.choice_dir, 1)
                self.assertNotEqual(f.gesture_action, 'toggle_hints')
                self.frame()
            self.assertEqual(f.wheel_focus_form, form)
            chosen = self.frame(right='ok')
            self.assertEqual(chosen.selected_form, form)
            self.assertFalse(chosen.wheel_open)
            self.assertFalse(self.frame(right='ok', ctx='INTERACTION').interact_pressed)

    def test_paired_l_and_legacy_pinch_then_cancel_does_not_pause(self):
        for pose in ('ell', 'pinch'):
            self.arm(pose, pose)
            f = self.frame(right='down_thumb')
            self.assertTrue(f.wheel_cancelled)
            self.assertFalse(f.wheel_open or f.pause_pressed)
            self.assertFalse(self.frame(right='down_thumb').pause_pressed)
            self.frame()
            self.assertTrue(self.frame(right='down_thumb').pause_pressed)

    def test_wheel_count_and_pinch_does_not_also_trigger_interaction(self):
        self.arm()
        for _ in range(9):
            f = self.frame('one', 'pinch', fingers=1)
        self.assertEqual(f.selected_form, 'swampfire')
        self.assertFalse(f.interact_pressed)
        self.assertFalse(self.frame(right='pinch', ctx='INTERACTION').interact_pressed)

    def test_journal_once_across_context_change(self):
        for ctx, prompt in [('MENU', True), ('MENU', False), ('INTERACTION', False), ('COMBAT', False)]:
            self.frame()
            f = self.frame('hi', ctx=ctx, story=prompt)
            self.assertTrue(f.journal_pressed)
            self.assertEqual(f.gesture_action, 'open_journal')
            self.assertFalse(self.frame('hi', ctx='MENU').journal_pressed)

    def test_interaction_cannot_confirm_menu_until_released(self):
        for pose in ('pinch', 'ok'):
            self.frame()
            self.assertTrue(self.frame(right=pose, ctx='INTERACTION').interact_pressed)
            self.ctrl.reset_holds()
            self.assertFalse(self.frame(right=pose, ctx='MENU', story=True).choice_confirm)
            self.frame(ctx='MENU', story=True)
            self.assertTrue(self.frame(right=pose, ctx='MENU', story=True).choice_confirm)
            self.assertFalse(self.frame(right=pose, ctx='INTERACTION').interact_held)

    def test_menu_scroll_both_directions(self):
        self.assertEqual(self.frame(right='thumb', ctx='MENU').choice_dir, -1)
        self.assertEqual(self.frame(right='rock', ctx='MENU').choice_dir, 1)
        self.assertEqual(self.frame(right='rock', ctx='MENU').choice_dir, 0)


class LiveHandsTests(unittest.TestCase):
    """Replay landmark samples through the real Game with no device access."""
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
        import pygame
        pygame.init()
        cls.screen = pygame.display.set_mode((960, 540))

    def setUp(self):
        import tempfile
        from pathlib import Path
        from ke_san_alien_contra import Game
        from test_kit0244 import LandmarkCamera
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cam = LandmarkCamera()
        self.g = Game(self.screen, self.cam, v41_mode=True, save_path=Path(tmp.name)/'scratch.json')
        self.g.mode, self.g.v41_screen = 'play', 'hud'

    def hold(self, left, right, frames=7):
        from unittest.mock import patch
        from test_kit0244 import points
        self.cam.lm = points(left, 'left')
        self.cam.rm = points(right)
        for _ in range(frames):
            self.cam.t += 50
            with patch('ke_san_alien_contra.time.monotonic', return_value=self.cam.t / 1000):
                state = self.g.poll_controls([])
        return state

    def test_gameplay_mode_changes_keep_stick_until_menu(self):
        import threading
        from ke_san_alien_contra import CameraInput
        camera = CameraInput.__new__(CameraInput)
        camera.lock = threading.Lock()
        camera.gesture_context, camera.gesture_group = 'COMBAT', 'action'
        camera.stick_reset = False
        for mode, group in [('INTERACTION', 'object'), ('COMBAT', 'action'), ('INTERACTION', 'pose')]:
            camera.set_gesture_mode(mode, group)
            self.assertEqual((camera.gesture_context, camera.gesture_group), (mode, group))
            self.assertFalse(camera.stick_reset, mode)
        camera.set_gesture_mode('MENU', 'pose')
        self.assertTrue(camera.stick_reset)

    def test_holding_thumb_down_does_not_unpause(self):
        self.hold('open', 'down_thumb', 7)
        self.assertTrue(self.g.paused)
        self.hold('open', 'down_thumb', 15)
        self.assertTrue(self.g.paused)
        self.hold('open', 'open')
        self.hold('open', 'down_thumb', 7)
        self.assertFalse(self.g.paused)

    def test_hi_opens_journal_until_deliberate_confirmation(self):
        self.hold('hi', 'open', 15)
        self.assertTrue(self.g.show_journal)
        self.hold('hi', 'open', 18)
        self.assertTrue(self.g.show_journal)
        self.hold('open', 'open')
        self.hold('open', 'ok')
        self.assertFalse(self.g.show_journal)

    def test_practice_wheel_one_left_l_and_ok(self):
        self.g.practice_mode = self.g.save_mgr.practice_mode = True
        self.g.v41_screen = 'practice'
        self.hold('ell', 'open', 23)
        self.assertTrue(self.g.input_ctrl.wheel_open)
        self.hold('open', 'open')
        self.hold('open', 'one', 12)
        self.assertEqual(self.g.sel_form, 'humungousaur')
        self.hold('open', 'ok')
        self.assertFalse(self.g.input_ctrl.wheel_open)
        self.assertEqual(self.g.trans['form'], 'humungousaur')
        self.assertFalse(self.g.save_mgr.path.exists())
