"""Webcam navigation exercises UI only, without camera hardware or save data."""
import unittest
from unittest.mock import Mock

import pygame
from v41_ui import FORMS_ORDER, UIManager


class TestHandsUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.font.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((960, 540), pygame.HIDDEN)
        cls.surface = pygame.Surface((960, 540))

    def setUp(self):
        self.ui = UIManager()

    def draw(self, screen, **kwargs):
        kwargs.setdefault('input_mode', 'WEBCAM')
        return self.ui.draw_screen(self.surface, screen, kwargs)

    def nav(self, step=0, **kwargs):
        return self.ui.handle_gesture_nav(step, not step, **kwargs)

    def test_every_enabled_button_is_reachable(self):
        for menu in ('lobby', 'start', 'mode', 'calibrate', 'chapters', 'settings',
                     'guide', 'practice', 'profile', 'intro', 'result', 'pause'):
            with self.subTest(menu=menu):
                buttons = self.draw(menu, has_checkpoint=True, unlocked_chapters=1,
                                    practice_tools=True, hands_practice=True)
                expected = [b.id for b in buttons if b.enabled]
                self.assertTrue(expected)
                for key in expected:
                    self.assertEqual(key, self.nav()['id'])
                    self.nav(1)
                self.nav(-1)
                self.assertEqual(expected[-1], self.nav()['id'])

    def test_continue_and_quit_are_separate(self):
        buttons = self.draw('lobby', has_checkpoint=True)
        self.assertEqual('quit_game', buttons[-1].id)
        self.assertFalse(buttons[-1].rect.colliderect(buttons[-2].rect))
        self.assertNotIn('quit_game', [b.id for b in self.draw('lobby', input_mode='MOUSE')])

    def test_focus_survives_underlying_gameplay_redraw(self):
        for background, menu in [('hud', 'pause'), ('practice', 'pause'), ('hud', 'result')]:
            self.ui = UIManager()
            self.draw(background)
            buttons = self.draw(menu)
            self.nav(1)
            self.draw(background)
            self.draw(menu)
            self.assertEqual(buttons[1].id, self.nav()['id'])

    def test_journal_paging_and_cancel(self):
        self.draw('story_prompt', show_journal=True, journal=['entry']*19)
        self.assertIsNone(self.nav(scroll=1))
        self.assertEqual('journal_older', self.nav(scroll=-1)['id'])
        self.draw('story_prompt', show_journal=True, journal=['entry']*19, journal_page=1)
        self.assertEqual('journal_newer', self.nav(scroll=1)['id'])
        self.assertEqual('journal_close', self.nav(choice_cancel=True)['id'])

    def test_wheel_has_six_forms_and_cancel(self):
        self.draw('wheel')
        for form in FORMS_ORDER[1:]:
            self.assertEqual('wheel_'+form, self.nav()['id'])
            self.nav(1)
        self.assertEqual('wheel_cancel', self.nav(choice_cancel=True)['id'])
        self.draw('wheel', sel_form='feedback')
        self.assertEqual('wheel_feedback', self.nav()['id'])

    def test_webcam_hints_do_not_fall_back_to_keyboard(self):
        self.draw('intro')
        self.ui._fonts = {k: Mock(wraps=v) for k, v in self.ui._fonts.items()}
        for screen in ('lobby', 'profile', 'practice', 'wheel', 'intro', 'hud', 'pause',
                       'story_prompt', 'result', 'settings', 'guide'):
            self.draw(screen, form='bigchill', radio_lines=['Ben — Thử lại.'])
        rendered = [str(call.args[0]) for font in self.ui._fonts.values() for call in font.render.call_args_list]
        for old in ('Enter', 'Backspace', 'Esc ', 'Shift', 'Tab ', 'W / S', 'Hai tay tạo chữ L', 'Bóp để'):
            self.assertFalse(any(old in line for line in rendered), old)
        self.assertIn('Cái lên / Búng', rendered)
        self.assertIn('Hi trái · Nhật ký', rendered)

    def test_hud_shows_yolo_state_under_camera_preview(self):
        preview = pygame.Surface((160, 104))
        self.draw('hud', webcam_surface=preview, yolo_active=True,
                  yolo_status='YOLO • điện thoại', yolo_objects={'cell phone'})
