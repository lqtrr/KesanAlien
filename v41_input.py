"""Ke San Alien V4.1 - Unified Keyboard, Mouse & Two-Hand MediaPipe Input System.

Owned by Team G (G4-01, G4-02, G4-03).
Normalizes Keyboard, Mouse, and Two-Hand MediaPipe Webcam into one InputFrame
contract with monotonic stale-frame safety (>0.3s), anti-accidental transform
wheel (0.7s two-hand pinch + arm-release), Big Chill wrist deadzone, 1.0s
interact priority arbitration, calibration helper, 10-trial benchmark CSV
exporter, and optional YOLO toggle.
"""
from __future__ import annotations

import csv
import math
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

STALE_TIMEOUT_S = 0.30
WHEEL_ARM_HOLD_S = 0.70
WHEEL_SELECT_HOLD_S = 0.45
ALIENX_HOLD_S = 0.90
INTERACT_HOLD_S = 1.00
WHEEL_WORLD_SCALE = 0.25

FINGER_FORM: dict[int, str] = {
    1: "swampfire",
    2: "humungousaur",
    3: "bigchill",
    4: "feedback",
    5: "waybig",
    6: "alienx",
}

INTERACT_PRIORITY: tuple[str, ...] = (
    "rescue_pod",
    "jammer_panel",
    "power_panel",
    "gate",
    "oxygen_station",
)

OXY_OBJECTS = frozenset({"bottle", "cup"})
GATE_OBJECTS = frozenset({"book", "remote"})
KEY_OBJECTS = frozenset({"cell phone", "phone"})

# Gesture Kit 15 identifiers.  The camera adapter may continue to send the
# historical ``lg``/``rg`` labels, while newer adapters can send these stable
# lower-case identifiers in ``left_gesture``/``right_gesture``.
GESTURE_IDS: tuple[str, ...] = (
    "open", "pinch", "gun", "thumb", "down_thumb",
    "hi", "fist", "ok", "ell", "rock",
    "shoot", "snap", "pick", "squeeze", "one",
)

GESTURE_CONFIG_PATH = Path(__file__).with_name("gesture-bindings.json")

# The kit calls these groups ``Tư thế``, ``Hành động`` and ``Vật thể``.  The
# game keeps the canonical lower-case ids so a binding file can be edited by a
# player without changing Python code.
GESTURE_GROUPS: dict[str, tuple[str, ...]] = {
    "pose": ("open", "pinch", "gun", "thumb", "down_thumb",
              "hi", "fist", "ok", "ell", "rock"),
    "action": ("shoot", "snap"),
    "object": ("pick", "squeeze", "one"),
}

_FINGERS = {"index": (8, 6), "middle": (12, 10), "ring": (16, 14), "pinky": (20, 18)}


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def finger_states(lm: list[tuple[float, float]]) -> dict[str, bool]:
    w = lm[0]
    return {name: _dist(lm[tip], w) > _dist(lm[pip], w) * 1.15 for name, (tip, pip) in _FINGERS.items()}


def thumb_extended(lm: list[tuple[float, float]]) -> bool:
    return _dist(lm[4], lm[17]) > _dist(lm[3], lm[17]) * 1.10


def count_fingers(lm: list[tuple[float, float]]) -> int:
    return sum(finger_states(lm).values()) + (1 if thumb_extended(lm) else 0)


def classify_static(lm: list[tuple[float, float]], pinch_ratio: float = 0.25) -> str:
    """Classify 21-point hand landmarks into PINCH, GUN, V, OPEN, FIST, or NONE."""
    size = _dist(lm[0], lm[9]) + 1e-6
    if _dist(lm[4], lm[8]) < pinch_ratio * size and _dist(lm[8], lm[0]) > _dist(lm[6], lm[0]) * 0.85:
        return "PINCH"
    f = finger_states(lm)
    n = sum(f.values())
    if f["index"] and not (f["middle"] or f["ring"] or f["pinky"]):
        return "GUN"
    if f["index"] and f["middle"] and not (f["ring"] or f["pinky"]):
        return "V"
    if n == 4:
        return "OPEN"
    if n == 0:
        return "FIST"
    return "NONE"


def _kit_finger_bits(lm: list[tuple[float, float]]) -> tuple[bool, bool, bool, bool]:
    """Return the four non-thumb finger states used by Gesture Kit 15.

    The kit measures extension against palm size as well as the preceding
    joint.  Keeping this test separate from the legacy classifier lets old
    V4.1 camera frames behave exactly as before while accepting all fifteen
    kit labels when a newer camera adapter supplies landmarks.
    """
    size = _dist(lm[0], lm[9])
    if size <= 1e-9:
        return (False, False, False, False)
    out: list[bool] = []
    for tip, pip in ((8, 6), (12, 10), (16, 14), (20, 18)):
        out.append(_dist(lm[tip], lm[0]) > max(1.1 * _dist(lm[pip], lm[0]), 1.2 * size))
    return tuple(out)  # type: ignore[return-value]


def classify_gesture15(lm: list[tuple[float, float]]) -> str:
    """Classify one normalized hand using the Gesture Kit 15 pose names.

    This is the Python counterpart of the kit's rule-based ``identify``
    routine.  It deliberately returns a few useful aliases (``one``,
    ``rock`` and ``ell``) instead of collapsing them into the old five-label
    classifier, so menu, combat and interaction bindings can remain distinct.
    Unknown or malformed landmarks return ``none``.
    """
    if not isinstance(lm, (list, tuple)) or len(lm) != 21:
        return "none"
    try:
        if any(len(p) < 2 or not all(math.isfinite(float(v)) for v in p[:2]) for p in lm):
            return "none"
        size = _dist(lm[0], lm[9])
        if size < 1e-9:
            return "none"
        d = lambda i, j=0: _dist(lm[i], lm[j]) / size
        bits = _kit_finger_bits(lm)
        bits_s = "".join("1" if v else "0" for v in bits)
        angle = math.degrees(math.atan2(lm[9][0] - lm[0][0], lm[0][1] - lm[9][1]))
        gap = _dist(lm[4], lm[8]) / size
        # Chụm and OK have a thumb/index gap.  OK additionally keeps at
        # least two of the other fingers extended.
        if gap < 0.30 and max(d(4), d(8)) > 1.03:
            return "ok" if sum(bits[1:]) >= 2 else "pinch"
        thumb = d(4) > d(3) * 1.12 and _dist(lm[4], lm[17]) > _dist(lm[3], lm[17])
        if bits_s == "0000":
            dy = lm[4][1] - lm[2][1]
            if abs(dy) > max(0.57 * size, abs(lm[4][0] - lm[2][0])) and d(4) > 1.0:
                return "thumb" if dy < 0 else "down_thumb"
            return "fist"
        if bits_s == "0001":
            # ``call``/``pinky`` are outside this game's fifteen-card set.
            # Keep the hand safe and neutral rather than misfiring an action.
            return "none"
        if bits_s == "1000":
            horizontal = abs(lm[8][0] - lm[0][0]) > abs(lm[8][1] - lm[0][1])
            if horizontal:
                return "gun" if thumb else "one"
            return "ell" if thumb else "one"
        if bits_s == "1001":
            return "rock"
        if bits_s == "1100":
            # The kit calls a close two-finger pose ``two``.  This project
            # uses its familiar combat equivalent V for legacy frames.
            return "v"
        if bits_s == "1110":
            return "three"
        if bits_s == "1111":
            if not thumb:
                return "none"
            return "hi" if _dist(lm[8], lm[20]) / size < 1.21 and abs(angle) < 35 else "open"
    except (IndexError, TypeError, ValueError, ZeroDivisionError):
        return "none"
    return "none"


