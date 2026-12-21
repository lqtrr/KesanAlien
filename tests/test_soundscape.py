"""Audio mix regression tests. No save files or physical speakers involved."""
import os
import sys
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pygame
from v41_audio import AudioManager, AUDIO_DIR, SOUNDSCAPE_DIR


class Soundscape(unittest.TestCase):
    def setUp(self):
        if pygame.mixer.get_init():
            pygame.mixer.stop()
        self.audio = AudioManager()
        self.assertTrue(self.audio.mixer_ok)
        self.addCleanup(pygame.mixer.stop)

    def test_original_layers_match_the_base_recordings(self):
        for region in ('lobby', 'hangar', 'lab', 'hive'):
            with wave.open(str(AUDIO_DIR / f'loop_{region}.wav')) as base:
                for part in ('signal', 'pulse', 'surge'):
                    if (part == 'surge' and region != 'hive') or (part == 'pulse' and region == 'lobby'):
                        continue
                    with wave.open(str(SOUNDSCAPE_DIR / f'{part}_{region}.wav')) as layer:
                        self.assertEqual(layer.getparams()[:3], base.getparams()[:3])
                        self.assertEqual(layer.getnframes(), base.getnframes() * (2 if part == 'signal' else 1))
                        samples = np.frombuffer(layer.readframes(layer.getnframes()), '<i2').astype(float).reshape(-1, 2)
                        self.assertLess(np.max(abs(samples[0] - samples[-1])), 512)
                        self.assertTrue(3000 < np.sqrt(np.mean(samples ** 2)) < 5600)

    def test_battle_layers_and_phase_cues(self):
        a = self.audio
        self.assertTrue(a.play_bgm('hive'))
        drum = pygame.mixer.Channel(4)
        brass = pygame.mixer.Channel(5)
        a.update_mix(1)
        self.assertEqual(drum.get_volume(), 0)
        a.update_mix(.5, danger=.9)
        self.assertGreater(drum.get_volume(), .2)
        self.assertEqual(brass.get_volume(), 0)
        with patch.object(a, 'play_sfx', wraps=a.play_sfx) as cue:
            for phase in (1, 1, 2, 2):
                a.update_mix(.5, boss_phase=phase)
            self.assertGreater(brass.get_volume(), .2)
            a.update_mix(2, quiet=True)
            self.assertLess(brass.get_volume(), .02)
            a.update_mix(.2, boss_phase=2)
            self.assertEqual([c.args[0] for c in cue.call_args_list], ['queen', 'rage'])
        a.play_bgm('lobby')
        self.assertFalse(drum.get_busy())
        self.assertFalse(brass.get_busy())
        a.stop_bgm(0)
        self.assertFalse(pygame.mixer.Channel(3).get_busy())

    def test_combat_burst_does_not_steal_intro_music_or_checkpoint(self):
        a = self.audio
        a.play_bgm('lab', 0)
        a.start_intro()
        a.update_intro(.37)
        a.play_sfx('checkpoint')
        expected = [pygame.mixer.Channel(i).get_sound() for i in (0, 1, 3, 4, 6)]
        for _ in range(12):
            for key in ('human_shoot', 'boss_attack', 'hit', 'boss_lunge'):
                a.play_sfx(key)
        for idx, sound in zip((0, 1, 3, 4, 6), expected):
            self.assertIsNotNone(sound)
            self.assertIs(pygame.mixer.Channel(idx).get_sound(), sound)
        a.stop_intro()

    def test_mute_while_fading_silences_every_channel(self):
        a = self.audio
        a.play_bgm('hive')
        a.update_mix(.17, boss_phase=2)
        a.play_sfx('restore')
        a.play_sfx('hit')
        a.set_volumes(muted=True)
        a.update_mix(.6, boss_phase=2)
        chime = Mock()
        a.play_form('human', chime)
        chime.assert_not_called()
        for idx in range(pygame.mixer.get_num_channels()):
            self.assertEqual(pygame.mixer.Channel(idx).get_volume(), 0)
        a.set_volumes(muted=False, sfx=.4, master=.5)
        a.play_form('human', chime)
        chime.return_value.set_volume.assert_called_with(.2)
        self.assertGreater(pygame.mixer.Channel(5).get_volume(), 0)

    def test_distinct_interaction_sounds(self):
        names = 'focus thought oxygen power jammer warning restore checkpoint queen rage'.split()
        self.assertEqual(len({self.audio._get_sound(k).get_raw() for k in names}), len(names))
        for key in names + ['glass', 'echo', 'ui_click']:
            self.assertTrue(self.audio.play_sfx(key), key)

    def test_missing_mixer_is_safe(self):
        a = self.audio
        with patch.object(pygame.mixer, 'get_init', return_value=None):
            a.update_mix(.016, boss_phase=2)
            a.set_volumes(master=1)
            self.assertFalse(a.play_bgm('hangar'))
            self.assertFalse(a.play_sfx('checkpoint'))
            a.stop_bgm()


if __name__ == '__main__':
    unittest.main()
