"""V4.1 Audio & Accessibility Cue Manager for Ke San Alien.

Mixes the original pack and the synchronized layers in assets/soundscape:
  - 4 BGM loops (`loop_lobby`, `loop_hangar`, `loop_lab`, `loop_hive`) with smooth fade
  - 35 skill SFX (`{form}_{action}.wav`)
  - Enemy, boss, UI, rescue, door, jump, hit, transform, win, loss SFX
  - Visual knock-lamp cue generator (`KnockLampCue`: 3 knocks + 4th echo) for muted/accessible play
  - Resilient fallback when `pygame.mixer` is unavailable or muted
  - `master`, `bgm`, `sfx`, `muted` settings sync
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from math import exp
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pygame

_HERE = Path(__file__).resolve().parent
AUDIO_DIR = _HERE / "assets" / "alien_v4" / "audio"
SOUNDSCAPE_DIR = _HERE / 'assets' / 'soundscape'
AUDIO_NEW_DIR = _HERE / 'assets' / 'audio_new'
AUDIO_CONFIG_PATH = _HERE / 'audio-config.json'
# Channel 1 carries the intro knocks, 2 the optional voice. Reserve the rest of
# the score and story cues as well, so rapid shots can't take over those slots.
_SCORE = (0, 3, 4, 5)
_BANKS = (_SCORE, (21, 22, 23, 24))
_MUSIC = frozenset(sum(_BANKS, ()))
_COUNT = 28
_PRIORITY = {
    'checkpoint': 6, 'restore': 6, 'win': 6, 'loss': 6,
    'queen': 7, 'rage': 7, 'warning': 7,
    'oxygen': 8, 'power': 8, 'jammer': 8, 'rescue': 8, 'door': 8,
    'echo': 9, 'glass': 9, 'thought': 10, 'focus': 10,
}
_EFFECTS = range(11, 17)
INTRO_VOICE_DIR = _HERE / 'assets' / 'voice' / 'intro'

# The selected V4.1 event sounds are data-driven.  Keep this table small and
# conservative so a malformed or incomplete config cannot stop the game.
_UI_EVENTS = {'ui_select', 'ui_confirm', 'ui_cancel', 'ui_pause'}
_VOICE_EVENTS = {'fake_ben_signal'}
_EVENT_ALIASES = {
    "click": "ui_select", "ui_click": "ui_select",
    "oxygen": "oxygen_pickup", "jammer": "jammer_activate",
    "power": "power_complete", "door": "door_open",
    "win": "victory", "loss": "defeat",
    "queen": "boss_phase1", "rage": "boss_phase2",
}
_EVENT_CHANNELS = {
    'checkpoint': 6, 'victory': 6, 'defeat': 6, 'teammate_rescued': 9,
    'linh_targeted': 7, 'linh_hit': 7, 'boss_telegraph': 7,
    'boss_phase1': 7, 'boss_phase2': 7, 'boss_finisher': 10,
    'linh_guard_block': 8, 'linh_power_start': 10,
    'linh_power_complete': 8, 'pod_open': 8, 'oxygen_pickup': 8,
    'door_open': 8, 'jammer_activate': 8, 'power_complete': 8,
    'knock_mystery': 1, 'lamp_reply': 9, 'fake_ben_signal': 2,
    'ui_confirm': 25, 'ui_cancel': 25, 'ui_select': 25, 'ui_pause': 25,
    'env_cold': 26, 'env_engine': 26, 'env_alarm': 27,
}
_FALLBACK_ALIASES = {
    "success": "win", "loss": "loss", "ui": "click", "warning": "warning",
    "alarm": "warning", "ambience": "loop_lobby", "boss": "queen",
    "finisher": "win", "progress": "power", "ready": "click",
    "charge": "power", "release": "human_shoot", "hit": "hit",
    "shield": "human_guard", "door": "door", "beep": "click",
    "impact": "hit", "radio": "focus", "transform": "transform",
}

# Seconds, optional WAV stem, radio source and open captions share one clock.
INTRO_LINES = (
    (0.0, '01_ben', 'BEN', 'Ai còn tỉnh, gõ lên kính một lần nhé.'),
    (2.85, '02_ben', 'BEN', 'Ba người… Vậy ai vừa gõ tiếng thứ tư?'),
    (6.1, '03_ship', 'TÀU CỨU HỘ', 'Ben, chúng tôi vừa nhận được lệnh cập bến của cậu.'),
    (9.95, '04_ben', 'BEN', 'Tôi chưa ra lệnh! Giữ khoảng cách. Tôi sẽ đưa cả ba về.'),
)

BGM_TRACKS: Dict[str, str] = {
    "lobby": "loop_lobby",
    "menu": "loop_lobby",
    "start": "loop_lobby",
    "hangar": "loop_hangar",
    "chapter0": "loop_hangar",
    "lab": "loop_lab",
    "chapter1": "loop_lab",
    "hive": "loop_hive",
    "chapter2": "loop_hive",
    "boss": "loop_hive",
}

CHAPTER_BGM: Tuple[str, ...] = ("loop_hangar", "loop_lab", "loop_hive")


@dataclass
class KnockState:
    """Snapshot of the 3+1 knock lamp cue for UI rendering & subtitles."""

    intensity: float = 0.0
    knock_index: int = 0  # 0=idle, 1..3=human knocks, 4=4th echo
    is_fourth_echo: bool = False
    caption: str = ""
    color: Tuple[int, int, int] = (90, 225, 185)


class KnockLampCue:
    """Generates the iconic 3-knocks + eerie 4th-echo rhythm with visual lamp intensity.

    Timeline (4.2s loop):
      - 0.35s: Knock 1 (green/teal)
      - 0.85s: Knock 2 (green/teal)
      - 1.35s: Knock 3 (green/teal)
      - 2.45s: Knock 4 — the eerie 4th echo (crimson/amber)
    """

    CYCLE_S: float = 4.2
    BEATS: Tuple[Tuple[float, int], ...] = (
        (0.35, 1),
        (0.85, 2),
        (1.35, 3),
        (2.45, 4),
    )

    def __init__(self) -> None:
        self.t: float = 0.0
        self._last_fired: int = 0
        self.state = KnockState()

    def reset(self) -> None:
        self.t = 0.0
        self._last_fired = 0
        self.state = KnockState()

    def update(self, dt: float) -> Optional[int]:
        """Advance rhythm clock. Returns knock index (1..4) on the frame a beat triggers."""
        if dt < 0:
            return None
        prev_t = self.t
        self.t = (self.t + dt) % self.CYCLE_S
        if self.t < prev_t:
            self._last_fired = 0

        triggered: Optional[int] = None
        active_intensity = 0.0
        active_idx = 0

        for beat_t, idx in self.BEATS:
            if prev_t <= beat_t <= self.t and self._last_fired < idx:
                triggered = idx
                self._last_fired = idx
            delta = self.t - beat_t
            if 0.0 <= delta <= 0.38:
                pulse = max(0.0, 1.0 - delta / 0.38)
                if pulse > active_intensity:
                    active_intensity = pulse
                    active_idx = idx

        is_fourth = (active_idx == 4) or (2.35 <= self.t <= 3.35)
        if active_idx == 4:
            caption = "...CỐC! (Tiếng gõ thứ tư vọng lại từ khoang khóa)"
            col = (255, 85, 110)
        elif active_idx in (1, 2, 3):
            caption = "Cốc... " * active_idx
            col = (95, 235, 190)
        elif 1.75 <= self.t < 2.45:
            caption = "(Khoảng lặng...)"
            col = (140, 175, 195)
        else:
            caption = "Đèn tín hiệu khoang tàu đang chờ nhịp gõ..."
            col = (95, 235, 190)

        self.state = KnockState(
            intensity=active_intensity,
            knock_index=active_idx,
            is_fourth_echo=is_fourth,
            caption=caption.strip(),
            color=col,
        )
        return triggered


class AudioManager:
    """Mix the base score, responsive layers, speech and interaction cues."""

    def __init__(self, settings: Optional[Dict[str, object]] = None) -> None:
        self.mixer_ok: bool = False
        self.master: float = 0.85
        self.bgm_vol: float = 0.65
        self.sfx_vol: float = 0.85
        self.voice_vol: float = 0.95
        self.ui_vol: float = 0.80
        self.muted: bool = False

        self.current_bgm: Optional[str] = None
        self._bgm_channel: Optional[pygame.mixer.Channel] = None
        self._sounds: Dict[str, pygame.mixer.Sound] = {}
        self._wav_files: Dict[str, Path] = {}
        self.knock_cue = KnockLampCue()
        self._intro_time: Optional[float] = None
        self._intro_sounds: Dict[str, pygame.mixer.Sound] = {}
        self._event_config: Dict[str, Dict[str, object]] = self._load_event_config()
        self._event_play_count: Dict[str, int] = {}

        self._intensity = self._surge = self._duck = 0.0
        self._quiet_gain = self._fade_gain = 1.0
        self._fade_seconds = 0.0
        self._boss_phase = 0
        self._effect_gains = {}
        self._bank = 0
        self._old_slots = _BANKS[1]
        self._old_layers = ()
        self._ambient_wait = 0.
        self._focused = True
        self._target_pan = 0.
        self._peaks = {}
        self._stereo = {}
        self._channel_gains = {}
        self._voice_env = 0.
        self._progress = 0
        self._scan_wavs()
        self._init_mixer()
        if settings:
            self.apply_settings(settings)

    @staticmethod
    def _load_event_config() -> Dict[str, Dict[str, object]]:
        """Load the measured V4.1 event map without making startup fragile."""
        try:
            payload = json.loads(AUDIO_CONFIG_PATH.read_text(encoding='utf-8'))
            events = payload.get('events', {}) if isinstance(payload, dict) else {}
            if not isinstance(events, dict):
                return {}
            clean: Dict[str, Dict[str, object]] = {}
            for event_id, item in events.items():
                if not isinstance(event_id, str) or not isinstance(item, dict):
                    continue
                stem = item.get('stem')
                if isinstance(stem, str) and stem.strip():
                    clean[event_id] = item
            return clean
        except (OSError, ValueError, TypeError):
            return {}

    def _scan_wavs(self) -> None:
        # New event cues are scanned first.  The legacy packs remain available
        # as fallbacks for machines that do not ship the optional new folder.
        for folder in (AUDIO_NEW_DIR, AUDIO_DIR, SOUNDSCAPE_DIR, _HERE / 'assets' / 'audio_candidates' / 'preview'):
            for p in sorted(folder.glob("*.wav")):
                if folder.name != 'preview' or any(v['stem'] == p.stem for v in self._event_config.values()):
                    self._wav_files.setdefault(p.stem, p)

    def _init_mixer(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=512)
            pygame.mixer.set_num_channels(_COUNT)
            # 17..20 are available to the short identification chimes in form_cues.
            pygame.mixer.set_reserved(0)
            self._bgm_channel = pygame.mixer.Channel(0)
            self.mixer_ok = True
        except Exception:
            self.mixer_ok = False
            self._bgm_channel = None

    def _get_sound(self, stem: str) -> Optional[pygame.mixer.Sound]:
        if not self.mixer_ok:
            return None
        snd = self._sounds.get(stem)
        if snd is not None:
            return snd
        path = self._wav_files.get(stem)
        if path is None or not path.exists():
            return None
        try:
            snd = pygame.mixer.Sound(str(path))
            self._peak(snd)
            self._sounds[stem] = snd
            return snd
        except Exception:
            return None

    def preload_all(self) -> int:
        """Eagerly load all available WAVs into memory. Returns loaded count."""
        count = 0
        for stem in self._wav_files:
            if self._get_sound(stem) is not None:
                count += 1
        for key in ['glass', 'echo', '05_fake_ben', *(item[1] for item in INTRO_LINES)]:
            sound = self._intro_sound(key)
            if sound:
                self._peak(sound)
        alert = self._get_sound('v41_linh_targeted')
        if alert:
            for direction in (-.8, .8):
                self._peak(self._pan_sound(alert, direction))
        return count

    def inventory(self) -> List[str]:
        """Return sorted list of all discovered WAV stems."""
        return sorted(self._wav_files.keys())

    # ------------------------------------------------------------------
    # Volume & Settings
    # ------------------------------------------------------------------
    def _effective_bgm(self) -> float:
        return 0.0 if self.muted else max(0.0, min(1.0, self.master * self.bgm_vol))

    def _effective_sfx(self) -> float:
        return 0.0 if self.muted else max(0.0, min(1.0, self.master * self.sfx_vol))

    def _effective_voice(self) -> float:
        return 0.0 if self.muted else max(0.0, min(1.0, self.master * self.voice_vol))

    def _effective_ui(self) -> float:
        return 0.0 if self.muted else max(0.0, min(1.0, self.master * self.ui_vol))

    def set_target_pan(self, value):
        self._target_pan = max(-1., min(1., value))

    def set_focus(self, focused):
        if self._focused != focused:
            self._focused = focused
            if self.mixer_ok and pygame.mixer.get_init():
                (pygame.mixer.unpause if focused else pygame.mixer.pause)()

    def _peak(self, sound):
        if sound not in self._peaks:
            import numpy as np
            pcm = np.frombuffer(sound.get_raw(), dtype='<i2')
            self._peaks[sound] = max(-int(pcm.min(initial=0)), int(pcm.max(initial=0))) / 32768
        return self._peaks[sound]

    def _layers(self):
        return (.78 - .25 * self._intensity, .74 - .24 * self._surge,
                .91 * self._intensity, .82 * self._surge)

    def _refresh_bgm_volume(self, pending=None):
        if not self.mixer_ok or not pygame.mixer.get_init():
            return
        sounds = {i: pygame.mixer.Channel(i).get_sound() for i in range(_COUNT)}
        if pending:
            sounds[pending[0]] = pending[1]
        if sounds[2] and self._effective_voice():
            self._voice_env = 1.
        speech = self._voice_env
        music = self._effective_bgm() * self._quiet_gain * (1 - .47 * self._duck)
        if self._intro_time is not None:
            music = self._effective_bgm() * .28
        music *= 1 - .94 * speech
        gains = dict.fromkeys(_MUSIC, 0.)
        for bank, layers, share in ((self._bank, self._layers(), self._fade_gain),
                                    (1-self._bank, self._old_layers, 1-self._fade_gain)):
            for idx, level in zip(_BANKS[bank] if bank == self._bank else self._old_slots, layers):
                gains[idx] = music * level * share
        for i in range(_COUNT):
            if i in _MUSIC:
                continue
            base = (self._effective_voice() if i == 2 else
                    self._effective_ui() if i == 25 else self._effective_sfx())
            if i != 2:
                base *= 1 - (.71 if i in (1,7) else .91) * speech
            gains[i] = base * self._effect_gains.get(i, 1.)
        # Limit the sum of PCM peak bounds even for fully coherent pulses.
        demand = sum(gains[i] * self._peak(snd) for i,snd in sounds.items() if snd)
        self.limiter = min(1., .88 / max(.001, demand))
        for idx, gain in gains.items():
            volume = int(gain * self.limiter * 128) / 128
            if volume != self._channel_gains.get(idx) or pending and idx == pending[0]:
                pygame.mixer.Channel(idx).set_volume(volume)
                self._channel_gains[idx] = volume

    def _pan_sound(self, sound, pan):
        if not pan or pygame.mixer.get_init()[2] != 2:
            return sound
        import numpy as np
        pan = round(min(1., max(-1., pan)), 1)
        key = (sound, pan)
        if key not in self._stereo:
            samples = pygame.sndarray.array(sound)
            samples = samples * [min(1., 1-pan), min(1., 1+pan)]
            self._stereo[key] = pygame.sndarray.make_sound(samples.astype(np.int16))
        return self._stereo[key]

    def _route(self, idx, sound, gain, pan=0.):
        if not self._focused or sound.get_num_channels() >= 3:
            return False
        self._effect_gains[idx] = gain
        sound = self._pan_sound(sound, pan)
        self._refresh_bgm_volume((idx, sound))
        channel = pygame.mixer.Channel(idx)
        channel.play(sound)
        return True

    def update_mix(self, dt: float, danger: float = 0.0, boss_phase: int = 0,
                   quiet: bool = False) -> None:
        """Fade the percussion in on approach. The second phase adds a brass ostinato."""
        if not self.mixer_ok or not pygame.mixer.get_init():
            return
        if not self._focused:
            return
        dt = max(0.0, dt)
        self._voice_env = max(0., self._voice_env - dt / .38)
        if self.current_bgm:
            self._ambient_wait -= dt
            if self._ambient_wait <= 0:
                self._ambient_wait = 9.
                self.play_event('env_cold' if self.current_bgm in ('loop_lab','loop_hive') else 'env_engine', .23)

        # SDL's built-in fade-in overwrites later gain changes (even mute).
        if self._fade_seconds and self._fade_gain < 1:
            self._fade_gain = min(1, self._fade_gain + dt / self._fade_seconds)
            if self._fade_gain >= 1 - 1e-9 and self._old_layers:
                self._fade_gain = 1.
                for idx in self._old_slots:
                    pygame.mixer.Channel(idx).stop()
                self._old_layers = ()
        if not quiet and boss_phase != self._boss_phase:
            self._boss_phase = boss_phase
            if boss_phase:
                self.play_sfx('rage' if boss_phase >= 2 else 'queen')
        threat = 0 if quiet else 1 if boss_phase else max(0, min(1, danger))
        tau = .32 if threat > self._intensity or quiet else .44
        self._intensity += (threat - self._intensity) * (1 - exp(-dt / tau))
        self._surge += (int(not quiet and boss_phase >= 2) - self._surge) * (1 - exp(-dt / .32))
        self._quiet_gain += ((.62 if quiet else 1) - self._quiet_gain) * (1 - exp(-dt / .18))
        self._duck = max(0, self._duck - dt * 1.4)
        self._refresh_bgm_volume()

    def set_volumes(
        self,
        *,
        master: Optional[float] = None,
        bgm: Optional[float] = None,
        sfx: Optional[float] = None,
        voice: Optional[float] = None,
        ui: Optional[float] = None,
        muted: Optional[bool] = None,
    ) -> None:
        if master is not None:
            self.master = max(0.0, min(1.0, float(master)))
        if bgm is not None:
            self.bgm_vol = max(0.0, min(1.0, float(bgm)))
        if sfx is not None:
            self.sfx_vol = max(0.0, min(1.0, float(sfx)))
        if voice is not None:
            self.voice_vol = max(0.0, min(1.0, float(voice)))
        if ui is not None:
            self.ui_vol = max(0.0, min(1.0, float(ui)))
        if muted is not None:
            self.muted = bool(muted)
        self._refresh_bgm_volume()

    def apply_settings(self, settings: Dict[str, object]) -> None:
        """Apply volume keys from a persisted settings dict."""
        if not isinstance(settings, dict):
            return
        vol_master = settings.get('master_vol', settings.get("master_volume", settings.get("master", self.master)))
        vol_bgm = settings.get('bgm_vol', settings.get("bgm_volume", settings.get("bgm", self.bgm_vol)))
        vol_sfx = settings.get('sfx_vol', settings.get("sfx_volume", settings.get("sfx", self.sfx_vol)))
        vol_voice = settings.get('voice_vol', settings.get("voice_volume", settings.get("voice", self.voice_vol)))
        vol_ui = settings.get('ui_vol', settings.get("ui_volume", settings.get("ui", self.ui_vol)))
        if "sound_enabled" in settings:
            muted = not bool(settings["sound_enabled"])
        else:
            muted = bool(settings.get("muted", self.muted))
        self.set_volumes(master=vol_master, bgm=vol_bgm, sfx=vol_sfx, voice=vol_voice, ui=vol_ui, muted=muted)

    def export_settings(self) -> Dict[str, object]:
        return {
            "master": round(self.master, 3),
            "bgm": round(self.bgm_vol, 3),
            "sfx": round(self.sfx_vol, 3),
            "voice": round(self.voice_vol, 3),
            "ui": round(self.ui_vol, 3),
            "muted": self.muted,
            "sound_enabled": not self.muted,
        }

    # ------------------------------------------------------------------
    # BGM Playback (4 loops with smooth fade)
    # ------------------------------------------------------------------
    def play_bgm(self, track_key: str, fade_ms: int = 450) -> bool:
        """Begin a region score. update_mix advances the fade with the game clock."""
        stem = BGM_TRACKS.get(track_key, track_key)
        if not self.mixer_ok or self._bgm_channel is None or not pygame.mixer.get_init():
            return False
        if stem == self.current_bgm and self._bgm_channel.get_busy():
            return True
        # Decode every layer before starting any. Each overlay spans one or two
        # exact cycles of the base recording and keeps running while inaudible.
        region = stem.removeprefix('loop_')
        sounds = [self._get_sound(stem)] + [self._get_sound(f'{part}_{region}')
                                            for part in ('signal', 'pulse', 'surge')]
        if sounds[0] is None:
            return False
        try:
            switching = bool(self.current_bgm and fade_ms > 0)
            self._old_layers = self._layers() if switching else ()
            if switching:
                self._bank = 1-self._bank
            else:
                self.stop_bgm(0)
            self._intensity = self._surge = 0.0
            self._boss_phase = 0
            self._ambient_wait = .35
            self._fade_seconds = 1.4 if switching else max(0, fade_ms) / 1000
            self._fade_gain = 0.0 if self._fade_seconds else 1.0
            self._bgm_channel = pygame.mixer.Channel(_BANKS[self._bank][0])
            for idx, sound in zip(_BANKS[self._bank], sounds):
                channel = pygame.mixer.Channel(idx)
                channel.stop()
                channel.set_volume(0.)
                if sound is not None:
                    channel.play(sound, loops=-1)
            if switching and region == 'lobby':
                # The lobby has no combat stems. Continue their tails on its
                # two free slots until the outgoing bank finishes fading.
                import numpy as np
                old = list(_BANKS[1-self._bank])
                for j in (2,3):
                    ch = pygame.mixer.Channel(old[j])
                    layer = ch.get_sound()
                    if layer and ch.get_volume() > 0:
                        pcm = pygame.sndarray.array(layer)
                        shift = round((pygame.time.get_ticks()-self._music_start)*pygame.mixer.get_init()[0]/1000)
                        tail = pygame.sndarray.make_sound(np.roll(pcm, -shift, axis=0))
                        self._peaks.pop(getattr(self, '_tail_'+str(j), None), None)
                        setattr(self, '_tail_'+str(j), tail)
                        old[j] = _BANKS[self._bank][j]
                        pygame.mixer.Channel(old[j]).play(tail, loops=-1)
                    ch.stop()
                self._old_slots = tuple(old)
            else:
                self._old_slots = _BANKS[1-self._bank]
            self._music_start = pygame.time.get_ticks()
            self._channel_gains.clear()
            self.current_bgm = stem
            self._refresh_bgm_volume()
            return True
        except pygame.error:
            self.stop_bgm(0)
            return False

    def play_chapter_bgm(self, chapter_idx: int, fade_ms: int = 450) -> bool:
        idx = max(0, min(len(CHAPTER_BGM) - 1, int(chapter_idx)))
        return self.play_bgm(CHAPTER_BGM[idx], fade_ms=fade_ms)

    def stop_bgm(self, fade_ms: int = 300) -> None:
        self.current_bgm = None
        if self.mixer_ok and pygame.mixer.get_init():
            for idx in _MUSIC:
                channel = pygame.mixer.Channel(idx)
                if fade_ms > 0:
                    channel.fadeout(int(fade_ms))
                else:
                    channel.stop()

    def play_form(self, form, play_chime):
        gain = self._effective_sfx()
        if gain and self.mixer_ok and pygame.mixer.get_init():
            ch = play_chime(form)
            if ch is not None:
                ch.set_volume(gain)
                if isinstance(ch, pygame.mixer.Channel):
                    self._channel_gains.clear()
                    self._refresh_bgm_volume()
            return ch

    def play_sfx(self, key: str, volume_scale: float = 1.0) -> bool:
        """Protect priority cues and avoid restarting identical simultaneous hits."""
        event_id = _EVENT_ALIASES.get(key, key)
        # Event IDs are opt-in so legacy callers retain their established
        # channel priorities and fallback sounds.
        if event_id in self._event_config:
            return self.play_event(event_id, volume_scale)
        if not self.mixer_ok or not pygame.mixer.get_init() or not self._effective_sfx():
            return False
        stem = 'click' if key == 'ui_click' else key.replace('/', '_')
        snd = self._intro_sound(stem) if stem in ('glass', 'echo') else self._get_sound(stem)
        if snd is None or volume_scale <= 0:
            return False
        idx = _PRIORITY.get(stem)
        if idx is None:
            # A burst of attacks should never steal a music or voice channel.
            if snd.get_num_channels() >= 2:
                return False
            idx = next((i for i in _EFFECTS if not pygame.mixer.Channel(i).get_busy()), None)
            if idx is None:
                return False
            scale = .54 if stem.endswith(('_attack', '_shoot')) else .67
        else:
            scale = .80 if idx not in (9, 10) else .68
            if idx != 10:
                self._duck = 1.0
            if stem == 'focus' and pygame.mixer.Channel(idx).get_busy():
                return False
        try:
            return self._route(idx, snd, min(1., scale * volume_scale))
        except pygame.error:
            return False

    def event_config(self, event_id: str) -> Dict[str, object]:
        """Return a copy of one measured event definition for UI/previews."""
        item = self._event_config.get(str(event_id), {})
        return dict(item) if isinstance(item, dict) else {}

    def event_inventory(self) -> List[str]:
        """Return event IDs in the order stored by ``audio-config.json``."""
        return list(self._event_config.keys())

    def _play_event_stem(self, event_id: str, stem: str, volume_scale: float,
                         channel_idx: Optional[int], *, fallback: bool = False, pan=0.) -> bool:
        if not self.mixer_ok or not pygame.mixer.get_init() or volume_scale <= 0:
            return False
        snd = self._intro_sound('05_fake_ben') if event_id == 'fake_ben_signal' else None
        snd = snd or self._get_sound(stem)
        if snd is None:
            return False
        # Voice and menu cues have independent user volumes.  Every other event
        # follows the SFX slider so gameplay remains predictable.
        if event_id in _VOICE_EVENTS:
            base_gain = self._effective_voice()
        elif event_id in _UI_EVENTS:
            base_gain = self._effective_ui()
        else:
            base_gain = self._effective_sfx()
        if base_gain <= 0:
            return False
        idx = channel_idx
        if idx is None:
            if snd.get_num_channels() >= 3:
                return False
            idx = next((i for i in _EFFECTS if not pygame.mixer.Channel(i).get_busy()), None)
            if idx is None:
                return False
        scale = .58 if event_id in _UI_EVENTS else (.98 if event_id in _VOICE_EVENTS else .80)
        if event_id == 'linh_power_start':
            self._progress = 0
        elif event_id == 'linh_power_progress':
            self._progress = min(8, self._progress + 1)
            scale *= .54 + .08 * self._progress
        try:
            if not self._route(idx, snd, min(1., scale * volume_scale), pan):
                return False
            if event_id in _EVENT_CHANNELS and idx not in (25,26):
                self._duck = max(self._duck, .65 if fallback else 1.)
            self._event_play_count[event_id] = self._event_play_count.get(event_id, 0) + 1
            return True
        except pygame.error:
            return False

    def play_event(self, event_id: str, volume_scale: float = 1.0, *, pan=None) -> bool:
        """Play a measured event from ``audio-config.json``.

        The selected normalized WAV is attempted first.  If it is absent or
        cannot be decoded, the configured legacy fallback is used.  This keeps
        the new Linh/boss/checkpoint cues available in a partial asset install.
        """
        event_id = str(event_id)
        item = self._event_config.get(event_id)
        if not isinstance(item, dict):
            return self.play_sfx(event_id, volume_scale) if event_id else False
        stem = str(item.get("stem", "")).strip()
        fallback_stem = str(item.get("fallback", "")).strip()
        gain = item.get("gain", 1.0)
        try:
            gain = max(0.0, float(gain))
        except (TypeError, ValueError):
            gain = 1.0
        channel_idx = _EVENT_CHANNELS.get(event_id)
        if pan is None:
            pan = self._target_pan if event_id == 'linh_targeted' else 0.
        if self._get_sound(stem) is not None:
            return self._play_event_stem(event_id, stem, volume_scale * gain, channel_idx, pan=pan)
        if fallback_stem and fallback_stem != stem:
            candidates = [fallback_stem]
            alias = _FALLBACK_ALIASES.get(fallback_stem)
            if alias and alias not in candidates:
                candidates.append(alias)
            for candidate in candidates:
                if self._play_event_stem(event_id, candidate, volume_scale * gain,
                                         channel_idx, fallback=True, pan=pan):
                    return True
        return False

    def play_voice(self, key: str, volume_scale: float = 1.0) -> bool:
        """Play an intro voice take with voice-specific volume and ducking."""
        if not self.mixer_ok or not pygame.mixer.get_init() or self._effective_voice() <= 0:
            return False
        sound = self._intro_sound(str(key))
        if sound is None:
            return False
        try:
            if not self._route(2, sound, max(0., min(1., float(volume_scale)))):
                return False
            self._duck = 1.0
            return True
        except (pygame.error, TypeError, ValueError):
            return False

    def play_skill(self, form: str, action: str) -> bool:
        return self.play_sfx(f"{form}_{action}")

    def play_enemy_attack(self, enemy_kind: str, action: str = "attack") -> bool:
        if enemy_kind == "boss" and action in ("lunge", "summon", "attack"):
            if action == "lunge":
                return self.play_event("boss_telegraph")
            return self.play_sfx(f"boss_{action}")
        return self.play_sfx(f"{enemy_kind}_attack")

    def play_ui_click(self) -> bool:
        return self.play_event("ui_select", 0.75)

    def play_rescue(self) -> bool:
        return self.play_event("teammate_rescued", 1.0)

    def play_door(self) -> bool:
        return self.play_sfx("door", 0.9)

    def play_transform(self) -> bool:
        return self.play_sfx("transform", 0.95)

    def play_result(self, victory: bool) -> bool:
        return self.play_event("victory" if victory else "defeat", 0.95)

    # ------------------------------------------------------------------
    # Knock-lamp cue update (accessibility + audio)
    # ------------------------------------------------------------------
    def _intro_sound(self, key: str) -> Optional[pygame.mixer.Sound]:
        if key in self._intro_sounds:
            return self._intro_sounds[key]
        try:
            if key in ('glass', 'echo'):
                # Original damped glass impacts, mixed to match the current device.
                import numpy as np
                rate, fmt, channels = pygame.mixer.get_init()
                if fmt != -16:
                    return self._get_sound('door' if key == 'echo' else 'click')
                echo = key == 'echo'
                t = np.arange(round(rate * (0.64 if echo else 0.26))) / rate
                phase = 2 * np.pi * (147 if echo else 370) * t
                signal = np.sin(phase) + .53 * np.sin(phase * 2.39) + .27 * np.sin(phase * 5.12)
                signal *= (1 - np.exp(-1500*t)) * np.exp(-(9 if echo else 24)*t)
                if echo:
                    delay = round(.105 * rate)
                    signal[delay:] += .44 * signal[:-delay].copy()
                pcm = (signal * 14600).astype(np.int16)
                if channels > 1:
                    pcm = np.repeat(pcm[:, None], channels, axis=1)
                sound = pygame.mixer.Sound(buffer=pcm.tobytes())
            else:
                voice = INTRO_VOICE_DIR / (key + '.wav')
                if not voice.is_file():
                    return None
                # Scope the file handle even when SDL rejects a malformed take.
                with voice.open('rb') as stream:
                    sound = pygame.mixer.Sound(file=stream)
            if key == '05_fake_ben' and pygame.mixer.get_init()[1] == -16:
                # The recording stays untouched. Slight saturation and two
                # non-harmonic delays give the imposter a metallic double.
                import numpy as np
                samples = pygame.sndarray.array(sound).astype(np.float32) / 32768
                result = np.tanh(samples * 1.25)
                for delay, level in ((.019, .20), (.057, -.12)):
                    n = round(pygame.mixer.get_init()[0] * delay)
                    result[n:] += level * samples[:-n]
                sound = pygame.sndarray.make_sound((result * 22000).astype('<i2'))
            self._intro_sounds[key] = sound
            return sound
        except (pygame.error, OSError, ImportError, ValueError):
            return None

    def start_intro(self) -> None:
        self.stop_intro()
        self._intro_time = -1.0
        self._refresh_bgm_volume()
        self.update_intro(0.0)

    def update_intro(self, elapsed: float) -> None:
        """One pass only. Skip stale cues on a long frame instead of replaying a burst."""
        prev = self._intro_time
        if prev is None or elapsed <= prev:
            return
        self._intro_time = elapsed
        if not self.mixer_ok or not pygame.mixer.get_init() or (not self._effective_sfx() and not self._effective_voice()):
            return
        for when, idx in KnockLampCue.BEATS:
            if prev < when <= elapsed < when + .38:
                if idx == 4:
                    self.play_event('knock_mystery')
                elif self._effective_sfx():
                    sound = self._intro_sound('glass')
                    if sound:
                        self._route(1, sound, 1.)
        for when, key, _, _ in INTRO_LINES:
            if prev < when <= elapsed < when + .45:
                self.play_voice(key)

    def stop_intro(self) -> None:
        if self._intro_time is None:
            return
        self._intro_time = None
        if self.mixer_ok and pygame.mixer.get_init():
            for idx in (1, 2):
                pygame.mixer.Channel(idx).stop()
        self._refresh_bgm_volume()

    def update_knock_cue(self, dt: float, *, play_audio: bool = True) -> KnockState:
        triggered = self.knock_cue.update(dt)
        if triggered is not None and play_audio:
            if triggered == 4:
                self.play_event("knock_mystery", .85)
            else:
                self.play_sfx("glass", 0.62)
        return self.knock_cue.state


__all__ = [
    "AUDIO_DIR",
    "BGM_TRACKS",
    "CHAPTER_BGM",
    "KnockState",
    "KnockLampCue",
    "AudioManager",
]
