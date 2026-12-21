"""Play a complete V4.1 campaign using only synthetic 21-point hand samples."""
import os
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pygame
import ke_san_alien_contra as game
from gesture_kit import KitHand
from test_kit0244 import LandmarkCamera, points


class HandsCampaign(unittest.TestCase):
    def test_title_to_rescue_signal_with_landmarks_only(self):
        pygame.init()
        screen = pygame.display.set_mode((game.W, game.H))
        folder = TemporaryDirectory(prefix="hands_campaign_")
        self.addCleanup(folder.cleanup)
        self.addCleanup(random.setstate, random.getstate())
        random.seed(17)
        cam = LandmarkCamera()
        self.assertIsInstance(cam.left, KitHand)
        self.assertIsInstance(cam.right, KitHand)
        g = game.Game(screen, cam, v41_mode=True, save_path=Path(folder.name)/'trial.json')
        g.save_mgr.update_settings(difficulty='easy', auto_aim=True)
        menus, prompts, relays, memories, phases = set(), set(), set(), set(), set()
        guarded = fired = jammed = oxygen = False
        jumps, stations = set(), set()
        previous = None
        with patch('ke_san_alien_contra.time.monotonic', new=lambda: cam.t / 1000):
            for tick in range(180 * 30):
                if g.mode in ('win', 'lose'):
                    break
                key = g.story_prompt and g.story_prompt['key']
                page = (g.v41_screen, key, g.memory and g.memory.index)
                if page != previous:
                    previous, opened = page, tick
                # Start each decision with released hands, then confirm once.
                left, right, dx, dy = 'fist', 'gun', 0., 0.
                p = g.p
                if key or g.memory or g.mode == 'menu':
                    menus.add(g.v41_screen)
                    if key:
                        prompts.add(key)
                    if g.memory:
                        memories.add(g.memory.index)
                    left, right = 'open', 'open' if tick - opened < 16 else 'ok'
                else:
                    dest = game.LEVEL_W
                    if g.repair:
                        dest = game.Repair.x
                        if abs(p.x - dest) <= 24:
                            left = 'open'
                    elif g.relay:
                        relays.add((g.relay.index, g.relay.step))
                        dest = g.relay.target_x
                        if g.at_lamp():
                            right = 'pinch'
                    elif g.extension or g.portal is not None:
                        if g.extension:
                            stations.add((g.extension.index, g.extension.step))
                            dest = g.extension.target_x
                        else:
                            dest = g.portal
                        if g.nearby_action() and p.on_ground:
                            right = 'open' if g.pinch_used else 'pinch'
                            if right == 'open':
                                dest = p.x
                    elif g.boss:
                        phases.add(g.boss.phase)
                        dest = game.JAMMER_X
                        if g.boss.phase == 2 and g.nearby_action():
                            right = 'pinch'
                    elif g.nearby_action() and p.on_ground:
                        dest = g.nearby_action()[0]
                        right = 'pinch'
                    if abs(dest - p.x) > 24:
                        dx = .20 if dest > p.x else -.20
                    if right == 'gun' and p.on_ground and any(0 < edge - p.x < 68 for _, edge in game.GROUND_SEGS[:-1]):
                        dy = -.28
                    # Re-center the left fist when switching recognition groups.
                    context = 'INTERACTION' if g.repair or g.nearby_action() else 'COMBAT'
                    if context != cam.context or not cam.stick.center:
                        dx = dy = 0.
                # Only raw landmarks and their capture time enter the camera.
                cam.lm = points(left, 'left', dx, dy)
                cam.rm = points(right)
                cam.t = 10000 + round((tick + 1) * 1000 / 30)
                reading = g.poll_controls([])
                if g.mode == 'menu':
                    g.draw(reading)
                self.assertIs(g.inp, cam)
                g.update(1 / 30, reading)
                guarded |= bool(g.repair and g.repair.covered)
                self.assertLessEqual(g.p.y, game.GROUND_Y + 1, (tick, p.x, p.y))
                if reading['jump']:
                    jumps.update(edge for _, edge in game.GROUND_SEGS[:-1] if 0 < edge - p.x < 80)
                oxygen |= g.mask_t > 0
                jammed |= bool(g.boss and g.boss.phase == 2 and g.jammer_cd > 0)
                fired |= bool(g.pshots)
        self.assertEqual((g.mode, g.v41_screen), ('win', 'result'),
                         (tick, page, p.x, p.hp, g.last_damage_cause, prompts, relays, phases, stations, g.nearby_action(), right, g.portal))
        self.assertTrue({'start', 'lobby'} <= menus)
        self.assertTrue({'intro', 'linh', 'minh', 'an', 'power', 'gate', 'arena', 'signal'} <= prompts)
        self.assertEqual(relays, {(path, step) for path in range(2) for step in range(3)})
        self.assertEqual(memories, {0, 1, 2, 3, 4})
        self.assertEqual(stations, {(room, step) for room in (3, 4) for step in range(4)})
        self.assertEqual(phases, {1, 2})
        self.assertTrue(guarded and fired and oxygen and jammed, (guarded, fired, oxygen, jammed))
        self.assertEqual(jumps, {edge for _, edge in game.GROUND_SEGS[:-1]})
        self.assertTrue(g.story.lamp_answered and g.level.gate_open)
        self.assertTrue(g.victory and all(g.crew))
