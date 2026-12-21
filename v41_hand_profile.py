"""Choose physical hands before recognition and apply user bindings afterwards."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from v41_input import load_gesture_bindings


class HandTracker:
    """Preserve the selected hand across frames. Never mix histories from different hands."""
    def __init__(self):
        self.source = None
        self.candidate = None
        self.since = self.last = None
        self.was_dual = False

    def select(self, left, right, now, mode='auto'):
        if self.last is not None and not 0 <= now - self.last <= .30:
            self.__init__()
            changed = True
        else:
            changed = False
        self.last = now
        both = left is not None and right is not None
        if both and mode != 'one':
            current = 'both'
            self.was_dual = True
        elif mode == 'two' or (left is None and right is None):
            current = None
        elif both and self.source in ('left', 'right'):
            current = self.source
        else:
            current = 'right' if right is not None else 'left'
        if self.candidate != current:
            self.candidate, self.since = current, now
        # A momentary hand loss during two-hand play must not turn a punch
        # into movement. Release immediately, then allow a deliberate change.
        if current in ('left', 'right'):
            if mode == 'auto' and self.was_dual and now - self.since < .4:
                current = None
            else:
                self.was_dual = False
        changed = changed or self.source != current
        self.source = current
        if current is None:
            return None, None, False, changed
        if current == 'both':
            return left, right, False, changed
        palm = left if current == 'left' else right
        return palm, palm, True, changed


MODES = {'auto': 'Tự động', 'one': 'Một tay', 'two': 'Hai tay'}
SENSITIVITY = {'normal': 'Vừa', 'high': 'Nhạy', 'low': 'Chậm'}
LABELS = {'transform': 'Biến hình', 'shoot': 'Bắn', 'special': 'Chiêu riêng',
          'guard': 'Đỡ đòn', 'dash': 'Lướt', 'melee': 'Cận chiến',
          'interact': 'Tương tác', 'journal': 'Nhật ký / bảng tập'}
POSES = {'ell': 'Chữ L', 'gun': 'Tay súng', 'rock': 'Rock', 'open': 'Xòe',
         'thumb': 'Cái lên', 'ok': 'OK', 'pinch': 'Chụm', 'hi': 'Hi'}
NAMES = {**POSES, 'fist': 'Nắm', 'one': 'Trỏ', 'down_thumb': 'Cái xuống',
         'shoot': 'Giật tay', 'pick': 'Nhặt', 'snap': 'Búng', 'squeeze': 'Bóp'}
LOGICAL_POSE = {'transform': 'ell', 'shoot': 'gun', 'special': 'rock', 'guard': 'open',
                'dash': 'thumb', 'melee': 'ok', 'interact': 'pinch', 'journal': 'hi'}
DEFAULT_PATH = Path(__file__).with_name('gesture-overrides.json')


class HandProfile:
    """Keep editable choices separate from the live profile until confirmed."""
    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)
        self.defaults = load_gesture_bindings()['hand_profile']
        self._live = self.defaults.copy()
        self._wheel_trigger = None
        self._owner = None
        self._shared_owner = None
        self._last_pose = {}
        self._blocked = {}
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if (isinstance(data, dict) and data.keys() == self.defaults.keys()
                    and data['mode'] in MODES and data['sensitivity'] in SENSITIVITY
                    and self.valid_poses(data)):
                self._live = data
        except (OSError, ValueError, TypeError, KeyError):
            pass
        self.discard()

    @staticmethod
    def valid_poses(data):
        values = [data[k] for k in LABELS]
        distinct = len(LABELS) - int(data['interact'] == data['melee'])
        return set(values) <= set(POSES) and len(set(values)) == distinct

    def toggle_shared(self):
        if self.draft['melee'] != self.draft['interact']:
            self.draft['interact'] = self.draft['melee']
        else:
            free = set(POSES) - {self.draft[k] for k in LABELS}
            self.draft['interact'] = free.pop()

    @property
    def mode(self):
        return self.draft['mode']

    @property
    def active_mode(self):
        return self._live['mode']

    def rows(self):
        return [('mode', 'Số tay', MODES[self.mode]),
                ('sensitivity', 'Độ nhạy kéo', SENSITIVITY[self.draft['sensitivity']]),
                *((key, label, POSES[self.draft[key]]) for key, label in LABELS.items())]

    def cycle(self, key, step=1):
        choices = list({'mode': MODES, 'sensitivity': SENSITIVITY}.get(key, POSES))
        old = self.draft[key]
        new = choices[(choices.index(old) + step) % len(choices)]
        if key in LABELS:
            # A shared pair swaps as a unit, even when the next pose is unused.
            for k in LABELS:
                if self.draft[k] == new:
                    self.draft[k] = old
                elif self.draft[k] == old:
                    self.draft[k] = new
        else:
            self.draft[key] = new

    def reset(self):
        self.draft = self.defaults.copy()

    def discard(self):
        self.draft = self._live.copy()

    def save(self):
        if not self.valid_poses(self.draft):
            return False
        # The preferences are independent of campaign saves and written atomically.
        tmp = None
        try:
            with NamedTemporaryFile('w', encoding='utf-8', dir=self.path.parent,
                                    prefix='.gesture-', suffix='.tmp', delete=False) as out:
                tmp = Path(out.name)
                json.dump(self.draft, out, ensure_ascii=False, indent=2)
            tmp.replace(self.path)
        except OSError:
            if tmp:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
            return False
        self._live = self.draft.copy()
        return True

    def hint(self, context, solo, wheel=False):
        if wheel or context == 'MENU':
            return ('Trỏ tới · Cái lên lùi · OK chọn · Cái xuống hủy' if solo else
                    'Trỏ trái / phải để duyệt · OK chọn · Cái xuống hủy')
        names = {k: POSES[self._live[k]] for k in LABELS}
        if context == 'INTERACTION':
            return f"{names['interact']} để tương tác · {names['guard']} để đỡ · {names['shoot']} bắn"
        move = 'Nắm kéo để chạy và bắn' if solo else 'Nắm kéo trái để chạy'
        return f"{move} · {names['transform']} đổi dạng · {names['special']} dùng chiêu"

    def adapt(self, raw, wheel=False):
        s = raw.copy()
        left, right = s.get('left_gesture') or 'none', s.get('right_gesture') or 'none'
        solo = bool(s.get('solo'))
        context = s.get('gesture_context', 'COMBAT')
        physical = s.get('object_gesture') or s.get('action_gesture') or (right if right != 'none' else left)
        s['physical_gesture'] = NAMES.get(physical, '')
        if s.get('warning') or not (s.get('has_L') and s.get('has_R')):
            self._wheel_trigger = None
            self._owner = self._shared_owner = None
            self._last_pose.clear()
            self._blocked.clear()
            return s
        # A confirmation held on exit must not become a punch or a new
        # interaction, even when the player remapped the logical action.
        owner = 'menu' if context == 'MENU' else 'wheel' if wheel else 'play'
        if owner != self._owner:
            if self._owner in ('menu', 'wheel') or (self._owner == 'play' and owner == 'menu'):
                commands = ('ok', 'pinch', 'hi', 'down_thumb')
                if self._owner == 'play':
                    commands += (self._live['interact'], self._live['journal'])
                self._blocked = {k: v for k, v in self._last_pose.items() if v in commands}
            self._owner = owner
        for side, value in (('left', left), ('right', right)):
            if value != 'none':
                self._last_pose[side] = value
                if self._blocked.get(side) != value:
                    self._blocked.pop(side, None)
        if self._blocked.get('left') == left:
            left = 'none'
            s['lg'] = 'NONE'
        if self._blocked.get('right') == right:
            right = 'none'
            s.update(rg='NONE', object_gesture=None, action_gesture=None)
        if solo:
            # The camera feeds the same landmarks to the two recognizers in
            # solo mode. Only dispatch one logical action per physical pose.
            s.update(lg='NONE', rg='NONE', both_fists=False, fingers=-1, r_swipe=False,
                     wrist_y=.5, fly=0)
        if context == 'MENU' or wheel:
            if wheel and self._wheel_trigger and left == self._wheel_trigger:
                left = 'ell'
                if solo:
                    right = 'none'
            else:
                self._wheel_trigger = None
                if solo:
                    pose = right if right != 'none' else left
                    if pose == 'thumb' and wheel:
                        left, right = 'one', 'none'
                    elif pose == 'hi' and not wheel:
                        left, right = 'hi', 'none'
                    else:
                        left, right = 'none', pose
            s.update(left_gesture=left, right_gesture=right, action_gesture=None, object_gesture=None)
            return s

        stick = s.get('stick') or {}
        if stick.get('engaged'):
            gain = {'low': .78, 'normal': 1., 'high': 1.48}[self._live['sensitivity']]
            s['stick'] = stick = dict(stick, x=max(-1., min(1., stick['x'] * gain)))
        bindings = {self._live[k]: LOGICAL_POSE[k] for k in LABELS}
        shared = self._live['melee'] == self._live['interact']
        if shared:
            pose = self._live['melee']
            at_station = context == 'INTERACTION' and not s.get('defending')
            bindings[pose] = 'pinch' if at_station else 'ok'
            # One held pose belongs to the original action until release.
            # Ignore detector gaps shorter than a deliberate neutral pose.
            held = right == pose or (solo and left == pose)
            if held:
                if self._shared_owner is None:
                    self._shared_owner = at_station
                if self._shared_owner != at_station:
                    right = 'none'
                    if solo:
                        left = 'none'
                    s.update(rg='NONE', lg='NONE')
                s.update(object_gesture=None, action_gesture=None, r_swipe=False)
                self._neutral_at = None
            elif right != 'none' or (solo and left != 'none'):
                self._shared_owner = None
            else:
                now = s.get('captured_at')
                if now is not None:
                    if getattr(self, '_neutral_at', None) is None:
                        self._neutral_at = now
                    if now - self._neutral_at >= .15:
                        self._shared_owner = None
            # Keep the original pinch usable unless assigned to another action.
            for unused in POSES.keys() - bindings.keys():
                if unused != 'pinch':
                    bindings[unused] = 'none'
        self._wheel_trigger = self._live['transform'] if left == self._live['transform'] else None
        if solo:
            pose = bindings.get(right, right) if right != 'none' else bindings.get(left, left)
            left, right = 'none', 'none'
            if stick.get('engaged') or pose == 'fist':
                left = 'fist'
                # An open hand closing to start moving must never also operate
                # a nearby terminal. Deliberate pinch works at every terminal.
                s.update(object_gesture=None, action_gesture=None, aim_vec=None)
                if abs(stick.get('x', 0)) > .12:
                    right = 'gun'
            elif pose in ('ell', 'hi'):
                left = pose
            elif pose == 'ok':
                right = 'fist'
            elif pose != 'pinch' or context == 'INTERACTION':
                right = pose
        else:
            left = bindings.get(left, left)
            right = bindings.get(right, right)
            if right == 'ok' and (shared or self._live['melee'] != 'ok'):
                right = 'fist'
        if self._live['shoot'] != 'gun':
            s['aim_vec'] = None
            if s.get('action_gesture') == 'shoot':
                s['action_gesture'] = None
        if self._live['interact'] != 'pinch':
            s['object_gesture'] = None
        s.update(left_gesture=left, right_gesture=right)
        return s
