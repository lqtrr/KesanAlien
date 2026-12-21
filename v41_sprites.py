"""V4.1 Sprite & Animation Engine for Ke San Alien.

Wraps `assets/alien_v4/code/alien_v4.py` (`Animation`, `CLIPS`, `RULES`,
`frame_image`, `draw`, `actor_pivot`) and provides:
  - All 7 player forms x 10 actions, 5 enemies, crew_idle/crew_run
  - All 37 FX overlays (35 skills + transform + impact) & 35 skill icons
  - Foot-pivot vs center-pivot (`bigchill`, living `flyer`)
  - Two-direction flip, anti-foot-slide (`dx`-driven run clock), flyer wing hover
  - Stealth alpha rendering, hit-flash, Way Big foot stomp VFX placement
  - Clean `hit` vs `death` state playback and safe clip fallbacks
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import importlib.util
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pygame

# ---------------------------------------------------------------------------
# Load vendored alien_v4 adapter safely
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
ASSET_ROOT = _HERE / "assets" / "alien_v4"
_ADAPTER_PATH = ASSET_ROOT / "code" / "alien_v4.py"


def _load_alien_v4():
    spec = importlib.util.spec_from_file_location("_alien_v4_pack", str(_ADAPTER_PATH))
    if spec is None or spec.loader is None:
        raise FileNotFoundError(f"Cannot load alien_v4 adapter at {_ADAPTER_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


alien_v4 = _load_alien_v4()

Animation = alien_v4.Animation
CLIPS: Dict[str, dict] = alien_v4.CLIPS
RULES: Dict[str, dict] = alien_v4.RULES
WORLD: Dict[str, object] = alien_v4.WORLD
ACTIONS: Tuple[str, ...] = tuple(alien_v4.ACTIONS)
INPUTS: Dict[str, str] = dict(alien_v4.INPUTS)
frame_image = alien_v4.frame_image
draw = alien_v4.draw
actor_pivot = alien_v4.actor_pivot
sound_path = alien_v4.sound_path

PLAYER_FORMS: Tuple[str, ...] = (
    "human",
    "swampfire",
    "humungousaur",
    "bigchill",
    "feedback",
    "waybig",
    "alienx",
)
PLAYER_ACTIONS: Tuple[str, ...] = (
    "idle",
    "move",
    "jump",
    "shoot",
    "melee",
    "guard",
    "special",
    "dash",
    "hit",
    "death",
)
ENEMY_KINDS: Tuple[str, ...] = ("walker", "flyer", "brute", "stealth", "boss")
SKILL_ACTIONS: Tuple[str, ...] = ("shoot", "melee", "guard", "special", "dash")

# Default stride (pixels per full move cycle) tuned per actor height
_DEFAULT_STRIDE: Dict[str, float] = {
    "human": 88.0,
    "swampfire": 96.0,
    "humungousaur": 118.0,
    "bigchill": 100.0,
    "feedback": 94.0,
    "waybig": 150.0,
    "alienx": 100.0,
    "walker": 78.0,
    "flyer": 95.0,
    "brute": 110.0,
    "stealth": 86.0,
    "boss": 140.0,
    "crew": 84.0,
}


def default_hitbox_height(actor: str) -> float:
    """Return canonical hitbox height from RULES for a player form or enemy."""
    forms = RULES.get("FORMS", {})
    if actor in forms:
        return float(forms[actor]["size"][1])
    espec = RULES.get("ESPEC", {})
    if actor in espec:
        return float(espec[actor]["h"])
    if actor == "crew":
        return 64.0
    return 64.0


def resolve_clip(actor: str, action: str) -> str:
    """Resolve an `(actor, action)` pair to a valid key in `CLIPS` with safe fallbacks."""
    if not actor:
        actor = "human"
    if not action:
        action = "idle"

    # Direct hit
    key = f"{actor}/{action}"
    if key in CLIPS:
        return key

    # Common aliases (run <-> move, attack <-> melee, die -> death)
    aliases = {
        "run": "move",
        "move": "run",
        "walk": "move",
        "die": "death",
        "dead": "death",
        "hurt": "hit",
        "melee": "attack",
        "shoot": "attack",
        "attack": "melee",
    }
    alt = aliases.get(action)
    if alt and f"{actor}/{alt}" in CLIPS:
        return f"{actor}/{alt}"

    # Actor idle fallback
    if f"{actor}/idle" in CLIPS:
        return f"{actor}/idle"

    # FX direct key fallback
    if action in CLIPS:
        return action
    if f"fx/{actor}_{action}" in CLIPS:
        return f"fx/{actor}_{action}"

    return "human/idle"


def fx_placement(
    form: str,
    action: str,
    x: float,
    feet_y: float,
    hitbox_h: Optional[float] = None,
    face: int = 1,
) -> Tuple[float, float, float, Optional[str]]:
    """Compute `(fx_x, fx_y, fx_height, fx_key)` for a form's skill overlay.

    Special cases:
      - `waybig/melee` (Giậm chân): anchored at foot stomp impact `(x + face*42, feet_y - 12)`.
      - `guard` skills: centered on the character body.
      - `shoot` / `special`: forward muzzle offset.
      - `dash`: trailing behind/around body center.
    """
    h = float(hitbox_h if hitbox_h is not None else default_hitbox_height(form))
    fdir = 1 if face >= 0 else -1
    fx_key = f"fx/{form}_{action}"
    if fx_key not in CLIPS:
        clip_spec = CLIPS.get(resolve_clip(form, action), {})
        fx_key = clip_spec.get("effect")
        if fx_key not in CLIPS:
            fx_key = None

    center_y = feet_y - h * 0.52

    if form == "waybig" and action == "melee":
        return (x + fdir * 42.0, feet_y - 12.0, max(120.0, h * 0.85), fx_key)
    if action == "guard":
        return (x, center_y, max(86.0, h * 1.25), fx_key)
    if action == "melee":
        return (x + fdir * (h * 0.48), center_y, max(84.0, h * 1.05), fx_key)
    if action == "shoot":
        return (x + fdir * (h * 0.55), feet_y - h * 0.58, max(72.0, h * 0.90), fx_key)
    if action == "special":
        return (x + fdir * (h * 0.52), center_y, max(110.0, h * 1.35), fx_key)
    if action == "dash":
        return (x - fdir * (h * 0.22), center_y, max(88.0, h * 1.10), fx_key)
    return (x, center_y, max(80.0, h), fx_key)


@dataclass
class ActorState:
    """Tracks one actor's animation clock, facing, and death/hit lock."""

    actor_id: str
    actor_kind: str
    action: str
    anim: Animation
    face: int = 1
    dead: bool = False
    gait_phase: float = 0.0


