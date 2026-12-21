"""Replay both sides of the actual 15-gesture package, without a webcam."""
from pathlib import Path
import json
import unittest
from gesture_kit import KitHand, PalmStick, POSES, ACTIONS, OBJECTS

SAMPLES = json.loads((Path(__file__).resolve().parents[1]/'assets/gesture_kit/synthetic.json').read_text())


def points(label, side='right', dx=0., dy=0., aspect=1.):
    hand = next(row['frames'][0]['hands'][0] for row in SAMPLES
                if row['id'] == label and row['frames'][0]['hands'][0]['side'] == side)
    return [((x+dx)/aspect, y+dy) for x, y in hand['points']]


class KitReplay(unittest.TestCase):
    def test_every_sample_in_kit_both_hands(self):
        covered = set()
        for row in SAMPLES:
            event = row['id']
            side = row['frames'][0]['hands'][0]['side']
            covered.add((event,side))
            group = 'pose' if event in POSES else 'action' if event in ACTIONS else 'object'
            with self.subTest(event=event,side=side):
                reader = KitHand()
                stream = [reader.update(f['hands'][0]['points'],f['t'],group) for f in row['frames']]
                values = [r['pose' if group == 'pose' else 'event'] for r in stream]
                self.assertEqual(set(values)-{None}, {event})
                if group != 'pose':
                    self.assertEqual(values.count(event), 1)
        self.assertEqual(covered, {(k,h) for h in ('left','right') for k in POSES|ACTIONS|OBJECTS})

    def test_drift_and_stale_never_complete_pose(self):
        kit = KitHand()
        for i,t in enumerate((0, 240, 541, 560, 500)):
            self.assertIsNone(kit.update(points('open',dx=.10*i),t)['pose'])
        for lm in (None, [], [(0,0)]*21, [(float('nan'),0)]*21):
            self.assertIsNone(kit.update(lm,750)['pose'])
        kit.reset()
        for t in (0, 245, 480, 599):
            self.assertIsNone(kit.update(points('hi'),t)['pose'])
        self.assertEqual(kit.update(points('hi'),600)['pose'],'hi')

    def test_group_switch_and_rearm(self):
        kit = KitHand()
        kit.update(points('open'),0,'pose')
        self.assertIsNone(kit.update(points('fist'),240,'object')['event'])
        kit.update(points('open'),260,'object')
        self.assertEqual(kit.update(points('fist'),390,'object')['event'],'squeeze')
        kit.update(points('open'),450,'object')
        self.assertIsNone(kit.update(points('fist'),650,'object')['event'])
        kit.update(None,680,'object')
        kit.update(points('open'),830,'object')
        self.assertEqual(kit.update(points('fist'),980,'object')['event'],'squeeze')

    def test_neutral_direction_blink_and_vertical_edges(self):
        for sign in (-1,1):
            for aspect in (1.,4/3,16/9):
                stick = PalmStick(smoothing_ms=0)
                def step(t, dx=0., dy=0.):
                    return stick.update(points('fist',dx=dx,dy=dy,aspect=aspect),t,True,aspect)
                self.assertEqual(step(0)['x'],0)
                self.assertEqual(step(10,.04)['x'],0)
                self.assertAlmostEqual(step(20,.24*sign)['x'],sign)
                self.assertEqual(step(199,.24*sign)['blink'],0)
                self.assertEqual(step(200,.24*sign)['blink'],sign)
                self.assertEqual(step(450,.24*sign)['blink'],0)
                step(500)
                self.assertTrue(step(580,dy=-.25)['jump'])
                self.assertFalse(step(630,dy=-.25)['jump'])
                step(700)
                self.assertTrue(step(800,dy=.24)['crouch'])

    def test_stick_releases_with_open_hand_missing_or_on_menu(self):
        for lm, active in [(points('open'),True),(None,True),(points('fist'),False)]:
            stick = PalmStick()
            stick.update(points('fist'),0)
            self.assertGreater(stick.update(points('fist',dx=.21),100)['x'],0)
            self.assertFalse(stick.update(lm,110,active)['engaged'])
            self.assertEqual(stick.update(points('fist',dx=.21),120)['x'],0)