def normalize_gesture_id(value: Any) -> str:
    """Normalize kit ids, historical camera labels and common aliases."""
    raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "none": "none", "null": "none", "": "none",
        "open_palm": "open", "open": "open", "xoè": "open",
        "pinch": "pinch", "chum": "pinch",
        "gun": "gun", "tay_sung": "gun",
        "thumb_up": "thumb", "thumb": "thumb",
        "thumb_down": "down_thumb", "down_thumb": "down_thumb",
        "hi": "hi", "wave": "hi",
        "fist": "fist", "closed_fist": "fist",
        "ok": "ok", "ell": "ell", "l": "ell",
        "rock": "rock", "horns": "rock",
        "shoot": "shoot", "snap": "snap",
        "pick": "pick", "squeeze": "squeeze",
        "one": "one", "point": "one",
        "v": "v", "victory": "v",
    }
    return aliases.get(raw, raw if raw in GESTURE_IDS or raw in {"v", "three"} else "none")


def _kit_to_legacy(hand: str, gesture: str) -> str:
    """Map kit ids into the historic two-hand labels consumed by V4.1."""
    g = normalize_gesture_id(gesture)
    if g in {"fist", "gun", "open", "pinch"}:
        return {"fist": "FIST", "gun": "GUN", "open": "OPEN", "pinch": "PINCH"}[g]
    if g in {"v", "rock"} or (hand == "left" and g == "thumb"):
        return "V"
    # Squeeze and pick are both deliberate object actions.  The existing game
    # handles them through its one-second pinch interaction arbiter.
    if g in {"squeeze", "pick"}:
        return "PINCH"
    return "NONE"


def recognize_gesture15_sequence(
    frames: list[tuple[float, list[tuple[float, float]]]] | list[list[tuple[float, float]]],
    *,
    group: str = "pose",
) -> str:
    """Recognize a static/action/object kit card from synthetic landmarks.

    ``frames`` may contain timestamps in milliseconds or just landmarks.  This
    small temporal layer mirrors the kit's action rules and is useful for the
    deterministic training room.  A live adapter can still emit an explicit
    ``action_gesture`` when its own frame history is richer.
    """
    if not frames:
        return "none"
    timed: list[tuple[float, list[tuple[float, float]]]] = []
    for i, item in enumerate(frames):
        if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], (int, float)):
            timed.append((float(item[0]), item[1]))
        else:
            timed.append((float(i * 50), item))  # type: ignore[arg-type]
    labels = [classify_gesture15(lm) for _, lm in timed]
    kind = str(group).lower()
    if kind in {"pose", "poses", "static", "1"}:
        # Use the final stable pose, matching the kit's 240 ms hold behavior.
        tail = labels[-max(1, min(len(labels), 6)):]
        for label in reversed(tail):
            if label != "none":
                return label
        return "none"
    if kind in {"action", "actions", "2"}:
        for i, (start_t, start_lm) in enumerate(timed[:-1]):
            size = max(_dist(start_lm[0], start_lm[9]), 1e-6)
            for j, (end_t, end_lm) in enumerate(timed[i + 1:], start=i + 1):
                dt = end_t - start_t
                if dt > 1450:
                    break
                if dt < 130:
                    continue
                x = (end_lm[0][0] - start_lm[0][0]) / size
                y = (end_lm[0][1] - start_lm[0][1]) / size
                # Mirror the kit's action(a,b,...) conditions on each temporal
                # pair. It scans recent pairs, not only the first and last frame.
                if labels[i] == labels[j] == "gun" and y < -0.60 and abs(x) < 0.60:
                    return "shoot"
                if dt < 480 and labels[i] == "pinch" and labels[j] in {"one", "ell"}:
                    gap = _dist(end_lm[4], end_lm[8]) / max(_dist(end_lm[0], end_lm[9]), 1e-6)
                    if gap > 1.0:
                        return "snap"
        return "none"
    if kind in {"object", "objects", "3"}:
        for i, (start_t, start_lm) in enumerate(timed[:-1]):
            size = max(_dist(start_lm[0], start_lm[9]), 1e-6)
            for j in range(i + 1, len(timed)):
                end_t, end_lm = timed[j]
                dt = end_t - start_t
                if dt > 1650:
                    break
                if dt < 120:
                    continue
                x = (end_lm[0][0] - start_lm[0][0]) / size
                y = (end_lm[0][1] - start_lm[0][1]) / size
                drift = abs(x) + abs(y)
                if labels[i] == "open" and labels[j] == "fist" and drift < 0.4:
                    return "squeeze"
                if labels[i] == labels[j] == "pinch" and y < -0.85 and abs(x) < 0.45:
                    return "pick"
        return "none"
    return "none"


class GestureKit15Recognizer:
    """Stateful per-hand adapter for kit pose, action and object groups.

    ``update`` receives normalized 21-point landmarks and a monotonic timestamp
    in milliseconds. It returns a stable pose id in group 1, or one-shot action
    and object ids in groups 2 and 3. Instantiate one recognizer per hand.
    Webcam samples and thresholds still require real-device validation.
    """

    def __init__(self, *, pose_hold_ms: float = 240.0, hi_hold_ms: float = 600.0, release_ms: float = 150.0):
        self.pose_hold_ms = max(0.0, float(pose_hold_ms))
        self.hi_hold_ms = max(self.pose_hold_ms, float(hi_hold_ms))
        self.release_ms = max(0.0, float(release_ms))
        self.history: list[tuple[float, list[tuple[float, float]]]] = []
        self.group: str | None = None
        self.candidate = "none"
        self.candidate_since = 0.0
        self.last_event: str | None = None
        self.neutral_since: float | None = None

    def reset(self) -> None:
        self.history.clear()
        self.group = None
        self.candidate = "none"
        self.candidate_since = 0.0
        self.last_event = None
        self.neutral_since = None

    def update(
        self,
        landmarks: list[tuple[float, float]] | None,
        now_ms: float,
        *,
        group: str = "pose",
    ) -> dict[str, str | None]:
        t = float(now_ms)
        kind = str(group).lower()
        if kind in {"1", "poses", "static"}:
            kind = "pose"
        elif kind in {"2", "actions"}:
            kind = "action"
        elif kind in {"3", "objects"}:
            kind = "object"
        if kind not in {"pose", "action", "object"} or not math.isfinite(t):
            self.reset()
            return {"pose": None, "event": None, "group": None}
        if kind != self.group or (self.history and t - self.history[-1][0] > 300):
            self.reset()
            self.group = kind
        if not landmarks or len(landmarks) != 21:
            if self.neutral_since is None:
                self.neutral_since = t
            if t - self.neutral_since >= self.release_ms:
                self.history.clear()
                self.candidate = "none"
                self.candidate_since = t
                self.last_event = None
            return {"pose": None, "event": None, "group": kind}
        lm = [(float(p[0]), float(p[1])) for p in landmarks]
        label = classify_gesture15(lm)
        if label == "none":
            if self.neutral_since is None:
                self.neutral_since = t
            if t - self.neutral_since >= self.release_ms:
                self.history.clear()
                self.candidate = "none"
                self.candidate_since = t
                self.last_event = None
            return {"pose": None, "event": None, "group": kind}
        self.neutral_since = None
        self.history.append((t, lm))
        self.history = [(stamp, points) for stamp, points in self.history if t - stamp <= 1800]
        if label != self.candidate:
            self.candidate = label
            self.candidate_since = t
        if kind == "pose":
            hold = self.hi_hold_ms if label == "hi" else self.pose_hold_ms
            stable_pose = label if t - self.candidate_since >= hold else None
            return {"pose": stable_pose, "event": None, "group": kind}
        event = recognize_gesture15_sequence(self.history, group=kind)
        if event == "none" or event == self.last_event:
            return {"pose": label, "event": None, "group": kind}
        self.last_event = event
        return {"pose": label, "event": event, "group": kind}


