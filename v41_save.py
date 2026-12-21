"""Ke San Alien V4.1 - Atomic Savegame, Settings, Migration & Practice Isolation.

Owned by Team G (G5-01, G5-02, G5-03).
"""
from __future__ import annotations

import copy
from contextlib import contextmanager
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    from .story_v41 import CREW, PODS, Story
except ImportError:
    from story_v41 import CREW, PODS, Story

SCHEMA_VERSION = "4.1"
DEFAULT_SAVE_PATH = Path(__file__).resolve().parent / "save_v41.json"
VALID_FORMS = (
    "human",
    "swampfire",
    "humungousaur",
    "bigchill",
    "feedback",
    "waybig",
    "alienx",
)
VALID_CONTROL_MODES = ("auto", "webcam", "mouse", "keyboard")
CHAPTER_CHECKPOINTS = (120.0, 2420.0, 4420.0, 4480.0, 4480.0)
LINH_POD_X = 990.0
LINH_SAFE_X = 1200.0


def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    if f != f:  # NaN
        return default
    return max(lo, min(hi, f))


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        i = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, i))


def default_settings() -> dict[str, Any]:
    return {
        "master_vol": 0.85,
        "bgm_vol": 0.70,
        "sfx_vol": 0.90,
        "voice_vol": 0.95,
        "ui_vol": 0.80,
        "sound_enabled": True,
        "gesture_hints": True,
        "sound_captions": True,
        "thought_mode": "all",
        "thought_size": "normal",
        "reduced_flash": False,
        "reduced_shake": False,
        "control_mode": "auto",
        "auto_aim": True,
        "camera_preview": True,
        "camera_id": 0,
        "difficulty": "normal",
        "yolo_enabled": False,
        "debug_collision": False,
    }


def default_player_snapshot() -> dict[str, Any]:
    return {
        "hp": 100.0,
        "energy": 0.0,
        "form": "human",
        "form_t": 0.0,
        "charge": 0.0,
        "mask_t": 0.0,
    }


def default_campaign() -> dict[str, Any]:
    return {
        "has_checkpoint": False,
        "defend_linh": False,
        "elapsed_s": 0.0,
        "chapter": 0,
        "extension_step": 0,
        "checkpoint_x": CHAPTER_CHECKPOINTS[0],
        "furthest_x": CHAPTER_CHECKPOINTS[0],
        "boss_phase": 0,
        "boss_hp": 0.0,
        "player": default_player_snapshot(),
        "story": Story().snapshot(),
        "defeated_enemies": [],
        "respawn_timers": {},
        "kills": 0,
        "score": 0,
        "claimed_rewards": [],
        "updated_at": 0.0,
    }


def default_records() -> dict[str, Any]:
    return {
        "best_score": 0,
        "fastest_clear_s": None,
        "best_crew_saved": 0,
        "total_kills": 0,
        "runs_completed": 0,
    }


def default_save_data() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "settings": default_settings(),
        "campaign": default_campaign(),
        "unlocked_chapters": [0],
        "best_records": default_records(),
        "completed_endings": [],
    }


