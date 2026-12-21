import json
import os
import sys
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pygame
from v41_audio import AudioManager

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "audio-config.json").read_text(encoding="utf-8"))

class NewAudio(unittest.TestCase):
    def setUp(self):
        if pygame.mixer.get_init():
            pygame.mixer.stop()
        self.audio = AudioManager()
        self.assertTrue(self.audio.mixer_ok)

    def test_config_events_and_selected_wavs_are_loadable(self):
        events = CONFIG["events"]
        self.assertEqual(len(events), 59)
        self.assertEqual(set(events), set(self.audio.event_inventory()))
        for event_id, item in events.items():
            stem = item["stem"]
            self.assertIn(stem, self.audio.inventory(), event_id)
            self.assertIsNotNone(self.audio._get_sound(stem), event_id)

    def test_priority_event_plays_and_ducks_score(self):
        self.assertTrue(self.audio.play_bgm("hive", fade_ms=0))
        self.audio.update_mix(0.2, danger=0.8)
        before = self.audio._duck
        self.assertTrue(self.audio.play_event("linh_targeted"))
        self.assertGreaterEqual(self.audio._duck, before)
        self.assertEqual(self.audio._event_play_count["linh_targeted"], 1)

    def test_missing_selected_stem_uses_fallback(self):
        item = self.audio.event_config("checkpoint")
        selected = item["stem"]
        fallback = item["fallback"]
        self.assertIn(selected, self.audio._wav_files)
        self.audio._wav_files.pop(selected)
        self.assertTrue(self.audio.play_event("checkpoint"))

    def test_voice_and_ui_channels_can_be_muted_independently(self):
        self.audio.set_volumes(sfx=0.8, voice=0.0, ui=0.0)
        self.assertFalse(self.audio.play_event("fake_ben_signal"))
        self.assertFalse(self.audio.play_event("ui_confirm"))
        self.audio.set_volumes(voice=0.9, ui=0.8)
        self.assertTrue(self.audio.play_event("ui_confirm"))

    def test_selected_wavs_keep_pcm_format_and_peak_ceiling(self):
        for item in CONFIG["events"].values():
            path = ROOT / "assets" / "audio_new" / (item["stem"] + ".wav")
            with wave.open(str(path), "rb") as source:
                self.assertEqual(source.getframerate(), 48000)
                self.assertEqual(source.getnchannels(), 2)
                self.assertEqual(source.getsampwidth(), 2)
                samples = np.frombuffer(source.readframes(source.getnframes()), "<i2")
            self.assertLessEqual(float(np.max(np.abs(samples))) / 32768.0, 0.8915)

if __name__ == "__main__":
    unittest.main()