@dataclass
class FxInstance:
    """One-shot or looping FX overlay instance in world coordinates."""

    anim: Animation
    x: float
    y: float
    height: float
    face: int = 1
    alpha: int = 255
    follow_actor: Optional[str] = None
    offset_x: float = 0.0
    offset_y: float = 0.0

    @property
    def done(self) -> bool:
        # Spawned world overlays play once even if the atlas loops.
        return self.anim.done or self.anim.time + 1e-9 >= self.anim.duration


@lru_cache(maxsize=256)
def _load_icon_surface(rel_path: str, w: int, h: int) -> pygame.Surface:
    full = ASSET_ROOT / rel_path
    if full.exists():
        img = pygame.image.load(str(full)).convert_alpha()
        if img.get_size() != (w, h):
            img = pygame.transform.smoothscale(img, (w, h))
        return img
    # Safe procedural fallback icon
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(surf, (32, 46, 62, 220), surf.get_rect(), border_radius=8)
    pygame.draw.rect(surf, (110, 220, 175, 255), surf.get_rect(), 2, border_radius=8)
    pygame.draw.circle(surf, (110, 220, 175, 220), (w // 2, h // 2), max(4, min(w, h) // 4))
    return surf


# Keep one native-direction gameplay size per frame. Full atlases would take
# about 252 MB and the adapter evicts them as soon as 16 clips are active.
@lru_cache(maxsize=len(CLIPS))
def _gameplay_frames(key):
    actor, action = key.split('/', 1)
    spec = CLIPS[key]
    if actor == 'fx':
        if action in ('impact', 'transform'):
            height = 72 if action == 'impact' else 120
        else:
            form, skill = action.rsplit('_', 1)
            height = round(fx_placement(form, skill, 0, 0)[2])
    else:
        height = round(default_hitbox_height(actor))
    cell = spec['cell']
    width = max(1, round(cell * height / spec['ref_height']))
    atlas = pygame.image.load(str(ASSET_ROOT / spec['sheet'])).convert_alpha()
    frames = []
    for i in range(spec['frames']):
        row, col = divmod(i, spec['columns'])
        tile = atlas.subsurface((col*cell, row*cell, cell, cell))
        frames.append(pygame.transform.smoothscale(tile, (width, width)))
    return tuple(frames)


@lru_cache(maxsize=256)
def _variant(key, index, width, mirrored):
    img = _gameplay_frames(key)[index]
    if img.get_width() != width:
        img = pygame.transform.smoothscale(img, (width, width))
    return pygame.transform.flip(img, True, False) if mirrored else img


class SpriteEngine:
    """Centralized sprite, animation, FX overlay, and icon manager for V4.1."""

    def __init__(self) -> None:
        self.actors: Dict[str, ActorState] = {}
        self.effects: List[FxInstance] = []
        self._prepared = False

    def preload(self) -> None:
        """Warm gameplay clips once after display setup, outside the simulation."""
        if self._prepared:
            return
        for key in CLIPS:
            _gameplay_frames(key)
        self._prepared = True

    # ------------------------------------------------------------------
    # Actor animation management
    # ------------------------------------------------------------------
    def ensure_actor(
        self,
        actor_id: str,
        actor_kind: str = "human",
        action: str = "idle",
        face: int = 1,
    ) -> ActorState:
        state = self.actors.get(actor_id)
        if state is None:
            clip = resolve_clip(actor_kind, action)
            state = ActorState(
                actor_id=actor_id,
                actor_kind=actor_kind,
                action=action,
                anim=Animation(clip),
                face=1 if face >= 0 else -1,
                dead=(action == "death"),
            )
            self.actors[actor_id] = state
        return state

    def remove_actor(self, actor_id: str) -> None:
        self.actors.pop(actor_id, None)

    def clear_actors(self) -> None:
        self.actors.clear()
        self.effects.clear()

    def set_action(
        self,
        actor_id: str,
        actor_kind: str,
        action: str,
        *,
        face: Optional[int] = None,
        force: bool = False,
        duration: Optional[float] = None,
    ) -> ActorState:
        """Set or switch an actor's animation clip without resetting active clips.

        Rules:
          - If actor is in `death`, ignore non-forced transitions so corpse stays on final frame.
          - If `(actor_kind, resolved_clip)` is unchanged and not `force`, keep running clock.
        """
        state = self.actors.get(actor_id)
        if state is None:
            state = self.ensure_actor(actor_id, actor_kind, action, face=1 if face is None else face)
            if duration is not None:
                state.anim.start(state.anim.key, duration=duration)
            return state

        if face is not None:
            state.face = 1 if face >= 0 else -1

        if state.dead and action != "death" and not force:
            return state

        target_clip = resolve_clip(actor_kind, action)
        changed = (state.actor_kind != actor_kind) or (state.anim.key != target_clip)

        if changed or force:
            if state.actor_kind != actor_kind or action in ('death', 'idle'):
                state.gait_phase = 0.0
            state.actor_kind = actor_kind
            state.action = action
            state.dead = (action == "death")
            state.anim.start(target_clip, duration=duration)
            # Attacks can interrupt a stride. Resume at the same contact phase
            # instead of showing the first step on every subsequent shot.
            if target_clip.endswith(('/move', '/run')) and not force:
                state.anim.time = state.gait_phase * state.anim.duration
        else:
            state.action = action
        return state

    def revive_actor(self, actor_id: str, actor_kind: Optional[str] = None) -> None:
        state = self.actors.get(actor_id)
        if state is not None:
            kind = actor_kind or state.actor_kind
            state.dead = False
            self.set_action(actor_id, kind, "idle", force=True)

    def cancel_actor(self, actor_id: str) -> None:
        state = self.actors.get(actor_id)
        if state is not None:
            state.anim.cancel()

    def advance_actor(
        self,
        actor_id: str,
        dt: float,
        *,
        dx: Optional[float] = None,
        stride: Optional[float] = None,
        blocked: bool = False,
    ) -> Optional[str]:
        """Advance an actor's clock and return any triggered event at `event_frame`.

        Anti-foot-slide:
          - For ground actors in `move`/`run`: if `blocked` is True or `dx` is ~0,
            automatically switch to `idle` so feet never slide in place.
          - Otherwise drive `move`/`run` via `dx` and `stride`.
        Flyer wing flapping:
          - Living `flyer` always flaps wings with `dt` even while hovering (`dx == 0`).
        """
        state = self.actors.get(actor_id)
        if state is None or dt < 0:
            return None

        is_move = state.anim.key.endswith(("/move", "/run"))
        is_flyer_hover = (state.actor_kind == "flyer" and not state.dead)

        if is_move and not is_flyer_hover:
            if blocked or (dx is not None and abs(dx) < 0.05):
                idle_key = resolve_clip(state.actor_kind, "idle")
                if state.anim.key != idle_key:
                    state.action = "idle"
                    state.anim.start(idle_key)
                    state.gait_phase = 0.0
                return state.anim.advance(dt)
            use_stride = stride if stride is not None else _DEFAULT_STRIDE.get(state.actor_kind, 90.0)
            event = state.anim.advance(dt, dx=dx, stride=use_stride)
            state.gait_phase = (state.anim.time / state.anim.duration) % 1.
            return event

        # Living flyer hovering or non-move clips: advance by pure time `dt`
        return state.anim.advance(dt)

    def get_frame(
        self,
        clip_key: str,
        index: int,
        height: float,
        face: int = 1,
    ) -> Tuple[pygame.Surface, Tuple[int, int]]:
        """Safe wrapper over `alien_v4.frame_image` with clamped frame index."""
        key = clip_key if clip_key in CLIPS else "human/idle"
        spec = CLIPS[key]
        clamped = max(0, min(spec["frames"] - 1, int(index)))
        fdir = 1 if face >= 0 else -1
        height = max(8, round(height))
        # Keep full resolution for enlarged character portraits and previews.
        if not self._prepared or (not key.startswith('fx/') and height > 1.25 * default_hitbox_height(key.split('/')[0])):
            return frame_image(key, clamped, height, fdir)
        cell = spec['cell']
        width = max(1, round(cell * height / spec['ref_height']))
        x, y = spec['anchor']
        mirror = fdir != spec['face']
        img = _gameplay_frames(key)[clamped]
        if mirror or img.get_width() != width:
            img = _variant(key, clamped, width, mirror)
        if mirror:
            x = cell - x
        return img, (round(x * width / cell), round(y * width / cell))

    def draw_actor(
        self,
        surface: pygame.Surface,
        actor_id: str,
        x: float,
        feet_y: float,
        *,
        height: Optional[float] = None,
        face: Optional[int] = None,
        alpha: int = 255,
        flash: float = 0.0,
        scale: float = 1.0,
    ) -> pygame.Rect:
        """Draw actor at screen `(x, feet_y)` with proper foot/center pivot & flip."""
        state = self.actors.get(actor_id)
        if state is None:
            return pygame.Rect(round(x), round(feet_y), 0, 0)

        h = float(height if height is not None else default_hitbox_height(state.actor_kind)) * float(scale)
        fdir = (1 if face >= 0 else -1) if face is not None else state.face
        pivot_y = actor_pivot(state.actor_kind, feet_y, h, state.action)

        img, (ax, ay) = self.get_frame(state.anim.key, state.anim.frame, h, fdir)
        draw_pos = (round(x) - ax, round(pivot_y) - ay)

        a_clamped = max(0, min(255, int(alpha)))
        if a_clamped <= 0:
            return pygame.Rect(draw_pos[0], draw_pos[1], img.get_width(), img.get_height())

        if a_clamped < 255 or flash > 0.01:
            tmp = img.copy()
            if flash > 0.01:
                tint_val = min(255, int(255 * min(1.0, flash)))
                tmp.fill((tint_val, tint_val, tint_val, 0), special_flags=pygame.BLEND_RGBA_ADD)
            if a_clamped < 255:
                tmp.set_alpha(a_clamped)
            return surface.blit(tmp, draw_pos)

        return surface.blit(img, draw_pos)

    def draw_clip_direct(
        self,
        surface: pygame.Surface,
        clip_key: str,
        frame_idx: int,
        x: float,
        y: float,
        height: float,
        face: int = 1,
        alpha: int = 255,
    ) -> pygame.Rect:
        """Stateless draw helper (useful for UI previews, profile cards, thumbnails)."""
        img, (ax, ay) = self.get_frame(clip_key, frame_idx, height, face)
        pos = (round(x) - ax, round(y) - ay)
        if alpha < 255:
            tmp = img.copy()
            tmp.set_alpha(max(0, min(255, int(alpha))))
            return surface.blit(tmp, pos)
        return surface.blit(img, pos)

    # ------------------------------------------------------------------
    # FX Overlay management
    # ------------------------------------------------------------------
    def spawn_fx(
        self,
        clip_key: str,
        x: float,
        y: float,
        *,
        height: float = 120.0,
        face: int = 1,
        duration: Optional[float] = None,
        alpha: int = 255,
        follow_actor: Optional[str] = None,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
    ) -> Optional[FxInstance]:
        if clip_key not in CLIPS:
            return None
        anim = Animation(clip_key)
        if duration is not None:
            anim.start(clip_key, duration=duration)
        inst = FxInstance(
            anim=anim,
            x=float(x),
            y=float(y),
            height=float(height),
            face=1 if face >= 0 else -1,
            alpha=max(0, min(255, int(alpha))),
            follow_actor=follow_actor,
            offset_x=float(offset_x),
            offset_y=float(offset_y),
        )
        self.effects.append(inst)
        return inst

    def spawn_skill_fx(
        self,
        form: str,
        action: str,
        x: float,
        feet_y: float,
        hitbox_h: Optional[float] = None,
        face: int = 1,
    ) -> Optional[FxInstance]:
        fx_x, fx_y, fx_h, fx_key = fx_placement(form, action, x, feet_y, hitbox_h, face)
        if fx_key is None:
            return None
        follows = action in ('guard', 'shoot') or (action == 'melee' and form != 'waybig')
        return self.spawn_fx(fx_key, fx_x, fx_y, height=fx_h, face=face,
                             follow_actor='player' if follows else None,
                             offset_x=fx_x-x, offset_y=fx_y-feet_y)

    def spawn_transform_fx(self, x: float, feet_y: float, hitbox_h: float = 80.0) -> Optional[FxInstance]:
        return self.spawn_fx("fx/transform", x, feet_y - hitbox_h * 0.5, height=max(120.0, hitbox_h * 1.5))

    def spawn_impact_fx(self, x: float, y: float, height: float = 72.0) -> Optional[FxInstance]:
        return self.spawn_fx("fx/impact", x, y, height=height)

    def update_fx(
        self,
        dt: float,
        actor_positions: Optional[Dict[str, Tuple[float, float]]] = None,
    ) -> None:
        alive: List[FxInstance] = []
        for fx in self.effects:
            fx.anim.advance(dt)
            if fx.follow_actor and actor_positions and fx.follow_actor in actor_positions:
                ax, ay = actor_positions[fx.follow_actor]
                fx.x = ax + fx.offset_x
                fx.y = ay + fx.offset_y
            if not fx.done:
                alive.append(fx)
        self.effects = alive

    def draw_fx(self, surface: pygame.Surface, cam_x: float = 0.0, cam_y: float = 0.0) -> None:
        bounds = surface.get_clip()
        for fx in self.effects:
            sx = fx.x - cam_x
            sy = fx.y - cam_y
            spec = fx.anim.spec
            extent = fx.height * spec['cell'] / spec['ref_height'] + 1
            if (sx + extent < bounds.left or sx - extent >= bounds.right or
                    sy + extent < bounds.top or sy - extent >= bounds.bottom or fx.alpha <= 0):
                continue
            # Preserve the authored release and ease only the last 20% to transparent.
            remaining = 1. - fx.anim.time / fx.anim.duration
            fade = max(0., min(1., remaining * 5.))
            self.draw_clip_direct(
                surface,
                fx.anim.key,
                fx.anim.frame,
                sx,
                sy,
                fx.height,
                face=fx.face,
                alpha=round(fx.alpha * fade * fade * (3. - 2. * fade)),
            )

    # ------------------------------------------------------------------
    # Skill icons (35 icons: 7 forms x 5 skills)
    # ------------------------------------------------------------------
    def get_icon(self, form: str, action: str, size: Tuple[int, int] = (48, 48)) -> pygame.Surface:
        """Load and cache one of the 35 skill icons (`07_icons/{form}/{action}.png`)."""
        f = form if form in PLAYER_FORMS else "human"
        a = action if action in SKILL_ACTIONS else "shoot"
        rel = f"07_icons/{f}/{a}.png"
        return _load_icon_surface(rel, int(size[0]), int(size[1]))


__all__ = [
    "ASSET_ROOT",
    "Animation",
    "CLIPS",
    "RULES",
    "WORLD",
    "ACTIONS",
    "INPUTS",
    "PLAYER_FORMS",
    "PLAYER_ACTIONS",
    "ENEMY_KINDS",
    "SKILL_ACTIONS",
    "ActorState",
    "FxInstance",
    "SpriteEngine",
    "actor_pivot",
    "default_hitbox_height",
    "draw",
    "frame_image",
    "fx_placement",
    "resolve_clip",
    "sound_path",
]