def load_gesture_bindings(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the editable Gesture Kit 15 binding file."""
    import json

    cfg_path = Path(path) if path is not None else GESTURE_CONFIG_PATH
    def unique_object(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"Khóa cử chỉ bị lặp: {key}")
            out[key] = value
        return out

    with cfg_path.open("r", encoding="utf-8") as fh:
        cfg = json.load(fh, object_pairs_hook=unique_object)
    contexts = cfg.get("contexts")
    if not isinstance(contexts, dict):
        raise ValueError("gesture-bindings.json thiếu contexts")
    for context, bindings in contexts.items():
        if not isinstance(bindings, dict):
            raise ValueError(f"Ngữ cảnh {context} phải là object")
        seen: set[str] = set()
        for key, action in bindings.items():
            if not isinstance(key, str) or not isinstance(action, str):
                raise ValueError(f"Binding {context} không hợp lệ")
            if key in seen:
                raise ValueError(f"Trùng cử chỉ {key} trong {context}")
            seen.add(key)
            raw_id = key.rsplit(":", 1)[-1]
            prefix = key.rsplit(":", 1)[0] if ":" in key else ""
            if raw_id not in GESTURE_IDS or (prefix and prefix not in {"left", "right", "action", "object", "two"}):
                raise ValueError(f"Id cử chỉ không thuộc bộ 15: {key}")
            if not action.strip():
                raise ValueError(f"Binding {context}:{key} thiếu hành động")
    return cfg


def quantize8(vx: float, vy: float) -> tuple[float, float] | None:
    if abs(vx) + abs(vy) < 1e-6:
        return None
    k = round(math.atan2(vy, vx) / (math.pi / 4.0)) % 8
    dx, dy = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)][k]
    norm = math.hypot(dx, dy)
    return (dx / norm, dy / norm)


class GestureBindingRouter:
    """Resolve a kit gesture into a context-specific game action.

    The router is intentionally independent from camera capture.  It accepts
    already-recognized ids, which makes the same mapping usable by MediaPipe,
    the kit's synthetic samples and the training room.  A binding key is
    ``hand:gesture`` (or ``two:gesture``/``action:gesture``).
    """

    def __init__(self, bindings: dict[str, Any] | None = None):
        cfg = bindings or load_gesture_bindings()
        self.contexts: dict[str, dict[str, str]] = {
            str(ctx).upper(): {str(key): str(value) for key, value in values.items()}
            for ctx, values in cfg.get("contexts", {}).items()
        }

    def action_for(self, context: str, gesture: Any, *, hand: str | None = None) -> str | None:
        ctx = self.contexts.get(str(context).upper(), {})
        g = normalize_gesture_id(gesture)
        candidates = []
        if hand:
            candidates.append(f"{str(hand).lower()}:{g}")
        candidates.append(g)
        if hand is None:
            candidates.extend((f"action:{g}", f"object:{g}"))
        for key in candidates:
            if key in ctx:
                return ctx[key]
        return None

    def route(
        self,
        context: str,
        *,
        left: Any = None,
        right: Any = None,
        action: Any = None,
        object_gesture: Any = None,
    ) -> dict[str, Any]:
        """Return deterministic action records for one camera update."""
        ctx = str(context).upper()
        records: list[dict[str, str]] = []
        if left is not None and normalize_gesture_id(left) != "none":
            act = self.action_for(ctx, left, hand="left")
            if act:
                records.append({"hand": "left", "gesture": normalize_gesture_id(left), "action": act})
        if right is not None and normalize_gesture_id(right) != "none":
            act = self.action_for(ctx, right, hand="right")
            if act:
                records.append({"hand": "right", "gesture": normalize_gesture_id(right), "action": act})
        if action is not None and normalize_gesture_id(action) != "none":
            act = self.action_for(ctx, action, hand="action")
            if act:
                records.append({"hand": "action", "gesture": normalize_gesture_id(action), "action": act})
        if object_gesture is not None and normalize_gesture_id(object_gesture) != "none":
            act = self.action_for(ctx, object_gesture, hand="object")
            if act:
                records.append({"hand": "object", "gesture": normalize_gesture_id(object_gesture), "action": act})
        # Two matching poses may have a dedicated two-hand binding.  Keeping
        # it as an additional record lets the game consume the configured
        # action while preserving the separate left/right records below.
        left_id, right_id = normalize_gesture_id(left), normalize_gesture_id(right)
        if left_id != "none" and left_id == right_id:
            act = self.contexts.get(ctx, {}).get(f"two:{left_id}")
            if act:
                records.append({"hand": "two", "gesture": left_id, "action": act})
        # At most one semantic action per frame.  Hand-specific bindings have
        # priority, then explicit motion/object actions, preserving left/right
        # movement while preventing a double-fire when a pose is also reported
        # as a canned action.
        priority = {
            "pause": 0, "cancel": 0, "open_journal": 1, "confirm": 1,
            "transform_wheel": 2, "interact": 3, "protect_linh": 3,
            "shoot": 4, "special": 4, "melee": 4, "dash": 5,
            "move_left": 6, "move_right": 6, "move_stick": 60,
        }
        chosen = min(records, key=lambda rec: priority.get(rec["action"], 50)) if records else None
        return {"context": ctx, "actions": records, "action": chosen["action"] if chosen else None,
                "gesture": chosen["gesture"] if chosen else None, "hand": chosen["hand"] if chosen else None}


@dataclass
class CalibrationProfile:
    wrist_center_y: float = 0.50
    wrist_deadzone: float = 0.10
    pinch_ratio: float = 0.25
    stale_timeout_s: float = STALE_TIMEOUT_S
    left_move_threshold: float = 0.08


class GestureCalibrator:
    """Collects neutral wrist samples to calibrate Big Chill elevation center & deadzone."""

    def __init__(self, profile: CalibrationProfile | None = None):
        self.profile = profile or CalibrationProfile()
        self._samples: list[float] = []

    def reset(self) -> None:
        self._samples.clear()

    def add_sample(self, wrist_y: float) -> None:
        self._samples.append(max(0.1, min(0.9, float(wrist_y))))

    def finalize(self, min_samples: int = 5) -> CalibrationProfile:
        if len(self._samples) >= min_samples:
            mean_y = sum(self._samples) / len(self._samples)
            spread = max(self._samples) - min(self._samples)
            self.profile.wrist_center_y = round(mean_y, 4)
            self.profile.wrist_deadzone = round(max(0.08, min(0.18, spread * 0.5 + 0.06)), 4)
        return self.profile


@dataclass
class InputFrame:
    """Unified V4.1 input contract across Keyboard, Mouse, and Two-Hand Webcam."""

    move_x: float = 0.0
    move_y: float = 0.0
    jump_pressed: bool = False
    jump_held: bool = False
    jump_released: bool = False
    shoot_pressed: bool = False
    shoot_held: bool = False
    shoot_released: bool = False
    melee_pressed: bool = False
    melee_held: bool = False
    melee_released: bool = False
    guard_pressed: bool = False
    guard_held: bool = False
    guard_released: bool = False
    special_pressed: bool = False
    special_held: bool = False
    special_released: bool = False
    dash_pressed: bool = False
    dash_held: bool = False
    dash_released: bool = False
    interact_pressed: bool = False
    interact_held: bool = False
    interact_released: bool = False
    pause_pressed: bool = False
    choice_dir: int = 0
    choice_confirm: bool = False
    skip_held: bool = False
    source: str = "keyboard"
    stale: bool = False
    ts: float = 0.0
    # Extended telemetry & V4.1 helpers
    aim_vec: tuple[float, float] | None = None
    status_msg: str = ""
    wheel_open: bool = False
    wheel_arm_progress: float = 0.0
    wheel_wait_release: bool = False
    wheel_world_scale: float = 1.0
    selected_form: str | None = None
    interact_target: str | None = None
    interact_progress: float = 0.0
    interact_triggered: str | None = None
    yolo_objects: set[str] = field(default_factory=set)
    gesture_context: str = ""
    gesture_action: str | None = None
    gesture_id: str | None = None
    gesture_hand: str | None = None
    gesture_hint: str = ""
    journal_pressed: bool = False
    wheel_focus_form: str | None = None
    wheel_cancelled: bool = False

    def to_contract_dict(self) -> dict[str, Any]:
        return {
            "move_x": self.move_x,
            "move_y": self.move_y,
            "jump_pressed": self.jump_pressed,
            "jump_held": self.jump_held,
            "shoot_pressed": self.shoot_pressed,
            "shoot_held": self.shoot_held,
            "melee_pressed": self.melee_pressed,
            "guard_held": self.guard_held,
            "special_pressed": self.special_pressed,
            "dash_pressed": self.dash_pressed,
            "interact_held": self.interact_held,
            "pause_pressed": self.pause_pressed,
            "choice_dir": self.choice_dir,
            "choice_confirm": self.choice_confirm,
            "skip_held": self.skip_held,
            "source": self.source,
            "stale": self.stale,
            "ts": self.ts,
            "gesture_context": self.gesture_context,
            "gesture_action": self.gesture_action,
            "gesture_id": self.gesture_id,
            "gesture_hand": self.gesture_hand,
            "journal_pressed": self.journal_pressed,
            "wheel_focus_form": self.wheel_focus_form,
            "wheel_cancelled": self.wheel_cancelled,
        }


class InputController:
    """Stateful normalizer & arbitrator for Keyboard/Mouse/Webcam two-hand input."""

    def __init__(
        self,
        *,
        calibration: CalibrationProfile | None = None,
        yolo_enabled: bool = False,
        gesture_bindings: dict[str, Any] | None = None,
    ):
        self.calib = calibration or CalibrationProfile()
        self.yolo_enabled = bool(yolo_enabled)
        bindings = gesture_bindings or load_gesture_bindings()
        self.gesture_router = GestureBindingRouter(bindings)
        self.l_hold = max(.25, min(.70, float(bindings.get('timing', {}).get('wheel_l_hold_s', .38))))
        self._prev_held: dict[str, bool] = {
            "jump": False,
            "shoot": False,
            "melee": False,
            "guard": False,
            "special": False,
            "dash": False,
            "interact": False,
            "pause": False,
            "choice_left": False,
            "choice_right": False,
            "choice_confirm": False,
        }
        self._last_ts: float | None = None
        self._last_wrist_l: tuple[float, float] | None = None
        # Transform wheel state
        self.wheel_arm_t: float = 0.0
        self.wheel_cursor = 1
        self._confirm_owner = None
        self._journal_held = False
        self._cancel_held = False
        self.wheel_open: bool = False
        self.wheel_wait_release: bool = False
        self.wheel_timeout_t: float = 0.0
        self.wheel_pick_form: int | None = None
        self.wheel_pick_t: float = 0.0
        self.alienx_hold_t: float = 0.0
        # Interact arbitration state
        self.interact_hold_t: float = 0.0
        self.interact_locked: bool = False
        self.interact_active_target: str | None = None

    def set_yolo_enabled(self, enabled: bool) -> None:
        self.yolo_enabled = bool(enabled)

    def reset_holds(self) -> None:
        """Clear all held states and timers (call on scene transition, pause, or stale frame)."""
        for k in self._prev_held:
            self._prev_held[k] = False
        self.wheel_arm_t = 0.0
        self.wheel_open = False
        self.wheel_wait_release = False
        self.wheel_timeout_t = 0.0
        self.wheel_pick_form = None
        self.wheel_pick_t = 0.0
        self.alienx_hold_t = 0.0
        self.interact_hold_t = 0.0
        self.interact_locked = False
        self.interact_active_target = None

    def _edge(self, name: str, is_held: bool) -> tuple[bool, bool, bool]:
        prev = self._prev_held.get(name, False)
        self._prev_held[name] = is_held
        return (is_held and not prev, is_held, prev and not is_held)

    def compute_bigchill_move_y(self, wrist_y: float) -> float:
        """Map left wrist Y to Big Chill vertical velocity with configurable deadzone."""
        dy = float(wrist_y) - self.calib.wrist_center_y
        dz = self.calib.wrist_deadzone
        if abs(dy) <= dz:
            return 0.0
        span = max(0.05, 0.35 - dz)
        signed = (abs(dy) - dz) / span
        val = max(0.0, min(1.0, signed))
        return -val if dy < 0 else val

    def arbitrate_interact(
        self,
        nearby_targets: list[str] | tuple[str, ...] | set[str],
        pinch_held: bool,
        dt: float,
    ) -> tuple[str | None, float, str | None]:
        """Priority-arbitrate right-hand pinch hold (1.0s) so at most ONE interactable fires."""
        if not pinch_held:
            self.interact_hold_t = 0.0
            self.interact_locked = False
            self.interact_active_target = None
            return (None, 0.0, None)

        chosen = None
        nearby_set = set(nearby_targets)
        for cand in INTERACT_PRIORITY:
            if cand in nearby_set:
                chosen = cand
                break

        if chosen is None or self.interact_locked:
            self.interact_hold_t = 0.0
            self.interact_active_target = chosen
            return (chosen, 0.0, None)

        if chosen != self.interact_active_target:
            self.interact_active_target = chosen
            self.interact_hold_t = 0.0

        self.interact_hold_t += max(0.0, dt)
        progress = min(1.0, self.interact_hold_t / INTERACT_HOLD_S)
        if self.interact_hold_t >= INTERACT_HOLD_S - 1e-9:
            self.interact_locked = True
            self.interact_hold_t = 0.0
            return (chosen, 1.0, chosen)
        return (chosen, progress, None)

    def update_keyboard_mouse(
        self,
        raw: dict[str, Any],
        *,
        now: float | None = None,
        omnitrix_ready: bool = False,
        story_prompt: bool = False,
        nearby_targets: list[str] | tuple[str, ...] = (),
    ) -> InputFrame:
        """Normalize keyboard/mouse snapshot dict into an InputFrame."""
        ts = time.monotonic() if now is None else float(now)
        dt = 0.0 if self._last_ts is None else max(0.0, min(0.25, ts - self._last_ts))
        self._last_ts = ts

        move_x = float(raw.get("move_x", 0.0))
        move_y = float(raw.get("move_y", 0.0))
        jp, jh, jr = self._edge("jump", bool(raw.get("jump", False)))
        sp, sh, sr = self._edge("shoot", bool(raw.get("shoot", False)))
        mp, mh, mr = self._edge("melee", bool(raw.get("melee", False)))
        gp, gh, gr = self._edge("guard", bool(raw.get("guard", False)))
        spp, sph, spr = self._edge("special", bool(raw.get("special", False)))
        dp, dh, dr = self._edge("dash", bool(raw.get("dash", False)))
        ip, ih, ir = self._edge("interact", bool(raw.get("interact", False)))
        pp, _, _ = self._edge("pause", bool(raw.get("pause", False)))

        cl_p, _, _ = self._edge("choice_left", move_x < -0.5)
        cr_p, _, _ = self._edge("choice_right", move_x > 0.5)
        cc_p, _, _ = self._edge("choice_confirm", bool(raw.get("confirm", False)) or ih)
        choice_dir = (-1 if cl_p else 1 if cr_p else 0) if story_prompt else 0
        choice_confirm = cc_p if story_prompt else False

        selected_form = None
        if omnitrix_ready and not story_prompt:
            fnum = int(raw.get("form_key", -1))
            if fnum in FINGER_FORM:
                selected_form = FINGER_FORM[fnum]

        target, prog, trig = (None, 0.0, None)
        if not story_prompt:
            target, prog, trig = self.arbitrate_interact(nearby_targets, ih, dt)

        objs = set(raw.get("objects", ())) if self.yolo_enabled else set()

        return InputFrame(
            move_x=0.0 if story_prompt else move_x,
            move_y=0.0 if story_prompt else move_y,
            jump_pressed=False if story_prompt else jp,
            jump_held=False if story_prompt else jh,
            jump_released=jr,
            shoot_pressed=False if story_prompt else sp,
            shoot_held=False if story_prompt else sh,
            shoot_released=sr,
            melee_pressed=False if story_prompt else mp,
            melee_held=False if story_prompt else mh,
            melee_released=mr,
            guard_pressed=False if story_prompt else gp,
            guard_held=False if story_prompt else gh,
            guard_released=gr,
            special_pressed=False if story_prompt else spp,
            special_held=False if story_prompt else sph,
            special_released=spr,
            dash_pressed=False if story_prompt else dp,
            dash_held=False if story_prompt else dh,
            dash_released=dr,
            interact_pressed=False if story_prompt else ip,
            interact_held=False if story_prompt else ih,
            interact_released=ir,
            pause_pressed=pp,
            choice_dir=choice_dir,
            choice_confirm=choice_confirm,
            skip_held=bool(raw.get("skip", False)),
            source=str(raw.get("source", "mouse")),
            stale=False,
            ts=ts,
            aim_vec=raw.get("aim_vec"),
            selected_form=selected_form,
            interact_target=target,
            interact_progress=prog,
            interact_triggered=trig,
            yolo_objects=objs,
        )

    def update_webcam(
        self,
        raw: dict[str, Any],
        *,
        now: float | None = None,
        omnitrix_ready: bool = False,
        is_bigchill: bool = False,
        story_prompt: bool = False,
        nearby_targets: list[str] | tuple[str, ...] = (),
    ) -> InputFrame:
        """Normalize Two-Hand MediaPipe webcam state into an InputFrame with full safety guards."""
        ts = time.monotonic() if now is None else float(now)
        dt = 0.0 if self._last_ts is None else max(0.0, min(0.25, ts - self._last_ts))
        self._last_ts = ts

        captured_at = float(raw.get("captured_at", -1.0))
        has_L = bool(raw.get("has_L", False))
        has_R = bool(raw.get("has_R", False))
        cam_err = str(raw.get("camera_error", "")).strip()
        frozen = captured_at < 0 or (ts - captured_at) > self.calib.stale_timeout_s

        # Monotonic stale / hand-loss safety: >0.3s freeze or missing hand -> release ALL held actions
        if cam_err or frozen or not (has_L and has_R):
            msg = (
                cam_err
                if cam_err
                else "Mất tín hiệu webcam (>0.3s) — đã nhả toàn bộ lệnh"
                if frozen
                else raw.get('warning') or "Đưa cả hai tay vào khung — đã nhả lệnh"
            )
            _, _, jr = self._edge("jump", False)
            _, _, sr = self._edge("shoot", False)
            _, _, mr = self._edge("melee", False)
            _, _, gr = self._edge("guard", False)
            _, _, spr = self._edge("special", False)
            _, _, dr = self._edge("dash", False)
            _, _, ir = self._edge("interact", False)
            self._edge("pause", False)
            self._edge("choice_left", False)
            self._edge("choice_right", False)
            self._edge("choice_confirm", False)
            self.wheel_arm_t = 0.0
            self.wheel_open = False
            self.wheel_wait_release = False
            self.wheel_pick_form = None
            self.wheel_pick_t = 0.0
            self.alienx_hold_t = 0.0
            self.interact_hold_t = 0.0
            self.interact_locked = False
            self.interact_active_target = None
            self._last_wrist_l = None
            self._edge('dash', False)
            self._edge('wheel_prev', False)
            self._edge('wheel_next', False)
            self._journal_held = self._cancel_held = False
            self._confirm_owner = None
            return InputFrame(
                jump_released=jr,
                shoot_released=sr,
                melee_released=mr,
                guard_released=gr,
                special_released=spr,
                dash_released=dr,
                interact_released=ir,
                source="webcam",
                stale=True,
                ts=ts,
                status_msg=msg,
            )

        # New adapters may provide Gesture Kit 15 ids next to the legacy
        # labels.  Prefer the kit ids when present, while preserving old V4.1
        # camera and every existing synthetic test.
        left_kit_raw = raw.get("left_gesture", raw.get("gesture_left"))
        right_kit_raw = raw.get("right_gesture", raw.get("gesture_right"))
        action_kit_raw = raw.get("action_gesture", raw.get("gesture_action"))
        object_kit_raw = raw.get("object_gesture", raw.get("gesture_object"))
        left_kit = normalize_gesture_id(left_kit_raw) if left_kit_raw is not None else "none"
        right_kit = normalize_gesture_id(right_kit_raw) if right_kit_raw is not None else "none"
        action_kit = normalize_gesture_id(action_kit_raw) if action_kit_raw is not None else "none"
        object_kit = normalize_gesture_id(object_kit_raw) if object_kit_raw is not None else "none"
        if left_kit != "none":
            lg = _kit_to_legacy("left", left_kit)
        else:
            lg = str(raw.get("lg", "NONE"))
        if right_kit != "none":
            rg = _kit_to_legacy("right", right_kit)
        else:
            rg = str(raw.get("rg", "NONE"))
        gesture_context = str(raw.get("gesture_context", raw.get("context", "COMBAT"))).upper()
        # One held confirmation belongs to one context, including across a
        # scene reset. A pinch used to choose a form must not also open a pod.
        in_wheel = self.wheel_open and not story_prompt and gesture_context != 'MENU'
        owner = 'WHEEL' if in_wheel else 'STORY' if story_prompt else gesture_context
        confirming = rg == 'PINCH' or right_kit == 'ok' or left_kit == 'ok'
        if not confirming:
            self._confirm_owner = None
        elif self._confirm_owner is None:
            self._confirm_owner = owner
        elif self._confirm_owner != owner:
            if rg == 'PINCH' or right_kit == 'ok':
                rg, right_kit = 'NONE', 'none'
            if left_kit == 'ok':
                left_kit = 'none'
        cancel_held = 'down_thumb' in (left_kit, right_kit)
        if self._cancel_held and cancel_held:
            if left_kit == 'down_thumb':
                left_kit = 'none'
            if right_kit == 'down_thumb':
                right_kit = 'none'
        self._cancel_held = cancel_held
        if (gesture_context == 'INTERACTION' and 'stick' in raw and 'defend_linh' not in nearby_targets
                and self.gesture_router.action_for(gesture_context, left_kit, hand='left') == 'protect_linh'):
            left_kit = 'none'
        routed = self.gesture_router.route(
            'WHEEL' if in_wheel else gesture_context, left=left_kit, right=right_kit,
            action=action_kit, object_gesture=object_kit
        )
        routed_actions = [str(item.get("action", "")) for item in routed.get("actions", ())]
        action_set = set(routed_actions)
        left_actions = {str(item.get("action", "")) for item in routed.get("actions", ())
                        if item.get("hand") == "left"}
        right_actions = {str(item.get("action", "")) for item in routed.get("actions", ())
                         if item.get("hand") == "right"}
        # A recognized kit id is authoritative for that hand.  If an older
        # camera adapter does not supply kit ids, its established labels keep
        # their V4.1 behavior.
        left_kit_supplied = left_kit_raw is not None
        right_kit_supplied = right_kit_raw is not None
        action_kit_supplied = action_kit_raw is not None
        object_kit_supplied = object_kit_raw is not None

        def routed_has(*actions: str) -> bool:
            return bool(action_set.intersection(actions))

        # Gesture Kit's two-hand L pose is the unambiguous transform-wheel
        # gesture.  Keep the historical two-hand pinch as a compatible alias.
        journal_pressed = routed_has('open_journal') and not self._journal_held
        self._journal_held = routed_has('open_journal')
        transform_pose = routed_has('transform_wheel', 'transform_wheel_legacy')
        fingers = int(raw.get("fingers", -1))
        wrist_l = raw.get("wrist_l")
        wrist_y = float(raw.get("wrist_y", wrist_l[1] if wrist_l else self.calib.wrist_center_y))
        yolo_objs = set(raw.get("objects", ())) if self.yolo_enabled else set()

        # Detect left hand motion to prevent accidental transform arming while moving
        left_moving = lg in ("FIST", "GUN")
        if wrist_l is not None and self._last_wrist_l is not None:
            if _dist(wrist_l, self._last_wrist_l) > self.calib.left_move_threshold:
                left_moving = True
        if wrist_l is not None:
            self._last_wrist_l = (float(wrist_l[0]), float(wrist_l[1]))

        # ---- Story Dialogue Prompt mode ----
        if story_prompt or gesture_context == 'MENU':
            self.wheel_open = self.wheel_wait_release = False
            self.wheel_arm_t = self.wheel_pick_t = self.alienx_hold_t = 0.
            self.wheel_pick_form = None
            self.arbitrate_interact((), False, dt)
        if story_prompt:
            left_choice = lg == "FIST" or left_kit == "down_thumb"
            right_choice = lg == "GUN" or left_kit in {"one", "rock"}
            if gesture_context == 'MENU' and (left_kit_supplied or right_kit_supplied):
                left_choice = routed_has('navigate_previous', 'scroll_up')
                right_choice = routed_has('navigate_next', 'scroll_down')
            confirm_choice = (rg == "PINCH" or right_kit in {"ok", "squeeze"}
                              or routed.get("action") in {"confirm", "confirm_hold"})
            if gesture_context == 'MENU' and (routed_has('cancel') or journal_pressed):
                left_choice = right_choice = confirm_choice = False
            cl_p, _, _ = self._edge("choice_left", left_choice)
            cr_p, _, _ = self._edge("choice_right", right_choice)
            cc_p, _, _ = self._edge("choice_confirm", confirm_choice)
            choice_dir = -1 if cl_p else 1 if cr_p else 0
            return InputFrame(
                choice_dir=choice_dir,
                choice_confirm=cc_p,
                journal_pressed=journal_pressed,
                skip_held=((lg == "OPEN" and rg == "OPEN") or (left_kit == "open" and right_kit == "open")),
                source="webcam",
                stale=False,
                ts=ts,
                gesture_context=gesture_context,
                gesture_action=routed.get("action"),
                gesture_id=routed.get("gesture"),
                gesture_hand=routed.get("hand"),
                gesture_hint="OK xác nhận · Ngón cái xuống/trỏ trái-phải đổi lựa chọn",
            )

        # Menu controls are edge-triggered so holding a pose does not scroll
        # through the whole menu. The resolved action remains in the frame for
        # callers that provide help/settings/guide UI actions.
        if gesture_context == "MENU":
            menu_cancel = routed_has("cancel", "pause_menu")
            menu_confirm = routed_has("confirm", "confirm_hold", "select_item")
            menu_prev = routed_has("navigate_previous", "scroll_up")
            menu_next = routed_has("navigate_next", "scroll_down")
            if not (left_kit_supplied or right_kit_supplied or action_kit_supplied or object_kit_supplied):
                # Legacy webcam frames did not carry kit ids. Keep their
                # familiar left/right navigation and pinch confirmation in
                # menu mode when a newer binding is unavailable.
                menu_prev = lg == "FIST"
                menu_next = lg == "GUN"
                menu_confirm = rg == "PINCH"
                menu_cancel = bool(raw.get("pause", False))
            if menu_cancel or journal_pressed:
                menu_confirm = False
            if menu_confirm or menu_cancel or journal_pressed:
                menu_prev = menu_next = False
            left_edge, _, _ = self._edge("choice_left", menu_prev)
            right_edge, _, _ = self._edge("choice_right", menu_next)
            confirm_edge, _, _ = self._edge("choice_confirm", menu_confirm)
            pause_edge, _, _ = self._edge("pause", menu_cancel)
            # Release gameplay holds while a menu owns the input context.
            self._edge("jump", False)
            self._edge("shoot", False)
            self._edge("melee", False)
            self._edge("guard", False)
            self._edge("special", False)
            self._edge("dash", False)
            self._edge("interact", False)
            return InputFrame(
                choice_dir=-1 if left_edge else 1 if right_edge else 0,
                choice_confirm=confirm_edge,
                journal_pressed=journal_pressed,
                pause_pressed=pause_edge,
                source="webcam", stale=False, ts=ts,
                gesture_context=gesture_context,
                gesture_action=routed.get("action"),
                gesture_id=routed.get("gesture"),
                gesture_hand=routed.get("hand"),
                gesture_hint="Trỏ trái/phải để chuyển · OK xác nhận · Ngón cái xuống để quay lại",
            )

        # Kit L already passed a 240 ms stability check. Pinch remains a
        # deliberately slower legacy shortcut, including on older adapters.
        arm_hold = self.l_hold if routed_has('transform_wheel') else WHEEL_ARM_HOLD_S
        selected_form: str | None = None
        wheel_cancelled = False
        wheel_dir = 0
        if not omnitrix_ready:
            self.wheel_arm_t = 0.0
            self.wheel_open = False
            self.wheel_wait_release = False
            self.wheel_pick_form = None
            self.wheel_pick_t = 0.0
            self.alienx_hold_t = 0.0
        elif self.wheel_open:
            self.wheel_timeout_t = max(0.0, self.wheel_timeout_t - dt)
            prev, _, _ = self._edge('wheel_prev', routed_has('navigate_previous'))
            nxt, _, _ = self._edge('wheel_next', routed_has('navigate_next'))
            if self.wheel_timeout_t <= 0 or routed_has('cancel'):
                wheel_cancelled = True
                self.wheel_open = False
                self.wheel_wait_release = False
                self.wheel_pick_form = None
                self.wheel_pick_t = 0.0
            elif self.wheel_wait_release:
                # Must release both pinches before 1-5 finger selection is enabled!
                if not confirming and lg != 'PINCH' and 'ell' not in (left_kit, right_kit):
                    self.wheel_wait_release = False
            elif routed_has('confirm'):
                selected_form = FINGER_FORM[self.wheel_cursor]
                self.wheel_open = False
            else:
                if rg != 'PINCH':
                    wheel_dir = int(nxt) - int(prev)
                    if wheel_dir:
                        self.wheel_cursor = (self.wheel_cursor - 1 + wheel_dir) % len(FINGER_FORM) + 1
                        self.wheel_timeout_t = 5.
                # Alien X via both fists (0.9s) or optional YOLO phone
                both_fists = (routed_has('select_alienx') or (not left_kit_supplied and lg == rg == 'FIST')
                              or bool(yolo_objs & KEY_OBJECTS))
                if both_fists:
                    self.alienx_hold_t += dt
                    if self.alienx_hold_t >= ALIENX_HOLD_S - 1e-9:
                        selected_form = FINGER_FORM[6]
                        self.wheel_open = False
                        self.alienx_hold_t = 0.0
                else:
                    self.alienx_hold_t = 0.0
                    # 1-5 finger selection confirmed by right pinch
                    if (routed_has('select_fingers') or (not right_kit_supplied and rg == 'PINCH')) and fingers in (1, 2, 3, 4, 5):
                        if self.wheel_pick_form == fingers:
                            self.wheel_pick_t += dt
                        else:
                            self.wheel_pick_form = fingers
                            self.wheel_pick_t = dt
                        if self.wheel_pick_t >= WHEEL_SELECT_HOLD_S - 1e-9:
                            selected_form = FINGER_FORM[fingers]
                            self.wheel_open = False
                            self.wheel_pick_form = None
                            self.wheel_pick_t = 0.0
                    else:
                        self.wheel_pick_form = None
                        self.wheel_pick_t = 0.0
        else:
            # Left L, paired L or paired pinch. Keep old camera frames usable.
            legacy_pinch = not (left_kit_supplied or right_kit_supplied) and lg == rg == 'PINCH'
            if (legacy_pinch or transform_pose) and not left_moving:
                self.wheel_arm_t += dt
                if self.wheel_arm_t >= arm_hold - 1e-9:
                    self.wheel_open = True
                    self.wheel_cursor = 1
                    self.wheel_pick_form = None
                    self.wheel_pick_t = self.alienx_hold_t = 0.
                    self.wheel_wait_release = True
                    self.wheel_timeout_t = 5.0
                    self.wheel_arm_t = 0.0
            else:
                self.wheel_arm_t = 0.0

        # While wheel is open (or arming), lock movement & combat actions and slow world!
        if in_wheel or self.wheel_open or self.wheel_arm_t > 0:
            self._edge("jump", False)
            self._edge("shoot", False)
            self._edge("melee", False)
            self._edge("guard", False)
            self._edge("special", False)
            self._edge("dash", False)
            self._edge("interact", False)
            self.arbitrate_interact((), False, dt)
            return InputFrame(
                source="webcam",
                stale=False,
                ts=ts,
                wheel_open=self.wheel_open,
                wheel_focus_form=FINGER_FORM[self.wheel_pick_form or self.wheel_cursor] if self.wheel_open else None,
                choice_dir=wheel_dir,
                wheel_cancelled=wheel_cancelled,
                wheel_arm_progress=min(1.0, self.wheel_arm_t / arm_hold),
                wheel_wait_release=self.wheel_wait_release,
                wheel_world_scale=WHEEL_WORLD_SCALE if self.wheel_open else 1.0,
                selected_form=selected_form,
                yolo_objects=yolo_objs,
                gesture_context=gesture_context,
                gesture_action=routed.get("action"),
                gesture_id=routed.get("gesture"),
                gesture_hand=routed.get("hand"),
                gesture_hint=('Chữ L trái hoặc chụm hai tay · Thả tay để chọn'
                              if self.wheel_wait_release or not self.wheel_open
                              else 'Trỏ trái/phải để chọn · OK chốt · Cái xuống hủy'),
            )

        # ---- Normal Gameplay Mapping ----
        stick = raw.get('stick') or {}
        stick_enabled = (bool(stick.get('engaged')) and
                         self.gesture_router.action_for(gesture_context, 'fist', hand='left') == 'move_stick')
        if stick_enabled:
            move_x = stick['x']
        elif left_kit_supplied:
            move_left = "move_left" in left_actions
            move_right = "move_right" in left_actions
            # If a player maps both directions to one pose, remain still.
            move_x = -1.0 if move_left and not move_right else 1.0 if move_right and not move_left else 0.0
        else:
            move_x = -1.0 if lg == "FIST" else 1.0 if lg == "GUN" else 0.0
        move_y = self.compute_bigchill_move_y(wrist_y) if is_bigchill and not raw.get('solo') else 0.0

        if left_kit_supplied or right_kit_supplied or action_kit_supplied or object_kit_supplied:
            wants_jump = (routed_has("jump") or (stick_enabled and stick.get('jump', False))) and not is_bigchill
            if is_bigchill and stick_enabled:
                move_y = stick['y']
            wants_shoot = routed_has("shoot", "shoot_threat")
            wants_melee = routed_has("melee")
            wants_special = routed_has("special")
            wants_dash = routed_has("dash", "quick_dash")
            wants_interact = routed_has(
                "interact", "connect_power", "pickup_oxygen", "select_item",
                "confirm_interaction", "open_panel", "special_interaction", "call_ally",
            )
            if routed_has('pickup_oxygen', 'connect_power'):
                wants_melee = wants_shoot = wants_special = False
            wants_pause = routed_has("pause", "pause_menu")
            wants_guard = routed_has("guard", "protect_linh", "block_projectile")
            if 'stick' in raw and gesture_context == 'INTERACTION':
                # Motion events take priority over the posture ending the gesture.
                if routed_has('pickup_oxygen'):
                    wants_interact = 'oxygen_station' in nearby_targets
                elif routed_has('connect_power'):
                    wants_interact = bool(set(nearby_targets) & {'power_panel', 'jammer_panel', 'gate'})
                elif routed_has('call_ally'):
                    wants_interact = bool(set(nearby_targets) & {'rescue_pod', 'lamp'})
        else:
            wants_jump = lg == "V" or rg == "V"
            wants_shoot = rg == "GUN"
            wants_melee = rg == "FIST"
            wants_special = rg == "V"
            wants_dash = bool(raw.get("r_swipe", False))
            wants_interact = rg == "PINCH"
            wants_pause = bool(raw.get("pause", False))
            wants_guard = rg == "OPEN"

        jp, jh, jr = self._edge("jump", wants_jump)
        sp, sh, sr = self._edge("shoot", wants_shoot)
        mp, mh, mr = self._edge("melee", wants_melee)
        # In INTERACTION context an open left hand is the explicit Linh
        # protection stance.  In combat the right hand remains the guard hand.
        if not (left_kit_supplied or right_kit_supplied or action_kit_supplied or object_kit_supplied):
            wants_guard = (rg == "OPEN" or
                           (gesture_context in {"INTERACTION", "RESCUE"} and left_kit == "open"))
        gp, gh, gr = self._edge("guard", wants_guard)
        spp, sph, spr = self._edge("special", wants_special)
        dp, dh, dr = self._edge("dash", wants_dash)
        ip, ih, ir = self._edge("interact", wants_interact)
        pp, _, _ = self._edge("pause", wants_pause)

        target, prog, trig = self.arbitrate_interact(nearby_targets, ih, dt)

        return InputFrame(
            move_x=move_x,
            move_y=move_y,
            jump_pressed=jp,
            jump_held=jh,
            jump_released=jr,
            shoot_pressed=sp,
            shoot_held=sh,
            shoot_released=sr,
            melee_pressed=mp,
            melee_held=mh,
            melee_released=mr,
            guard_pressed=gp,
            guard_held=gh,
            guard_released=gr,
            special_pressed=spp,
            special_held=sph,
            special_released=spr,
            dash_pressed=dp,
            dash_held=dh,
            dash_released=dr,
            interact_pressed=ip,
            interact_held=ih,
            interact_released=ir,
            pause_pressed=pp,
            journal_pressed=journal_pressed,
            source="webcam",
            stale=False,
            ts=ts,
            aim_vec=raw.get("aim_vec"),
            wheel_open=False,
            wheel_world_scale=1.0,
            selected_form=selected_form,
            interact_target=target,
            interact_progress=prog,
            interact_triggered=trig,
            yolo_objects=yolo_objs,
            gesture_context=gesture_context,
            gesture_action=routed.get("action"),
            gesture_id=routed.get("gesture"),
            gesture_hand=routed.get("hand"),
            gesture_hint=(
                "Xòe tay trái để bảo vệ Linh · Bóp để nối nguồn · Nhặt để lấy oxy"
                if gesture_context in {"INTERACTION", "RESCUE"}
                else "Nắm trái kéo để đi · Tay súng bắn · Rock dùng kỹ năng · Búng lướt"
            ),
        )


# =============================================================================
# Synthetic Landmark Generator & 10-Trial Gesture Benchmark CSV Exporter (G4-03)
# =============================================================================
def synthetic_hand_landmarks(gesture: str) -> list[tuple[float, float]]:
    """Generate clean 21-point normalized hand landmarks for deterministic QA & benchmarks."""
    lm = [(0.50, 0.70)] * 21  # wrist = 0
    # MCP / palm anchors
    lm[9] = (0.50, 0.50)   # middle MCP (hand size = 0.20)
    lm[17] = (0.60, 0.55)  # pinky MCP
    lm[3] = (0.44, 0.58)   # thumb IP
    lm[4] = (0.45, 0.56)   # thumb tip (curled default)

    # Default curled PIP & TIP for index, middle, ring, pinky
    curled = {
        "index": ((0.46, 0.48), (0.46, 0.55)),
        "middle": ((0.50, 0.47), (0.50, 0.55)),
        "ring": ((0.54, 0.48), (0.54, 0.56)),
        "pinky": ((0.58, 0.50), (0.58, 0.58)),
    }
    extended = {
        "index": ((0.46, 0.48), (0.46, 0.25)),
        "middle": ((0.50, 0.47), (0.50, 0.22)),
        "ring": ((0.54, 0.48), (0.54, 0.25)),
        "pinky": ((0.58, 0.50), (0.58, 0.30)),
    }
    for name, (tip, pip) in _FINGERS.items():
        lm[pip], lm[tip] = curled[name]

    g = gesture.upper()
    if g == "GUN":
        lm[6], lm[8] = extended["index"]
    elif g == "V":
        lm[6], lm[8] = extended["index"]
        lm[10], lm[12] = extended["middle"]
    elif g == "OPEN":
        for name, (tip, pip) in _FINGERS.items():
            lm[pip], lm[tip] = extended[name]
        lm[4] = (0.34, 0.50)
    elif g == "PINCH":
        lm[6] = (0.46, 0.48)
        lm[8] = (0.46, 0.42)
        lm[4] = (0.465, 0.425)  # distance to lm[8] < 0.25 * 0.20
    elif g == "FIST":
        pass  # all curled
    return lm


DEFAULT_BENCHMARK_GESTURES: tuple[str, ...] = (
    "FIST",
    "GUN",
    "OPEN",
    "V",
    "PINCH",
    "FIST",
    "GUN",
    "OPEN",
    "V",
    "PINCH",
)


def run_gesture_benchmark(
    out_csv_path: str | Path,
    trials: list[tuple[str, list[tuple[float, float]]]] | None = None,
    classifier: Callable[[list[tuple[float, float]]], str] = classify_static,
) -> dict[str, Any]:
    """Run >=10 gesture trials and export CSV with columns: expected,detected,latency_ms,false_idle."""
    if trials is None:
        trials = [(g, synthetic_hand_landmarks(g)) for g in DEFAULT_BENCHMARK_GESTURES]

    rows: list[dict[str, Any]] = []
    correct = 0
    false_idles = 0
    total_ms = 0.0

    for expected, lm in trials:
        t0 = time.perf_counter()
        detected = classifier(lm)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        false_idle = int(expected != "NONE" and detected == "NONE")
        if detected == expected:
            correct += 1
        false_idles += false_idle
        total_ms += latency_ms
        rows.append(
            {
                "expected": expected,
                "detected": detected,
                "latency_ms": round(latency_ms, 4),
                "false_idle": false_idle,
            }
        )

    out_path = Path(out_csv_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["expected", "detected", "latency_ms", "false_idle"])
        writer.writeheader()
        writer.writerows(rows)

    n = max(1, len(rows))
    return {
        "trials": len(rows),
        "accuracy": correct / n,
        "mean_latency_ms": round(total_ms / n, 4),
        "false_idle_rate": false_idles / n,
        "csv_path": str(out_path),
        "rows": rows,
    }
