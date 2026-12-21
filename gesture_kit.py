"""GestureKit 15 live rules (kit0244). One reader per physical hand.

Coordinates are normalized in an already mirrored image. Set frame_height to the
actual camera height so the 8-pixel rejection threshold matches the JS kit.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
from math import atan2, degrees, dist, exp, hypot, isfinite

POSES = frozenset('open pinch gun thumb down_thumb hi fist ok ell rock'.split())
ACTIONS = frozenset(('shoot', 'snap'))
OBJECTS = frozenset(('pick', 'squeeze', 'one'))


@dataclass(slots=True)
class _Palm:
    t: float
    x: float
    y: float
    size: float
    gap: float
    pose: str | None
    closed: bool
    points: tuple


def _palm(lm, t, aspect, height):
    try:
        if lm is None or len(lm) != 21 or not isfinite(aspect) or aspect <= 0:
            return None
        p = tuple((float(q[0])*aspect, float(q[1])) for q in lm)
        if not all(isfinite(x) and isfinite(y) for x, y in p):
            return None
    except (TypeError, ValueError, IndexError, KeyError, OverflowError):
        return None
    size = dist(p[0], p[9])
    if not isfinite(size) or size*height < 8 or dist(p[5], p[17]) < .12*size:
        return None

    def d(i, j):
        return dist(p[i], p[j]) / size

    def straight(i):
        length = sum(d(k-1, k) for k in range(i-2, i+1))
        return d(i-3, i) / max(.001/(height*size), length)

    tips = (8, 12, 16, 20)
    bits = tuple(d(i, 0) > max(1.1*d(i-2, 0), 1.2) for i in tips)
    mask = sum((8 >> i) for i, bit in enumerate(bits) if bit)
    gap = d(4, 8)
    thumb = d(4, 0) > 1.12*d(3, 0) and d(4, 17) > d(3, 17)
    x, y = p[0]
    angle = degrees(atan2(p[9][0]-x, y-p[9][1]))
    label = None
    if gap < .30 and max(d(4, 0), d(8, 0)) > 1.03:
        label = 'ok' if sum(bits[1:]) >= 2 else 'pinch'
    elif mask == 0:
        dy = p[4][1] - p[2][1]
        if abs(dy) > max(.57*size, abs(p[4][0]-p[2][0])) and d(4, 0) > 1:
            label = 'thumb' if dy < 0 else 'down_thumb'
        else:
            label = 'fist'
    elif mask == 8:
        if abs(p[8][0]-x) > abs(p[8][1]-y):
            label = 'gun' if thumb else 'point'
        else:
            label = 'ell' if thumb else 'one'
    elif mask == 9:
        label = 'rock'
    elif mask == 15 and thumb:
        label = 'hi' if d(8, 20) < 1.21 and abs(angle) < 35 else 'open'
    # Movement requires both recognition as a fist and zero extended fingers.
    closed = label == 'fist' and all(d(i, 0) < 1.2 for i in tips)
    if closed:
        raised = any(straight(i) > .85 and d(0,i) > d(0,i-2)+.12 and d(i,i-3) > .36 for i in tips)
        closed = not raised and not (straight(4) > .83 and d(4,2) > .34 and d(4,9) > .52 and d(4,17) > d(3,17)+.04)
    return _Palm(t, x, y, size, gap, label, closed, p)


class KitHand:
    def __init__(self, frame_height=1000):
        self.frame_height = frame_height
        self.history = deque(maxlen=220)
        self.reset()

    def reset(self):
        self.history.clear()
        self.locked = self.released = self.group = self.aspect = None

    def _held(self, hand):
        threshold = 600 if hand.pose == 'hi' else 240
        for previous in reversed(self.history):
            if previous.pose != hand.pose or hypot(previous.x-hand.x, previous.y-hand.y) > .38*hand.size:
                break
            if hand.t - previous.t >= threshold:
                return hand.pose
        return None

    def _motion(self, b):
        action = self.group == 'action'
        for a in self.history:
            dt = b.t-a.t
            if dt < (130 if action else 120):
                break
            if dt > (1450 if action else 1650):
                continue
            x, y = (b.x-a.x)/a.size, (b.y-a.y)/a.size
            if action:
                if a.pose == b.pose == 'gun' and y < -.60 and abs(x) < .60:
                    return 'shoot'
                if a.pose == 'pinch' and b.pose in ('one', 'ell') and dt < 480 and b.gap > 1:
                    return 'snap'
            else:
                if a.pose == 'open' and b.pose == 'fist' and abs(x)+abs(y) < .4:
                    return 'squeeze'
                if a.pose == b.pose == 'pinch' and y < -.85 and abs(x) < .45:
                    return 'pick'
        return None

    def update(self, lm, now_ms, group='pose', aspect=1.0):
        group = {'1':'pose', '2':'action', '3':'object', 'poses':'pose', 'actions':'action',
                 'objects':'object'}.get(str(group), group)
        if group not in ('pose','action','object') or not isfinite(now_ms):
            self.reset()
            return dict(pose=None, event=None, group=None, raw=None, closed=False)
        if (self.group != group or aspect != self.aspect or
            self.history and not 0 <= now_ms-self.history[-1].t <= 300 or
            self.released is not None and now_ms-self.released >= 150):
            self.reset()
        self.group, self.aspect = group, aspect
        hand = _palm(lm, now_ms, aspect, self.frame_height)
        if hand is None:
            self.history.clear()
            if self.released is None:
                self.released = now_ms
            return dict(pose=None, event=None, group=group, raw=None, closed=False)
        self.released = None
        self.history.append(hand)
        while now_ms-self.history[0].t > 1800:
            self.history.popleft()
        held = self._held(hand)
        pose = held if held in POSES or held == 'one' else None
        event = None
        if group == 'pose':
            if pose != 'one' and pose and pose != self.locked:
                self.locked = pose
        elif self.locked is None:
            event = self._motion(hand)
            if group == 'object' and held == 'one':
                event = 'one'
            self.locked = event
        return dict(pose=pose, event=event, group=group, raw=hand.pose, closed=hand.closed)


class PalmStick:
    """Stick in units of frame height, neutralized immediately on hand loss."""
    def __init__(self, frame_height=1000, smoothing_ms=68):
        self.frame_height = frame_height
        self.smoothing_ms = max(0, min(500, smoothing_ms))
        self.reset()

    def reset(self):
        self.center = self.last = self.blink_start = self.aspect = None
        self.x = self.y = self.side = 0
        self.armed = True
        self.locked = False

    def update(self, lm, now_ms, active=True, aspect=1.0):
        out = dict(x=0., y=0., jump=False, crouch=False, blink=0, engaged=False)
        hand = _palm(lm, now_ms, aspect, self.frame_height) if active and isfinite(now_ms) else None
        # Accept a relaxed thumb when the four fingers are curled. Keep
        # rejecting a raised finger and any ambiguous pinch, gun or OK.
        loose = (hand and hand.pose == 'fist' and all(
            dist(hand.points[i], hand.points[0]) < 1.16 * hand.size for i in (8, 12, 16, 20)))
        if not hand or not (hand.closed or loose):
            self.reset()
            return out
        if self.aspect != aspect or self.last is not None and not 0 <= now_ms-self.last <= 500:
            self.reset()
        self.aspect = aspect
        out['engaged'] = True
        x, y = (sum(hand.points[i][j] for i in (0,5,9,13,17))/5 for j in (0,1))
        if self.center is None:
            self.center, self.last = (x,y), now_ms
            return out
        dx, dy = x-self.center[0], y-self.center[1]
        distance = hypot(dx,dy)
        amount = min(1., max(0., (distance-.047)/.148))
        magnitude = amount*amount*(3-2*amount)
        blend = 1-exp(-(now_ms-self.last)/self.smoothing_ms) if self.smoothing_ms else 1
        self.x += (dx/(distance or 1)*magnitude-self.x)*blend
        self.y += (dy/(distance or 1)*magnitude-self.y)*blend
        if not magnitude and hypot(self.x,self.y) < .018:
            self.x = self.y = 0.
        out.update(x=self.x, y=self.y)
        if self.armed and abs(self.y) >= .52:
            out['jump' if self.y < 0 else 'crouch'] = True
            self.armed = False
        elif abs(self.y) <= .22:
            self.armed = True
        if abs(dx) < .75*.22:
            self.locked = False
        if now_ms-self.last > 250:
            self.blink_start = None
        self.last = now_ms
        if self.locked or out['jump'] or out['crouch'] or abs(dx/.22) < 1-1e-8 or abs(dy) > abs(dx)*.5:
            self.blink_start = None
        elif self.blink_start is None or self.side*dx < 0:
            self.blink_start, self.side = now_ms, (1 if dx > 0 else -1)
        elif now_ms-self.blink_start >= 180:
            self.locked = True
            out['blink'] = self.side
        return out