def _sanitize_settings(raw: Any) -> dict[str, Any]:
    out = default_settings()
    if not isinstance(raw, dict):
        return out
    out["master_vol"] = _clamp_float(raw.get("master_vol"), 0.0, 1.0, out["master_vol"])
    out["bgm_vol"] = _clamp_float(raw.get("bgm_vol"), 0.0, 1.0, out["bgm_vol"])
    out["sfx_vol"] = _clamp_float(raw.get("sfx_vol"), 0.0, 1.0, out["sfx_vol"])
    out["voice_vol"] = _clamp_float(raw.get("voice_vol"), 0.0, 1.0, out["voice_vol"])
    out["ui_vol"] = _clamp_float(raw.get("ui_vol"), 0.0, 1.0, out["ui_vol"])
    if isinstance(raw.get("sound_enabled"), bool):
        out["sound_enabled"] = raw["sound_enabled"]
    mode = str(raw.get("control_mode", out["control_mode"])).lower().strip()
    out["control_mode"] = mode if mode in VALID_CONTROL_MODES else "auto"
    for key, valid in (("thought_mode", ("all", "reduced", "off")),
                       ("thought_size", ("small", "normal", "large"))):
        if raw.get(key) in valid:
            out[key] = raw[key]
    for key in ("auto_aim", "camera_preview", "gesture_hints", "sound_captions",
                "reduced_flash", "reduced_shake"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    if type(raw.get("camera_id")) is int and 0 <= raw["camera_id"] <= 3:
        out["camera_id"] = raw["camera_id"]
    if raw.get("difficulty") in ("easy", "normal", "hard"):
        out["difficulty"] = raw["difficulty"]
    out["yolo_enabled"] = bool(raw.get("yolo_enabled", False))
    out["debug_collision"] = bool(raw.get("debug_collision", False))
    return out


def _sanitize_player(raw: Any) -> dict[str, Any]:
    out = default_player_snapshot()
    if not isinstance(raw, dict):
        return out
    out["hp"] = _clamp_float(raw.get("hp"), 1.0, 100.0, 100.0)
    out["energy"] = _clamp_float(raw.get("energy"), 0.0, 100.0, 0.0)
    form = str(raw.get("form", "human")).lower().strip()
    out["form"] = form if form in VALID_FORMS else "human"
    out["form_t"] = _clamp_float(raw.get("form_t"), 0.0, 60.0, 0.0)
    if out["form"] == "human":
        out["form_t"] = 0.0
    out["charge"] = _clamp_float(raw.get("charge"), 0.0, 100.0, 0.0)
    out["mask_t"] = _clamp_float(raw.get("mask_t"), 0.0, 30.0, 0.0)
    return out


def _sanitize_story(raw: Any) -> dict[str, Any]:
    if isinstance(raw, Story):
        return raw.snapshot()
    if isinstance(raw, dict):
        try:
            # Older snapshots can lack fields introduced after the save was made.
            return Story.from_dict({**Story().snapshot(), **raw}).snapshot()
        except Exception:
            pass
    return Story().snapshot()


def _sanitize_str_list(raw: Any, max_len: int = 512) -> list[str]:
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in raw:
        if isinstance(item, str) and item and len(item) <= 128 and item not in seen:
            seen.add(item)
            out.append(item)
            if len(out) >= max_len:
                break
    return out


def _sanitize_respawn_timers(raw: Any, defeated: list[str]) -> dict[str, float]:
    """Only regular patrols can return. Values are remaining gameplay seconds."""
    if not isinstance(raw, dict):
        return {}
    timers = {}
    for key in defeated:
        kind, _, position = key.partition('@')
        seconds = raw.get(key)
        if (kind in ('walker', 'flyer', 'brute', 'stealth') and position.isascii()
                and position.isdecimal() and type(seconds) in (float, int) and 0 <= seconds <= 30):
            timers[key] = float(seconds)
    return timers


def _sanitize_unlocked_chapters(raw: Any) -> list[int]:
    chapters = {0}
    if isinstance(raw, list):
        for item in raw:
            try:
                c = int(item)
                if 0 <= c < len(CHAPTER_CHECKPOINTS):
                    chapters.add(c)
            except (TypeError, ValueError):
                continue
    return sorted(chapters)


def _sanitize_records(raw: Any) -> dict[str, Any]:
    out = default_records()
    if not isinstance(raw, dict):
        return out
    out["best_score"] = _clamp_int(raw.get("best_score"), 0, 10_000_000, 0)
    fc = raw.get("fastest_clear_s")
    if fc is not None:
        fc_val = _clamp_float(fc, 1.0, 86400.0, -1.0)
        out["fastest_clear_s"] = fc_val if fc_val > 0 else None
    out["best_crew_saved"] = _clamp_int(raw.get("best_crew_saved"), 0, len(CREW), 0)
    out["total_kills"] = _clamp_int(raw.get("total_kills"), 0, 10_000_000, 0)
    out["runs_completed"] = _clamp_int(raw.get("runs_completed"), 0, 1_000_000, 0)
    return out


def _sync_story_rewards(story_dict: dict[str, Any], claimed: list[str]) -> list[str]:
    """Ensure rescued crew or completed signal in story are marked claimed to prevent duplicate rewards."""
    out = list(claimed)
    seen = set(out)
    crew_flags = story_dict.get("crew", [False, False, False])
    for idx, saved in enumerate(crew_flags):
        if saved and idx < len(PODS):
            rid = f"crew:{PODS[idx]}"
            if rid not in seen:
                seen.add(rid)
                out.append(rid)
    if story_dict.get("signal"):
        for rid in ("boss:queen", "campaign:clear"):
            if rid not in seen:
                seen.add(rid)
                out.append(rid)
    return out


def _merge_story_progress(current: dict[str, Any], previous: Any) -> dict[str, Any]:
    """Merge immutable story progress when saving after a deliberate backtrack."""
    if not isinstance(previous, dict):
        return current
    merged = copy.deepcopy(current)
    for key in ("opening", "power", "signal"):
        if merged.get(key) is None:
            merged[key] = previous.get(key)
    for key in ("clue", "gate_open", "ambush", "arena", "heal_used", "block_used"):
        merged[key] = bool(merged.get(key) or previous.get(key))
    prior_crew = previous.get("crew", [])
    current_crew = merged.get("crew", [])
    if isinstance(prior_crew, list) and isinstance(current_crew, list) and len(prior_crew) == len(current_crew):
        merged["crew"] = [bool(a or b) for a, b in zip(current_crew, prior_crew)]
    for key in ("seen", "journal"):
        out: list[Any] = []
        for source in (previous.get(key, []), merged.get(key, [])):
            if isinstance(source, list):
                for item in source:
                    if item not in out:
                        out.append(item)
        merged[key] = out[-128:] if key == 'journal' else out
    if merged.get('return_to') is not None and (merged['arena'] or merged['crew'][merged['return_to']]):
        merged['return_to'] = None
    # A rescue clears the return request, so the current value intentionally wins.
    return merged


def migrate_save_data(raw: Any) -> tuple[dict[str, Any], bool]:
    """Normalize and migrate legacy (v1/v2/v3/v4.0) or partial saves to schema 4.1.

    Returns (normalized_data, was_migrated).
    Raises ValueError if raw is not a dict (so caller can treat as corrupt).
    """
    if not isinstance(raw, dict):
        raise ValueError("Save root must be a JSON object")

    version = str(raw.get("schema_version", raw.get("version", ""))).strip()
    migrated = version != SCHEMA_VERSION
    data = default_save_data()

    # Settings: support both nested "settings" and legacy top-level keys
    settings_src = raw.get("settings") if isinstance(raw.get("settings"), dict) else {}
    merged_settings = dict(settings_src)
    for k in ("master_vol", "bgm_vol", "sfx_vol", "voice_vol", "ui_vol", "sound_enabled", "control_mode", "yolo_enabled", "debug_collision"):
        if k not in merged_settings and k in raw:
            merged_settings[k] = raw[k]
    # Legacy volume key fallback
    if "volume" in raw and "master_vol" not in merged_settings:
        merged_settings["master_vol"] = raw["volume"]
    data["settings"] = _sanitize_settings(merged_settings)

    # Campaign: support v4.1 nested "campaign" or legacy flat fields
    camp_src = raw.get("campaign") if isinstance(raw.get("campaign"), dict) else raw
    camp = default_campaign()
    chapter = _clamp_int(camp_src.get("chapter"), 0, 4, 0)
    camp['extension_step'] = _clamp_int(camp_src.get('extension_step'), 0, 3, 0) if chapter >= 3 else 0
    camp["chapter"] = chapter
    camp["defend_linh"] = camp_src.get("defend_linh") is True
    camp["elapsed_s"] = _clamp_float(camp_src.get("elapsed_s"), 0, 1e8, 0)
    default_cp = CHAPTER_CHECKPOINTS[chapter]
    camp["checkpoint_x"] = _clamp_float(
        camp_src.get("checkpoint_x", camp_src.get("checkpoint")),
        0.0,
        5500.0,
        default_cp,
    )
    camp["boss_phase"] = _clamp_int(camp_src.get("boss_phase"), 0, 2, 0)
    camp["boss_hp"] = _clamp_float(camp_src.get("boss_hp"), 0.0, 100_000.0, 0.0)
    camp["player"] = _sanitize_player(
        camp_src.get("player")
        if isinstance(camp_src.get("player"), dict)
        else {
            "hp": camp_src.get("hp", 100.0),
            "energy": camp_src.get("energy", 0.0),
            "form": camp_src.get("form", "human"),
        }
    )

    # Story snapshot (or legacy crew list migration)
    if "story" in camp_src and isinstance(camp_src["story"], dict):
        camp["story"] = _sanitize_story(camp_src["story"])
    elif isinstance(camp_src.get("crew"), list) and len(camp_src["crew"]) == len(CREW):
        st = Story()
        st.crew = [bool(x) for x in camp_src["crew"]]
        for i, saved in enumerate(st.crew):
            if saved:
                st.seen.append(PODS[i])
        camp["story"] = st.snapshot()
        migrated = True

    story = camp['story']
    camp['defend_linh'] = bool(camp['defend_linh'] and story['crew'][0] and not story['arena'])
    # Old saves had a chapter start even after a rescue. Resolve the station
    # before the lobby draws its label so Continue and the lobby agree.
    x = camp['checkpoint_x']
    if x == CHAPTER_CHECKPOINTS[0]:
        if story['crew'][0]:
            x = LINH_SAFE_X
        elif 'linh' in story['seen']:
            x = LINH_POD_X
    elif x == CHAPTER_CHECKPOINTS[1]:
        if story['gate_open']:
            x = 3240.0
        elif story['crew'][1] or 'minh' in story['seen']:
            x = 2690.0
    elif x == CHAPTER_CHECKPOINTS[2] and story['arena']:
        x = 4640.0
    # A late rescue may temporarily move the retry point to Linh's pod.
    # Older defense saves retained only their chapter as evidence of progress.
    fallback = max(x, default_cp) if camp['defend_linh'] else x
    camp['furthest_x'] = max(x, _clamp_float(camp_src.get('furthest_x'), 0., 5500., fallback))
    camp['checkpoint_x'] = LINH_POD_X if camp['defend_linh'] else camp['furthest_x']
    camp["defeated_enemies"] = _sanitize_str_list(camp_src.get("defeated_enemies", []))
    camp["respawn_timers"] = _sanitize_respawn_timers(camp_src.get("respawn_timers"), camp["defeated_enemies"])
    camp["kills"] = _clamp_int(camp_src.get("kills"), 0, 100_000, len(camp["defeated_enemies"]))
    camp["score"] = _clamp_int(camp_src.get("score"), 0, 10_000_000, 0)
    raw_claimed = _sanitize_str_list(camp_src.get("claimed_rewards", []))
    camp["claimed_rewards"] = _sync_story_rewards(camp["story"], raw_claimed)
    camp["updated_at"] = _clamp_float(camp_src.get("updated_at"), 0.0, 1e12, 0.0)

    if "has_checkpoint" in camp_src:
        camp["has_checkpoint"] = bool(camp_src["has_checkpoint"])
    else:
        camp["has_checkpoint"] = bool(
            chapter > 0 or camp["score"] > 0 or camp["kills"] > 0 or any(camp["story"]["crew"])
        )
    if chapter >= 3:
        # Coordinates in each of the last two rooms are local to that room.
        camp['checkpoint_x'] = camp['furthest_x'] = _clamp_float(x, 4440., 5460., 4480.)
    if chapter >= 3 or not camp["story"].get("arena"):
        camp["boss_phase"] = 0
        camp["boss_hp"] = 0.0
    elif camp["boss_phase"] == 0:
        # A pre-phase-state save that already entered the boss arena resumes at phase one.
        camp["boss_phase"] = 1
    data["campaign"] = camp

    # Unlocked chapters
    unlocked = _sanitize_unlocked_chapters(raw.get("unlocked_chapters"))
    for ch in range(chapter + 1):
        if ch not in unlocked:
            unlocked.append(ch)
    data["unlocked_chapters"] = sorted(set(unlocked))

    # Best records (support legacy high_score / best_score at top level)
    rec_src = raw.get("best_records") if isinstance(raw.get("best_records"), dict) else {}
    merged_rec = dict(rec_src)
    if "best_score" not in merged_rec:
        merged_rec["best_score"] = raw.get("best_score", raw.get("high_score", camp["score"]))
    data["best_records"] = _sanitize_records(merged_rec)
    if camp["score"] > data["best_records"]["best_score"]:
        data["best_records"]["best_score"] = camp["score"]

    # Completed endings
    data["completed_endings"] = _sanitize_str_list(raw.get("completed_endings", []), max_len=32)

    return data, migrated


def atomic_write_json(path: str | Path, data: dict[str, Any]) -> None:
    """Write JSON atomically via sibling temporary file + fsync + os.replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp_path), str(target))
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


class SaveManager:
    """Manages V4.1 campaign save, settings, records, and strict practice isolation."""

    def __init__(self, path: str | Path | None = None, *, practice_mode: bool = False):
        self.path = Path(path) if path is not None else DEFAULT_SAVE_PATH
        self.practice_mode = bool(practice_mode)
        self.last_recovery_reason: str = ""
        self.last_backup_path: Path | None = None
        self.migrated_from_legacy: bool = False
        self._batching = False
        self._pending_defeats = False
        self._primary = None
        self._data: dict[str, Any] = default_save_data()
        self.load()

    @property
    def data(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    @property
    def replaying(self) -> bool:
        return self._primary is not None

    def begin_replay(self) -> None:
        """Chapter selection gets temporary checkpoints when a campaign already exists."""
        self.end_replay()
        if self._data['campaign']['has_checkpoint']:
            self._primary = self._data
            self._data = copy.deepcopy(self._primary)
            self._data['campaign'] = default_campaign()

    def end_replay(self) -> None:
        if self.replaying:
            self._data, self._primary = self._primary, None

    def _backup_corrupt_file(self) -> Path | None:
        if not self.path.exists():
            return None
        stamp = int(time.time() * 1000)
        backup = self.path.with_name(f"{self.path.name}.corrupt.{stamp}.bak")
        try:
            shutil.copy2(str(self.path), str(backup))
            self.last_backup_path = backup
            return backup
        except OSError:
            return None

    def load(self) -> dict[str, Any]:
        """Load save file safely. In practice_mode, campaign state is isolated from disk."""
        self.last_recovery_reason = ""
        self.migrated_from_legacy = False

        if self.practice_mode:
            # Strict Practice Mode isolation: never load campaign checkpoint, endings, or records.
            self._data = default_save_data()
            return self.data

        if not self.path.exists():
            self._data = default_save_data()
            return self.data

        try:
            raw_text = self.path.read_text(encoding="utf-8")
            raw_obj = json.loads(raw_text)
            normalized, migrated = migrate_save_data(raw_obj)
            self._data = normalized
            self.migrated_from_legacy = migrated
            if migrated:
                # Persist migrated v4.1 file atomically
                atomic_write_json(self.path, self._data)
        except Exception as exc:
            self.last_recovery_reason = f"Corrupt save recovered: {exc}"
            self._backup_corrupt_file()
            self._data = default_save_data()
            try:
                atomic_write_json(self.path, self._data)
            except OSError:
                pass
        return self.data

    def save(self, data: dict[str, Any] | None = None) -> bool:
        """Persist current save data atomically. Strict no-op in practice_mode."""
        if self.practice_mode:
            return False
        if data is not None:
            normalized, _ = migrate_save_data(data)
            self._data = normalized
        if not self.replaying:
            atomic_write_json(self.path, self._data)
        self._pending_defeats = False
        return True

    # ---- Settings ----
    def get_settings(self) -> dict[str, Any]:
        # All setting values are scalars.
        return self._data['settings'].copy()

    def hud_progress(self):
        """Copy only the fields displayed on screen, never the entire journal per frame."""
        camp = self._data['campaign']
        summary = {k: camp.get(k) for k in ('chapter', 'checkpoint_x', 'defend_linh',
                                           'boss_phase', 'has_checkpoint', 'extension_step')}
        summary['story'] = {'seen': tuple(camp['story'].get('seen', ()))}
        return dict(campaign=summary, best_records=self._data['best_records'].copy(),
                    unlocked_chapters=tuple(self._data['unlocked_chapters']))

    def update_settings(self, **kwargs: Any) -> dict[str, Any]:
        merged = dict(self._data["settings"])
        merged.update(kwargs)
        self._data["settings"] = _sanitize_settings(merged)
        if self.replaying:
            self._primary['settings'] = self.get_settings()
            atomic_write_json(self.path, self._primary)
        elif not self.practice_mode:
            self.save()
        return self.get_settings()

    # ---- Anti-duplicate reward ledger ----
    def has_claimed_reward(self, reward_id: str) -> bool:
        return reward_id in self._data["campaign"]["claimed_rewards"]

    def claim_reward(self, reward_id: str, *, auto_save: bool = False) -> bool:
        """Mark reward_id claimed. Returns True only on first claim; False on duplicate."""
        if not isinstance(reward_id, str) or not reward_id:
            return False
        claimed = self._data["campaign"]["claimed_rewards"]
        if reward_id in claimed:
            return False
        claimed.append(reward_id)
        if auto_save and not self.practice_mode:
            self.save()
        return True

    # ---- Campaign checkpoint ----
    def save_checkpoint(
        self,
        *,
        story: Story | dict[str, Any],
        chapter: int,
        checkpoint_x: float,
        defend_linh: bool = False,
        extension_step: int = 0,
        elapsed_s: float = 0.0,
        player: dict[str, Any],
        kills: int = 0,
        score: int = 0,
        defeated_enemies: list[str] | set[str] | None = None,
        respawn_timers: dict[str, float] | None = None,
        claimed_rewards: list[str] | set[str] | None = None,
        boss_phase: int = 0,
        boss_hp: float = 0.0,
    ) -> bool:
        """Save campaign checkpoint atomically. Strict no-op in practice_mode."""
        if self.practice_mode:
            return False

        ch = _clamp_int(chapter, 0, 4, 0)
        story_dict = _sanitize_story(story)
        merged_claimed = list(self._data["campaign"]["claimed_rewards"])
        if claimed_rewards is not None:
            for rid in claimed_rewards:
                if isinstance(rid, str) and rid and rid not in merged_claimed:
                    merged_claimed.append(rid)
        merged_claimed = _sync_story_rewards(story_dict, merged_claimed)

        defeated = _sanitize_str_list(list(defeated_enemies) if defeated_enemies is not None else [])
        camp = {
            "has_checkpoint": True,
            "defend_linh": bool(defend_linh),
            "elapsed_s": _clamp_float(elapsed_s, 0, 1e8, 0),
            "chapter": ch,
            "checkpoint_x": _clamp_float(checkpoint_x, 0.0, 5500.0, CHAPTER_CHECKPOINTS[ch]),
            "boss_phase": _clamp_int(boss_phase, 0, 2, 0),
            "boss_hp": _clamp_float(boss_hp, 0.0, 100_000.0, 0.0),
            "player": _sanitize_player(player),
            "story": story_dict,
            "defeated_enemies": defeated,
            "kills": _clamp_int(kills, 0, 100_000, 0),
            "score": _clamp_int(score, 0, 10_000_000, 0),
            "claimed_rewards": merged_claimed,
            "updated_at": time.time(),
        }
        # Backtracking to rescue a crew member must not erase the furthest saved
        # checkpoint, defeated enemies, score, or boss phase already reached.
        previous_camp = self._data["campaign"]
        if ch >= 3:
            camp['extension_step'] = _clamp_int(extension_step, 0, 3, 0)
            camp['furthest_x'] = camp['checkpoint_x']
        else:
            camp['extension_step'] = 0
            camp['furthest_x'] = max(previous_camp['furthest_x'], camp['checkpoint_x'])
        camp['checkpoint_x'] = LINH_POD_X if camp['defend_linh'] else camp['furthest_x']
        camp["chapter"] = max(int(previous_camp.get("chapter", 0)), camp["chapter"])
        camp["elapsed_s"] = max(float(previous_camp.get("elapsed_s", 0.0)), camp["elapsed_s"])
        camp["kills"] = max(int(previous_camp.get("kills", 0)), camp["kills"])
        camp["score"] = max(int(previous_camp.get("score", 0)), camp["score"])
        camp["defeated_enemies"] = _sanitize_str_list(
            list(previous_camp.get("defeated_enemies", [])) + camp["defeated_enemies"]
        )
        # Timers are a snapshot, not an accumulating reward ledger. Expired
        # entries must disappear when the caller supplies a fresh snapshot.
        timers = previous_camp.get("respawn_timers") if respawn_timers is None else respawn_timers
        camp["respawn_timers"] = _sanitize_respawn_timers(timers, camp["defeated_enemies"])
        camp["claimed_rewards"] = _sanitize_str_list(
            list(previous_camp.get("claimed_rewards", [])) + camp["claimed_rewards"]
        )
        camp["story"] = _merge_story_progress(camp["story"], previous_camp.get("story"))
        camp["claimed_rewards"] = _sync_story_rewards(camp["story"], camp["claimed_rewards"])
        camp["boss_phase"] = max(int(previous_camp.get("boss_phase", 0)), camp["boss_phase"])
        if camp["boss_phase"] == int(previous_camp.get("boss_phase", 0)) and camp["boss_phase"] > 0:
            old_boss_hp = _clamp_float(previous_camp.get("boss_hp"), 0.0, 100_000.0, 0.0)
            if old_boss_hp > 0:
                camp["boss_hp"] = old_boss_hp if camp["boss_hp"] <= 0 else min(old_boss_hp, camp["boss_hp"])
        if ch >= 3:
            camp['boss_phase'] = 0
            camp['chapter'] = ch
        if camp["boss_phase"] == 0:
            camp["boss_hp"] = 0.0
        previous = copy.deepcopy(self._data)
        self._data["campaign"] = camp
        for c in range(ch + 1):
            if c not in self._data["unlocked_chapters"]:
                self._data["unlocked_chapters"].append(c)
        self._data["unlocked_chapters"] = sorted(set(self._data["unlocked_chapters"]))
        if camp["score"] > self._data["best_records"]["best_score"]:
            self._data["best_records"]["best_score"] = camp["score"]
        try:
            return self.save()
        except OSError:
            self._data = previous
            return False

    def load_checkpoint(self) -> dict[str, Any] | None:
        """Return validated checkpoint snapshot with a restored Story instance, or None."""
        if self.practice_mode:
            return None
        camp = self._data.get("campaign", {})
        if not camp.get("has_checkpoint"):
            return None
        out = copy.deepcopy(camp)
        out["story_obj"] = Story.from_dict(out["story"])
        return out

    @contextmanager
    def batch_defeats(self):
        """One atomic write for a multi-kill. Checkpoints also flush pending kills."""
        self._batching = True
        try:
            yield
        finally:
            self._batching = False
            if self._pending_defeats:
                try:
                    self.save()
                except OSError:
                    # Keep the in-memory rewards and retry on the next write.
                    self._pending_defeats = False

    def record_defeat(self, enemy_id: str, *, kills: int | None = None, score: int | None = None,
                      respawn_timers: dict[str, float] | None = None) -> bool:
        """Keep the original defeat and patrol cooldown atomic without duplicate rewards."""
        if self.practice_mode or not isinstance(enemy_id, str) or not enemy_id or len(enemy_id) > 128:
            return False
        camp = self._data["campaign"]
        defeated = camp["defeated_enemies"]
        repeated = enemy_id in defeated
        if repeated and respawn_timers is None:
            return False
        previous = None if self._batching else copy.deepcopy(self._data)
        if not repeated:
            defeated.append(enemy_id)
        if respawn_timers is not None:
            timers = _sanitize_respawn_timers(respawn_timers, defeated)
            if repeated and (enemy_id not in timers or timers == camp['respawn_timers']):
                return False
            camp['respawn_timers'] = timers
        if not repeated and kills is not None:
            camp["kills"] = max(camp["kills"], _clamp_int(kills, 0, 100_000, camp["kills"]))
        if not repeated and score is not None:
            camp["score"] = max(camp["score"], _clamp_int(score, 0, 10_000_000, camp["score"]))
        if self._batching:
            self._pending_defeats = True
            return True
        try:
            return self.save()
        except OSError:
            self._data = previous
            return False

    def clear_checkpoint(self) -> bool:
        if self.practice_mode:
            return False
        self._data["campaign"] = default_campaign()
        return self.save()

    def reset_campaign_run(self) -> bool:
        """Start a fresh campaign run while preserving meta unlocks, records, endings, settings."""
        return self.clear_checkpoint()

    # ---- Progression & Records ----
    def unlock_chapter(self, chapter: int) -> bool:
        if self.practice_mode:
            return False
        ch = _clamp_int(chapter, 0, 4, 0)
        if ch not in self._data["unlocked_chapters"]:
            self._data["unlocked_chapters"].append(ch)
            self._data["unlocked_chapters"].sort()
            self.save()
            return True
        return False

    def record_completion(
        self,
        *,
        ending: str,
        score: int,
        clear_time_s: float,
        crew_saved: int,
        kills: int,
        reward_id: str | None = "campaign:clear",
    ) -> bool:
        """Record a campaign clear. Protected against practice mode and duplicate completion rewards."""
        if self.practice_mode:
            return False
        if reward_id and not self.claim_reward(reward_id, auto_save=False):
            return False

        rec = self._data["best_records"]
        score_i = _clamp_int(score, 0, 10_000_000, 0)
        crew_i = _clamp_int(crew_saved, 0, len(CREW), 0)
        kills_i = _clamp_int(kills, 0, 100_000, 0)
        time_f = _clamp_float(clear_time_s, 1.0, 86400.0, 9999.0)

        rec["best_score"] = max(rec["best_score"], score_i)
        rec["best_crew_saved"] = max(rec["best_crew_saved"], crew_i)
        rec["total_kills"] += kills_i
        rec["runs_completed"] += 1
        if rec["fastest_clear_s"] is None or time_f < rec["fastest_clear_s"]:
            rec["fastest_clear_s"] = round(time_f, 2)

        end_str = str(ending).strip()
        if end_str and end_str not in self._data["completed_endings"]:
            self._data["completed_endings"].append(end_str)

        self._data["unlocked_chapters"] = list(range(len(CHAPTER_CHECKPOINTS)))
        return self.save()
