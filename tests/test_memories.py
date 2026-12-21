"""Exercise all montage branches without loading a save or starting a campaign."""
from itertools import product
from pathlib import Path
from types import SimpleNamespace
import unittest

import pygame
from v41_memories import BEAT_SECONDS, MemoryScene, NAMES


class TestMemories(unittest.TestCase):
    def test_four_beats_and_end(self):
        for index in range(3):
            scene = MemoryScene(index, [True]*3, 1)
            self.assertEqual(14., scene.duration)
            for beat in range(4):
                self.assertEqual(beat, scene.beat)
                suffix = '_lit' if index == 0 and beat == 3 else ''
                self.assertEqual(f'memory_{index+1}_{beat+1}{suffix}', scene.voice_key)
                self.assertEqual(beat == 3, scene.tick(BEAT_SECONDS))
            self.assertTrue(scene.tick(10))
            self.assertEqual(3, scene.beat)

    def test_clock_at_60_fps(self):
        scene = MemoryScene(1, [False]*3, 0)
        self.assertFalse(scene.tick(-1))
        self.assertEqual(0, scene.elapsed)
        for _ in range(839):
            self.assertFalse(scene.tick(1/60))
        self.assertTrue(scene.tick(1/60))

    def test_only_rescued_crew_speak_and_every_variant_has_a_script(self):
        script = (Path(__file__).resolve().parents[1] / 'assets/voice/intro/THU_GIONG.md').read_text(encoding='utf-8')
        recordings = {}
        for index, crew, clues in product(range(3), product([True, False], repeat=3), (0, 1)):
            scene = MemoryScene(index, crew, clues)
            self.assertEqual(4, len(scene.lines))
            for key, (name, text) in zip(scene.voice_keys, scene.lines):
                if name in NAMES:
                    self.assertTrue(crew[NAMES.index(name)])
                self.assertEqual((name, text), recordings.setdefault(key, (name, text)))
                self.assertIn(key+'.wav', script)
                self.assertIn(text, script)

    def test_lamp_already_answered(self):
        for saved in (True, False):
            scene = MemoryScene(0, [saved, False, False], 1)
            self.assertIn('thấy đèn rồi', scene.lines[-1][1])
            self.assertNotEqual(scene.voice_keys[-1], MemoryScene(0, scene.crew, 0).voice_keys[-1])

    def test_scene_keeps_its_own_crew_snapshot(self):
        crew = [True, False, False]
        scene = MemoryScene(2, crew, 0)
        crew[:] = [True]*3
        self.assertEqual((True, False, False), scene.crew)
        self.assertIn('Hai người', scene.lines[-1][1])

    def test_frames_render_without_altering_progress(self):
        pygame.font.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((960, 540), pygame.HIDDEN)
        screen = pygame.Surface((960, 540))
        for index, rescued in product(range(3), [True, False]):
            game = SimpleNamespace(screen=screen, save_mgr=SimpleNamespace(get_settings=lambda: {'reduced_flash': rescued}))
            scene = MemoryScene(index, [rescued]*3, 0)
            frames = set()
            scene.tick(.55)
            for beat in range(4):
                t = scene.elapsed
                scene.draw(game)
                self.assertEqual(t, scene.elapsed)
                self.assertEqual(beat, scene.beat)
                frames.add(pygame.image.tostring(pygame.transform.scale(screen.subsurface((0,60,960,360)), (96,36)), 'RGB'))
                scene.tick(BEAT_SECONDS)
            self.assertEqual(4, len(frames))
