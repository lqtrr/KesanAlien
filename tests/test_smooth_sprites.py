"""Deterministic sprite timing and performance checks, independent of game saves."""
import unittest
from unittest.mock import patch

import pygame
from v41_sprites import (CLIPS, PLAYER_FORMS, SKILL_ACTIONS, SpriteEngine,
                         default_hitbox_height, frame_image, resolve_clip)


class SmoothSpriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not pygame.display.get_surface():
            pygame.display.set_mode((960, 540), pygame.HIDDEN)
        cls.screen = pygame.Surface((960, 540))
        cls.warm = SpriteEngine()
        cls.warm.preload()

    def test_prepared_frames_match_authored_anchor_and_pixels(self):
        for key in ('human/move', 'boss/idle', 'crew/run', 'bigchill/idle', 'waybig/melee'):
            height = int(default_hitbox_height(key.split('/')[0]))
            for face in (-1, 1):
                for i in (0, CLIPS[key]['frames'] - 1):
                    expected, anchor = frame_image(key, i, height, face)
                    actual, pivot = self.warm.get_frame(key, i, height, face)
                    self.assertEqual(anchor, pivot)
                    self.assertEqual(pygame.image.tostring(expected, 'RGBA'), pygame.image.tostring(actual, 'RGBA'))

    def test_all_skill_clips_stay_available_without_disk_io(self):
        with patch('pygame.image.load', side_effect=AssertionError('disk IO during gameplay')):
            self.warm.preload()
            for form in PLAYER_FORMS:
                for action in SKILL_ACTIONS:
                    key = resolve_clip(form, action)
                    for face in (1, -1):
                        self.warm.get_frame(key, 0, default_hitbox_height(form), face)
                        fx = self.warm.spawn_skill_fx(form, action, 300, 410, face=face)
                        self.warm.draw_fx(self.screen)
                        self.warm.update_fx(fx.anim.duration)
            self.assertFalse(self.warm.effects)

    def test_run_phase_survives_shot_and_resets_on_stop(self):
        e = SpriteEngine()
        player = e.ensure_actor('player', 'human', 'run')
        e.advance_actor('player', .1, dx=44)
        self.assertEqual(3, player.anim.frame)
        e.set_action('player', 'human', 'shoot', duration=.24, force=True)
        e.advance_actor('player', .25)
        e.set_action('player', 'human', 'run')
        self.assertEqual(3, player.anim.frame)
        e.advance_actor('player', .01, dx=0, blocked=True)
        self.assertEqual('idle', player.action)
        e.set_action('player', 'human', 'run')
        self.assertEqual(0, player.anim.frame)

    def test_offscreen_fx_continue_timing_without_blitting(self):
        engine = SpriteEngine()
        fx = engine.spawn_skill_fx('human', 'dash', -2000, 300)
        with patch.object(engine, 'draw_clip_direct') as draw:
            engine.draw_fx(self.screen)
            draw.assert_not_called()
            engine.update_fx(.9 * fx.anim.duration)
            engine.draw_fx(self.screen, -2100)
            self.assertAlmostEqual(128, draw.call_args.kwargs['alpha'], delta=1)
            self.assertEqual(255, fx.alpha)
            engine.update_fx(.1 * fx.anim.duration)
            self.assertFalse(engine.effects)

    def test_melee_follows_player_but_stomp_stays_at_impact(self):
        engine = SpriteEngine()
        hand = engine.spawn_skill_fx('human', 'melee', 90, 340)
        stomp = engine.spawn_skill_fx('waybig', 'melee', 90, 340)
        original = hand.x, hand.y, stomp.x, stomp.y
        engine.update_fx(.04, {'player': (139, 320)})
        self.assertAlmostEqual(original[0]+49, hand.x)
        self.assertAlmostEqual(original[1]-20, hand.y)
        self.assertEqual(original[2:], (stomp.x, stomp.y))

    def test_melee_release_is_once_even_across_long_frame(self):
        e = SpriteEngine()
        player = e.set_action('player', 'human', 'melee', duration=.34)
        self.assertIsNone(e.advance_actor('player', .16))
        self.assertEqual(player.anim.spec['event'], e.advance_actor('player', .12))
        self.assertTrue(player.anim.fired)
        self.assertIsNone(e.advance_actor('player', .2))
