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
from test_kit0244 import points
from test_solo_ui import SoloCamera


class SoloCampaign(unittest.TestCase):
    def test_title_to_rescue_signal_with_landmarks_only(self):
        pygame.init()
        screen = pygame.display.set_mode((game.W, game.H))
        folder = TemporaryDirectory(prefix="hands_campaign_")
        self.addCleanup(folder.cleanup)
        self.addCleanup(random.setstate, random.getstate())
        random.seed(17)
        cam = SoloCamera()
        self.assertIsInstance(cam.left, KitHand)
        self.assertIsInstance(cam.right, KitHand)
        g = game.Game(screen, cam, v41_mode=True, save_path=Path(folder.name)/'trial.json')
        g.save_mgr.update_settings(difficulty='easy', auto_aim=True)
        menus, prompts, relays, memories, phases = set(), set(), set(), set(), set()
        guarded = fired = oxygen = False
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
                # Start each decision with a relaxed palm, then confirm once.
                pose, dx, dy = 'fist', 0., 0.
                p = g.p
                if key or g.memory or g.mode == 'menu':
                    menus.add(g.v41_screen)
                    if key:
                        prompts.add(key)
                    if g.memory:
                        memories.add(g.memory.index)
                    pose = 'open' if tick - opened < 16 else 'ok'
                else:
                    dest = game.LEVEL_W
                    if g.repair:
                        dest = game.Repair.x
                        if abs(p.x - dest) <= 24 and tick % 36 < 9:
                            pose = 'open'
                    elif g.relay:
                        relays.add((g.relay.index, g.relay.step))
                        dest = g.relay.target_x
                        if g.at_lamp():
                            pose = 'pinch'
                    elif g.extension or g.portal is not None:
                        if g.extension:
                            stations.add((g.extension.index, g.extension.step))
                            dest = g.extension.target_x
                        else:
                            dest = g.portal
                        if g.nearby_action() and p.on_ground:
                            pose = 'open' if g.pinch_used else 'pinch'
                            if pose == 'open':
                                dest = p.x
                    elif g.boss:
                        phases.add(g.boss.phase)
                        dest = game.JAMMER_X
                        if g.boss.phase == 2 and g.nearby_action():
                            pose = 'pinch'
                    elif g.nearby_action() and p.on_ground:
                        dest = g.nearby_action()[0]
                        pose = 'pinch'
                    if pose == 'fist' and abs(dest - p.x) <= 24:
                        pose = 'gun'
                    if pose == 'fist' and abs(dest - p.x) > 24:
                        dx = .20 if dest > p.x else -.20
                    if pose == 'fist' and p.on_ground and any(0 < edge - p.x < 60 for _, edge in game.GROUND_SEGS[:-1]):
                        dy = -.28
                    # Re-center the fist when switching recognition groups.
                    context = 'INTERACTION' if g.repair or g.nearby_action() else 'COMBAT'
                    if context != cam.context or not cam.stick.center:
                        dx = dy = 0.
                # Only raw landmarks and their capture time enter the camera.
                cam.palm = points(pose, dx=dx, dy=dy)
                cam.t = 10000 + round((tick + 1) * 1000 / 30)
                reading = g.poll_controls([])
                if g.mode == 'menu':
                    g.draw(reading)
                self.assertIs(g.inp, cam)
                self.assertTrue(reading["solo"])
                g.update(1 / 30, reading)
                guarded |= bool(g.repair and g.repair.covered)
                self.assertLessEqual(g.p.y, game.GROUND_Y + 1, (tick, p.x, p.y))
                if reading['jump']:
                    jumps.update(edge for _, edge in game.GROUND_SEGS[:-1] if 0 < edge - p.x < 80)
                oxygen |= g.mask_t > 0
                fired |= bool(g.pshots)
        self.assertEqual((g.mode, g.v41_screen), ('win', 'result'),
                         (tick, page, p.x, p.hp, g.last_damage_cause, prompts, relays, phases, stations, g.nearby_action(), pose, g.portal))
        self.assertTrue({'start', 'lobby'} <= menus)
        self.assertTrue({'intro', 'linh', 'minh', 'an', 'power', 'gate', 'arena', 'signal'} <= prompts)
        self.assertEqual(relays, {(path, step) for path in range(2) for step in range(3)})
        self.assertEqual(memories, {0, 1, 2, 3, 4})
        self.assertEqual(stations, {(room, step) for room in (3, 4) for step in range(4)})
        self.assertEqual(phases, {1, 2})
        self.assertTrue(guarded and fired and oxygen, (guarded, fired, oxygen))
        self.assertEqual(jumps, {edge for _, edge in game.GROUND_SEGS[:-1]})
        self.assertTrue(g.story.lamp_answered and g.level.gate_open)
        self.assertTrue(g.victory and all(g.crew))

    def test_solo_jammer_with_armor_closed(self):
        # An can expose the queen before a nearby panel is needed in the full run.
        pygame.init()
        screen = pygame.display.set_mode((game.W, game.H))
        cam = SoloCamera()
        with TemporaryDirectory() as folder:
            g = game.Game(screen, cam, v41_mode=True, save_path=Path(folder)/'trial.json')
            g.mode, g.v41_screen, g.chapter = 'play', 'hud', 2
            g.p.x = game.JAMMER_X
            g._activate_boss()
            g.boss.phase = 2
            g.boss.hp = g.boss.max * .4
            self.assertEqual(g.jammer_cd, 0)
            with patch('ke_san_alien_contra.time.monotonic', new=lambda: cam.t / 1000):
                for pose in ['open'] * 12 + ['pinch'] * 30:
                    cam.palm = points(pose)
                    cam.t += 33
                    reading = g.poll_controls([])
                    self.assertTrue(reading['solo'])
                    g.update(1/30, reading)
                    if g.jammer_cd > 0:
                        break
            self.assertGreater(g.jammer_cd, 0)
            self.assertGreater(g.reveal_until, g.t)

