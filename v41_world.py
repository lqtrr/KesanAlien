"""V4.1 World & Environment Renderer for Ke San Alien.

Renders all 3 chapters (Hangar 0-2399, Lab 2400-4399, Hive 4400-5499) using:
  - `world/backdrop.png` + zone-clipped parallax accents from `03_world/{zone}/`
  - `world/solids.png` rendered ONCE (strictly no double-drawn floors)
  - Interactive world props from `04_rescue/` and `05_objects/`:
      * Cryo pods (closed/open) at CREW_X (1050, 2750, 4250)
      * Oxygen station at x=2250
      * Power panel at x=2400
      * Gas zone 2430-3060 with animated filter fan (`story.fan`) or scan wave (`story.scan`)
      * Security gate at x=3300 (closed/open)
      * Arena lock barrier at x=4560 & Boss jammer panel at x=4720
      * Checkpoints at 120, 2420, 4420
  - Optional debug collision overlay matching `world/level.json`.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pygame

_HERE = Path(__file__).resolve().parent
ASSET_ROOT = _HERE / "assets" / "alien_v4"

LEVEL: Dict[str, Any] = json.loads((ASSET_ROOT / "world" / "level.json").read_text(encoding="utf-8"))

VIEW_W: int = int(LEVEL.get("W", 960))
VIEW_H: int = int(LEVEL.get("H", 540))
LEVEL_W: int = int(LEVEL.get("LEVEL_W", 5500))
GROUND_Y: int = int(LEVEL.get("GROUND_Y", 440))
CHAPTER_X: Tuple[int, ...] = tuple(int(x) for x in LEVEL.get("CHAPTER_X", [0, 2400, 4400]))
CHAPTER_NAMES: Tuple[str, ...] = tuple(LEVEL.get("CHAPTER_NAMES", [
    "CHƯƠNG 1: Khoang đáp",
    "CHƯƠNG 2: Phòng thí nghiệm",
    "CHƯƠNG 3: Hoàng hậu Alien",
]))
CHECKPOINTS: Tuple[int, ...] = tuple(int(x) for x in LEVEL.get("CHECKPOINTS", [120, 2420, 4420]))
GROUND_SEGS: Tuple[Tuple[int, int], ...] = tuple((int(a), int(b)) for a, b in LEVEL.get("GROUND_SEGS", []))
PLATFORMS: Tuple[Tuple[int, int, int], ...] = tuple((int(x), int(y), int(w)) for x, y, w in LEVEL.get("PLATFORMS", []))
CREW_X: Tuple[int, ...] = tuple(int(x) for x in LEVEL.get("CREW_X", [1050, 2750, 4250]))
CREW_NAMES: Tuple[str, ...] = ("Linh", "Minh", "An")
OXY_X: int = int(LEVEL.get("oxygen_terminal", 2250))
POWER_PANEL_X: int = 2400
GAS_RANGE: Tuple[int, int] = (int(LEVEL["GAS"][0]), int(LEVEL["GAS"][1])) if "GAS" in LEVEL else (2430, 3060)
GATE_X: int = int(LEVEL.get("GATE_X", 3300))
ARENA_L: int = int(LEVEL.get("ARENA_L", 4560))
BOSS_X: int = int(LEVEL.get("BOSS_X", 4620))
JAMMER_X: int = 4720

ZONES: Tuple[Tuple[str, int, int], ...] = (
    ("hangar", 0, 2400),
    ("lab", 2400, 4400),
    ("hive", 4400, LEVEL_W),
)


def chapter_at(x: float) -> int:
    """Return 0 (Hangar), 1 (Lab), or 2 (Hive) for world coordinate `x`."""
    if x >= CHAPTER_X[2]:
        return 2
    if x >= CHAPTER_X[1]:
        return 1
    return 0


def zone_name_at(x: float) -> str:
    return ZONES[chapter_at(x)][0]


def _get_field(state: Any, name: str, default: Any = None) -> Any:
    if state is None:
        return default
    if isinstance(state, dict):
        if name in state:
            return state[name]
        story = state.get("story")
        if story is not None:
            return _get_field(story, name, default)
        return default
    if hasattr(state, name):
        return getattr(state, name)
    story = getattr(state, "story", None)
    if story is not None:
        return _get_field(story, name, default)
    return default


def _load_img(rel: str, size: Optional[Tuple[int, int]] = None, alpha: bool = True) -> Optional[pygame.Surface]:
    p = ASSET_ROOT / rel
    if not p.exists():
        return None
    img = pygame.image.load(str(p))
    img = img.convert_alpha() if alpha else img.convert()
    if size is not None and img.get_size() != size:
        img = pygame.transform.smoothscale(img, size)
    return img


class WorldRenderer:
    """Renders V4.1 chapters, parallax accents, solids (single-pass), props, and debug overlay."""

    def __init__(self, *, use_parallax: bool = True) -> None:
        self.use_parallax = use_parallax
        self._loaded = False
        self._backdrop: Optional[pygame.Surface] = None
        self._solids: Optional[pygame.Surface] = None
        self._solid_bounds = pygame.Rect(0, 0, 0, 0)
        self._parallax_mid: Dict[str, Optional[pygame.Surface]] = {}
        self._props: Dict[str, Optional[pygame.Surface]] = {}
        self._font_small: Optional[pygame.font.Font] = None

    def preload(self) -> None:
        """Prepare the scrolling layers after the display has been initialized."""
        self._ensure_loaded()

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        self._backdrop = _load_img("world/backdrop.png", alpha=False)
        self._solids = _load_img("world/solids.png", alpha=True)

        if self._solids is not None:
            self._solid_bounds = self._solids.get_bounding_rect()

        # Subtle zone mid parallax plates scaled to viewport height (960x540)
        for zname, _, _ in ZONES:
            mid = _load_img(f"03_world/{zname}/{zname}_mid.png", size=(VIEW_W, VIEW_H), alpha=True)
            if mid is not None:
                # Bake opacity once to keep the fast per-pixel blit during scrolling.
                mid.fill((255, 255, 255, 52), special_flags=pygame.BLEND_RGBA_MULT)
            self._parallax_mid[zname] = mid

        # Interactive world props
        self._props["pod_closed"] = _load_img("04_rescue/pod_closed.png", size=(104, 104))
        self._props["pod_open"] = _load_img("04_rescue/pod_open.png", size=(104, 104))
        self._props["oxygen"] = _load_img("04_rescue/oxygen.png", size=(96, 96))
        self._props["orb"] = _load_img("04_rescue/orb.png", size=(42, 42))
        self._props["gate"] = _load_img("05_objects/gate.png", size=(112, 168))
        self._props["gas"] = _load_img("05_objects/gas.png", size=(630, 320))
        self._props["lock"] = _load_img("05_objects/lock.png", size=(34, 210))
        self._props["spawn"] = _load_img("05_objects/spawn.png", size=(72, 72))

        try:
            self._font_small = pygame.font.SysFont("tahoma,segoeui,dejavusans", 13, bold=True)
        except Exception:
            self._font_small = pygame.font.Font(None, 16)

    # ------------------------------------------------------------------
    # Camera clamping helper
    # ------------------------------------------------------------------
    @staticmethod
    def clamp_camera(cam_x: float, view_w: int = VIEW_W) -> float:
        return max(0.0, min(float(LEVEL_W - view_w), float(cam_x)))

    # ------------------------------------------------------------------
    # Pass 1: Backdrop + zone-clipped parallax accents
    # ------------------------------------------------------------------
    def draw_background(self, surface: pygame.Surface, cam_x: float, time_s: float = 0.0) -> None:
        self._ensure_loaded()
        w, h = surface.get_size()
        cx = int(round(self.clamp_camera(cam_x, w)))

        if self._backdrop is not None:
            src = pygame.Rect(cx, 0, min(w, self._backdrop.get_width() - cx), min(h, self._backdrop.get_height()))
            surface.blit(self._backdrop, (0, 0), src)
        else:
            surface.fill((14, 20, 30))

        # Optional subtle parallax mid-plate clipped cleanly to each chapter's X range
        if self.use_parallax:
            prev_clip = surface.get_clip()
            for zname, zx0, zx1 in ZONES:
                sx0 = max(0, zx0 - cx)
                sx1 = min(w, zx1 - cx)
                if sx1 <= sx0:
                    continue
                plate = self._parallax_mid.get(zname)
                if plate is None:
                    continue
                surface.set_clip(pygame.Rect(sx0, 0, sx1 - sx0, h))
                scroll = int(round(cam_x * 0.25)) % VIEW_W
                surface.blit(plate, (-scroll, 0))
                surface.blit(plate, (VIEW_W - scroll, 0))
            surface.set_clip(prev_clip)

    # ------------------------------------------------------------------
    # Pass 2: Solids (single pass, NO double-drawn floors)
    # ------------------------------------------------------------------
    def draw_solids(self, surface: pygame.Surface, cam_x: float) -> None:
        self._ensure_loaded()
        w, h = surface.get_size()
        cx = int(round(self.clamp_camera(cam_x, w)))

        if self._solids is not None:
            src = self._solid_bounds.clip((cx, 0, w, h))
            if src:
                surface.blit(self._solids, (src.x - cx, src.y), src)
        else:
            # Fallback only if solids.png is missing
            for x0, x1 in GROUND_SEGS:
                rx = x0 - cx
                rw = x1 - x0
                if rx + rw >= 0 and rx <= w:
                    pygame.draw.rect(surface, (42, 54, 68), (rx, GROUND_Y, rw, h - GROUND_Y))
            for px, py, pw in PLATFORMS:
                rx = px - cx
                if rx + pw >= 0 and rx <= w:
                    pygame.draw.rect(surface, (70, 96, 118), (rx, py, pw, 16), border_radius=4)

    # ------------------------------------------------------------------
    # Pass 3: Interactive world props
    # ------------------------------------------------------------------
    def draw_props(
        self,
        surface: pygame.Surface,
        cam_x: float,
        time_s: float = 0.0,
        world_state: Any = None,
    ) -> None:
        self._ensure_loaded()
        w, _ = surface.get_size()
        cx = self.clamp_camera(cam_x, w)

        crew_rescued = _get_field(world_state, "crew_rescued", None)
        if crew_rescued is None:
            crew_rescued = _get_field(world_state, "rescued", [False, False, False])
        fan_on = bool(_get_field(world_state, "fan", False))
        scan_on = bool(_get_field(world_state, "scan", False))
        gate_open = bool(_get_field(world_state, "gate_open", False))
        jammer_disabled = bool(_get_field(world_state, "jammer_disabled", False))
        jammer_active = bool(_get_field(world_state, "jammer_active", not jammer_disabled))
        arena_locked = bool(_get_field(world_state, "arena_locked", False))
        active_cp = int(_get_field(world_state, "checkpoint_idx", 0))
        oxygen_ready = bool(_get_field(world_state, "oxygen_ready", True))
        defending = bool(_get_field(world_state, "defending", False))
        guard_x = float(_get_field(world_state, "guard_x", CREW_X[0]))
        guard_radius = max(24.0, float(_get_field(world_state, "guard_radius", 104.0)))
        guard_covered = bool(_get_field(world_state, "guard_covered", False))
        guard_hp = float(_get_field(world_state, "guard_hp", 1.0))
        guard_max_hp = max(1.0, float(_get_field(world_state, "guard_max_hp", 3.0)))
        guard_progress = max(0.0, min(1.0, float(_get_field(world_state, "guard_progress", 0.0))))
        guard_raiders = _get_field(world_state, "guard_raiders", ()) or ()
        boss_active = bool(_get_field(world_state, "boss_active", False))
        boss_x = float(_get_field(world_state, "boss_x", BOSS_X))
        boss_phase = int(_get_field(world_state, "boss_phase", 1))
        boss_hp = float(_get_field(world_state, "boss_hp", 0.0))
        boss_max_hp = max(1.0, float(_get_field(world_state, "boss_max_hp", 80.0)))
        boss_telegraph = bool(_get_field(world_state, "boss_telegraph", False))
        boss_armour_open = bool(_get_field(world_state, "boss_armor_open", False))
        interaction_x = _get_field(world_state, "interaction_world_x", None)
        interaction_kind = str(_get_field(world_state, "interaction_kind", "interact"))
        interaction_progress = max(0.0, min(1.0, float(_get_field(world_state, "interaction_progress", 0.0))))

        # 1. Checkpoints (120, 2420, 4420)
        orb = self._props.get("orb")
        for idx, cpx in enumerate(CHECKPOINTS):
            sx = int(round(cpx - cx))
            if -80 <= sx <= w + 80:
                reached = idx <= active_cp
                col = (70, 240, 175) if reached else (110, 130, 155)
                pygame.draw.rect(surface, (28, 38, 48), (sx - 6, GROUND_Y - 56, 12, 56), border_radius=3)
                pygame.draw.rect(surface, col, (sx - 3, GROUND_Y - 52, 6, 48), border_radius=2)
                bob = math.sin(time_s * 3.5 + idx) * 4.0
                if orb is not None and reached:
                    surface.blit(orb, (sx - orb.get_width() // 2, int(GROUND_Y - 94 + bob)))
                else:
                    pygame.draw.circle(surface, col, (sx, int(GROUND_Y - 68 + bob)), 7)

        # 2. Cryo pods at CREW_X (1050, 2750, 4250)
        pod_closed = self._props.get("pod_closed")
        pod_open = self._props.get("pod_open")
        for idx, px in enumerate(CREW_X):
            sx = int(round(px - cx))
            if -120 <= sx <= w + 120:
                is_open = False
                if isinstance(crew_rescued, (list, tuple)):
                    is_open = bool(crew_rescued[idx]) if idx < len(crew_rescued) else False
                elif isinstance(crew_rescued, set):
                    is_open = (idx in crew_rescued) or (CREW_NAMES[idx] in crew_rescued)
                pod_img = pod_open if is_open else pod_closed
                if pod_img is not None:
                    surface.blit(pod_img, (sx - pod_img.get_width() // 2, GROUND_Y - pod_img.get_height() + 8))
                else:
                    c = (70, 220, 160) if is_open else (90, 165, 225)
                    pygame.draw.rect(surface, c, (sx - 26, GROUND_Y - 82, 52, 82), 2, border_radius=8)
                # Status beacon + name tag
                led_col = (80, 255, 160) if is_open else (255, 195, 70)
                pulse = 4 + int(2 * math.sin(time_s * 5.0 + idx))
                pygame.draw.circle(surface, led_col, (sx, GROUND_Y - 96), pulse)
                if self._font_small is not None and not (idx == 0 and _get_field(world_state, 'repairing_linh', False)):
                    tag = f"{CREW_NAMES[idx]} ({'Đã cứu' if is_open else 'Khoang lạnh'})"
                    txt = self._font_small.render(tag, True, (225, 245, 240))
                    bg = pygame.Rect(sx - txt.get_width() // 2 - 5, GROUND_Y - 120, txt.get_width() + 10, 18)
                    pygame.draw.rect(surface, (10, 18, 28, 190), bg, border_radius=4)
                    surface.blit(txt, (bg.x + 5, bg.y + 1))

        # Linh's protection radius is rendered in the world so that the
        # player can understand where a guard action is effective. The ring
        # uses the same accent as the HUD card and does not alter collision.
        if defending:
            gx = int(round(guard_x - cx))
            if -guard_radius - 140 <= gx <= w + guard_radius + 140:
                ring_y = GROUND_Y - 7
                ring_rect = pygame.Rect(gx - round(guard_radius), ring_y - round(guard_radius), round(guard_radius * 2), round(guard_radius * 2))
                guard_col = (78, 250, 188) if guard_covered else (255, 207, 89)
                pygame.draw.ellipse(surface, (guard_col[0], guard_col[1], guard_col[2], 28), ring_rect, 0)
                pygame.draw.ellipse(surface, guard_col, ring_rect, 2)
                # Progress arc is a directional cue for the nine-second hold.
                pygame.draw.arc(surface, (81, 222, 255), ring_rect.inflate(8, 8), -math.pi / 2, -math.pi / 2 + math.tau * guard_progress, 4)
                for rx in guard_raiders:
                    try:
                        rsx = int(round(float(rx) - cx))
                    except (TypeError, ValueError):
                        continue
                    if abs(rsx - gx) <= guard_radius + 220:
                        direction = 1 if rsx < gx else -1
                        ay = ring_rect.top - 15
                        pygame.draw.polygon(surface, (255, 86, 102), [(rsx, ay), (rsx + 14 * direction, ay - 8), (rsx + 14 * direction, ay + 8)])
                if self._font_small is not None:
                    title = self._font_small.render("VÙNG CHE CHẮN LINH", True, guard_col)
                    surface.blit(title, (gx - title.get_width() // 2, ring_rect.bottom + 7))
                    hp_track = pygame.Rect(gx - 48, ring_rect.bottom + 25, 96, 5)
                    pygame.draw.rect(surface, (39, 64, 74), hp_track, border_radius=2)
                    pygame.draw.rect(surface, (255, 82, 99) if guard_hp < guard_max_hp else guard_col, (hp_track.x, hp_track.y, round(hp_track.w * max(0.0, min(1.0, guard_hp / guard_max_hp))), hp_track.h), border_radius=2)

        # 3. Oxygen station at x=2250
        ox_sx = int(round(OXY_X - cx))
        if -120 <= ox_sx <= w + 120:
            ox_img = self._props.get("oxygen")
            if ox_img is not None:
                surface.blit(ox_img, (ox_sx - ox_img.get_width() // 2, GROUND_Y - ox_img.get_height() + 6))
            else:
                pygame.draw.rect(surface, (60, 200, 240), (ox_sx - 22, GROUND_Y - 76, 44, 76), border_radius=6)
            if oxygen_ready:
                r = 16 + int(5 * math.sin(time_s * 4.0))
                aura = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
                pygame.draw.circle(aura, (80, 230, 255, 70), (r + 2, r + 2), r, 3)
                surface.blit(aura, (ox_sx - r - 2, GROUND_Y - 62 - r))
            if self._font_small is not None:
                txt = self._font_small.render("TRẠM OXY", True, (130, 240, 255))
                surface.blit(txt, (ox_sx - txt.get_width() // 2, GROUND_Y - 110))

        # 4. Power panel at x=2400
        pp_sx = int(round(POWER_PANEL_X - cx))
        if -100 <= pp_sx <= w + 100:
            panel_rect = pygame.Rect(pp_sx - 18, GROUND_Y - 72, 36, 68)
            pygame.draw.rect(surface, (28, 36, 48), panel_rect, border_radius=5)
            pygame.draw.rect(surface, (110, 145, 175), panel_rect, 2, border_radius=5)
            if fan_on:
                led = (70, 245, 165)
                label = "ĐIỆN: QUẠT LỌC"
            elif scan_on:
                led = (80, 200, 255)
                label = "ĐIỆN: ĐÈN QUÉT"
            else:
                led = (255, 195, 60) if int(time_s * 3) % 2 == 0 else (180, 110, 30)
                label = "BẢNG ĐIỆN"
            pygame.draw.rect(surface, led, (pp_sx - 10, GROUND_Y - 62, 20, 14), border_radius=3)
            pygame.draw.circle(surface, led, (pp_sx, GROUND_Y - 32), 5)
            if self._font_small is not None:
                txt = self._font_small.render(label, True, led)
                surface.blit(txt, (pp_sx - txt.get_width() // 2, GROUND_Y - 92))

        # 5. Gas zone 2430..3060 + Fan or Scan wave visuals
        gx0 = int(round(GAS_RANGE[0] - cx))
        gx1 = int(round(GAS_RANGE[1] - cx))
        if gx1 >= 0 and gx0 <= w:
            gw = max(1, gx1 - gx0)
            gas_surf = pygame.Surface((gw, 300), pygame.SRCALPHA)
            base_alpha = 52 if fan_on else 118
            gas_col = (80, 210, 130, base_alpha) if not fan_on else (95, 220, 195, base_alpha)
            gas_surf.fill(gas_col)
            gas_img = self._props.get("gas")
            if gas_img is not None:
                g_copy = gas_img.copy()
                g_copy.set_alpha(65 if fan_on else 145)
                drift = int(math.sin(time_s * 1.4) * 18)
                gas_surf.blit(g_copy, (drift, 0))
            surface.blit(gas_surf, (gx0, GROUND_Y - 300))

            if fan_on:
                # Draw 3 animated ceiling exhaust fans clearing the toxic gas
                for fx_world in (2540, 2745, 2950):
                    fsx = int(round(fx_world - cx))
                    if -50 <= fsx <= w + 50:
                        pygame.draw.rect(surface, (36, 48, 60), (fsx - 28, 36, 56, 22), border_radius=4)
                        pygame.draw.circle(surface, (90, 240, 190), (fsx, 47), 12, 2)
                        ang = time_s * 12.0
                        for b in range(3):
                            a = ang + b * (2.0 * math.pi / 3.0)
                            pygame.draw.line(
                                surface,
                                (140, 255, 215),
                                (fsx, 47),
                                (int(fsx + math.cos(a) * 10), int(47 + math.sin(a) * 10)),
                                2,
                            )
                        # Upward airflow streaks
                        for k in range(3):
                            yy = GROUND_Y - 20 - int(((time_s * 140 + k * 90) % 340))
                            pygame.draw.line(surface, (110, 245, 200), (fsx - 10 + k * 10, yy), (fsx - 10 + k * 10, yy - 18), 1)
            elif scan_on:
                # Sweeping radar scan beam across 2430..3060
                span = GAS_RANGE[1] - GAS_RANGE[0]
                sweep_x = GAS_RANGE[0] + ((time_s * 240.0) % span)
                ssx = int(round(sweep_x - cx))
                if -60 <= ssx <= w + 60:
                    beam = pygame.Surface((44, 340), pygame.SRCALPHA)
                    pygame.draw.rect(beam, (70, 210, 255, 70), (0, 0, 44, 340))
                    pygame.draw.line(beam, (150, 245, 255, 220), (22, 0), (22, 340), 3)
                    surface.blit(beam, (ssx - 22, GROUND_Y - 340))

        # 6. Security gate at x=3300
        gate_sx = int(round(GATE_X - cx))
        if -120 <= gate_sx <= w + 120:
            gate_img = self._props.get("gate")
            y_lift = 132 if gate_open else 0
            if gate_img is not None:
                surface.blit(gate_img, (gate_sx - gate_img.get_width() // 2, GROUND_Y - gate_img.get_height() - y_lift))
            else:
                pygame.draw.rect(surface, (120, 130, 145), (gate_sx - 18, GROUND_Y - 160 - y_lift, 36, 160))
            led_col = (70, 255, 150) if gate_open else (255, 70, 80)
            pygame.draw.circle(surface, led_col, (gate_sx, GROUND_Y - 174), 6)
            if self._font_small is not None:
                gate_label = "CỬA ĐÃ MỞ" if gate_open else "CỬA AN NINH · GIỮ ĐỂ MỞ"
                gate_txt = self._font_small.render(gate_label, True, led_col)
                surface.blit(gate_txt, (gate_sx - gate_txt.get_width() // 2, GROUND_Y - 198 - y_lift))

        # 7. Arena lock barrier at x=4560
        if arena_locked:
            lock_sx = int(round(ARENA_L - cx))
            if -60 <= lock_sx <= w + 60:
                lock_img = self._props.get("lock")
                if lock_img is not None:
                    surface.blit(lock_img, (lock_sx - lock_img.get_width() // 2, GROUND_Y - lock_img.get_height()))
                else:
                    pygame.draw.rect(surface, (255, 65, 110), (lock_sx - 6, GROUND_Y - 200, 12, 200))

        # 8. Boss jammer panel at x=4720
        jm_sx = int(round(JAMMER_X - cx))
        if -100 <= jm_sx <= w + 100:
            rect = pygame.Rect(jm_sx - 20, GROUND_Y - 78, 40, 78)
            pygame.draw.rect(surface, (36, 26, 44), rect, border_radius=5)
            col = (255, 75, 135) if jammer_active else (70, 240, 165)
            pygame.draw.rect(surface, col, rect, 2, border_radius=5)
            pygame.draw.line(surface, col, (jm_sx, GROUND_Y - 78), (jm_sx, GROUND_Y - 104), 3)
            if jammer_active:
                r = 10 + int((time_s * 34) % 24)
                pygame.draw.circle(surface, col, (jm_sx, GROUND_Y - 104), r, 2)
            if self._font_small is not None:
                lbl = "BẢNG GÂY NHIỄU" if jammer_active else "ĐÃ PHÁ NHIỄU"
                txt = self._font_small.render(lbl, True, col)
                surface.blit(txt, (jm_sx - txt.get_width() // 2, GROUND_Y - 109))

        # Boss arena telegraph. A clear ring and phase badge keeps the warning
        # readable even when the sound channel is muted. The warning is only
        # presentation and follows authoritative boss fields supplied by the
        # game loop.
        if boss_active and -180 <= boss_x - cx <= w + 180:
            bsx = int(round(boss_x - cx))
            bcol = (255, 82, 99) if boss_telegraph else (255, 198, 72) if not boss_armour_open else (84, 238, 176)
            br = pygame.Rect(bsx - 66, GROUND_Y - 180, 132, 132)
            if boss_telegraph:
                pygame.draw.ellipse(surface, bcol, br, 3)
                pygame.draw.arc(surface, (255, 230, 160), br.inflate(12, 12), -math.pi / 2, -math.pi / 2 + (time_s * 4.0 % math.tau), 3)
            else:
                pygame.draw.ellipse(surface, (bcol[0], bcol[1], bcol[2], 30), br, 0)
                pygame.draw.ellipse(surface, bcol, br, 2)
            if self._font_small is not None:
                status = "ĐÒN LAO!" if boss_telegraph else "GIÁP HỞ" if boss_armour_open else f"GIAI ĐOẠN {boss_phase}"
                label = self._font_small.render(status, True, bcol)
                surface.blit(label, (bsx - label.get_width() // 2, br.top - 22))
                hp_track = pygame.Rect(bsx - 62, br.bottom + 8, 124, 5)
                pygame.draw.rect(surface, (44, 40, 52), hp_track, border_radius=2)
                pygame.draw.rect(surface, bcol, (hp_track.x, hp_track.y, round(hp_track.w * max(0.0, min(1.0, boss_hp / boss_max_hp))), hp_track.h), border_radius=2)

        # 9. Optional floating interaction prompt (e.g. hold E / hold hand 1s)
        hint = _get_field(world_state, "interact_hint", None)
        if hint and self._font_small is not None:
            hx, htext, hprog = hint
            hsx = int(round(float(hx) - cx))
            if -120 <= hsx <= w + 120:
                txt = self._font_small.render(str(htext), True, (245, 250, 255))
                box = pygame.Rect(hsx - txt.get_width() // 2 - 10, GROUND_Y - 148, txt.get_width() + 20, 28)
                pygame.draw.rect(surface, (12, 22, 34), box, border_radius=6)
                pygame.draw.rect(surface, (90, 235, 185), box, 2, border_radius=6)
                surface.blit(txt, (box.x + 10, box.y + 4))
                if float(hprog) > 0.0:
                    pw = int((box.w - 8) * max(0.0, min(1.0, float(hprog))))
                    pygame.draw.rect(surface, (90, 235, 185), (box.x + 4, box.bottom - 5, pw, 3), border_radius=2)

        # Optional world-anchored progress marker for actions that are not
        # represented by the legacy tuple above. This is intentionally below
        # the prop label and can coexist with the old hint during migration.
        if interaction_x is not None and self._font_small is not None:
            ix = int(round(float(interaction_x) - cx))
            if -140 <= ix <= w + 140:
                tint = {"rescue": (90, 247, 193), "oxygen": (84, 214, 255), "power": (255, 198, 72), "gate": (255, 146, 76), "jammer": (255, 92, 170)}.get(interaction_kind, (90, 235, 185))
                pygame.draw.circle(surface, tint, (ix, GROUND_Y - 118), 11 + int(2 * math.sin(time_s * 5.0)), 2)
                pygame.draw.line(surface, tint, (ix, GROUND_Y - 106), (ix, GROUND_Y - 90), 2)
                if interaction_progress > 0:
                    track = pygame.Rect(ix - 48, GROUND_Y - 84, 96, 4)
                    pygame.draw.rect(surface, (36, 58, 68), track, border_radius=2)
                    pygame.draw.rect(surface, tint, (track.x, track.y, round(track.w * interaction_progress), track.h), border_radius=2)

    # ------------------------------------------------------------------
    # Optional debug collision overlay matching world/level.json
    # ------------------------------------------------------------------
    def draw_debug_collision(self, surface: pygame.Surface, cam_x: float) -> None:
        self._ensure_loaded()
        w, h = surface.get_size()
        cx = int(round(self.clamp_camera(cam_x, w)))

        # Ground segments (green)
        for x0, x1 in GROUND_SEGS:
            rx = x0 - cx
            rw = x1 - x0
            if rx + rw >= 0 and rx <= w:
                pygame.draw.rect(surface, (50, 255, 110), (rx, GROUND_Y, rw, h - GROUND_Y), 2)

        # Pits between ground segments (red)
        for i in range(len(GROUND_SEGS) - 1):
            px0 = GROUND_SEGS[i][1]
            px1 = GROUND_SEGS[i + 1][0]
            rx = px0 - cx
            rw = px1 - px0
            if rx + rw >= 0 and rx <= w:
                pygame.draw.rect(surface, (255, 65, 65), (rx, GROUND_Y, rw, h - GROUND_Y), 2)

        # Platforms (cyan)
        for px, py, pw in PLATFORMS:
            rx = px - cx
            if rx + pw >= 0 and rx <= w:
                pygame.draw.rect(surface, (60, 220, 255), (rx, py, pw, 14), 2)

        # Gas zone (yellow)
        gx0 = GAS_RANGE[0] - cx
        gw = GAS_RANGE[1] - GAS_RANGE[0]
        if gx0 + gw >= 0 and gx0 <= w:
            pygame.draw.rect(surface, (255, 225, 60), (gx0, GROUND_Y - 300, gw, 300), 2)

        # Key vertical markers
        markers = [
            (OXY_X, (80, 230, 255)),
            (POWER_PANEL_X, (255, 195, 60)),
            (GATE_X, (255, 120, 60)),
            (ARENA_L, (255, 70, 170)),
            (JAMMER_X, (255, 90, 220)),
        ]
        for mx, col in markers:
            sx = mx - cx
            if 0 <= sx <= w:
                pygame.draw.line(surface, col, (sx, 40), (sx, GROUND_Y), 2)

    # ------------------------------------------------------------------
    # Combined full-frame convenience draw
    # ------------------------------------------------------------------
    def draw_world(
        self,
        surface: pygame.Surface,
        cam_x: float,
        *,
        time_s: float = 0.0,
        world_state: Any = None,
        debug_collision: bool = False,
    ) -> None:
        self.draw_background(surface, cam_x, time_s)
        self.draw_solids(surface, cam_x)
        self.draw_props(surface, cam_x, time_s, world_state)
        if debug_collision:
            self.draw_debug_collision(surface, cam_x)

    @staticmethod
    def get_solid_rects() -> List[pygame.Rect]:
        rects = [pygame.Rect(x0, GROUND_Y, x1 - x0, VIEW_H - GROUND_Y) for x0, x1 in GROUND_SEGS]
        rects.extend(pygame.Rect(px, py, pw, 16) for px, py, pw in PLATFORMS)
        return rects


__all__ = [
    "ASSET_ROOT",
    "LEVEL",
    "VIEW_W",
    "VIEW_H",
    "LEVEL_W",
    "GROUND_Y",
    "CHAPTER_X",
    "CHAPTER_NAMES",
    "CHECKPOINTS",
    "GROUND_SEGS",
    "PLATFORMS",
    "CREW_X",
    "CREW_NAMES",
    "OXY_X",
    "POWER_PANEL_X",
    "GAS_RANGE",
    "GATE_X",
    "ARENA_L",
    "BOSS_X",
    "JAMMER_X",
    "ZONES",
    "WorldRenderer",
    "chapter_at",
    "zone_name_at",
]