class LandmarkCamera:
    name = 'WEBCAM'

    def __init__(self):
        import threading
        self.lock, self.seen = threading.Lock(), {}
        self.left, self.right = KitHand(), KitHand()
        self.stick = PalmStick()
        self.t = 10_000
        self.context = self.group = None
        self.lm, self.rm = None, None
        self.fingers = -1
        self.last_object, self.expires = None, 0

    def set_gesture_mode(self, context, group):
        if (context, group) != (self.context, self.group):
            self.left.reset()
            self.right.reset()
            self.stick.reset()
            self.last_object = None
        self.context, self.group = context, group

    def poll(self, events):
        if not self.lm or not self.rm:
            self.left.reset()
            self.right.reset()
            self.stick.reset()
        left = self.left.update(self.lm, self.t)
        right = self.right.update(self.rm, self.t, self.group)
        event = right['event']
        if event in ('pick','squeeze'):
            self.last_object, self.expires = event, self.t + 1050
        if not self.lm or not self.rm or self.t >= self.expires:
            self.last_object = None
        self.state = dict(captured_at=self.t/1000,has_L=bool(self.lm),has_R=bool(self.rm),move=0,fly=0,
                    jump=False, aim_vec=None, aim_mouse=None, rg='NONE',lg='NONE',fingers=self.fingers,
                    r_swipe=False,both_fists=False,calib=False,gesture_context=self.context,
                    left_gesture=left['pose'] or 'none',right_gesture=right['pose'] or 'none',
                    action_gesture=event if event in ACTIONS else None,
                    object_gesture=self.last_object,
                    stick=self.stick.update(self.lm,self.t,bool(self.rm) and self.context!='MENU'),
                    wrist_l=self.lm[0] if self.lm else None)

        from ke_san_alien_contra import CameraInput
        return CameraInput.poll(self, events)

    def close(self):
        pass


class GameKitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('SDL_VIDEODRIVER','dummy')
        os.environ.setdefault('SDL_AUDIODRIVER','dummy')
        import pygame
        pygame.init()
        cls.screen = pygame.display.set_mode((960,540))

    def setUp(self):
        import tempfile
        import ke_san_alien_contra as game
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cam = LandmarkCamera()
        self.g = game.Game(self.screen,self.cam,v41_mode=True,save_path=Path(temp.name)/'campaign.json')
        self.g.mode, self.g.v41_screen = 'play', 'hud'

    def sample(self,left,right,n=7,dx=0.,fingers=-1):
        from unittest.mock import patch
        self.cam.lm = points(left,'left',dx) if left else None
        self.cam.rm = points(right) if right else None
        self.cam.fingers = fingers
        for _ in range(n):
            self.cam.t += 50
            with patch('ke_san_alien_contra.time.monotonic',return_value=self.cam.t/1000):
                state = self.g.poll_controls([])
        return state

    def test_linh_simultaneous_cover_and_fire(self):
        from v41_rescue import Repair
        self.g.p.x = Repair.x
        self.g.open_story_prompt('linh')
        self.g.commit_story_choice(0)
        state = self.sample('open','gun')
        self.assertEqual(state['gesture_context'],'INTERACTION')
        self.assertTrue(state['cover_linh'])
        self.assertEqual(state['rg'],'GUN')
        self.g.update(1/60,state)
        self.assertTrue(self.g.repair.covered)
        self.assertGreater(len(self.g.pshots),0)

    def test_walk_then_release_immediately_when_one_hand_lost(self):
        self.sample('fist','gun')
        state = self.sample('fist','gun',dx=.22)
        self.assertGreater(state['move'],.8)
        x = self.g.p.x
        self.g.update(1/60,state)
        self.assertGreater(self.g.p.x,x)
        state = self.sample('fist',None,n=1,dx=.22)
        self.assertEqual(state['move'],0)
        self.assertEqual(state['rg'],'NONE')
        self.assertFalse(state['jump'])

    def test_menu_to_settings_and_back(self):
        self.g.mode, self.g.v41_screen = 'menu','lobby'
        self.g.draw(self.sample('open','open'))
        self.sample('open','ell')
        self.assertEqual(self.g.v41_screen,'settings')
        self.g.draw(self.sample('open','open'))
        self.sample('open','down_thumb')
        self.assertEqual(self.g.v41_screen,'lobby')

    def test_pod_prompt_and_confirmation(self):
        from ke_san_alien_contra import CREW_X
        self.g.p.x=CREW_X[0]
        state=self.sample('open','hi',n=15)
        self.assertEqual(state['rg'],'PINCH')
        self.g.update(1/60,state)
        self.assertEqual(self.g.story_prompt['key'],'linh')
        self.sample('open','ok')
        self.assertIsNotNone(self.g.repair)

    def test_training_wheel_and_form(self):
        self.g.practice_mode = self.g.save_mgr.practice_mode = True
        self.g.v41_screen = 'practice'
        self.sample('ell','ell',n=23)
        self.assertTrue(self.g.input_ctrl.wheel_open)
        self.sample('open','open')
        self.assertFalse(self.g.input_ctrl.wheel_wait_release)
        self.sample('one','pinch',n=16,fingers=1)
        self.assertIsNotNone(self.g.trans)
        self.assertEqual(self.g.trans['form'],'swampfire')
        self.assertFalse(self.g.save_mgr.path.exists())

    def play_object(self, name):
        from unittest.mock import patch
        row = next(r for r in SAMPLES if r['id'] == name and r['frames'][0]['hands'][0]['side'] == 'right')
        self.cam.lm = points('open','left')
        emitted = []
        for frame in row['frames'] + [row['frames'][-1]]*22:
            self.cam.t += 50
            self.cam.rm = frame['hands'][0]['points']
            with patch('ke_san_alien_contra.time.monotonic',return_value=self.cam.t/1000):
                state = self.g.poll_controls([])
            if state.get('object_gesture'):
                emitted.append(state['object_gesture'])
            self.g.update(.05,state)
            if self.g.story_prompt or self.g.mask_t > 0:
                break
        return set(emitted)

    def test_pick_at_oxygen_station(self):
        self.g.p.x = 2250
        self.assertEqual(self.play_object('pick'), {'pick'})
        self.assertGreater(self.g.mask_t,0)
        self.assertFalse(self.g.story_prompt)

    def test_squeeze_at_gate(self):
        self.g.p.x = 3230
        self.assertEqual(self.play_object('squeeze'), {'squeeze'})
        self.assertEqual(self.g.story_prompt['key'], 'gate')
        self.sample('open','ok')
        self.assertTrue(self.g.level.gate_open)

    def test_held_ok_does_not_choose_after_scene_change(self):
        self.g.p.x=3230
        self.g.open_story_prompt('gate')
        self.sample('open','ok',n=6)
        self.assertTrue(self.g.story.gate_open)
        self.g.open_story_prompt('an')
        self.sample('open','ok',n=14)
        self.assertFalse(self.g.story.crew[2])
        self.assertEqual(self.g.story_prompt['key'],'an')
        self.sample('open','open')
        self.sample('open','ok')
        self.assertTrue(self.g.story.crew[2])

    def test_two_ell_near_gate_has_priority_over_panel(self):
        self.g.p.x=3230
        self.g.p.energy=100
        for i in range(23):
            state=self.sample('ell','ell',n=1)
            self.assertNotEqual(state['rg'],'PINCH')
            self.g.update(.05,state)
        self.assertTrue(self.g.input_ctrl.wheel_open)
        self.assertFalse(self.g.story_prompt)
        self.assertFalse(self.g.level.gate_open)

    def test_analog_strength_and_direction(self):
        self.sample('fist','open')
        self.assertEqual(self.sample('fist','open',dx=.045)['move'],0)
        slow=self.sample('fist','open',dx=.13)['move']
        fast=self.sample('fist','open',dx=.22)['move']
        self.assertGreater(slow,0)
        self.assertLess(slow,fast)
        self.assertGreater(fast,.90)
        self.assertLess(self.sample('fist','open',dx=-.22)['move'],-.90)
