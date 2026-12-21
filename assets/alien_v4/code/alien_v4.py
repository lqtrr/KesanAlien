"""Pygame adapter. Import after placing the entire pack in assets/alien_v4.
The clock and its tests run without a display or pygame installation.
"""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

CLIPS = read("manifest.json")["clips"]
RULES = read("rules.json")
WORLD = read("world/level.json")
ACTIONS = ("shoot", "melee", "guard", "special", "dash")
INPUTS = {"GUN": "shoot", "FIST": "melee", "OPEN": "guard", "V": "special",
          "r_swipe": "dash"}

class Animation:
    """One clock per actor. Call start once per accepted action, not each draw."""
    def __init__(self, key):
        self.start(key)

    def start(self, key, duration=None):
        a = CLIPS[key]
        self.key, self.spec = key, a
        self.time, self.fired = 0., False
        self.duration = duration if duration is not None else a["frames"] / a["fps"]
        if self.duration <= 0:
            raise ValueError("duration must be positive")
        self.cancelled = False

    @property
    def done(self):
        return self.cancelled or (not self.spec["loop"] and self.time >= self.duration)

    @property
    def frame(self):
        n = self.spec["frames"]
        pos = int(self.time * n / self.duration + 1e-9)
        return pos % n if self.spec["loop"] else min(n-1, pos)

    def cancel(self):
        self.cancelled = True

    def advance(self, dt, *, dx=None, stride=90.0):
        """Return a single gameplay event even when a long frame crosses release."""
        if self.done or dt < 0:
            return None
        if dx is not None and self.key.endswith(("/move","/run")):
            if stride <= 0:
                raise ValueError("stride must be positive")
            dt = self.duration * abs(dx) / stride
        self.time += dt
        at = self.spec["event_frame"]
        if at is not None and not self.fired and self.time+1e-9 >= self.duration*at/self.spec["frames"]:
            self.fired = True
            return self.spec["event"]
        return None

@lru_cache(maxsize=16)
def _atlas(key):
    import pygame
    return pygame.image.load(str(ROOT / CLIPS[key]["sheet"])).convert_alpha()

@lru_cache(maxsize=384)
def frame_image(key, index, height, face):
    """Cache quantized integer output heights. Call after pygame.display.set_mode."""
    import pygame
    a = CLIPS[key]
    c, s = a["columns"], a["cell"]
    if not 0 <= index < a["frames"]:
        raise IndexError(index)
    rect = pygame.Rect(index % c * s, index // c * s, s, s)
    pixels = max(1, round(s * height / a["ref_height"]))
    image = pygame.transform.smoothscale(_atlas(key).subsurface(rect), (pixels,pixels))
    x, y = a["anchor"]
    if face != a["face"]:
        image = pygame.transform.flip(image, True, False)
        x = s-x
    return image, (round(x*pixels/s), round(y*pixels/s))

def draw(screen, anim, x, y, height, face=None):
    """x,y is the foot pivot except for centered flyers and effects."""
    image, (ax,ay) = frame_image(anim.key, anim.frame, round(height), face or anim.spec["face"])
    return screen.blit(image,(round(x)-ax,round(y)-ay))

def actor_pivot(actor, feet_y, hitbox_height, action):
    if actor=="bigchill" or (actor=="flyer" and action!="death"):
        return feet_y-hitbox_height/2
    return feet_y

def sound_path(key):
    return ROOT / "audio" / (key.replace("/","_")+".wav")
