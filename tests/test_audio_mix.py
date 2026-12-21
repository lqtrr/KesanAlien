"""Stereo mix checks on the game mixer. No display, speakers or player profile."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pygame
from v41_audio import AudioManager, _COUNT, _MUSIC


def rms(x):
    return np.sqrt(np.mean(x*x))


def db(value):
    return 20*np.log10(max(1e-9, value))


def dense_mix(a):
    a.preload_all()
    a.play_bgm('hive', 0)
    a.update_mix(2., boss_phase=2)
    for form in ('feedback','humungousaur','bigchill'):
        assert a.play_event(form+'_release')
    a.set_target_pan(-.8)
    assert a.play_event('linh_targeted')
    # Controlled voice-bus probe. A real recording may have another loudness.
    a._intro_sounds['05_fake_ben'] = a._get_sound('v41_fake_ben_signal')
    assert a.play_event('fake_ben_signal')
    a.update_mix(.016, boss_phase=2)
    frame_count = round(pygame.mixer.get_init()[0]*.36)
    tracks = []
    for idx in range(_COUNT):
        ch = pygame.mixer.Channel(idx)
        sound = ch.get_sound()
        track = np.zeros((frame_count, 2))
        if sound:
            samples = pygame.sndarray.array(sound)[:frame_count] / 32768.
            if samples.ndim == 1:
                samples = np.repeat(samples[:, None], 2, axis=1)
            track[:len(samples)] = samples * ch.get_volume()
        tracks.append(track)
    total = sum(tracks)
    background = total - tracks[2]
    assert all(rms(tracks[k]) > 0 for k in (0,3,4,5,7,11,12,13))
    return dict(voice_db=db(rms(tracks[2])/rms(background)),
                warning_db=db(rms(tracks[7])/rms(background-tracks[7])),
                peak_db=db(np.max(np.abs(total))), clips=int(np.count_nonzero(abs(total)>=1)))


class Mix(unittest.TestCase):
    def setUp(self):
        self.a = AudioManager()
        pygame.mixer.stop()
        self.addCleanup(pygame.mixer.stop)

    def test_dense(self):
        result = dense_mix(self.a)
        self.assertGreaterEqual(result['voice_db'], 6, result)
        self.assertGreater(result['warning_db'], 0, result)
        self.assertLess(result['peak_db'], -1, result)
        self.assertEqual(result['clips'], 0)

    def test_preload_and_limit(self):
        a = self.a
        a.preload_all()
        with patch('pygame.mixer.Sound', side_effect=AssertionError('decoded during play')):
            for key in a.event_inventory():
                pygame.mixer.stop()
                self.assertTrue(a.play_event(key), key)
                self.assertGreater(a._event_play_count[key],0)
        pygame.mixer.stop()
        self.assertEqual(sum(a.play_event('human_release') for _ in range(6)), 3)
        for k in a.event_inventory():
            a.play_event(k)
        self.assertEqual(pygame.mixer.get_num_channels(),_COUNT)
        bound = sum(a._peak(ch.get_sound())*ch.get_volume() for ch in map(pygame.mixer.Channel,range(_COUNT)) if ch.get_sound())
        self.assertLessEqual(bound,.89)

    def test_four_independent_buses_and_focus(self):
        a = self.a
        a.play_bgm('hangar',0)
        a.play_event('ui_pause')
        a.play_event('fake_ben_signal')
        a.play_event('checkpoint')
        for key,slot in [('bgm',0),('sfx',6),('voice',2),('ui',25)]:
            a.set_volumes(**{key:0})
            for i in (0,2,6,25):
                self.assertEqual(pygame.mixer.Channel(i).get_volume()==0, i==slot,(key,i))
            a.set_volumes(**{key:1})
        a.set_focus(False)
        self.assertFalse(a.play_event('human_hit'))
        a.update_mix(4)
        a.set_focus(True)
        self.assertTrue(a.play_event('human_hit'))

    def test_region_crossfade(self):
        a = self.a
        a.play_bgm('lab',0)
        a.play_bgm('hive')
        outgoing, incoming = [],[]
        for _ in range(14):
            a.update_mix(.1)
            outgoing.append(pygame.mixer.Channel(0).get_volume())
            incoming.append(pygame.mixer.Channel(21).get_volume())
        self.assertTrue(all(np.diff(outgoing)<=0))
        self.assertTrue(all(np.diff(incoming)>=0))
        self.assertGreater(min(incoming[6],outgoing[6]), .1)
        self.assertEqual(outgoing[-1],0)
        self.assertFalse(pygame.mixer.Channel(0).get_busy())

    def test_same_frame_story_cues(self):
        a = self.a
        for key in ('pod_open','linh_power_start','teammate_rescued','checkpoint'):
            self.assertTrue(a.play_event(key))
        for i in (6,8,9,10):
            self.assertTrue(pygame.mixer.Channel(i).get_busy())
        if pygame.mixer.get_init()[2] == 2:
            for pan in [-.8,.8]:
                a.set_target_pan(pan)
                a.play_event('linh_targeted')
                x,y = pygame.sndarray.array(pygame.mixer.Channel(7).get_sound()).T.astype(float)
                self.assertGreater((rms(y)-rms(x))*pan,0)

    def test_intro_knock_separate_from_voice(self):
        a = self.a
        a._intro_sounds['01_ben'] = a._get_sound('v41_fake_ben_signal')
        a.set_volumes(sfx=0)
        a.start_intro()
        self.assertTrue(pygame.mixer.Channel(2).get_busy())
        a.set_volumes(sfx=1, voice=0)
        a.update_intro(2.5)
        self.assertEqual(pygame.mixer.Channel(2).get_volume(),0)
        self.assertEqual(a._event_play_count['knock_mystery'],1)
        a.stop_intro()


if __name__ == '__main__':
    unittest.main()

