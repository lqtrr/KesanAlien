"""Headless checks for story beats and HUD layout. No campaign files are opened."""
import os
import unittest
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
import pygame
from v41_ui import UIManager
from story_v41 import Story, TEXT


class StoryEffects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((960, 540))
        cls.ui = UIManager()
        cls.ui._ensure_loaded()

    def setUp(self):
        self.s = pygame.Surface((960, 540), pygame.SRCALPHA)

    def test_catch_up_with_an_after_reloading_linh(self):
        story = Story()
        story.choose('linh', 1)
        story.choose('power')
        story.choose('an')
        story.choose('linh')
        retry = Story.from_dict(story.snapshot())
        pages = retry.finish_repair()
        self.assertEqual(pages, [TEXT['pages'][key] for key in ('restored_late', 'sisters', 'both')])
        self.assertNotIn(TEXT['pages']['breaker'], pages)
        self.assertTrue(all(row in retry.journal for page in pages for row in page))
        self.assertFalse(Story().finish_repair())

    def test_first_rescue_gives_personal_lamp_clue(self):
        story = Story()
        story.choose('linh')
        self.assertEqual(story.finish_repair(), [TEXT['pages'][k] for k in ('restored', 'breaker')])
        self.assertTrue(story.answer_lamp())
        self.assertIn(TEXT['pages']['sisters'], story.choose('an')['pages'])

    def test_follow_speaker_avoid_target_and_card(self):
        state = dict(head=(20, 360), defending=True, settings={'thought_size': 'large'},
                     speaker_heads={'Linh': (775, 326)}, target_rect=(650, 258, 58, 78))
        box = self.ui._draw_thought(self.s, state, TEXT['pages']['linh'])
        self.assertFalse(box.colliderect(state['target_rect']))
        self.assertFalse(box.colliderect((14, 134, 286, 73)))
        state['speaker_heads']['Linh'] = (161, 359)
        left = self.ui._draw_thought(self.s, state, TEXT['pages']['linh'])
        self.assertLess(left.centerx, box.centerx)

    def test_every_page_fits_at_screen_edges(self):
        for x in (0, 140, 416, 920, 959):
            for y in (75, 330):
                for rows in TEXT['pages'].values():
                    state = dict(head=(x, y), settings={'thought_size': 'large'}, webcam_surface=self.s)
                    box = self.ui._draw_thought(self.s, state, rows)
                    self.assertTrue(pygame.Rect(0, 100, 960, 330).contains(box))
                    self.assertFalse(box.colliderect((774, 64, 166, 110)))

    def test_reduced_off_collapsed_and_faded_keep_decisions(self):
        lines = TEXT['pages']['fan']
        draw = self.ui._draw_thought
        self.assertIsNone(draw(self.s, {'settings': {'thought_mode': 'reduced'}}, lines))
        state = dict(settings={'thought_mode': 'off'})
        self.assertIsNone(draw(self.s, state, lines))
        self.assertIsNotNone(draw(self.s, state, lines, 'Bảng điện'))
        self.assertLess(draw(self.s, {'thought_collapsed': True}, lines).h, draw(self.s, {}, lines).h)
        self.s.fill((0, 0, 0, 0))
        draw(self.s, {'radio_t': 0.}, lines)
        self.assertEqual(self.s.get_bounding_rect().w, 0)

    def test_accessibility_and_audio_controls_reachable(self):
        buttons = self.ui.draw_screen(self.s, 'settings', {'input_mode': 'WEBCAM'})
        for key in ('voice', 'ui', 'sound_enabled', 'reduced_shake', 'reduced_flash', 'thought_mode',
                    'thought_size', 'sound_captions', 'gesture_hints'):
            button, = [b for b in buttons if b.id == 'setting_' + key]
            self.assertEqual(self.ui.hit_test(button.rect.center), button)
            self.assertTrue(self.s.get_rect().contains(button.rect))
            self.assertFalse(any(b.rect.colliderect(button.rect) for b in buttons if b is not button))

    def test_gesture_help_obeys_preference(self):
        self.assertTrue(self.ui._show_gestures({'input_mode': 'WEBCAM'}))
        self.assertFalse(self.ui._show_gestures(dict(input_mode='WEBCAM', settings={'gesture_hints': False})))
        self.assertFalse(self.ui._show_gestures({'input_mode': 'BÀN PHÍM'}))
