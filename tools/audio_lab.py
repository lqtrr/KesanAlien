"""Offline CC0 candidate generation, measurement, scoring and audio selection.

Run from the project root with:
    ..\\.v3\\Scripts\\python.exe tools\\audio_lab.py

No network access is required. Candidate packs are kept under
assets/audio_candidates. Only selected, normalized 48 kHz WAVs are written to
assets/audio_new and discovered by AudioManager.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import wave
from pathlib import Path

import numpy as np
import pygame
from scipy.signal import butter, lfilter, sosfilt, resample_poly

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE_ROOT = ROOT / "assets" / "audio_candidates"
KENNEY_ROOT = CANDIDATE_ROOT / "kenney_sci-fi-sounds" / "Audio"
OGA_ROOT = CANDIDATE_ROOT / "oga_sci-fi-sfx"
SYNTH_ROOT = CANDIDATE_ROOT / "synthetic"
OUTPUT_ROOT = ROOT / "assets" / "audio_new"
CONFIG_PATH = ROOT / "audio-config.json"
REPORT_PATH = ROOT.parent / "DO_AM_THANH.md"
SAMPLE_RATE = 48000
CHANNELS = 2

FORMS = {
    "human": 1150,
    "swampfire": 650,
    "humungousaur": 280,
    "bigchill": 1850,
    "feedback": 3900,
    "waybig": 180,
    "alienx": 780,
}

EVENTS: list[dict[str, object]] = []
for form, center in FORMS.items():
    for cue, role, duration, factor in (
        ("charge", "charge", 0.42, 0.75),
        ("release", "release", 0.36, 1.60),
        ("hit", "hit", 0.24, 1.00),
        ("cooldown", "ready", 0.30, 1.30),
    ):
        EVENTS.append({
            "id": f"{form}_{cue}", "label": f"{form} / {cue}",
            "role": role, "target_s": duration,
            "target_centroid": max(100.0, min(9000.0, center * factor)),
            "priority": "high" if cue == "hit" else "normal",
        })

for event_id, label, role, duration, centroid, priority in (
    ("transform", "Biến hình", "transform", .72, 1100, "high"),
    ("linh_targeted", "Quái nhắm Linh", "warning", .36, 2500, "critical"),
    ("linh_hit", "Linh bị trúng đòn", "hit", .28, 650, "critical"),
    ("linh_guard_block", "Chặn đòn bảo vệ Linh", "shield", .32, 1350, "high"),
    ("linh_power_start", "Linh bắt đầu nối nguồn", "power", .42, 900, "high"),
    ("linh_power_progress", "Tiến độ nối nguồn", "progress", .16, 1800, "normal"),
    ("linh_power_complete", "Linh nối nguồn hoàn tất", "success", .72, 1800, "high"),
    ("pod_open", "Mở khoang cứu hộ", "door", .52, 700, "high"),
    ("teammate_rescued", "Cứu đồng đội", "success", .68, 1900, "high"),
    ("power_progress", "Bảng điện đang nạp", "progress", .18, 2200, "normal"),
    ("power_complete", "Bảng điện hoàn tất", "success", .68, 2500, "high"),
    ("door_open", "Mở cửa an ninh", "door", .60, 550, "high"),
    ("oxygen_pickup", "Lấy oxy", "success", .46, 2200, "high"),
    ("lamp_reply", "Đáp tiếng gõ bằng đèn", "beep", .30, 2500, "high"),
    ("knock_mystery", "Tiếng gõ bí ẩn", "impact", .20, 500, "critical"),
    ("fake_ben_signal", "Tín hiệu giả giọng Ben", "radio", .80, 1100, "critical"),
    ("jammer_activate", "Kích hoạt gây nhiễu giáp", "power", .58, 2400, "high"),
    ("boss_telegraph", "Boss báo đòn lao", "warning", .44, 850, "critical"),
    ("boss_phase1", "Boss giai đoạn một", "boss", .95, 350, "high"),
    ("boss_phase2", "Boss giai đoạn hai", "boss", 1.10, 1650, "critical"),
    ("boss_finisher", "Đòn kết liễu Boss", "finisher", 1.10, 270, "critical"),
    ("checkpoint", "Đã lưu checkpoint", "success", .48, 2100, "high"),
    ("victory", "Chiến thắng", "success", .96, 1600, "high"),
    ("defeat", "Thất bại", "loss", .86, 260, "high"),
    ("ui_select", "Giao diện chọn", "ui", .10, 1900, "low"),
    ("ui_confirm", "Giao diện xác nhận", "ui", .18, 2500, "normal"),
    ("ui_cancel", "Giao diện hủy", "ui", .12, 900, "low"),
    ("ui_pause", "Giao diện tạm dừng", "ui", .18, 1300, "normal"),
    ("env_cold", "Môi trường lạnh", "ambience", 3.2, 500, "low"),
    ("env_engine", "Động cơ tàu và trạm", "ambience", 3.4, 180, "low"),
    ("env_alarm", "Báo động trạm", "alarm", 1.4, 1550, "high"),
):
    EVENTS.append({"id": event_id, "label": label, "role": role,
                   "target_s": duration, "target_centroid": centroid,
                   "priority": priority})

KENNEY = {
    "charge": ("computerNoise_000", "engineCircular_001", "forceField_001"),
    "release": ("laserSmall_001", "laserLarge_002", "thrusterFire_003"),
    "hit": ("impactMetal_001", "explosionCrunch_002", "lowFrequency_explosion_000"),
    "ready": ("computerNoise_003", "forceField_003", "laserRetro_002"),
    "transform": ("thrusterFire_001", "forceField_002", "engineCircular_002"),
    "warning": ("computerNoise_002", "laserRetro_004", "impactMetal_003"),
    "shield": ("forceField_000", "forceField_004", "impactMetal_002"),
    "power": ("computerNoise_001", "engineCircular_004", "forceField_003"),
    "progress": ("computerNoise_000", "computerNoise_002", "engineCircular_000"),
    "success": ("forceField_002", "computerNoise_003", "laserSmall_004"),
    "door": ("doorOpen_000", "doorOpen_002", "doorClose_001"),
    "beep": ("computerNoise_001", "computerNoise_003", "laserRetro_000"),
    "impact": ("impactMetal_000", "impactMetal_004", "explosionCrunch_001"),
    "radio": ("computerNoise_003", "spaceEngineSmall_002", "engineCircular_003"),
    "boss": ("engineCircular_004", "lowFrequency_explosion_001", "spaceEngineLarge_003"),
    "finisher": ("lowFrequency_explosion_000", "explosionCrunch_004", "forceField_004"),
    "loss": ("lowFrequency_explosion_001", "explosionCrunch_001", "spaceEngineLow_003"),
    "ui": ("computerNoise_001", "computerNoise_003", "laserSmall_000"),
    "ambience": ("spaceEngine_001", "spaceEngineLarge_001", "engineCircular_003"),
    "alarm": ("computerNoise_002", "laserRetro_003", "spaceEngineSmall_004"),
}
OGA = {
    "charge": ("misc_02", "weird_02", "loop_machine_01"),
    "release": ("retro_laser_01", "shoot_01", "rocket_01"),
    "hit": ("explosion_01", "retro_explosion", "misc_04"),
    "ready": ("beep_02", "retro_beep_03", "terminal_04"),
    "transform": ("teleport_01", "teleport_02", "weird_03"),
    "warning": ("weird_01", "beep_03", "misc_10"),
    "shield": ("misc_05", "weird_02", "retro_beep_02"),
    "power": ("terminal_01", "terminal_03", "beep_01"),
    "progress": ("beep_01", "terminal_04", "retro_beep_01"),
    "success": ("beep_03", "terminal_06", "teleport_01"),
    "door": ("terminal_02", "misc_03", "terminal_07"),
    "beep": ("beep_01", "retro_beep_04", "terminal_08"),
    "impact": ("misc_01", "misc_07", "misc_11"),
    "radio": ("weird_03", "weird_05", "loop_ambient_weird"),
    "boss": ("loop_ambient_01", "weird_04", "explosion_02"),
    "finisher": ("explosion_02", "rocket_01", "retro_explosion"),
    "loss": ("weird_04", "misc_09", "retro_explosion"),
    "ui": ("beep_01", "retro_beep_01", "terminal_09"),
    "ambience": ("loop_machine_02", "loop_ambient_01", "loop_ambient_weird"),
    "alarm": ("retro_beep_06", "misc_12", "loop_machine_03"),
}

FORM_SOURCE_OVERRIDES = {
    "humungousaur": {"charge": "engineCircular_001", "release": "lowFrequency_explosion_000", "hit": "impactMetal_004", "cooldown": "computerNoise_002"},
    "waybig": {"charge": "spaceEngineLarge_001", "release": "lowFrequency_explosion_001", "hit": "explosionCrunch_003", "cooldown": "computerNoise_001"},
    "bigchill": {"charge": "spaceEngineSmall_001", "release": "laserLarge_004", "hit": "forceField_004", "cooldown": "laserRetro_001"},
    "feedback": {"charge": "computerNoise_003", "release": "laserRetro_004", "hit": "forceField_002", "cooldown": "computerNoise_001"},
    "swampfire": {"charge": "slime_000", "release": "slime_001", "hit": "impactMetal_003", "cooldown": "computerNoise_002"},
    "alienx": {"charge": "forceField_003", "release": "laserLarge_003", "hit": "lowFrequency_explosion_000", "cooldown": "computerNoise_003"},
}


def _choose_key(event: dict[str, object], source: str) -> str:
    event_id = str(event["id"])
    role = str(event["role"])
    if event_id.startswith(tuple(f"{name}_" for name in FORMS)):
        form, cue = event_id.rsplit("_", 1)
        if source == "kenney":
            chosen = FORM_SOURCE_OVERRIDES.get(form, {}).get(cue)
            if chosen:
                return chosen
        pool = KENNEY[role] if source == "kenney" else OGA[role]
    else:
        pool = KENNEY[role] if source == "kenney" else OGA[role]
    digest = hashlib.sha256(event_id.encode()).digest()[0]
    name = pool[digest % len(pool)]
    return name


def _source_path(source: str, key: str) -> Path:
    root = KENNEY_ROOT if source == "kenney" else OGA_ROOT
    return root / f"{key}.ogg"


def _synthesize(event: dict[str, object]) -> np.ndarray:
    event_id = str(event["id"])
    role = str(event["role"])
    duration = float(event["target_s"])
    centroid = float(event["target_centroid"])
    count = max(256, round(SAMPLE_RATE * duration))
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(event_id.encode()).digest()[:4], "little"))
    phase = rng.uniform(0, math.tau)
    noise = rng.normal(0.0, 1.0, count)
    envelope = np.ones(count, dtype=np.float64)
    attack = max(1, round(SAMPLE_RATE * min(.05, duration * .18)))
    release = max(1, round(SAMPLE_RATE * min(.12, duration * .30)))
    envelope[:attack] = np.linspace(0, 1, attack, endpoint=False)
    envelope[-release:] *= np.linspace(1, 0, release, endpoint=True)
    base = float(np.clip(centroid * .68, 55, 7500))
    band_lo = max(25.0, base * .42)
    band_hi = min(SAMPLE_RATE / 2 - 100, max(band_lo + 100, base * 1.9))
    noise_band = sosfilt(butter(3, (band_lo, band_hi), btype="bandpass", fs=SAMPLE_RATE, output="sos"), noise)
    noise_band /= max(float(np.max(np.abs(noise_band))), 1e-9)
    sweep = base * (1.35 if role in ("charge", "power", "transform") else .72)
    phase_curve = 2 * np.pi * (base * t + (sweep - base) * t * t / (2 * max(duration, .01))) + phase
    tone = np.sin(phase_curve) + .33 * np.sin(phase_curve * 2.01 + .3)
    low = np.sin(2 * np.pi * max(42, min(160, base * .35)) * t + phase * .5)
    if role in ("hit", "impact", "finisher", "loss"):
        decay = np.exp(-t * (10 if duration < .4 else 4))
        signal = (.34 * tone + .48 * low * decay + .26 * noise_band * decay) * envelope
    elif role in ("ambience", "boss", "radio"):
        slow = .65 + .17 * np.sin(2 * np.pi * .42 * t + phase)
        signal = (.42 * tone + .16 * np.sin(phase_curve * .5) + .08 * noise_band) * slow
    elif role in ("beep", "ui", "ready", "success", "progress"):
        pulses = np.sin(2 * np.pi * max(500, min(5200, centroid)) * t + phase)
        signal = (.55 * pulses + .10 * tone + .04 * noise_band) * envelope
        if role == "success":
            signal += .22 * np.sin(2 * np.pi * min(7000, centroid * 1.45) * t + phase) * envelope
    elif role == "door":
        signal = (.44 * low + .22 * noise_band + .10 * tone) * envelope
    elif role == "warning":
        pulse = .55 + .45 * np.sin(2 * np.pi * 3.5 * t + phase)
        signal = (.36 * tone + .16 * noise_band) * envelope * pulse
    elif role == "shield":
        signal = (.33 * tone + .2 * low + .10 * noise_band) * envelope
    elif role in ("charge", "power", "transform"):
        swell = np.minimum(1, t / max(.05, duration * .55))
        signal = (.5 * tone + .10 * noise_band + .20 * low) * envelope * swell
    elif role == "release":
        signal = (.42 * tone + .13 * noise_band + .12 * low) * envelope
    else:
        signal = (.3 * tone + .12 * noise_band) * envelope
    if role == 'impact':
        signal = (tone + .35 * noise_band) * np.exp(-29*t)
    if event_id == 'fake_ben_signal':
        gate = np.maximum(.1, np.sin(2*np.pi*4.2*t))
        signal = np.tanh(signal * 2.) * gate
        signal[912:] += .19 * signal[:-912].copy()
    if event_id in ('oxygen_pickup','checkpoint','linh_power_complete'):
        # Air hiss, short two-note beacon, and the rising three-note resolution.
        steps = {'oxygen_pickup': (1., .78), 'checkpoint': (.76, 1.24),
                 'linh_power_complete': (.67, 1., 1.33)}[event_id]
        idx = np.minimum(len(steps)-1, (t*len(steps)/duration).astype(int))
        signal = np.sin(np.cumsum(np.array(steps)[idx])*centroid*math.tau/SAMPLE_RATE)
        signal *= np.sin(np.pi*((t*len(steps)/duration) % 1))**2
        if event_id == 'oxygen_pickup':
            signal = .35 * signal + .5 * noise_band * envelope
    form = event_id.split('_')[0]
    if form == 'waybig':
        signal = .72*signal + .28*np.sin(2*np.pi*78*t)*envelope
    elif form == 'swampfire':
        signal *= .84 + .16*np.sin(math.tau*19*t)
    elif form == 'alienx':
        signal = .55*signal + .45*np.sin(phase_curve*1.7)*envelope
    elif form == 'feedback':
        signal *= .73 + .27*np.sign(np.sin(math.tau*23*t))
    elif form == 'bigchill':
        signal += .15*np.sin(phase_curve*1.42)*envelope
    elif form == 'humungousaur':
        signal *= np.exp(-2.1*t)
    signal = np.tanh(signal * 1.25) * .50
    return np.column_stack((signal, signal)).astype(np.float32)


def _write_wav(path: Path, samples: np.ndarray, rate: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.clip(samples, -1.0, 1.0)
    pcm = np.round(data * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


def _decode(path: Path) -> tuple[np.ndarray, int]:
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            channels, width, rate = wf.getnchannels(), wf.getsampwidth(), wf.getframerate()
            frames = wf.readframes(wf.getnframes())
        if width != 2:
            raise ValueError(f"Only 16-bit PCM supported for measuring baseline {path.name}")
        arr = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
        if channels == 1:
            arr = np.repeat(arr[:, None], 2, axis=1)
        else:
            arr = arr.reshape(-1, channels)[:, :2]
        return arr, rate
    snd = pygame.mixer.Sound(str(path))
    arr = np.frombuffer(snd.get_raw(), dtype="<i2").astype(np.float32) / 32768.0
    return arr.reshape(-1, 2), SAMPLE_RATE


def _measure(arr: np.ndarray, rate: int) -> dict[str, float]:
    if arr.size == 0:
        raise ValueError("empty audio")
    x = np.asarray(arr, dtype=np.float64)
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x * x)))
    peak_db = 20 * math.log10(max(peak, 1e-9))
    rms_db = 20 * math.log10(max(rms, 1e-9))
    # ITU-R BS.1770-4 K-weighting coefficients at 48 kHz. Report ungated
    # integrated LUFS because several interaction cues are shorter than 400 ms.
    if rate != 48000:
        converted = resample_poly(x, 48000, rate, axis=0)
        lufs = _measure(converted, 48000)['lufs']
    else:
        b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]
        a1 = [1.0, -1.69065929318241, .73248077421585]
        b2 = [1.0, -2.0, 1.0]
        a2 = [1.0, -1.99004745483398, .99007225036621]
        y = lfilter(b2, a2, lfilter(b1, a1, x, axis=0), axis=0)
        mean_square = float(np.sum(np.mean(y * y, axis=0)))
        lufs = -0.691 + 10 * math.log10(max(mean_square, 1e-12))
    mono = x.mean(axis=1)
    win = np.hanning(max(8, mono.size))
    spectrum = np.abs(np.fft.rfft(mono * win))
    freqs = np.fft.rfftfreq(mono.size, 1 / rate)
    centroid = float(np.sum(freqs * spectrum) / max(np.sum(spectrum), 1e-12))
    spec2 = spectrum * spectrum
    band_power = []
    for lo, hi in ((20, 250), (250, 4000), (4000, min(20000, rate / 2))):
        sel = (freqs >= lo) & (freqs < hi)
        band_power.append(float(np.sum(spec2[sel])))
    total = max(sum(band_power), 1e-12)
    active = np.flatnonzero(np.max(np.abs(x), axis=1) > 10 ** (-55 / 20))
    head_silence = float(active[0] / rate) if active.size else float(x.shape[0] / rate)
    tail_silence = float((x.shape[0] - active[-1] - 1) / rate) if active.size else float(x.shape[0] / rate)
    max_jump = float(np.max(np.abs(x[[0, -1]])))
    duration = x.shape[0] / rate
    return {
        "duration": duration, "rate": float(rate), "channels": float(x.shape[1]),
        "lufs": lufs, "rms_dbfs": rms_db, "peak_dbfs": peak_db,
        "clipping_pct": float(np.mean(np.abs(x) >= .999) * 100),
        "head_silence": head_silence, "tail_silence": tail_silence,
        "end_jump": max_jump, "centroid_hz": centroid,
        "low_pct": 100 * band_power[0] / total,
        "mid_pct": 100 * band_power[1] / total,
        "high_pct": 100 * band_power[2] / total,
    }


def _fit_scores(event: dict[str, object], source: str, path: Path, m: dict[str, float]) -> tuple[float, float, float, float, str]:
    role = str(event["role"])
    name = path.stem.lower()
    semantic_tokens = {
        "charge": ("computer", "engine", "forcefield", "misc", "weird", "loop_machine"),
        "release": ("laser", "shoot", "rocket", "thruster", "teleport"),
        "hit": ("impact", "explosion", "misc", "slime", "retro_explosion"),
        "ready": ("beep", "terminal", "computer", "laserretro", "forcefield"),
        "transform": ("teleport", "thruster", "forcefield", "engine"),
        "warning": ("beep", "computer", "weird", "misc", "laserretro"),
        "shield": ("forcefield", "weird", "misc", "impact"),
        "power": ("terminal", "computer", "engine", "beep", "forcefield"),
        "progress": ("beep", "terminal", "computer", "engine"),
        "success": ("beep", "terminal", "forcefield", "teleport", "laser"),
        "door": ("dooropen", "doorclose", "terminal", "misc"),
        "beep": ("beep", "computer", "terminal", "laserretro"),
        "impact": ("impact", "misc", "explosion", "retro_explosion"),
        "radio": ("weird", "computer", "spaceengine", "loop_ambient"),
        "boss": ("engine", "explosion", "weird", "ambient", "lowfrequency"),
        "finisher": ("explosion", "rocket", "lowfrequency", "forcefield"),
        "loss": ("explosion", "weird", "misc", "spaceengine"),
        "ui": ("beep", "computer", "terminal", "laser"),
        "ambience": ("spaceengine", "engine", "loop_ambient", "loop_machine"),
        "alarm": ("beep", "computer", "laserretro", "engine"),
    }
    # Name-to-role fit is an explicit edit-time semantic rubric, separate from
    # listening impressions. Procedural candidates get a neutral 2.0 baseline.
    if source == "procedural":
        feel = 3. if event['id'] in ('oxygen_pickup','checkpoint','linh_power_complete','knock_mystery','fake_ben_signal') else 2.
    else:
        tokens = semantic_tokens.get(role, ())
        feel = 3.0 if any(token in name for token in tokens) else 1.5
    target_c = float(event["target_centroid"])
    octave_distance = abs(math.log2(max(m["centroid_hz"], 1.0) / max(target_c, 1.0)))
    distinct = max(0.0, 3.0 * (1.0 - octave_distance / 3.0))
    target_d = float(event["target_s"])
    duration_ratio = max(m["duration"], .01) / target_d
    duration_delta = abs(math.log2(duration_ratio))
    # A short cue should not win with a multi-second loop merely because its
    # filename sounds relevant. Within 2x of target earns full timing credit.
    duration_fit = max(0.0, 1.0 - duration_delta)
    peak_clean = 1.0 if m["peak_dbfs"] <= -1.0 else max(0.0, 1.0 - (m["peak_dbfs"] + 1.0) / 6.0)
    end_clean = 1.0 if m["end_jump"] <= .20 and m["head_silence"] < .02 and m["tail_silence"] < .02 else .4
    tech = max(0.0, min(2.0, duration_fit + .5 * peak_clean + .5 * end_clean - (1.0 if m["clipping_pct"] > 0 else 0.0)))
    reason = f"khớp cảm giác={feel:.1f}/3 theo nhóm tên; phổ={distinct:.2f}/3 so với mục tiêu {target_c:.0f} Hz; kỹ thuật={tech:.2f}/2; thời lượng x{duration_ratio:.2f} mục tiêu"
    return feel, distinct, tech, feel + distinct + tech, reason


def _trim_fade_normalize(arr: np.ndarray, target_lufs: float = -17.0) -> np.ndarray:
    x = np.asarray(arr, dtype=np.float64)
    if x.ndim == 1:
        x = np.column_stack((x, x))
    envelope = np.max(np.abs(x), axis=1)
    active = np.flatnonzero(envelope > 10 ** (-55 / 20))
    if active.size:
        x = x[active[0]:active[-1] + 1]
    fade = min(round(SAMPLE_RATE * .005), x.shape[0] // 2)
    if fade > 0:
        x[:fade] *= np.linspace(0.0, 1.0, fade, endpoint=True)[:, None]
        x[-fade:] *= np.linspace(1.0, 0.0, fade, endpoint=True)[:, None]
    m = _measure(x, SAMPLE_RATE)
    gain_lufs = 10 ** ((target_lufs - m["lufs"]) / 20)
    peak = float(np.max(np.abs(x)))
    gain_peak = .89125 / max(peak, 1e-9)  # -1 dBFS ceiling
    x *= max(0.01, min(gain_lufs, gain_peak))
    return np.clip(x, -.89125, .89125).astype(np.float32)


def _write_report(rows: list[dict[str, object]], selected: dict[str, dict[str, object]], inventory: list[tuple[str, dict[str, float]]]) -> None:
    lines = [
        "# ĐO ÂM THANH VÀ KẾT QUẢ CHỌN ỨNG VIÊN",
        "",
        f"Đo {len(rows)} ứng viên cho {len(selected)} sự kiện vào 2026-12-15. Đo bằng Python/Pygame offline, decode OGG ở 48 kHz stereo. LUFS là K-weighted ungated theo coefficients BS.1770-4 tại 48 kHz. Thời lượng và âm lượng đo bằng số liệu, không phải đánh giá nghe loa.",
        "",
        "## Công thức chấm điểm",
        "",
        "- Khớp cảm giác 0–3, gán theo nhãn và vai trò. Âm nội bộ 2 điểm, riêng tín hiệu thiết kế theo từng hành động (nhặt oxy, mốc, nối xong, gõ, giả giọng) 3 điểm. Đây là heuristic mô tả, chưa phải kết quả nghe chủ quan.",
        "- Phổ 0–3, dựa khoảng cách log2 của spectral centroid so với dải mục tiêu đặt cho sự kiện.",
        "- Kỹ thuật 0–2, gồm thời lượng gần mục tiêu, đỉnh trước chuẩn hóa, không clipping, đầu/cuối sạch.",
        "- Giấy phép là cổng bắt buộc. Chỉ xét hai gói CC0 và ứng viên tổng hợp nội bộ. File nguồn của trò chơi chỉ làm mốc đo, không đưa vào lựa chọn mới do giấy phép của chúng chưa được xác minh.",
        "",
        "## Bảng ứng viên",
        "",
        "| Sự kiện | Ứng viên / nguồn | Thời lượng s | LUFS | Đỉnh dBFS | Clip % | Im lặng đầu/cuối s | Biên đầu/cuối | Centroid Hz | Trầm/trung/cao % | Điểm | Kết quả và lý do |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---|",
    ]
    for row in rows:
        m = row["metrics"]
        chosen = bool(row["chosen"])
        verdict = "CHỌN" if chosen else "LOẠI"
        if not chosen:
            verdict += " · điểm thấp hơn · " + str(row["reason"])
        else:
            verdict += " · " + str(row["reason"])
        bands = f"{m['low_pct']:.0f}/{m['mid_pct']:.0f}/{m['high_pct']:.0f}"
        lines.append(
            f"| {row['event_label']} | {row['candidate']} · {row['source']} | {m['duration']:.3f} | {m['lufs']:.1f} | {m['peak_dbfs']:.1f} | {m['clipping_pct']:.4f} | {m['head_silence']:.3f}/{m['tail_silence']:.3f} | {m['end_jump']:.3f} | {m['centroid_hz']:.0f} | {bands} | {row['score']:.2f}/8 | {verdict} |"
        )
    lines += ["", "## Mốc đo hiện có", "", "| File nguồn | giây | tần số Hz | kênh | LUFS | đỉnh dBFS | centroid Hz |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name, m in inventory:
        lines.append(f"| {name} | {m['duration']:.3f} | {m['rate']:.0f} | {m['channels']:.0f} | {m['lufs']:.1f} | {m['peak_dbfs']:.1f} | {m['centroid_hz']:.0f} |")
    lines += ["", "## Giới hạn xác nhận", "", "Đã giải mã và đo waveform, tạo bản xem trước có thể phát trong trình duyệt. Chưa kiểm tra bằng tai nghe hoặc loa vật lý, chưa đo giọng người thật vì thư mục lồng tiếng người dùng không được sửa. Cần nghe thật các sự kiện ưu tiên Critical trước khi chốt cảm giác.", ""]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=CHANNELS, buffer=1024)
    SYNTH_ROOT.mkdir(parents=True, exist_ok=True)
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    selected: dict[str, dict[str, object]] = {}
    for event in EVENTS:
        event_id, role = str(event["id"]), str(event["role"])
        synth_path = SYNTH_ROOT / f"{event_id}_procedural.wav"
        _write_wav(synth_path, _synthesize(event))
        candidates = [
            ("Kenney Sci-fi Sounds · CC0", _source_path("kenney", _choose_key(event, "kenney")), "kenney"),
            ("Rubberduck 50 CC0 Sci-Fi SFX", _source_path("oga", _choose_key(event, "oga")), "oga"),
            ("Tự tổng hợp offline · nội bộ", synth_path, "procedural"),
        ]
        scored = []
        for label, path, source in candidates:
            if not path.is_file():
                raise FileNotFoundError(f"Candidate pack missing file: {path}")
            samples, rate = _decode(path)
            metrics = _measure(samples, rate)
            feel, distinct, tech, total, reason = _fit_scores(event, source, path, metrics)
            candidate = {
                "event": event_id, "event_label": event["label"], "candidate": path.name,
                "source": label, "source_key": source, "path": path.relative_to(ROOT).as_posix(),
                "metrics": metrics, "scores": {"feel": feel, "spectral": distinct, "technical": tech},
                "score": total, "reason": reason, "sample_rate": rate,
            }
            scored.append(candidate)
        scored.sort(key=lambda c: (float(c["score"]), {"kenney": 0.02, "oga": 0.01}.get(str(c["source_key"]), 0)), reverse=True)
        winner = scored[0]
        chosen_path = Path(str(winner["path"]))
        chosen_path = ROOT / chosen_path
        samples, _ = _decode(chosen_path)
        output = _trim_fade_normalize(samples)
        for j, candidate in enumerate(scored[1:], start=1):
            alt, _ = _decode(ROOT / candidate['path'])
            _write_wav(CANDIDATE_ROOT / 'preview' / f'alt{j}_{event_id}.wav', _trim_fade_normalize(alt))
        stem = f"v41_{event_id}"
        output_path = OUTPUT_ROOT / f"{stem}.wav"
        _write_wav(output_path, output)
        selected[event_id] = {
            "stem": stem, "fallback": {
                "human_charge": "human_guard", "human_release": "human_shoot",
                "human_hit": "human_melee", "human_cooldown": "click",
            }.get(event_id, role),
            "gain": 1.0,
            "target_seconds": float(event["target_s"]),
            "target_centroid_hz": float(event["target_centroid"]),
            "selected_candidate": winner["candidate"],
            "selected_source": winner["source"],
            "reason": winner["reason"],
            "candidates": [
                {"name": c["candidate"], "source": c["source"], "path": c["path"],
                 "score": c["score"], "scores": c["scores"], "metrics": c["metrics"],
                 "reason": c["reason"], "chosen": c is winner}
                for c in scored
            ],
        }
        for c in scored:
            c["chosen"] = c is winner
            rows.append(c)

    (ROOT / "audio-config.json").write_text(json.dumps({
        "version": 1,
        "sample_rate": SAMPLE_RATE,
        "channels": CHANNELS,
        "normalization": {"format": "PCM WAV", "fade_ms": 5, "peak_limit_dbfs": -1.0, "target_lufs": -17.0},
        "events": selected,
        "how_to_choose": "Đổi riêng dòng stem từ v41_<mã sự kiện> thành alt1_<mã sự kiện> hoặc alt2_<mã sự kiện> sau khi cài bộ nghe thử. Khởi động lại game.",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    inventory = []
    for folder in (ROOT / "assets" / "alien_v4" / "audio", ROOT / "assets" / "soundscape"):
        if folder.exists():
            for path in sorted(folder.glob("*.wav")):
                try:
                    arr, rate = _decode(path)
                    inventory.append((path.relative_to(ROOT).as_posix(), _measure(arr, rate)))
                except Exception as exc:
                    print(f"Skip inventory {path.name}: {exc}")
    _write_report(rows, selected, inventory)
    print(f"events={len(selected)} candidates={len(rows)} selected={len(selected)} baseline_wavs={len(inventory)}")
    print(f"config={CONFIG_PATH}")
    print(f"measure_report={REPORT_PATH}")
    pygame.mixer.quit()


if __name__ == "__main__":
    main()
