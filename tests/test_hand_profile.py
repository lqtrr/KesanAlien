"""Single-hand replay through the live kit, without any player saves or devices."""
from pathlib import Path
import tempfile
import unittest

from gesture_kit import KitHand, PalmStick
from test_kit0244 import points
from v41_input import InputController
from v41_hand_profile import HandProfile, HandTracker


class SingleHand(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'profile.json'
        self.profile = HandProfile(self.path)
        self.ctrl = InputController()
        self.tracker = HandTracker()
        self.reader, self.stick = KitHand(), PalmStick()
        self.t = 0

    def step(self, pose, side='left', ctx='COMBAT', **offset):
        self.t += 50
        lm = points(pose, side, **offset) if pose else None
        left, right, solo, changed = self.tracker.select(lm if side == 'left' else None,
            lm if side == 'right' else None, self.t / 1000, self.profile.active_mode)
        if changed:
            self.reader.reset()
            self.stick.reset()
        detected = self.reader.update(right, self.t)['pose'] or 'none'
        raw = dict(solo=solo, has_L=bool(left), has_R=bool(right), captured_at=self.t / 1000,
                   gesture_context=ctx, left_gesture=detected, right_gesture=detected,
                   stick=self.stick.update(left, self.t, ctx != 'MENU'), wrist_l=left[0] if left else None)
        return self.ctrl.update_webcam(self.profile.adapt(raw, self.ctrl.wheel_open),
            now=self.t / 1000, omnitrix_ready=True, nearby_targets=['rescue_pod'])

    def hold(self, pose, count=6, **kwargs):
        for _ in range(count):
            result = self.step(pose, **kwargs)
        return result

    def test_either_hand_runs_shoots_jumps_and_releases(self):
        for side in ('left', 'right'):
            self.assertFalse(self.hold('fist', side=side).melee_held)
            f = self.hold('fist', side=side, dx=.22)
            self.assertGreater(f.move_x, .90)
            self.assertTrue(f.shoot_held)
            self.assertFalse(f.melee_held)
            self.assertTrue(any(self.step('fist', side=side, dy=-.22).jump_pressed for _ in range(5)))
            f = self.step(None)
            self.assertTrue(f.stale)
            self.assertFalse(f.shoot_held or f.jump_held or f.move_x)

    def test_auto_does_not_convert_a_lost_hand_to_a_punch(self):
        left, right = points('fist','left'), points('fist')
        self.assertEqual(self.tracker.select(left, right, 0)[:3], (left, right, False))
        for t in (.05, .25, .44):
            self.assertEqual(self.tracker.select(None, right, t)[:2], (None, None))
        self.assertEqual(self.tracker.select(None, right, .46), (right, right, True, True))
        self.assertEqual(self.tracker.select(left, right, .50), (left, right, False, True))

    def test_explicit_modes_and_recenter(self):
        l, r = points('fist','left'), points('fist')
        self.assertEqual(self.tracker.select(l, None, 0, 'two')[:2], (None, None))
        self.assertEqual(self.tracker.select(l, None, .1, 'one'), (l, l, True, True))
        self.assertEqual(self.tracker.select(l, r, .2, 'one'), (l, l, True, False))
        self.assertEqual(self.tracker.select(None, r, .3, 'one'), (r, r, True, True))

    def test_one_hand_wheel_both_directions_and_confirm(self):
        self.assertTrue(self.hold('ell', count=15).wheel_open)
        self.hold('open')
        self.assertEqual(self.hold('thumb').wheel_focus_form, 'alienx')
        self.assertEqual(self.hold('one').wheel_focus_form, 'swampfire')
        self.assertEqual(self.hold('ok').selected_form, 'swampfire')
        self.assertFalse(self.ctrl.wheel_open)

    def test_one_hand_menu(self):
        self.assertEqual(self.hold('one', ctx='MENU').choice_dir, 1)
        self.assertEqual(self.hold('thumb', ctx='MENU').choice_dir, -1)
        self.assertTrue(self.hold('ok', ctx='MENU').choice_confirm)
        self.assertFalse(self.step('ok', ctx='MENU').choice_confirm)
        self.assertTrue(self.hold('down_thumb', ctx='MENU').pause_pressed)

    def test_combat_actions_and_interactions_separate(self):
        for pose, action in [('ok','melee'), ('gun','shoot'), ('open','guard'),
                             ('rock','special'), ('thumb','dash')]:
            f = self.hold(pose, ctx='INTERACTION')
            self.assertTrue(getattr(f, action + '_held'), pose)
            self.assertFalse(f.interact_held, pose)
        self.assertTrue(self.hold('pinch', ctx='INTERACTION').interact_held)
        self.assertTrue(self.hold('hi', count=13).journal_pressed)
        self.assertTrue(self.hold('down_thumb').pause_pressed)

    def test_edit_swap_confirm_reload_revert(self):
        first = self.profile.rows()
        self.profile.cycle('mode')
        self.profile.cycle('transform')
        self.assertEqual(self.profile.mode, 'one')
        self.assertEqual(self.profile.active_mode, 'auto')
        self.assertEqual(self.profile.draft['shoot'], 'ell')
        self.assertEqual(self.profile.draft['transform'], 'gun')
        self.assertTrue(self.profile.save())
        self.assertEqual(self.profile.rows(), HandProfile(self.path).rows())
        self.assertTrue(self.hold('ell').shoot_held)
        self.assertTrue(self.hold('gun', count=15).wheel_open)
        self.profile.reset()
        self.assertEqual(self.profile.rows(), first)
        self.profile.discard()
        self.assertEqual(self.profile.mode, 'one')
        self.profile.reset()
        self.assertTrue(self.profile.save())
        self.assertEqual(HandProfile(self.path).rows(), first)

    def test_invalid_or_unwritable_profile_preserves_controls(self):
        self.path.write_text('[]')
        self.assertEqual(self.profile.rows(), HandProfile(self.path).rows())
        profile = HandProfile(self.path / 'missing.json')
        profile.cycle('mode')
        self.assertFalse(profile.save())
        self.assertEqual(profile.active_mode, 'auto')

    def test_sensitivity_only_scales_horizontal_movement(self):
        raw = dict(has_L=True, has_R=True, stick=dict(engaged=True, x=.25, y=.51))
        self.profile.cycle('sensitivity')
        self.assertTrue(self.profile.save())
        self.assertGreater(self.profile.adapt(raw)['stick']['x'], .25)
        self.assertEqual(self.profile.adapt(raw)['stick']['y'], .51)
        self.assertEqual(raw['stick']['x'], .25)

    def test_confirmation_held_into_combat_cannot_punch(self):
        self.assertTrue(self.hold('ok', ctx='MENU').choice_confirm)
        self.assertFalse(self.hold('ok').melee_held)
        self.assertTrue(self.hold('open').guard_held)
        self.assertTrue(self.hold('ok').melee_held)

    def test_remapped_interaction_does_not_confirm_a_dialog(self):
        self.profile.cycle('interact', -1)
        self.assertTrue(self.profile.save())
        self.assertTrue(self.hold('ok', ctx='INTERACTION').interact_held)
        for _ in range(12):
            self.assertFalse(self.step('ok', ctx='MENU').choice_confirm)
        self.hold('open', ctx='MENU')
        self.assertTrue(self.hold('ok', ctx='MENU').choice_confirm)
