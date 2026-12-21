"""V4.1 UI/UX Screen & HUD Manager for Ke San Alien.

Implements all 15 V4.1 screens based on `assets/alien_v4/ui/layout.json` (960x540 base, scalable):
  1. `start`        - Title screen (`ui/lobby.png`)
  2. `lobby`        - Main hub with campaign/practice/profile/guide/settings
  3. `mode`         - Input mode selection (Keyboard+Mouse vs 2-Hand Webcam)
  4. `calibrate`    - Webcam 2-hand calibration & 10-trial progress
  5. `chapters`     - 5-chapter selector with unlock & crew status
  6. `intro`        - "Tiếng gõ thứ tư" opening with blinking knock lamp + Reply/Listen/Skip
  7. `guide`        - Controls & 2-hand gesture reference (`06_ui/hand_*.png`)
  8. `settings`     - Audio volumes (`master`, `bgm`, `sfx`, mute) & gameplay options
  9. `profile`      - 7-form character dossier (`roster` alias) with 35 skill icons
 10. `practice`     - Training room HUD (`training` alias) isolated from campaign save
 11. `hud`          - Non-overlapping gameplay HUD (`battle` alias), camera-lost banner
 12. `wheel`        - Omnitrix transform wheel overlay
 13. `pause`        - Pause menu modal
 14. `story_prompt` - 2-line Vietnamese dialogue + choices + journal viewer
 15. `result`       - Victory (3 endings) / Defeat with cause-specific Vietnamese hint (`win`/`loss` aliases)
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pygame

_HERE = Path(__file__).resolve().parent
ASSET_ROOT = _HERE / "assets" / "alien_v4"

LAYOUT: Dict[str, Any] = json.loads((ASSET_ROOT / "ui" / "layout.json").read_text(encoding="utf-8"))
RULES: Dict[str, Any] = json.loads((ASSET_ROOT / "rules.json").read_text(encoding="utf-8"))

BASE_W: int = int(LAYOUT.get("width", 960))
BASE_H: int = int(LAYOUT.get("height", 540))

SCREEN_NAMES: Tuple[str, ...] = (
    "start",
    "lobby",
    "mode",
    "calibrate",
    "chapters",
    "intro",
    "guide",
    "settings",
    "profile",
    "practice",
    "hud",
    "wheel",
    "pause",
    "story_prompt",
    "result",
)

SCREEN_ALIASES: Dict[str, str] = {
    "roster": "profile",
    "training": "practice",
    "battle": "hud",
    "win": "result",
    "loss": "result",
}

FORMS_ORDER: Tuple[str, ...] = (
    "human",
    "swampfire",
    "humungousaur",
    "bigchill",
    "feedback",
    "waybig",
    "alienx",
)
SKILL_KEYS: Tuple[str, ...] = ("shoot", "melee", "guard", "special", "dash")
SKILL_KEY_HINTS: Tuple[str, ...] = ("Chuột / J", "F / K", "X / L", "R / U", "Q / Shift")
HAND_SKILLS = ('Tạo hình súng', 'Nắm đấm', 'Xòe tay', 'Rock', 'Cái lên / Búng')
HAND_MENU = 'Trỏ trái / phải để duyệt  •  OK chọn  •  Cái xuống quay lại'


@lru_cache(maxsize=256)
def _hud_text(font, text, antialias, color):
    """HUD labels repeat across frames. Keep only a bounded set of read-only glyphs."""
    return font.render(text, antialias, color)


@lru_cache(maxsize=96)
def _text_width(font, text):
    return font.size(text)[0]


def _webcam(st):
    device = str(st.get('input_mode', st.get('inp_name', ''))).upper()
    return bool(st.get('is_webcam') or 'WEBCAM' in device or 'CAMERA' in device)

# Color palette (Sci-Fi Omnitrix dark slate + emerald/cyan/amber accents)
COL_BG = (11, 17, 26)
COL_PANEL = (16, 26, 40)
COL_PANEL_ALT = (22, 35, 52)
COL_BORDER = (66, 138, 168)
COL_ACCENT = (84, 238, 176)
COL_CYAN = (84, 214, 255)
COL_AMBER = (255, 198, 72)
COL_DANGER = (255, 84, 108)
COL_TEXT = (238, 246, 252)
COL_MUTED = (152, 176, 198)


@dataclass
class UIButton:
    """Clickable/focusable button in 960x540 virtual UI space."""

    id: str
    label: str
    rect: pygame.Rect
    enabled: bool = True
    primary: bool = False
    badge: str = ""


def _wrap_text(font: pygame.font.Font, text: str, max_w: int, max_lines: Optional[int] = None) -> List[str]:
    words = str(text).split()
    if not words:
        return [""]
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        if font.size(test)[0] <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if max_lines is not None and len(lines) >= max_lines - 1:
                break
    lines.append(cur)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines


def _load_ui_img(rel: str, size: Optional[Tuple[int, int]] = None, alpha: bool = True) -> Optional[pygame.Surface]:
    p = ASSET_ROOT / rel
    if not p.exists():
        return None
    img = pygame.image.load(str(p))
    img = img.convert_alpha() if alpha else img.convert()
    if size is not None and img.get_size() != size:
        img = pygame.transform.smoothscale(img, size)
    return img


class UIManager:
    """Renders all 15 V4.1 screens and handles mouse/keyboard/gesture navigation."""

    def __init__(self) -> None:
        self._loaded = False
        self._images: Dict[str, Optional[pygame.Surface]] = {}
        self._icons: Dict[Tuple[str, str, int], pygame.Surface] = {}
        self._panel_cache: Dict[Tuple[int, int, Tuple[int, ...], Tuple[int, ...], int], pygame.Surface] = {}
        self._shade_cache: Dict[int, pygame.Surface] = {}
        self._fonts: Dict[str, pygame.font.Font] = {}
        self._canvas: Optional[pygame.Surface] = None

        self.buttons: List[UIButton] = []
        self.focus_idx: int = 0
        self.hovered_id: Optional[str] = None
        self._last_screen: str = ""
        self._overlay_focus = {}
        self._hands = self._solo = False
        self._skills, self._labels = HAND_SKILLS, {}
        self._practice_menu = False
        self._last_surface_size: Tuple[int, int] = (BASE_W, BASE_H)

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True

        # Vietnamese-capable fonts
        fam = "tahoma,segoeui,dejavusans"
        self._fonts["title"] = pygame.font.SysFont(fam, 30, bold=True)
        self._fonts["h1"] = pygame.font.SysFont(fam, 22, bold=True)
        self._fonts["h2"] = pygame.font.SysFont(fam, 17, bold=True)
        self._fonts["body"] = pygame.font.SysFont(fam, 14, bold=False)
        self._fonts["body_b"] = pygame.font.SysFont(fam, 14, bold=True)
        self._fonts["small"] = pygame.font.SysFont(fam, 12, bold=False)
        self._fonts["small_b"] = pygame.font.SysFont(fam, 12, bold=True)

        self._fonts["large"] = pygame.font.SysFont(fam, 17)

        # Backgrounds & UI plates
        self._images["lobby_bg"] = _load_ui_img("ui/lobby.png", size=(BASE_W, BASE_H), alpha=False)
        self._images["bridge_bg"] = _load_ui_img("ui/bridge.png", size=(BASE_W, BASE_H), alpha=False)
        self._images["wheel"] = _load_ui_img("06_ui/wheel.png", size=(240, 240), alpha=True)
        self._images["cam"] = _load_ui_img("06_ui/cam.png", size=(166, 110), alpha=True)
        self._images["hud"] = _load_ui_img("06_ui/hud.png", size=(340, 78), alpha=True)
        self._images["slot"] = _load_ui_img("06_ui/slot.png", size=(52, 52), alpha=True)
        self._images["win"] = _load_ui_img("06_ui/win.png", size=(120, 120), alpha=True)
        self._images["loss"] = _load_ui_img("06_ui/loss.png", size=(120, 120), alpha=True)

        for hand in ("hand_gun", "hand_fist", "hand_open", "hand_v", "hand_swipe", "hand_pinch"):
            self._images[hand] = _load_ui_img(f"06_ui/{hand}.png", size=(60, 60), alpha=True)

    def preload_gameplay(self):
        self._ensure_loaded()
        for form in FORMS_ORDER:
            for action in SKILL_KEYS:
                self._get_icon(form, action, 48)
                self._get_icon(form, action, 40)

    def _get_icon(self, form: str, action: str, size: int = 44) -> pygame.Surface:
        key = (form, action, size)
        cached = self._icons.get(key)
        if cached is not None:
            return cached
        img = _load_ui_img(f"07_icons/{form}/{action}.png", size=(size, size), alpha=True)
        if img is None:
            img = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.rect(img, COL_PANEL_ALT, img.get_rect(), border_radius=8)
            pygame.draw.rect(img, COL_ACCENT, img.get_rect(), 2, border_radius=8)
        self._icons[key] = img
        return img

    # ------------------------------------------------------------------
    # Coordinate mapping & hit-testing
    # ------------------------------------------------------------------
    def to_virtual(self, pos: Tuple[int, int]) -> Tuple[int, int]:
        sw, sh = self._last_surface_size
        if sw <= 0 or sh <= 0 or (sw == BASE_W and sh == BASE_H):
            return pos
        return (int(pos[0] * BASE_W / sw), int(pos[1] * BASE_H / sh))

    def hit_test(self, pos: Tuple[int, int]) -> Optional[UIButton]:
        vx, vy = self.to_virtual(pos)
        for btn in reversed(self.buttons):
            if btn.enabled and btn.rect.collidepoint(vx, vy):
                return btn
        return None

    def handle_event(self, event: pygame.event.Event, screen_name: str = "") -> Optional[Dict[str, Any]]:
        """Process a Pygame event (mouse/keyboard) and return an action dict when triggered."""
        if event.type == pygame.MOUSEMOTION:
            hit = self.hit_test(event.pos)
            self.hovered_id = hit.id if hit else None
            if hit is not None:
                for i, b in enumerate(self.buttons):
                    if b.id == hit.id:
                        self.focus_idx = i
                        break
            return None

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = self.hit_test(event.pos)
            if hit is not None:
                return {"type": "action", "id": hit.id, "label": hit.label, "screen": screen_name or self._last_screen}
            return None

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return {"type": "back", "id": "back", "label": "Quay lại", "screen": screen_name or self._last_screen}
            enabled_indices = [i for i, b in enumerate(self.buttons) if b.enabled]
            if not enabled_indices:
                return None
            if event.key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_TAB):
                cur = enabled_indices.index(self.focus_idx) if self.focus_idx in enabled_indices else -1
                self.focus_idx = enabled_indices[(cur + 1) % len(enabled_indices)]
                return None
            if event.key in (pygame.K_UP, pygame.K_LEFT):
                cur = enabled_indices.index(self.focus_idx) if self.focus_idx in enabled_indices else 0
                self.focus_idx = enabled_indices[(cur - 1) % len(enabled_indices)]
                return None
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                if 0 <= self.focus_idx < len(self.buttons) and self.buttons[self.focus_idx].enabled:
                    b = self.buttons[self.focus_idx]
                    return {"type": "action", "id": b.id, "label": b.label, "screen": screen_name or self._last_screen}
        return None

    def handle_gesture_nav(self, choice_dir: int, choice_confirm: bool, *,
                           choice_cancel: bool = False, scroll: int = 0) -> Optional[Dict[str, Any]]:
        """Move through enabled controls. Journal scroll changes pages directly."""
        enabled = [i for i, button in enumerate(self.buttons)
                   if button.enabled and not (self._hands and button.id in ('wheel_cancel', 'open_journal'))]
        if not enabled:
            return None
        self.hovered_id = None
        journal = self.buttons[0].id == 'journal_close'
        if choice_cancel:
            cancel_id = {'wheel': 'wheel_cancel', 'pause': 'pause_resume', 'result': 'result_lobby'}.get(self._last_screen, 'back')
            if journal:
                cancel_id = 'journal_close'
            return {'type': 'back', 'id': cancel_id, 'label': 'Quay lại', 'screen': self._last_screen}
        if scroll and journal:
            page = 'journal_older' if scroll < 0 else 'journal_newer'
            button = next((b for b in self.buttons if b.enabled and b.id == page), None)
            if button is None:
                return None
        else:
            direction = choice_dir or scroll
            if self.focus_idx not in enabled:
                self.focus_idx = enabled[-1 if direction < 0 else 0]
            elif direction:
                step = 1 if direction > 0 else -1
                self.focus_idx = enabled[(enabled.index(self.focus_idx) + step) % len(enabled)]
            if not choice_confirm:
                return None
            button = self.buttons[self.focus_idx]
        return {'type': 'action', 'id': button.id, 'label': button.label, 'screen': self._last_screen}

    # ------------------------------------------------------------------
    # Primitives
    # ------------------------------------------------------------------
    def _draw_bg(self, surf: pygame.Surface, key: str, dim_alpha: int = 125) -> None:
        bg = self._images.get(key)
        if bg is not None:
            surf.blit(bg, (0, 0))
        else:
            surf.fill(COL_BG)
        if dim_alpha > 0:
            shade = self._shade_cache.get(dim_alpha)
            if shade is None:
                shade = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
                shade.fill((8, 14, 22, dim_alpha))
                self._shade_cache[dim_alpha] = shade
            surf.blit(shade, (0, 0))

    def _draw_panel(
        self,
        surf: pygame.Surface,
        rect: pygame.Rect,
        *,
        fill: Tuple[int, int, int, int] = (14, 24, 36, 225),
        border: Tuple[int, int, int] = COL_BORDER,
        radius: int = 10,
    ) -> None:
        w, h = max(1, rect.w), max(1, rect.h)
        key = (w, h, fill, border, radius)
        box = self._panel_cache.get(key)
        if box is None:
            if len(self._panel_cache) > 160:
                self._panel_cache.clear()
            box = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(box, fill, box.get_rect(), border_radius=radius)
            pygame.draw.rect(box, border, box.get_rect(), 2, border_radius=radius)
            self._panel_cache[key] = box
        surf.blit(box, rect.topleft)

    def _draw_button(self, surf: pygame.Surface, btn: UIButton, idx: int) -> None:
        focused = (idx == self.focus_idx) or (self.hovered_id == btn.id)
        if not btn.enabled:
            bg = (24, 30, 38, 175)
            border = (65, 76, 88)
            txt_col = (120, 134, 148)
        elif btn.primary:
            bg = (30, 120, 92, 240) if focused else (22, 92, 72, 230)
            border = COL_ACCENT if focused else (72, 185, 145)
            txt_col = (250, 255, 252)
        else:
            bg = (34, 58, 84, 240) if focused else (20, 34, 50, 225)
            border = COL_ACCENT if focused else COL_BORDER
            txt_col = COL_TEXT

        self._draw_panel(surf, btn.rect, fill=bg, border=border, radius=8)
        if (self._hands and idx == self.focus_idx and btn.enabled and self._last_screen != 'hud'
                and (self._last_screen != 'practice' or self._practice_menu)):
            pygame.draw.rect(surf, COL_AMBER, btn.rect, 3, border_radius=8)
        f = self._fonts["body_b"] if btn.rect.h >= 36 else self._fonts["small_b"]
        label_surf = f.render(btn.label, True, txt_col)
        tx = btn.rect.centerx - label_surf.get_width() // 2
        ty = btn.rect.centery - label_surf.get_height() // 2
        surf.blit(label_surf, (tx, ty))
        if btn.badge:
            b_surf = self._fonts["small_b"].render(btn.badge, True, COL_AMBER)
            surf.blit(b_surf, (btn.rect.right - b_surf.get_width() - 8, btn.rect.y + 4))

    def draw_interaction_prompt(
        self,
        surf: pygame.Surface,
        *,
        x: float,
        y: float,
        label: str,
        key: str = "E",
        progress: float = 0.0,
        hold_s: float = 0.0,
        kind: str = "interact",
        time_s: float = 0.0,
    ) -> pygame.Rect:
        """Draw a compact, world-anchored interaction cue.

        The game loop can use this helper for rescue, oxygen, power, gate,
        jammer and checkpoint actions.  It deliberately stays below the
        character head and outside the centre reticle, so the prompt remains
        readable while combat is active.  ``progress`` is a normalized value
        and is clamped before drawing.
        """
        self._ensure_loaded()
        progress = max(0.0, min(1.0, float(progress)))
        palette = {
            "rescue": COL_ACCENT,
            "oxygen": COL_CYAN,
            "power": COL_AMBER,
            "gate": (255, 146, 76),
            "jammer": (255, 92, 170),
            "checkpoint": (138, 238, 255),
            "interact": COL_ACCENT,
        }
        tint = palette.get(str(kind), COL_ACCENT)
        title = str(label).strip() or "Tương tác"
        action = f"[{key}]  {title}"
        if hold_s > 0:
            action += f"  {hold_s:g}s"
        font = self._fonts["small_b"]
        text = font.render(action[:70], True, COL_TEXT)
        box = text.get_rect().inflate(28, 18)
        box.centerx = round(max(box.w // 2 + 8, min(BASE_W - box.w // 2 - 8, float(x))))
        box.bottom = round(max(96, min(BASE_H - 78, float(y))))
        # A small up-facing pointer keeps the cue attached to its prop.
        self._draw_panel(surf, box, fill=(7, 22, 34, 242), border=tint, radius=8)
        surf.blit(text, text.get_rect(center=box.center))
        pygame.draw.polygon(
            surf, tint,
            [(box.centerx - 7, box.bottom), (box.centerx + 7, box.bottom), (box.centerx, box.bottom + 8)],
        )
        if hold_s > 0 or progress > 0:
            track = pygame.Rect(box.x + 7, box.bottom - 5, max(2, box.w - 14), 3)
            pygame.draw.rect(surf, (32, 62, 74), track, border_radius=2)
            pygame.draw.rect(surf, tint, (track.x, track.y, round(track.w * progress), track.h), border_radius=2)
        # Pulse the border subtly while an action is available.  This is a
        # bounded alpha-free cue and does not obscure the scene.
        if progress <= 0.0 and math.sin(float(time_s) * 5.0) > 0.55:
            pygame.draw.rect(surf, (225, 255, 250), box.inflate(3, 3), 1, border_radius=9)
        return box

    def _add_btn(
        self,
        bid: str,
        label: str,
        rect: pygame.Rect,
        *,
        enabled: bool = True,
        primary: bool = False,
        badge: str = "",
    ) -> UIButton:
        b = UIButton(id=bid, label=label, rect=rect, enabled=enabled, primary=primary, badge=badge)
        self.buttons.append(b)
        return b

    def _layout_rect(self, page: str, index: int, fallback: Tuple[int, int, int, int]) -> pygame.Rect:
        items = LAYOUT.get("pages", {}).get(page, [])
        if 0 <= index < len(items):
            it = items[index]
            return pygame.Rect(round(it["x"]), round(it["y"]), round(it["w"]), round(it["h"]))
        return pygame.Rect(*fallback)

    # ------------------------------------------------------------------
    # Main entry point: draw any of the 15 screens
    # ------------------------------------------------------------------
    def draw_screen(
        self,
        surface: pygame.Surface,
        screen_name: str,
        state: Optional[Dict[str, Any]] = None,
        *,
        time_s: float = 0.0,
        mouse_pos: Optional[Tuple[int, int]] = None,
        sprite_engine: Any = None,
    ) -> List[UIButton]:
        self._ensure_loaded()
        st = state if isinstance(state, dict) else {}
        canonical = SCREEN_ALIASES.get(screen_name, screen_name)
        if canonical not in SCREEN_NAMES:
            canonical = "lobby"

        sw, sh = surface.get_size()
        self._last_surface_size = (sw, sh)
        self._hands = _webcam(st)
        self._solo = bool(st.get('solo'))
        self._labels = st.get('hand_labels', {})
        self._skills = tuple(self._labels.get(key, HAND_SKILLS[i]) for i, key in enumerate(
            ('shoot', 'melee', 'guard', 'special', 'dash')))
        if not self._solo and self._skills[1] == 'OK':
            self._skills = (self._skills[0], 'Nắm đấm', *self._skills[2:])
        self._practice_menu = bool(st.get('hands_practice'))
        if canonical != self._last_screen:
            # Gameplay is redrawn underneath modal screens every frame.
            if canonical in ('hud', 'practice') and self._last_screen in ('pause', 'result', 'story_prompt', 'wheel'):
                self._overlay_focus = {self._last_screen: self.focus_idx}
            elif canonical in ('hud', 'practice'):
                self._overlay_focus.clear()
            self.focus_idx = self._overlay_focus.pop(canonical, 0)
            self._last_screen = canonical
            self.hovered_id = None
        elif canonical in ('hud', 'practice'):
            self._overlay_focus.clear()
        if self._hands:
            self.hovered_id = None
        elif mouse_pos is not None:
            hit = self.hit_test(mouse_pos)
            self.hovered_id = hit.id if hit else None

        # Render onto 960x540 directly when matching, otherwise scale cleanly
        use_direct = (sw == BASE_W and sh == BASE_H)
        if use_direct:
            target = surface
        else:
            if self._canvas is None:
                self._canvas = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
            self._canvas.fill((0, 0, 0, 0))
            target = self._canvas

        self.buttons = []

        dispatch = {
            "start": self._draw_start,
            "lobby": self._draw_lobby,
            "mode": self._draw_mode,
            "calibrate": self._draw_calibrate,
            "chapters": self._draw_chapters,
            "intro": self._draw_intro,
            "guide": self._draw_guide,
            "settings": self._draw_settings,
            "profile": self._draw_profile,
            "practice": self._draw_practice,
            "hud": self._draw_hud,
            "wheel": self._draw_wheel,
            "pause": self._draw_pause,
            "story_prompt": self._draw_story_prompt,
            "result": self._draw_result,
        }
        dispatch[canonical](target, st, time_s, sprite_engine)

        if self._hands and self.buttons and not (0 <= self.focus_idx < len(self.buttons) and self.buttons[self.focus_idx].enabled):
            self.focus_idx = next((i for i, b in enumerate(self.buttons) if b.enabled), 0)
        if self._show_gestures(st) and canonical not in ('start', 'intro', 'hud', 'practice', 'wheel'):
            rect = pygame.Rect(234, 3, 485, 47)
            hint = HAND_MENU
            if canonical == 'story_prompt':
                if st.get('show_journal'):
                    hint = 'Cái lên xem trang trước  •  Rock trang sau  •  Cái xuống đóng'
                else:
                    rect = pygame.Rect(335, 104, 430, 47)
            elif canonical in ('guide', 'mode', 'calibrate', 'chapters', 'profile'):
                rect = pygame.Rect(367, 22, 380, 47)
            elif canonical == 'settings':
                hint = 'Trỏ trái / phải để duyệt  •  OK đổi giá trị  •  Cái xuống quay lại'
            elif canonical == 'result':
                hint = 'Trỏ trái / phải để chọn  •  OK xác nhận'
            if st.get('solo'):
                hint = 'Trỏ tới  •  Cái lên lùi  •  OK chọn  •  Cái xuống quay lại'
            self._draw_gesture_help(target, dict(st, gesture_context='MENU', gesture_hint=hint), rect)

        if not use_direct and self._canvas is not None:
            scaled = pygame.transform.smoothscale(self._canvas, (sw, sh))
            surface.blit(scaled, (0, 0))

        return list(self.buttons)

    # ------------------------------------------------------------------
    # 1. START
    # ------------------------------------------------------------------
    def _draw_start(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "lobby_bg", dim_alpha=95)
        self._draw_panel(s, pygame.Rect(42, 118, 490, 210), fill=(10, 18, 28, 210), border=COL_ACCENT)
        s.blit(self._fonts["small_b"].render("PHIÊN BẢN V4.1 • CHIẾN DỊCH CỨU HỘ", True, COL_ACCENT), (62, 136))
        s.blit(self._fonts["title"].render("KẺ SĂN ALIEN", True, COL_TEXT), (62, 162))
        s.blit(self._fonts["h1"].render("TIẾNG GÕ THỨ TƯ", True, COL_CYAN), (62, 202))
        desc = "Ba tiếng gõ từ khoang cứu hộ... và tiếng gõ thứ tư vọng lại từ bóng tối."
        for i, line in enumerate(_wrap_text(self._fonts["body"], desc, 446, 2)):
            s.blit(self._fonts["body"].render(line, True, COL_MUTED), (62, 246 + i * 22))

        b = self._add_btn("enter_lobby", "VÀO SẢNH    ›", self._layout_rect("start", 0, (54, 360, 250, 55)), primary=True)
        self._draw_button(s, b, 0)

        hint = 'Giơ OK để vào sảnh' if self._hands else "Nhấn Enter / Click chuột để bắt đầu"
        s.blit(self._fonts["small"].render(hint, True, COL_MUTED), (56, 430))

    # ------------------------------------------------------------------
    # 2. LOBBY
    # ------------------------------------------------------------------
    def _draw_lobby(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "lobby_bg", dim_alpha=115)
        s.blit(self._fonts["title"].render("KẺ SĂN ALIEN V4.1", True, COL_TEXT), (54, 64))
        s.blit(self._fonts["h2"].render("Sảnh chỉ huy tàu cứu hộ — Tiếng gõ thứ tư", True, COL_ACCENT), (54, 106))

        knock = st.get('knock_state')
        for i in range(1, 5):
            lit = knock and knock.knock_index == i
            color = (COL_DANGER if i == 4 else COL_ACCENT) if lit else (51, 75, 96)
            pygame.draw.circle(s, color, (52 + i * 22, 160), 7)
        s.blit(self._fonts['small_b'].render('3 khoang còn người  ·  4 tín hiệu cầu cứu', True, COL_TEXT), (158, 152))
        specs = [
            ("campaign", "Chiến dịch mới" if st.get("has_checkpoint") else "Bắt đầu chiến dịch", True),
            ("practice", "Phòng luyện tập", False),
            ("profile", "Hồ sơ nhân vật", False),
            ("guide", "Cách chơi", False),
            ("settings", "Cài đặt", False),
        ]
        for idx, (bid, label, is_pri) in enumerate(specs):
            r = self._layout_rect("lobby", idx, (53, 199 + idx * 54, 270, 44))
            b = self._add_btn(bid, label, r, primary=is_pri)
            self._draw_button(s, b, idx)

        if st.get('has_checkpoint'):
            resume = self._add_btn('continue_campaign', 'Tiếp tục từ điểm lưu', pygame.Rect(560, 396, 330, 43), primary=True)

        # Right status card
        card = pygame.Rect(540, 178, 370, 280)
        self._draw_panel(s, card, fill=(12, 22, 34, 220), border=COL_BORDER)
        s.blit(self._fonts["h2"].render("HỒ SƠ CHIẾN DỊCH", True, COL_CYAN), (card.x + 20, card.y + 18))
        unlocked = int(st.get("unlocked_chapters", 1))
        best_score = int(st.get("best_score", 0))
        rescued_best = int(st.get("best_rescued", 0))
        has_cp = bool(st.get("has_checkpoint", False))
        rows = [
            f"Chương đã mở   {unlocked} / 5",
            f"Đồng đội cứu được nhiều nhất: {rescued_best} / 3",
            f"Điểm kỷ lục: {best_score}",
            "Mốc lưu  ·  " + (st.get('checkpoint_name', 'Đã lưu') if has_cp else 'Chưa có'),
            f"Điều khiển: {st.get('input_mode', 'Bàn phím + Chuột')}",
        ]
        for i, line in enumerate(rows):
            s.blit(self._fonts["body"].render(line, True, COL_TEXT), (card.x + 20, card.y + 62 + i * 32))

        if has_cp:
            self._draw_button(s, resume, len(specs))
        if self._hands:
            exit_button = self._add_btn('quit_game', 'Thoát game', pygame.Rect(560, 469, 330, 42))
            self._draw_button(s, exit_button, len(self.buttons) - 1)

    # ------------------------------------------------------------------
    # 3. MODE
    # ------------------------------------------------------------------
    def _draw_mode(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "bridge_bg", dim_alpha=135)
        s.blit(self._fonts["h1"].render("CHỌN CHẾ ĐỘ ĐIỀU KHIỂN", True, COL_TEXT), (48, 34))

        b_back = self._add_btn("back", "‹   Quay lại", self._layout_rect("mode", 0, (770, 31, 145, 40)))
        self._draw_button(s, b_back, 0)

        # Card 1: Keyboard
        c1 = pygame.Rect(64, 112, 382, 330)
        self._draw_panel(s, c1, border=COL_ACCENT)
        s.blit(self._fonts["h1"].render("Bàn phím & Chuột", True, COL_ACCENT), (c1.x + 24, c1.y + 24))
        for i, line in enumerate([
            "• Di chuyển: A / D hoặc mũi tên",
            "• Nhảy: W / Space   • Tương tác: giữ E",
            "• 5 chiêu: J, K, L, U, Shift",
            "• Biến hình: Tab / 1-7   • Tạm dừng: Esc",
            "• Ổn định 100%, không cần webcam.",
        ]):
            s.blit(self._fonts["body"].render(line, True, COL_TEXT), (c1.x + 24, c1.y + 76 + i * 32))
        b_kb = self._add_btn("mode_keyboard", "Chọn chương", self._layout_rect("mode", 1, (85, 369, 340, 51)), primary=True)
        self._draw_button(s, b_kb, 1)

        # Card 2: Webcam 2-hand
        c2 = pygame.Rect(514, 112, 382, 330)
        self._draw_panel(s, c2, border=COL_CYAN)
        s.blit(self._fonts["h1"].render("Webcam 1 hoặc 2 tay", True, COL_CYAN), (c2.x + 24, c2.y + 24))
        for i, line in enumerate([
            "• Nắm kéo ngang để đi, kéo lên để nhảy",
            "• Chữ L mở vòng chọn, Hi mở nhật ký",
            "• Một tay chạy tự bắn, OK để đấm",
            "• Rock dùng chiêu, cái lên hoặc búng để lướt",
            "• Chụm để tương tác, cái xuống tạm dừng",
        ]):
            s.blit(self._fonts["body"].render(line, True, COL_TEXT), (c2.x + 24, c2.y + 76 + i * 32))
        b_wc = self._add_btn("mode_webcam", "Căn chỉnh tay", self._layout_rect("mode", 2, (534, 369, 340, 51)))
        self._draw_button(s, b_wc, 2)

    # ------------------------------------------------------------------
    # 4. CALIBRATE
    # ------------------------------------------------------------------
    def _draw_calibrate(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "bridge_bg", dim_alpha=150)
        s.blit(self._fonts["h1"].render("CĂN CHỈNH WEBCAM", True, COL_CYAN), (48, 34))

        b_back = self._add_btn("back", "‹   Quay lại", self._layout_rect("calibrate", 0, (770, 31, 145, 40)))
        self._draw_button(s, b_back, 0)

        # Left webcam frame
        cam_rect = pygame.Rect(48, 102, 468, 352)
        self._draw_panel(s, cam_rect, fill=(8, 14, 22, 240), border=COL_CYAN)
        cam_surf = st.get("webcam_surface")
        if isinstance(cam_surf, pygame.Surface):
            scaled_cam = pygame.transform.smoothscale(cam_surf, (cam_rect.w - 12, cam_rect.h - 12))
            s.blit(scaled_cam, (cam_rect.x + 6, cam_rect.y + 6))
        else:
            msg = "Đang chờ khung hình webcam..." if st.get("camera_ok", True) else "Không tìm thấy webcam — hãy dùng bàn phím"
            m_surf = self._fonts["body_b"].render(msg, True, COL_AMBER)
            s.blit(m_surf, (cam_rect.centerx - m_surf.get_width() // 2, cam_rect.centery - 10))

        # Right checklist
        info = pygame.Rect(536, 102, 376, 234)
        self._draw_panel(s, info, border=COL_BORDER)
        trial = int(st.get("trial", 0))
        total_trials = int(st.get("total_trials", 10))
        target_g = str(st.get("target_gesture", "GUN (Súng)"))
        detected_g = str(st.get("detected_gesture", "Chưa nhận diện"))
        stability = float(st.get("stability", 0.0))

        s.blit(self._fonts["h2"].render(f"Lần thử: {trial} / {total_trials}", True, COL_ACCENT), (info.x + 18, info.y + 18))
        s.blit(self._fonts["body"].render(f"Yêu cầu cử chỉ: {target_g}", True, COL_TEXT), (info.x + 18, info.y + 56))
        s.blit(self._fonts["body"].render(f"Đang nhận: {detected_g}", True, COL_CYAN), (info.x + 18, info.y + 88))
        s.blit(self._fonts["small"].render("Độ ổn định khung tay:", True, COL_MUTED), (info.x + 18, info.y + 132))
        bar = pygame.Rect(info.x + 18, info.y + 154, info.w - 36, 18)
        pygame.draw.rect(s, (24, 36, 50), bar, border_radius=6)
        pygame.draw.rect(s, COL_ACCENT, (bar.x, bar.y, int(bar.w * max(0.0, min(1.0, stability))), bar.h), border_radius=6)

        b_next = self._add_btn("cal_continue", "Xem thử tiếp", self._layout_rect("calibrate", 1, (550, 351, 340, 46)), primary=True)
        b_kb = self._add_btn("cal_keyboard", "Dùng phím thay thế", self._layout_rect("calibrate", 2, (550, 408, 340, 42)))
        self._draw_button(s, b_next, 1)
        self._draw_button(s, b_kb, 2)

    # ------------------------------------------------------------------
    # 5. CHAPTERS
    # ------------------------------------------------------------------
    def _draw_chapters(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "bridge_bg", dim_alpha=140)
        s.blit(self._fonts["h1"].render("CHỌN CHƯƠNG CHIẾN DỊCH", True, COL_TEXT), (48, 34))

        b_back = self._add_btn("back", "‹   Quay lại", self._layout_rect("chapters", 0, (770, 31, 145, 40)))
        self._draw_button(s, b_back, 0)

        unlocked = int(st.get("unlocked_chapters", 1))
        chapters = (
            ('Khoang đáp', 'Tìm Linh, khôi phục hộp đen và nạp oxy.'),
            ('Phòng thí nghiệm', 'Cứu Minh và An, truy tìm nguồn tín hiệu mồi.'),
            ('Tổ Hoàng hậu', 'Phá giáp và ngăn Hoàng hậu gọi tiếp viện.'),
            ('Kho lưu âm', 'Tách giọng giả và xóa lệnh cập bến.'),
            ('Đài dẫn đường', 'Đổi hướng ăng-ten và liên lạc với tàu cứu hộ.'),
        )
        for idx, (title, desc) in enumerate(chapters):
            is_open = idx < unlocked
            y = 94 + idx * 82
            color = COL_ACCENT if is_open else COL_MUTED
            card = pygame.Rect(48, y, 864, 73)
            self._draw_panel(s, card, border=color if is_open else (65, 82, 101))
            number = self._fonts['h2'].render(f'{idx + 1:02}', True, color)
            s.blit(number, number.get_rect(center=(92, y + 36)))
            pygame.draw.line(s, color, (136, y+15), (136, y+57), 2)
            s.blit(self._fonts['h2'].render(title, True, COL_TEXT if is_open else COL_MUTED), (158, y+9))
            s.blit(self._fonts['body'].render(desc, True, COL_MUTED), (158, y+41))
            button = self._add_btn(f'chapter_{idx}', 'Vào chương   ›' if is_open else 'Đã khóa',
                                   pygame.Rect(690, y+14, 200, 45), enabled=is_open, primary=is_open)
            self._draw_button(s, button, idx + 1)

    # ------------------------------------------------------------------
    # 6. INTRO ("Tiếng gõ thứ tư" + blinking knock lamp + Reply/Listen/Skip)
    # ------------------------------------------------------------------
    def _draw_intro(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        if __package__:
            from .v41_audio import INTRO_LINES, KnockLampCue
        else:
            from v41_audio import INTRO_LINES, KnockLampCue
        elapsed = max(0.0, float(st.get('intro_elapsed', t)))
        beat = sum(elapsed >= at for at, _ in KnockLampCue.BEATS)
        voice = max(i for i, line in enumerate(INTRO_LINES) if elapsed >= line[0])
        _, _, speaker, line = INTRO_LINES[voice]
        tint = (255, 120, 117) if beat == 4 else COL_ACCENT
        if 'intro_shade' not in self._images:
            for name, path, size in (
                ('bay', 'world/hangar.png', (2222, 500)),
                ('glass', '04_rescue/pod_closed.png', (268, 268)),
                ('pilot', 'ui/lobby.png', (1104, 621)),
            ):
                self._images['intro_' + name] = _load_ui_img(path, size)
            for i in range(4):
                crew = _load_ui_img(f'04_rescue/crew_idle/{i:02}.png', (145, 145))
                if crew:
                    crew.set_alpha(196)
                self._images[f'intro_crew{i}'] = crew
            shade = pygame.Surface((960, 360), pygame.SRCALPHA)
            for x in range(960):
                alpha = int(245 - 200 * min(1, max(0, (x - 230) / 275)))
                pygame.draw.line(shade, (4, 12, 23, alpha), (x, 0), (x, 359))
            footer = pygame.Surface((960, 110), pygame.SRCALPHA)
            for y in range(110):
                pygame.draw.line(footer, (4, 12, 23, round(255*(y/109)**1.6)), (0, y), (959, y))
            self._images['intro_shade'] = shade
            self._images['intro_footer'] = footer
            self._fonts['intro'] = pygame.font.SysFont('tahoma,segoeui,dejavusans', 41, bold=True)
            self._fonts['speech'] = pygame.font.SysFont('tahoma,segoeui,dejavusans', 20)

        def label(text, pos, color=COL_TEXT, font='body_b', centered=False):
            img = self._fonts[font].render(text, True, color)
            s.blit(img, img.get_rect(center=pos) if centered else pos)

        s.fill((4, 12, 23))
        bg = self._images['intro_bay' if voice < 2 else 'intro_pilot']
        if bg:
            # Track behind the pods, then cut to Ben when the ship calls him.
            pos = (-int(110 + 9 * elapsed), -62) if voice < 2 else (-int(76 + 38 * math.tanh((elapsed-6)/6)), -96)
            s.blit(bg, pos, (0, 0, bg.get_width(), 360 - pos[1]))
        s.blit(self._images['intro_shade'], (0, 0))
        if voice < 2:
            for i, (at, _) in enumerate(KnockLampCue.BEATS[:3]):
                x = 490 + 153 * i - round(elapsed * 3)
                passed = elapsed >= at
                pulse = max(0, 1 - (elapsed - at) / .38) if passed else 0
                glass = self._images['intro_glass']
                if glass:
                    s.blit(glass, (x-134, 37))
                figure = self._images[f'intro_crew{(int(elapsed*5)+i)%4}']
                if figure:
                    s.blit(figure, (x-72, 100))
                if pulse:
                    pygame.draw.circle(s, (205, 255, 246), (x, 163), int(9+46*(1-pulse)), 2)
                lamp = COL_ACCENT if passed else COL_MUTED
                pygame.draw.circle(s, (8, 26, 40), (x, 71), 10)
                pygame.draw.circle(s, lamp, (x, 71), 5+int(4*pulse), 0 if passed else 2)
                name = ('LINH', 'MINH', 'AN')[i]
                self._draw_panel(s, pygame.Rect(x-54, 263, 108, 28), fill=(5, 14, 23, 235), border=lamp, radius=6)
                label(f'0{i+1}   {name}', (x,277), lamp, 'small_b', True)
            # A fourth sound with no corresponding pod.
            if beat == 4:
                for i in range(22):
                    y = (i * 37 + int(elapsed*56)) % 295
                    x = 415 + (i*127 + int(elapsed*23)) % 475
                    pygame.draw.line(s, (218,75,99), (x,y), (x + 4 + i % 7,y))
        s.blit(self._images['intro_footer'], (0, 219))
        s.fill((4, 12, 23), (0, 329, 960, 31))
        label('ORION-9    /    LIÊN LẠC KHẨN', (50,32), COL_CYAN, 'small_b')
        label('TIẾNG GÕ', (48, 55), COL_TEXT, 'intro')
        label('THỨ TƯ', (48, 103), tint, 'intro')
        label('Ba người mắc kẹt trong trạm.', (51, 168), COL_TEXT, 'h2')
        label('Tàu cứu hộ đang đến gần.', (51, 192), COL_TEXT, 'h2')
        for i, (at, number) in enumerate(KnockLampCue.BEATS):
            x, y = 69 + 54*i + (25 if i == 3 else 0), 255
            passed = elapsed >= at
            color = (tint if i == 3 else COL_ACCENT) if passed else (105,133,159)
            pygame.draw.circle(s, color, (x,y), 16, 2 if not passed else 0)
            label(str(number) if i < 3 or passed else '?', (x, y), (4,17,26) if passed else color, 'h2', True)
            if 0 <= elapsed - at < .38:
                pygame.draw.circle(s, color, (x,y), 19 + int(19*(elapsed-at)), 2)
        caption = ('Đang chờ tín hiệu…', 'CỐC   /   Khoang 01', 'CỐC   /   Khoang 02', 'CỐC   /   Khoang 03', 'CỐC   /   Nguồn phát không xác định')[beat]
        label(caption, (51, 286), tint)
        pygame.draw.line(s, (37, 65, 79), (50, 329), (909, 329))
        label(speaker, (50, 342), COL_CYAN if voice == 2 else COL_ACCENT)
        label(line, (49, 364), COL_TEXT, 'speech')
        for i in range(36):
            x = 734 + i*5
            height = 2 + round(8 * abs(math.sin(i*1.68 + elapsed*6.2) * math.cos(i*.37 - elapsed*3)))
            pygame.draw.line(s, tint, (x,350-height), (x,350+height), 2)
        self.focus_idx = (st.get('story_prompt') or {}).get('selected', self.focus_idx)
        for idx, (cid, text) in enumerate((('intro_reply', 'Gõ đáp lại  ·  2 nhịp'), ('intro_listen', 'Nghe thêm'), ('intro_skip', 'Bỏ qua  ›  Vào trạm'))):
            b = self._add_btn(cid, text, pygame.Rect(50+idx*292, 412, 276, 49), primary=idx == self.focus_idx)
            self._draw_button(s, b, idx)
        hint = ('Trỏ tới   •   Cái lên lùi   •   OK xác nhận   •   Cái xuống về sảnh' if self._solo else
                'Trỏ trái / phải để chọn phản hồi     •     OK xác nhận     •     Cái xuống về sảnh' if self._hands else
                '← / →   Chọn phản hồi        Enter   Xác nhận        Tab   Bỏ qua        Backspace   Về sảnh')
        label(hint, (480,485), COL_MUTED, 'body', True)
        if st.get('has_checkpoint'):
            label('Bắt đầu lượt mới sẽ thay điểm lưu hiện tại.', (480, 513), COL_AMBER, 'small_b', True)

    # ------------------------------------------------------------------
    # 7. GUIDE
    # ------------------------------------------------------------------
    def _draw_guide(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "bridge_bg", dim_alpha=155)
        s.blit(self._fonts["h1"].render("CÁCH CHƠI", True, COL_TEXT), (48, 34))

        b_back = self._add_btn("back", "‹   Quay lại", self._layout_rect("guide", 0, (770, 31, 145, 40)))
        self._draw_button(s, b_back, 0)

        rows = [
            ('DUYỆT MENU', 'Trỏ tới, cái lên lùi.' if self._solo else 'Trỏ trái về mục trước, trỏ phải tới mục sau.', 'Giơ OK để chọn, ngón cái xuống để quay lại.'),
            ('DI CHUYỂN' if self._solo else 'DI CHUYỂN  ·  TAY TRÁI', 'Nắm tay rồi kéo ngang để đi, kéo lên để nhảy.', self._labels.get('journal', 'Hi') + ' mở nhật ký hoặc bảng chọn phòng tập.'),
            ('BIẾN HÌNH' if self._solo else 'BIẾN HÌNH  ·  TAY TRÁI', self._labels.get('transform', 'Chữ L') + ' mở vòng chọn sáu dạng.', 'Trỏ tới, cái lên lùi, OK chọn.' if self._solo else 'Trỏ trái / phải để duyệt, OK chọn, cái xuống hủy.'),
            ('CHIẾN ĐẤU' if self._solo else 'CHIẾN ĐẤU  ·  TAY PHẢI', f'{self._skills[0]} bắn, {self._skills[1]} đánh, {self._skills[2]} đỡ.', f'{self._skills[3]} dùng chiêu, {self._skills[4]} lướt.'),
            ('CỨU HỘ' if self._solo else 'CỨU HỘ  ·  TAY PHẢI', self._labels.get('interact', 'Chụm') + ' ở khoang, bảng điều khiển hoặc oxy.', 'Đứng gần Linh và xòe tay đỡ đòn hoặc bắn quái.'),
            ('TẠM DỪNG VÀ NHẬT KÝ', 'Hạ ngón cái để tạm dừng khi đang chơi.', 'Trong nhật ký, cái lên lùi trang, Rock tiến trang.'),
        ]
        for i, (name, first, second) in enumerate(rows):
            box = pygame.Rect(48 + i%2 * 442, 93 + i//2 * 128, 422, 112)
            self._draw_panel(s, box, border=COL_BORDER)
            for j, line in enumerate((name, first, second)):
                font = self._fonts['body_b' if j == 0 else 'body']
                s.blit(font.render(line, True, COL_ACCENT if j == 0 else COL_TEXT), (box.x + 17, box.y + 15 + j*28))
        foot = ('Một tay tự bắn khi chạy. Đổi cử chỉ tại Cài đặt  ›  Bảng cử chỉ.' if self._hands else
                'Di chuyển A / D   •   Nhảy W   •   Giữ E tương tác   •   Tab nhật ký   •   Esc tạm dừng')
        s.blit(self._fonts["body_b"].render(foot, True, COL_AMBER), (48, 487))

    # ------------------------------------------------------------------
    # 8. SETTINGS
    # ------------------------------------------------------------------
    def _draw_settings(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        self._draw_bg(s, "bridge_bg", dim_alpha=174)
        settings = st.get("settings", {})
        mode = settings.get("control_mode", "auto")

        def text(value, x, y, color=COL_TEXT, font="body"):
            s.blit(self._fonts[font].render(value, True, color), (x, y))

        def button(bid, label, x, y, w, selected=False):
            b = self._add_btn(bid, label, pygame.Rect(x, y, w, 38), primary=selected)
            self._draw_button(s, b, len(self.buttons) - 1)

        if st.get('hand_rows'):
            text('BẢNG CỬ CHỈ', 32, 14, COL_TEXT, 'h1')
            self._draw_panel(s, pygame.Rect(32, 62, 572, 452))
            self._draw_panel(s, pygame.Rect(618, 62, 310, 452))
            for i, (key, label, value) in enumerate(st['hand_rows']):
                y = 75 + i * 43
                text(label, 53, y + 9, COL_CYAN if i < 2 else COL_TEXT, 'body_b')
                button('hand_bind_' + key, value + '   ›', 315, y, 270)
            text('THỬ NHẬN TAY', 640, 81, COL_ACCENT, 'body_b')
            preview = st.get('webcam_surface')
            if isinstance(preview, pygame.Surface):
                s.blit(pygame.transform.smoothscale(preview, (176, 132)), (684, 113))
            else:
                text('Bật camera và xem trước', 663, 147, COL_MUTED)
                text('để thử ngay tại đây.', 683, 173, COL_MUTED)
            text(st.get('hand_warning') or st.get('gesture_detected') or 'Chờ nhận tay', 640, 253, COL_AMBER, 'body_b')
            shared = st.get('shared_pose')
            button('hand_share', 'Dùng chung đấm và tương tác' if not shared else 'Tách đấm và tương tác', 638, 280, 270)
            text('Gần trạm để thao tác, xa để đấm.' if shared else 'Chọn lại sẽ hoán đổi hai cử chỉ.', 640, 331, COL_MUTED, 'small')
            text(st.get('hand_feedback') or 'Chọn từng dòng để đổi.', 640, 360, COL_CYAN, 'small_b')
            button('hand_save', 'Duyệt và lưu', 638, 394, 270, True)
            button('hand_reset', 'Mặc định', 638, 449, 132)
            button('back', 'Hủy', 778, 449, 130)
            return
        text("CÀI ĐẶT", 32, 15, COL_TEXT, "h1")
        button("back", "‹   Quay lại", 792, 9, 136)
        self._draw_panel(s, pygame.Rect(32, 57, 896, 109))
        text("ĐIỀU KHIỂN", 48, 65, COL_ACCENT, "body_b")
        if mode == "auto":
            text("Đang chọn tự động", 180, 65, COL_MUTED)
        text('Chơi bằng một hoặc hai tay' if self._hands else 'Chọn camera để thử cử chỉ', 688, 66, COL_AMBER, 'small_b')
        modes = (("mouse", "Chuột + bàn phím"), ("webcam", "Cử chỉ qua camera"), ("keyboard", "Chỉ bàn phím"))
        for i, (key, label) in enumerate(modes):
            button("setting_" + key, label, 48 + i * 291, 88, 281, mode == key)
        status = str(st.get("control_status") or st.get("inp_name") or "")
        text(status[:120], 48, 135, COL_CYAN, "small_b")
        for i, name in enumerate(("CAMERA VÀ TRẬN ĐẤU", "ÂM THANH", "HIỂN THỊ")):
            x = 32 + i * 302
            self._draw_panel(s, pygame.Rect(x, 178, 292, 315))
            text(name, x + 15, 193, COL_ACCENT, "body_b")

        def option(column, row, key, name, value=None, default=True):
            x, y = 47 + column * 302, 222 + row * 44
            selected = value is None and settings.get(key, default)
            text(name, x, y + 10)
            button("setting_" + key, value or ("Bật" if selected else "Tắt"), x + 153, y, 109, selected)

        difficulty = {"easy": "Dễ", "normal": "Thường", "hard": "Khó"}.get(settings.get("difficulty"), "Thường")
        option(0, 0, "camera", "Thiết bị ghi hình", f"Camera {settings.get('camera_id', 0)}  ›")
        option(0, 1, "preview", "Xem trước camera", "Bật" if settings.get("camera_preview", True) else "Tắt")
        option(0, 2, "aim", "Tự ngắm", "Bật" if settings.get("auto_aim", True) else "Tắt")
        option(0, 3, "diff", "Độ khó", difficulty + "  ›")
        option(0, 4, "gesture_hints", "Gợi ý cử chỉ")
        button('open_hand_menu', 'Bảng cử chỉ   ›', 47, 448, 262)
        option(1, 0, "sound_enabled", "Phát âm thanh")
        volumes = (("sound", "master", "Âm lượng tổng", .85), ("bgm", "bgm", "Nhạc nền", .7),
                   ("sfx", "sfx", "Hiệu ứng", .9), ("voice", "voice", "Giọng nói", 1.), ("ui", "ui", "Giao diện", .8))
        for i, (key, channel, label, default) in enumerate(volumes, 1):
            ratio = max(0, min(1, float(settings.get(channel + "_vol", st.get(channel, default)))))
            y = 222 + i * 44
            text(label, 349, y + 1)
            pygame.draw.rect(s, (42, 65, 84), (349, y + 25, 136, 6), border_radius=3)
            pygame.draw.rect(s, COL_CYAN if settings.get("sound_enabled", True) else COL_MUTED,
                             (349, y + 25, round(136 * ratio), 6), border_radius=3)
            button("setting_" + key, f"{ratio:.0%}   +", 502, y, 109)
        mode_label = {"all": "Đầy đủ", "reduced": "Ít hơn", "off": "Tắt"}.get(settings.get("thought_mode"), "Đầy đủ")
        size_label = {"small": "Nhỏ", "normal": "Vừa", "large": "Lớn"}.get(settings.get("thought_size"), "Vừa")
        option(2, 0, "thought_mode", "Suy nghĩ", mode_label + "  ›")
        option(2, 1, "thought_size", "Cỡ chữ thoại", size_label + "  ›")
        option(2, 2, "sound_captions", "Phụ đề âm thanh")
        option(2, 3, "reduced_shake", "Giảm rung", default=False)
        option(2, 4, "reduced_flash", "Giảm chớp", default=False)
        text(self._labels.get('journal', 'Hi') + ' mở nhật ký khi chơi' if self._hands else 'H   Thu gọn hoặc hiện lại suy nghĩ', 651, 451, COL_MUTED, 'small')
        text('Cái lên cuộn lên   •   Rock cuộn xuống' if self._hands else 'Mũi tên  Di chuyển     •     Enter  Chọn     •     Esc  Quay lại', 34, 505, COL_TEXT, 'small_b')
        text("Âm lượng tăng 10% mỗi lần nhấn. Qua 100% sẽ về 0%.", 604, 505, COL_MUTED, "small")

    # ------------------------------------------------------------------
    # 9. PROFILE / ROSTER
    # ------------------------------------------------------------------
    def _draw_profile(self, s: pygame.Surface, st: Dict[str, Any], t: float, sprite_engine: Any) -> None:
        self._draw_bg(s, "bridge_bg", dim_alpha=150)
        s.blit(self._fonts["h1"].render("HỒ SƠ 7 DẠNG OMNITRIX", True, COL_TEXT), (48, 34))

        b_back = self._add_btn("back", "‹   Quay lại", self._layout_rect("roster", 0, (770, 31, 145, 40)))
        self._draw_button(s, b_back, 0)

        form = str(st.get("selected_form", "human"))
        if form not in FORMS_ORDER:
            form = "human"
        finfo = RULES["FORMS"][form]
        abils = RULES["ABIL"][form]

        # Left preview box
        prev = pygame.Rect(48, 96, 260, 314)
        self._draw_panel(s, prev, border=tuple(finfo["col"]))
        s.blit(self._fonts["h1"].render(finfo["vn"], True, tuple(finfo["col"])), (prev.x + 18, prev.y + 16))
        if sprite_engine is not None:
            sprite_engine.draw_clip_direct(s, f"{form}/idle", int(t * 3) % 2, prev.centerx, prev.y + 240, 150, face=1)
        stats_txt = f"Tốc độ {finfo['spd']} • Giảm ST {int((1 - finfo['dmg_in']) * 100)}%"
        s.blit(self._fonts["small_b"].render(stats_txt, True, COL_TEXT), (prev.x + 16, prev.bottom - 30))

        # Right 5 skills panel
        sk_box = pygame.Rect(328, 96, 586, 314)
        self._draw_panel(s, sk_box, border=COL_BORDER)
        s.blit(self._fonts["h2"].render("BỘ 5 KỸ NĂNG", True, COL_CYAN), (sk_box.x + 18, sk_box.y + 14))
        for i, act in enumerate(SKILL_KEYS):
            ry = sk_box.y + 48 + i * 51
            ic = self._get_icon(form, act, 42)
            s.blit(ic, (sk_box.x + 18, ry))
            s.blit(self._fonts["body_b"].render(f"{i + 1}. {abils[i]}", True, COL_TEXT), (sk_box.x + 74, ry + 4))
            hint = ('Một tay  ·  ' if self._solo else 'Tay phải  ·  ') + self._skills[i] if self._hands else SKILL_KEY_HINTS[i]
            s.blit(self._fonts['small'].render(hint, True, COL_MUTED), (sk_box.x + 74, ry + 24))

        # Bottom 7 form tabs from layout.json["pages"]["roster"]
        for idx, fname in enumerate(FORMS_ORDER):
            r = self._layout_rect("roster", idx + 1, (45 + idx * 125, 437, 119, 38))
            lbl = RULES["FORMS"][fname]["vn"]
            b = self._add_btn(f"form_{fname}", lbl, r, primary=(fname == form))
            self._draw_button(s, b, idx + 1)

    # ------------------------------------------------------------------
    # 10. PRACTICE / TRAINING
    # ------------------------------------------------------------------
    def _draw_practice(self, s: pygame.Surface, st: Dict[str, Any], t: float, sprite_engine: Any) -> None:
        form = st.get("form") if st.get("form") in FORMS_ORDER else "human"
        target = st.get("practice_target")
        tried = st.get("practice_tried", set())
        tools = st.get("practice_tools", False)
        enemy = str(st.get("enemy", "walker"))
        enemy_label = "Hoàng hậu" if enemy == "boss" else enemy.capitalize()
        font = self._fonts["small_b"]

        def button(bid, label, rect, primary=False):
            btn = self._add_btn(bid, label, rect, primary=primary)
            self._draw_button(s, btn, len(self.buttons) - 1)

        def focused(btn):
            return (not self._hands or st.get('hands_practice')) and (
                self.hovered_id == btn.id or (not self.hovered_id and self.focus_idx == len(self.buttons) - 1))

        # The count and short progress strips only represent accepted actions this session.
        pygame.draw.rect(s, COL_BG, (0, 0, BASE_W, 99))
        s.blit(self._fonts["body_b"].render("PHÒNG TẬP", True, COL_ACCENT), (13, 5))
        count = f"Đã thử {len(tried)}/{len(FORMS_ORDER) * len(SKILL_KEYS)} chiêu"
        s.blit(self._fonts["small"].render(count, True, COL_TEXT), (13, 24))
        buttons = (
            ("cycle_enemy", f"Đổi quái · {enemy_label}", 152),
            ("practice_boss", "Thử trùm", 83),
            ("enemy_attack", "Quái đánh", 86),
            ("cycle_speed", f"Tốc độ  {st.get('speed_label', '1×')}", 103),
            ("practice_reset", "Đặt lại", 63),
            ("practice_tools", "Đóng bảng" if tools else "Thử động tác", 103),
            ("back_lobby", "‹  Sảnh", 59),
        )
        x = BASE_W - 14 - sum(width + 6 for _, _, width in buttons) + 6
        if st.get("practice_max"):
            hp = max(0, st.get("practice_hp", 0))
            maximum = st["practice_max"]
            text = font.render(f"Máu quái  {hp:.1f}/{maximum:g}", True, COL_TEXT)
            s.blit(text, (131, 8))
            pygame.draw.rect(s, (48, 61, 80), (131, 29, 113, 5), border_radius=2)
            pygame.draw.rect(s, COL_DANGER, (131, 29, int(113 * min(1, hp / maximum)), 5), border_radius=2)
        for bid, label, width in buttons:
            selected = (tools and bid == "practice_tools") or (enemy == "boss" and bid == "practice_boss")
            button(bid, label, pygame.Rect(x, 6, width, 33), selected)
            x += width + 6

        for i, name in enumerate(FORMS_ORDER):
            r = pygame.Rect(14 + i * 134, 45, 128, 48)
            title = RULES["FORMS"][name]["vn"]
            b = self._add_btn(f"practice_form_{name}", title, r, primary=name == form)
            border = (COL_AMBER if name == target else COL_ACCENT if b.primary
                      else COL_CYAN if focused(b) else (49, 71, 92))
            fill = (18, 66, 58, 255) if b.primary else (23, 36, 53, 255)
            self._draw_panel(s, r, fill=fill, border=border, radius=7)
            if self._hands and focused(b):
                pygame.draw.rect(s, COL_AMBER, r, 3, border_radius=7)
            if sprite_engine is not None:
                pivot = r.centery if name == "bigchill" else r.y + 39
                sprite_engine.draw_clip_direct(s, f"{name}/idle", 0, r.x + 16, pivot, 30)
            s.blit(font.render(title, True, COL_TEXT), (r.x + 29, r.y + 6))
            if not self._hands:
                s.blit(font.render(str(i), True, COL_AMBER if name == target else COL_CYAN), (r.x + 30, r.y + 25))
            for j, skill in enumerate(SKILL_KEYS):
                color = COL_ACCENT if (name, skill) in tried else (73, 95, 113)
                pygame.draw.rect(s, color, (r.x + 46 + j * 15, r.y + 30, 11, 5), border_radius=2)

        aim = "Bật" if st.get("settings", {}).get("auto_aim", True) else "Tắt"
        reach = st.get("shot_range")
        range_label = f"Tầm bắn {reach / 10:g} m    •    " if isinstance(reach, (float, int)) else ""
        values = font.render(f"{range_label}Tự ngắm {aim.lower()}", True, COL_CYAN)
        box = values.get_rect(midleft=(27, 118))
        self._draw_panel(s, box.inflate(26, 15), border=(48, 76, 95), radius=6)
        s.blit(values, box)
        if tools:
            motions = (("idle", "Đứng"), ("move", "Chạy"), ("jump", "Nhảy"), ("hit", "Bị đánh"),
                       ("death", "Tan biến"), ("emove", "Quái chạy"), ("edeath", "Quái gục"),
                       ("summon", "Gọi lính"), ("lunge", "Lao tới"))
            left = box.right + 19
            step = (BASE_W - left - 9) // len(motions)
            for i, (key, label) in enumerate(motions):
                button(f"test_{key}", label, pygame.Rect(left + i * step, 103, step - 5, 30))
        else:
            hint = "Chọn dạng bằng thẻ hoặc phím 0–6    •    Bấm chiêu bên dưới để thử    •    Không lưu vào chiến dịch"
            if form == "bigchill":
                hint = "Big Chill    •    W / S để bay lên hoặc hạ xuống    •    A / D để di chuyển ngang"
            if self._hands:
                hint = st.get('gesture_hint') or HAND_MENU
            if st.get('camera_lost'):
                hint = st.get('hand_warning') or 'Đưa tay vào khung camera'
            if target in FORMS_ORDER:
                hint = "Đang chuyển sang " + RULES["FORMS"][target]["vn"]
            caption = font.render(hint, True, COL_AMBER if target or st.get("camera_lost") else COL_TEXT)
            hint_box = pygame.Rect(box.right + 19, 103, BASE_W - box.right - 33, 30)
            area = caption.get_rect(center=hint_box.center)
            self._draw_panel(s, hint_box, border=(48, 76, 95), radius=6)
            s.blit(caption, area)

        preview = st.get('webcam_surface')
        if isinstance(preview, pygame.Surface):
            self._draw_panel(s, pygame.Rect(813, 141, 134, 102), border=COL_CYAN, radius=6)
            s.blit(pygame.transform.smoothscale(preview, (128, 96)), (816, 144))
        if self._show_gestures(st):
            help_state = (dict(st, gesture_context='MENU', gesture_hint=HAND_MENU) if st.get('hands_practice') else
                          dict(st, gesture_context='COMBAT', gesture_hint='Nắm kéo ngang để đi, kéo lên để nhảy · Cái xuống để tạm dừng'))
            self._draw_gesture_help(s, help_state, pygame.Rect(335, 140, 430, 47))
        keys = ('J', 'K', 'L', 'U', 'Shift')
        for i, skill in enumerate(SKILL_KEYS):
            r = pygame.Rect(13 + i * 188, 457, 182, 72)
            name = RULES["ABIL"][form][i]
            b = self._add_btn(f"practice_skill_{i}", name, r, primary=st.get("active_skill") == skill)
            border = COL_ACCENT if b.primary else COL_CYAN if focused(b) else (57, 92, 114)
            self._draw_panel(s, r, fill=(12, 22, 36, 245), border=border, radius=8)
            s.blit(self._get_icon(form, skill, 40), (r.x + 7, r.y + 16))
            name_font = font if font.size(name)[0] <= r.w - 56 else self._fonts["small"]
            s.blit(name_font.render(name, True, COL_TEXT), (r.x + 52, r.y + 9))
            if self._hands and focused(b):
                pygame.draw.rect(s, COL_AMBER, r, 3, border_radius=8)
            hint = self._skills[i] if self._hands else keys[i]
            s.blit(font.render(hint, True, COL_CYAN), (r.x + 52, r.y + 29))
            cd = st.get("cooldowns", {}).get(skill, 0)
            used = (form, skill) in tried
            status = f"Hồi chiêu {cd:.1f}s" if cd > 0.01 else "Đã thử" if used else "Chưa thử"
            color = COL_AMBER if cd > 0.01 else COL_ACCENT if used else COL_MUTED
            s.blit(self._fonts["small"].render(status, True, color), (r.x + 52, r.y + 48))

    # ------------------------------------------------------------------
    # 11. HUD (Non-overlapping: skill bar y=461..528 below GROUND_Y=440)
    # ------------------------------------------------------------------
    def _draw_skill_bar(
        self,
        s: pygame.Surface,
        form: str,
        cooldowns: Dict[str, float],
        active_skill: Optional[str] = None,
        input_mode: str = '',
    ) -> None:
        if form not in FORMS_ORDER:
            form = "human"
        abils = RULES["ABIL"][form]
        for idx, act in enumerate(SKILL_KEYS):
            r = self._layout_rect("battle", 3 + idx, (13 + idx * 188, 461, 181, 67))
            cd = float(cooldowns.get(act, 0.0)) if isinstance(cooldowns, dict) else 0.0
            is_act = (active_skill == act)
            border = COL_ACCENT if is_act else (COL_MUTED if cd > 0.01 else COL_BORDER)
            self._draw_panel(s, r, fill=(12, 20, 32, 228), border=border, radius=8)

            ic = self._get_icon(form, act, 48)
            s.blit(ic, (r.x + 8, r.y + 9))
            if cd > 0.01:
                ov = pygame.Surface((48, 48), pygame.SRCALPHA)
                ov.fill((8, 12, 18, 165))
                s.blit(ov, (r.x + 8, r.y + 9))
                cd_t = _hud_text(self._fonts["body_b"], f"{cd:.1f}", True, COL_AMBER)
                s.blit(cd_t, (r.x + 32 - cd_t.get_width() // 2, r.y + 24))

            name_surf = _hud_text(self._fonts["small_b"], abils[idx], True, COL_TEXT)
            if name_surf.get_width() > r.w - 68:
                name_surf = pygame.transform.smoothscale(name_surf, (r.w - 68, name_surf.get_height()))
            s.blit(name_surf, (r.x + 62, r.y + 12))
            hints = {'WEBCAM': self._skills,
                     'BÀN PHÍM': ('J', 'K', 'L', 'U', 'Shift')}.get(input_mode, SKILL_KEY_HINTS)
            hint_surf = _hud_text(self._fonts["small"], hints[idx], True, COL_MUTED)
            s.blit(hint_surf, (r.x + 62, r.y + 36))

            self._add_btn(f"skill_{act}", act, r)

    def _draw_hud(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        form = str(st.get("form", "human"))
        finfo = RULES["FORMS"].get(form, RULES["FORMS"]["human"])
        hp = float(st.get("hp", 100))
        max_hp = max(1.0, float(st.get("max_hp", 100)))
        energy = float(st.get("energy", 100))
        max_energy = max(1.0, float(st.get("max_energy", 100)))
        oxygen = st.get("oxygen", None)
        form_timer = float(st.get("form_timer", 0.0))
        chapter_name = str(st.get("chapter_name", "CHƯƠNG 1: Khoang đáp"))
        crew = st.get("crew_rescued", [False, False, False])

        # Top-left compact HUD card (never covers playfield center)
        hud_r = pygame.Rect(14, 12, 316, 86)
        self._draw_panel(s, hud_r, fill=(10, 18, 28, 215), border=tuple(finfo["col"]), radius=9)
        s.blit(_hud_text(self._fonts["body_b"], finfo["vn"], True, tuple(finfo["col"])), (26, 18))
        if form != "human" and form_timer > 0:
            s.blit(_hud_text(self._fonts["small_b"], f"{form_timer:.1f}s", True, COL_AMBER), (146, 20))
        s.blit(_hud_text(self._fonts["small"], chapter_name, True, COL_MUTED), (26, 78))

        # HP bar
        hp_r = pygame.Rect(26, 40, 210, 12)
        pygame.draw.rect(s, (30, 38, 48), hp_r, border_radius=4)
        pygame.draw.rect(s, (72, 235, 130), (hp_r.x, hp_r.y, int(hp_r.w * max(0.0, min(1.0, hp / max_hp))), hp_r.h), border_radius=4)
        s.blit(_hud_text(self._fonts["small_b"], f"HP {int(hp)}/{int(max_hp)}", True, COL_TEXT), (244, 38))

        # Energy bar
        en_r = pygame.Rect(26, 58, 210, 10)
        pygame.draw.rect(s, (30, 38, 48), en_r, border_radius=4)
        pygame.draw.rect(s, COL_CYAN, (en_r.x, en_r.y, int(en_r.w * max(0.0, min(1.0, energy / max_energy))), en_r.h), border_radius=4)
        s.blit(_hud_text(self._fonts["small"], f"EN {int(energy)}", True, COL_CYAN), (244, 55))

        # Oxygen bar (if in Lab / gas)
        if oxygen is not None:
            ox_r = pygame.Rect(14, 104, 186, 20)
            self._draw_panel(s, ox_r, fill=(10, 20, 32, 210), border=COL_CYAN, radius=6)
            ox_val = max(0.0, min(1.0, float(oxygen) / 100.0))
            pygame.draw.rect(s, (70, 225, 255), (ox_r.x + 6, ox_r.y + 5, int((ox_r.w - 60) * ox_val), 10), border_radius=3)
            s.blit(_hud_text(self._fonts["small_b"], f"O2 {int(oxygen)}%", True, COL_TEXT), (ox_r.right - 50, ox_r.y + 2))

        # Crew rescued status pills (top-center-left, y=14)
        names = ("Linh", "Minh", "An")
        for i, nm in enumerate(names):
            saved = bool(crew[i]) if isinstance(crew, (list, tuple)) and i < len(crew) else False
            pr = pygame.Rect(344 + i * 74, 16, 68, 24)
            self._draw_panel(s, pr, fill=(16, 46, 38, 220) if saved else (20, 28, 40, 200), border=COL_ACCENT if saved else (72, 86, 102), radius=6)
            txt = _hud_text(self._fonts["small_b"], f"{'●' if saved else '○'} {nm}", True, COL_ACCENT if saved else COL_MUTED)
            s.blit(txt, (pr.centerx - txt.get_width() // 2, pr.y + 4))

        # Boss HP bar (top-center, only when boss active)
        boss_hp = st.get("boss_hp")
        boss_max = float(st.get("boss_max_hp", 80))
        if boss_hp is not None and float(boss_hp) > 0:
            br = pygame.Rect(344, 46, 286, 26)
            self._draw_panel(s, br, fill=(28, 12, 22, 228), border=COL_DANGER, radius=6)
            ratio = max(0.0, min(1.0, float(boss_hp) / max(1.0, boss_max)))
            pygame.draw.rect(s, COL_DANGER, (br.x + 6, br.y + 14, int((br.w - 12) * ratio), 8), border_radius=3)
            armor_tag = " [GIÁP BẬT]" if st.get("boss_armored") else ""
            if st.get('armor_hint'):
                armor_tag = '   •   An — Giáp đã hở!'
            s.blit(_hud_text(self._fonts["small_b"], f"HOÀNG HẬU ALIEN{armor_tag}", True, COL_TEXT), (br.x + 8, br.y + 1))

        # Top-right buttons from layout.json["pages"]["battle"]
        b_tf = self._add_btn('open_wheel', self._labels.get('transform', 'L') + ' · Đổi dạng' if self._hands else 'Biến hình', self._layout_rect('battle', 0, (644, 16, 132, 40)))
        b_ps = self._add_btn('open_pause', 'Cái xuống · Dừng' if self._hands else 'Ⅱ  Tạm dừng', self._layout_rect('battle', 1, (785, 16, 155, 40)))
        self._draw_button(s, b_tf, 0)
        self._draw_button(s, b_ps, 1)

        # Compact webcam preview tucked cleanly at top-right BELOW buttons (never overlaps rescue prompt)
        cam_surf = st.get("webcam_surface")
        if isinstance(cam_surf, pygame.Surface):
            cr = pygame.Rect(774, 64, 166, 110)
            self._draw_panel(s, cr, fill=(8, 14, 22, 220), border=COL_CYAN, radius=6)
            s.blit(pygame.transform.smoothscale(cam_surf, (cr.w - 6, cr.h - 6)), (cr.x + 3, cr.y + 3))
            status = str(st.get('yolo_status', 'YOLO • tắt'))
            status_color = (COL_DANGER if st.get('yolo_warning') else
                            COL_ACCENT if st.get('yolo_objects') else COL_MUTED)
            sr = pygame.Rect(774, 178, 166, 18)
            self._draw_panel(s, sr, fill=(8, 14, 22, 220), border=status_color, radius=5)
            status_surface = _hud_text(self._fonts['small_b'], status, True, status_color)
            if status_surface.get_width() > sr.w - 8:
                status_surface = pygame.transform.smoothscale(
                    status_surface, (sr.w - 8, status_surface.get_height()))
            s.blit(status_surface, (sr.centerx - status_surface.get_width() // 2, sr.y + 2))

        # Camera-lost status banner (top-center, y=78)
        if st.get("camera_lost"):
            bn = pygame.Rect(220, 110, 520, 28)
            self._draw_panel(s, bn, fill=(66, 22, 24, 235), border=COL_AMBER, radius=6)
            msg = st.get('hand_warning') or 'Đưa tay vào khung camera'
            mt = _hud_text(self._fonts["small_b"], msg, True, COL_AMBER)
            s.blit(mt, (bn.centerx - mt.get_width() // 2, bn.y + 6))

        # Mission objective pill (top-center, below crew pills when no boss, or below boss)
        mission_txt = str(st.get("mission_hint") or st.get("mission") or "")
        if mission_txt and not st.get("defending"):
            my = 76 if (boss_hp is not None and float(boss_hp) > 0) else 46
            mr = pygame.Rect(344, my, 286, 24)
            self._draw_panel(s, mr, fill=(12, 22, 34, 215), border=COL_CYAN, radius=6)
            mt = _hud_text(self._fonts["small_b"], mission_txt[:42], True, COL_TEXT)
            s.blit(mt, (mr.x + 10, mr.y + 4))

        # Rescue objective card. Keeping the countdown, Linh's remaining
        # health and the current cover state together makes the escort task
        # legible without placing a modal over the arena.
        if st.get("defending"):
            guard_left = max(0.0, float(st.get("guard_left", st.get("repair_left", 0.0))))
            guard_duration = max(0.1, float(st.get("guard_duration", 9.0)))
            guard_progress = float(st.get("guard_progress", 1.0 - guard_left / guard_duration))
            guard_progress = max(0.0, min(1.0, guard_progress))
            guard_hp = float(st.get("guard_hp", st.get("linh_hp", 1.0)))
            guard_max = max(1.0, float(st.get("guard_max_hp", st.get("linh_max_hp", 3.0))))
            covered = bool(st.get("guard_covered", st.get("covered", False)))
            card_y = 148 if st.get("camera_lost") else 134
            card = pygame.Rect(14, card_y, 286, 73)
            self._draw_panel(s, card, fill=(10, 26, 36, 238), border=COL_ACCENT if covered else COL_AMBER, radius=8)
            title = "LINH  ·  ĐANG NỐI NGUỒN"
            s.blit(_hud_text(self._fonts["small_b"], title, True, COL_ACCENT if covered else COL_AMBER), (card.x + 10, card.y + 7))
            direction = st.get("guard_direction") or ""
            direction = {"left": "← Trái", "right": "Phải →", "both": "← Hai bên →"}.get(direction, direction)
            status = "Đang chắn" if covered else "Đỡ gần Linh hoặc bắn"
            if direction:
                status += "    •    " + str(direction)
            s.blit(_hud_text(self._fonts["small"], status, True, COL_TEXT), (card.x + 10, card.y + 24))
            # Time and health use separate compact bars, so a hit to Linh is
            # distinguishable from progress in the power panel.
            s.blit(_hud_text(self._fonts["small_b"], f"{max(0, math.ceil(guard_left))}s", True, COL_TEXT), (card.right - 42, card.y + 7))
            hp_track = pygame.Rect(card.x + 10, card.y + 43, 122, 7)
            hp_fill = pygame.Rect(hp_track.x, hp_track.y, round(hp_track.w * max(0.0, min(1.0, guard_hp / guard_max))), hp_track.h)
            pygame.draw.rect(s, (46, 66, 74), hp_track, border_radius=3)
            pygame.draw.rect(s, COL_DANGER if guard_hp < guard_max else COL_ACCENT, hp_fill, border_radius=3)
            s.blit(_hud_text(self._fonts["small"], f"Linh {int(guard_hp)}/{int(guard_max)}", True, COL_MUTED), (card.x + 140, card.y + 40))
            pct = _hud_text(self._fonts["small_b"], f"{guard_progress:.0%}", True, COL_CYAN)
            s.blit(pct, (card.right - pct.get_width() - 10, card.y + 40))
            prog_track = pygame.Rect(card.x + 10, card.y + 58, card.w - 20, 5)
            pygame.draw.rect(s, (46, 66, 74), prog_track, border_radius=2)
            pygame.draw.rect(s, COL_CYAN, (prog_track.x, prog_track.y, round(prog_track.w * guard_progress), prog_track.h), border_radius=2)

        # Boss intent and armour state are redundant visual cues for players
        # who cannot rely on sound. The fields are optional for V3 callers.
        if boss_hp is not None and float(boss_hp) > 0:
            phase = int(st.get("boss_phase", 1))
            telegraph = bool(st.get("boss_telegraph", False))
            armour_open = bool(st.get("boss_armor_open", st.get("armor_hint", False)))
            intent = "ĐÒN LAO SẮP TỚI" if telegraph else ("GIÁP HỞ · TẤN CÔNG" if armour_open else f"GIAI ĐOẠN {phase}")
            tint = COL_DANGER if telegraph else COL_ACCENT if armour_open else COL_AMBER
            ib = pygame.Rect(646, 186, 294, 30)
            self._draw_panel(s, ib, fill=(28, 13, 24, 232), border=tint, radius=7)
            isurf = _hud_text(self._fonts["small_b"], intent, True, tint)
            s.blit(isurf, (ib.centerx - isurf.get_width() // 2, ib.y + 7))

        # Main loop may provide a fully resolved world interaction. Drawing
        # it here keeps the same cue available to keyboard, mouse and camera
        # modes and prevents prompts from drifting to the screen centre.
        interaction = st.get("interaction_prompt")
        if isinstance(interaction, dict):
            self.draw_interaction_prompt(
                s,
                x=float(interaction.get("screen_x", interaction.get("x", BASE_W // 2))),
                y=float(interaction.get("screen_y", interaction.get("y", 395))),
                label=str(interaction.get("label", "Tương tác")),
                key=self._labels.get('interact', 'Chụm') if self._hands else str(interaction.get('key', 'E')),
                progress=float(interaction.get("progress", 0.0)),
                hold_s=float(interaction.get("hold_s", 0.0)),
                kind=str(interaction.get("kind", "interact")),
                time_s=0 if st.get("settings", {}).get("reduced_flash") else t,
            )

        if st.get('checkpoint_note') and not st.get('story_prompt'):
            label = _hud_text(self._fonts['small_b'], st['checkpoint_note'], True, COL_ACCENT)
            x = 763 if cam_surf is not None else 941
            badge = pygame.Rect(x-label.get_width()-40, 154 if cam_surf is not None else 67, label.get_width()+40, 28)
            self._draw_panel(s, badge, fill=(7,30,38,237), border=COL_ACCENT, radius=8)
            x, y = badge.x+15, badge.centery
            pygame.draw.lines(s, COL_ACCENT, False, [(x-6,y),(x-2,y+4),(x+6,y-5)],3)
            s.blit(label,(x+14, y-label.get_height()//2))
        if self._show_gestures(st) and not any(st.get(key) for key in ('camera_lost', 'story_prompt', 'show_journal', 'selecting')):
            self._draw_gesture_help(s, st, pygame.Rect(326, 104, 429, 47))
        if st.get('sound_caption') and st.get('settings', {}).get('sound_captions', True):
            note = _hud_text(self._fonts['small_b'], str(st['sound_caption']), True, COL_AMBER)
            caption = note.get_rect(midleft=(23, 113))
            if st.get('oxygen') is not None:
                caption.topleft = (23, 132)
            self._draw_panel(s, caption.inflate(15, 7), fill=(10, 19, 32, 242), border=COL_AMBER, radius=5)
            s.blit(note, caption)
        # The decision overlay replaces both the passing thought and the skill row.
        if st.get('story_prompt') or st.get('show_journal'):
            return
        radio_lines = st.get("radio_lines") or []
        if radio_lines:
            self._draw_thought(s, st, radio_lines)
        elif st.get("msg"):
            tb = pygame.Rect(210, 424, 540, 28)
            self._draw_panel(s, tb, fill=(10, 18, 30, 224), border=COL_CYAN, radius=7)
            mt = _hud_text(self._fonts["small_b"], str(st["msg"])[:72], True, COL_TEXT)
            s.blit(mt, (tb.centerx - mt.get_width() // 2, tb.y + 6))

        # Bottom 5 skill cards (strictly y=461..528, below GROUND_Y=440)
        self._draw_skill_bar(s, form, st.get('cooldowns', {}), st.get('active_skill'), 'WEBCAM' if self._hands else st.get('input_mode', ''))

    # ------------------------------------------------------------------
    # 12. WHEEL (Omnitrix Transform Wheel)
    # ------------------------------------------------------------------
    def _draw_wheel(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        shade = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
        shade.fill((6, 12, 20, 175))
        s.blit(shade, (0, 0))

        wh = self._images.get("wheel")
        if wh is not None:
            s.blit(wh, (BASE_W // 2 - wh.get_width() // 2, BASE_H // 2 - wh.get_height() // 2))
        else:
            pygame.draw.circle(s, COL_ACCENT, (BASE_W // 2, BASE_H // 2), 118, 3)

        cur_form = str(st.get("form", "human"))
        unlocked = set(st.get("unlocked_forms", FORMS_ORDER))
        if self._hands:
            pick = st.get('wheel_pick_form') or st.get('sel_form')
            if pick in FORMS_ORDER:
                self.focus_idx = FORMS_ORDER.index(pick)
            elif self.focus_idx == 0:
                self.focus_idx = 1
        for idx, fname in enumerate(FORMS_ORDER):
            r = self._layout_rect("wheel", idx, (150 + idx * 90, 140, 162, 41))
            lbl = RULES['FORMS'][fname]['vn']
            if not self._hands:
                lbl = f'{idx}. {lbl}'
            b = self._add_btn(
                f"wheel_{fname}",
                lbl,
                r,
                enabled=(fname in unlocked and (not self._hands or fname != 'human')),
                primary=(idx == self.focus_idx if self._hands else fname == cur_form),
            )
            self._draw_button(s, b, idx)

        b_cancel = self._add_btn('wheel_cancel', 'Cái xuống · Hủy' if self._hands else 'Hủy', self._layout_rect('wheel', 7, (419, 247, 122, 43)))
        self._draw_button(s, b_cancel, len(FORMS_ORDER))

        tip = ('Trỏ tới  •  Cái lên lùi  •  OK chọn dạng  •  Cái xuống hủy' if self._solo else
               'Trỏ trái / phải để duyệt 6 dạng   •   OK biến hình   •   Cái xuống để hủy' if self._hands else
               'Chọn dạng bằng phím 1–6 hoặc nhấp vào thẻ nhân vật')
        ts = self._fonts["small_b"].render(tip, True, COL_ACCENT)
        hr = pygame.Rect(BASE_W // 2 - ts.get_width() // 2 - 14, 436, ts.get_width() + 28, 24)
        self._draw_panel(s, hr, fill=(10, 18, 28, 235), border=COL_ACCENT, radius=6)
        s.blit(ts, (BASE_W // 2 - ts.get_width() // 2, 440))

    # ------------------------------------------------------------------
    # 13. PAUSE
    # ------------------------------------------------------------------
    def _draw_pause(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        shade = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
        shade.fill((6, 10, 18, 185))
        s.blit(shade, (0, 0))

        box = pygame.Rect(292, 54, 376, 424)
        self._draw_panel(s, box, fill=(12, 20, 32, 242), border=COL_ACCENT, radius=12)
        title = self._fonts["h1"].render("TẠM DỪNG", True, COL_TEXT)
        s.blit(title, (box.centerx - title.get_width() // 2, box.y + 20))

        items = [
            ("pause_resume", "Tiếp tục", True),
            ("pause_chapters", "Chọn chương", False),
            ("pause_journal", "Nhật ký hành trình", False),
            ("pause_settings", "Cài đặt", False),
            ("pause_lobby", "Về sảnh", False),
        ]
        if st.get('practice_mode'):
            items = [items[0], ('pause_reset', 'Đặt lại phòng tập', False), items[-2], items[-1]]
        elif st.get('has_checkpoint'):
            items.insert(1, ('retry_checkpoint', 'Về mốc  ·  ' + st.get('checkpoint_name', 'Đã lưu'), False))
        for idx, (bid, lbl, pri) in enumerate(items):
            r = pygame.Rect(317, 125 + idx * 57, 326, 45)
            b = self._add_btn(bid, lbl, r, primary=pri)
            self._draw_button(s, b, idx)

    # ------------------------------------------------------------------
    # 14. STORY PROMPT (2-line Vietnamese dialogue + choices + journal viewer)
    # ------------------------------------------------------------------
    def _draw_thought(self, s, st, lines, title=''):
        """Follow the speaker. Keep required decisions legible even with chatter off."""
        settings = st.get('settings', {})
        mode = settings.get('thought_mode', 'all')
        rows = list(map(str, lines[:2]))
        if not rows or (not title and mode == 'off'):
            return None
        who, sep, text = rows[0].partition(' — ')
        if not sep:
            who = 'Ben'
        if not title and mode == 'reduced' and len(rows) == 1 and who == 'Ben':
            return None
        if sep and not title:
            rows[0] = text
        palette = {'Ben': COL_ACCENT, 'Linh': COL_CYAN, 'Minh': (189, 235, 137), 'An': COL_AMBER,
                   'Hoàng hậu': (255, 115, 191), 'Tàu cứu hộ': (183, 177, 255)}
        tint = palette.get(who, (255, 138, 104))
        anchor = st.get('speaker_heads', {}).get(who, st.get('head', (384, 360)))
        hx, hy = map(round, anchor)
        if not 0 <= hx <= BASE_W:
            hx, hy = map(round, st.get('head', (384, 360)))
        collapsed = not title and st.get('thought_collapsed')
        tag = title or who
        hint = '' if title else (self._labels.get('journal', 'Hi') + '  ·  Nhật ký' if self._hands else 'H  Hiện' if collapsed else 'H  Gọn    Tab  Nhật ký')
        label = self._fonts['small_b']
        body = self._fonts[{'small': 'small', 'large': 'large'}.get(settings.get('thought_size'), 'body')]
        if collapsed:
            rows = []
        guide = _hud_text(self._fonts['small'], hint, True, COL_MUTED)
        header_w = _text_width(label, tag) + (guide.get_width() + 23 if hint else 0)
        width = 34 + min(394, max([header_w] + [_text_width(body, row) for row in rows]))
        step = body.get_linesize() + 3
        height = 33 + step * len(rows)
        ceiling = 145 if st.get('camera_lost') else 130
        floor = 252 if st.get('near_action') else 275 if st.get('defending') else 392
        avoid = [pygame.Rect(444, 244, 72, 52), pygame.Rect(hx - 25, hy - 22, 50, 95)]
        if st.get('relay_x') is not None:
            rx = max(130, min(830, st['relay_x']))
            avoid.append(pygame.Rect(rx-138, 174, 276, 56))
        if st.get('target_rect'):
            avoid.append(pygame.Rect(st['target_rect']).inflate(16, 16))
        if st.get('webcam_surface') is not None:
            avoid.append(pygame.Rect(765, 54, 190, 130))
        if st.get('defending'):
            avoid.append(pygame.Rect(8, 124, 304, 108))
        if st.get('boss_hp'):
            avoid.append(pygame.Rect(640, 176, 314, 48))
        if self._show_gestures(st):
            avoid.append(pygame.Rect(316, 98, 434, 76))
        proposals = []
        for side in (-1, 1):
            for y, gap in ((hy-43, -32), (hy+16, 48), (246, -32), (ceiling+height, 36)):
                box = pygame.Rect(0, 0, width, height)
                box.bottom = min(floor, max(ceiling + height, y))
                x = hx + gap if side > 0 else hx - gap - width
                box.x = max(12, min(BASE_W - width - 12, x))
                if st.get('webcam_surface') is not None and box.top < 184 and box.right > 765:
                    box.right = 765
                penalty = sum(1 for obstacle in avoid if box.colliderect(obstacle))
                proposals.append((penalty, abs(box.centerx-hx) + abs(box.bottom-hy), box))
        box = min(proposals, key=lambda item: item[:2])[2]
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        self._draw_panel(panel, panel.get_rect(), fill=(9, 22, 35, 244), border=tint, radius=15)
        panel.blit(_hud_text(label, tag, True, tint), (17, 8))
        panel.blit(guide, (width - guide.get_width() - 17, 8))
        for i, row in enumerate(rows):
            speaker, split, _ = row.partition(' — ')
            glyph = _hud_text(body, row, True, palette.get(speaker, COL_TEXT) if split else COL_TEXT)
            if glyph.get_width() > width - 34:
                glyph = pygame.transform.smoothscale(glyph, (width - 34, glyph.get_height()))
            panel.blit(glyph, (17, 25 + step * i))
        alpha = 255 if title else round(255 * max(0, min(1, st.get('radio_t', 1) / .43)))
        panel.set_alpha(alpha)
        s.blit(panel, box)
        start = (max(box.left + 12, min(box.right - 12, hx)), max(box.top + 9, min(box.bottom - 4, hy)))
        for frac, radius in ((.22, 6), (.48, 4), (.74, 3)):
            px, py = (round(a + (b-a)*frac) for a, b in zip(start, (hx, hy-8)))
            if any(r.collidepoint(px, py) for r in avoid[2:]):
                continue
            dot = pygame.Surface((16, 16), pygame.SRCALPHA)
            pygame.draw.circle(dot, (9, 22, 35), (8, 8), radius+1)
            pygame.draw.circle(dot, tint, (8, 8), radius, 2)
            dot.set_alpha(alpha)
            s.blit(dot, (px-8, py-8))
        return box

    def _draw_gesture_help(self, s, st, box):
        context = st.get('gesture_context', 'COMBAT')
        mode = {'COMBAT': 'Chiến đấu', 'MENU': 'Menu', 'INTERACTION': 'Tương tác'}.get(context, 'Cử chỉ')
        detected = st.get('gesture_detected') or 'Chờ nhận tay'
        action = st.get('gesture_action') or '—'
        detected = {'none':'Chờ nhận tay', 'fist':'Nắm', 'open':'Xòe', 'gun':'Tay súng', 'thumb':'Cái lên',
                    'down_thumb':'Cái xuống', 'hi':'Giơ Hi', 'ok':'OK', 'ell':'Chữ L', 'rock':'Rock',
                    'shoot':'Giật lên', 'snap':'Búng', 'pick':'Nhặt', 'squeeze':'Bóp', 'one':'Trỏ',
                    'pinch':'Chụm'}.get(detected, detected)
        action = {'move_stick':'Di chuyển', 'jump':'Nhảy', 'shoot':'Bắn', 'melee':'Cận chiến',
                  'guard':'Đỡ', 'special':'Đặc biệt', 'dash':'Lướt', 'transform_wheel':'Biến hình',
                  'transform_wheel_legacy':'Biến hình', 'toggle_thought':'Thu gọn / hiện thoại',
                  'toggle_hints':'Gợi ý', 'protect_linh':'Che cho Linh', 'navigate_previous':'Mục trước',
                  'navigate_next':'Mục sau', 'show_help':'Cách chơi', 'open_settings':'Cài đặt',
                  'confirm':'Xác nhận', 'cancel':'Quay lại', 'scroll_up':'Lên', 'scroll_down':'Xuống',
                  'journal':'Nhật ký', 'open_journal':'Nhật ký', 'practice_menu':'Bảng tập',
                  'pause':'Tạm dừng', 'interact':'Tương tác', 'connect_power':'Nối nguồn',
                  'pickup_oxygen':'Lấy oxy', 'call_ally':'Gọi đồng đội', 'shoot_threat':'Bắn',
                  'open_panel':'Mở bảng', 'quick_dash':'Lướt', 'confirm_interaction':'Xác nhận'}.get(action, action)
        hint = st.get('gesture_hint') or {
            'INTERACTION': 'Chụm tay phải để tương tác  •  Xòe tay phải gần Linh để đỡ đòn',
            'COMBAT': 'Nắm trái kéo để đi, kéo lên nhảy  •  L trái đổi dạng  •  Hi trái nhật ký',
        }.get(context, HAND_MENU)
        self._draw_panel(s, box, fill=(10, 23, 36, 238), border=COL_CYAN, radius=7)
        rows = (f'{mode}   •   {detected}  →  {action}', str(hint))
        for i, line in enumerate(rows):
            txt = self._fonts['small' if i else 'small_b'].render(line, True, COL_TEXT if i else COL_CYAN)
            if txt.get_width() > box.w - 18:
                txt = pygame.transform.smoothscale(txt, (box.w - 18, txt.get_height()))
            s.blit(txt, (box.x + 9, box.top + 6 + 19*i))

    @staticmethod
    def _show_gestures(st):
        return _webcam(st) and st.get('settings', {}).get('gesture_hints', True)

    def _draw_story_prompt(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:

        show_journal = bool(st.get("show_journal", False))
        if show_journal:
            shade = pygame.Surface((BASE_W, BASE_H), pygame.SRCALPHA)
            shade.fill((6, 10, 18, 170))
            s.blit(shade, (0, 0))
            jr = pygame.Rect(110, 58, 740, 424)
            self._draw_panel(s, jr, fill=(12, 20, 32, 245), border=COL_CYAN, radius=12)
            entries = st.get('journal') or ['Chưa ghi nhận manh mối nào.']
            pages = (len(entries) + 7) // 8
            page = min(pages - 1, st.get('journal_page', 0))
            end = len(entries) - 8 * page
            title = self._fonts['h2'].render(f'NHẬT KÝ  /  TIẾNG GÕ THỨ TƯ     •     {pages-page}/{pages}', True, COL_CYAN)
            s.blit(title, (jr.x + 24, jr.y + 18))
            for i, entry in enumerate(entries[max(0, end-8):end]):
                f = self._fonts['body']
                if f.size(entry)[0] > jr.w - 64:
                    f = self._fonts['small']
                s.blit(f.render('• ' + entry, True, COL_TEXT), (jr.x + 24, jr.y + 65 + i * 36))
            for bid, label, x, enabled in [('journal_close', 'Đóng nhật ký', 562, True),
                                             ('journal_older', '←  Trang trước', 24, page < pages - 1),
                                             ('journal_newer', 'Trang sau  →', 192, page > 0)]:
                b = self._add_btn(bid, label, pygame.Rect(jr.x + x, jr.bottom - 56, 154, 40), enabled=enabled, primary=bid == 'journal_close')
                self._draw_button(s, b, len(self.buttons) - 1)
            return

        lines = st.get('lines') or [st.get('text', 'Có tiếng gõ sau cửa thép…')]
        self._draw_thought(s, st, lines, st.get('speaker') or 'Ben')

        choices = st.get("choices") or [
            {"id": "choice_0", "label": "Xác nhận"},
        ]
        hints = st.get('hints') or []
        s.fill((7, 16, 27), (0, 446, BASE_W, 94))
        pygame.draw.line(s, COL_BORDER, (0, 446), (BASE_W, 446))
        bw = 365
        left = 14 + (2 - len(choices)) * (bw + 10) // 2
        self.focus_idx = (st.get('story_prompt') or {}).get('selected', self.focus_idx)
        for idx, ch in enumerate(choices):
            cid = str(ch.get("id", f"choice_{idx}")) if isinstance(ch, dict) else f"choice_{idx}"
            lbl = str(ch.get("label", ch)) if isinstance(ch, dict) else str(ch)
            r = pygame.Rect(left + idx * (bw + 10), 453, bw, 58)
            selected = idx == self.focus_idx
            self._add_btn(cid, lbl, r, primary=selected)
            tint = COL_ACCENT if selected else COL_BORDER
            self._draw_panel(s, r, fill=(15, 68, 59, 255) if selected else (17, 34, 50, 255), border=tint, radius=10)
            if selected:
                pygame.draw.polygon(s, tint, [(r.x+16, 475), (r.x+23, 482), (r.x+16, 489)])
            action = self._fonts['h2'].render(lbl, True, COL_ACCENT if selected else COL_TEXT)
            detail = hints[idx] if idx < len(hints) else ''
            s.blit(action, action.get_rect(center=(r.centerx, 471 if detail else 482)))
            if detail:
                caption = self._fonts['body'].render(detail, True, COL_TEXT if selected else COL_MUTED)
                s.blit(caption, caption.get_rect(center=(r.centerx, 494)))

        b_j = self._add_btn("open_journal", self._labels.get('journal', 'Hi') + (' · Nhật ký' if self._solo else ' trái · Nhật ký') if self._hands else "Xem nhật ký", pygame.Rect(766, 453, 180, 58))
        self._draw_button(s, b_j, len(choices))

        if self._hands:
            hint = ('Trỏ tới   •   Cái lên lùi   •   OK xác nhận' if self._solo else
                    'Trỏ trái / phải để chọn   •   OK xác nhận   •   Cái xuống quay lại') if len(choices) > 1 else 'OK xác nhận'
        else:
            hint = '←  →   Chọn      Enter   Xác nhận' if len(choices) > 1 else 'Enter   Xác nhận'
            hint += '      •      Hoặc nhấp vào lựa chọn'
            if (st.get('story_prompt') or {}).get('can_skip'):
                hint += '      Tab   Bỏ qua'
        controls = self._fonts['small'].render(hint, True, COL_MUTED)
        s.blit(controls, controls.get_rect(center=(384, 525)))

    # ------------------------------------------------------------------
    # 15. RESULT (Victory 3 endings / Defeat with cause-specific hint)
    # ------------------------------------------------------------------
    def _draw_result(self, s: pygame.Surface, st: Dict[str, Any], t: float, _sp: Any) -> None:
        victory = bool(st.get("victory", True))
        self._draw_bg(s, "bridge_bg", dim_alpha=170)

        box = pygame.Rect(140, 62, 680, 412)
        accent = COL_ACCENT if victory else COL_DANGER
        self._draw_panel(s, box, fill=(12, 20, 32, 242), border=accent, radius=14)

        ic = self._images.get("win" if victory else "loss")
        if ic is not None:
            s.blit(ic, (box.x + 26, box.y + 24))

        if victory:
            ending_title = str(st.get("ending_title", "CHIẾN THẮNG — KẾT THÚC CHÂN THẬT"))
            summary = str(st.get("summary", "Toàn bộ phi hành đoàn đã an toàn rời khỏi tàu Orion-9!"))
            f = self._fonts['h2']
            if f.size(ending_title)[0] > box.w - 175:
                f = self._fonts['body_b']
            s.blit(f.render(ending_title, True, COL_ACCENT), (box.x + 162, box.y + 34))
        else:
            s.blit(self._fonts["h1"].render("NHIỆM VỤ THẤT BẠI", True, COL_DANGER), (box.x + 162, box.y + 34))
            summary = str(st.get("cause_hint", "Mẹo: Hãy nạp Trạm Oxy (x=2250) trước khi vào vùng khí độc hoặc giữ Guard để chặn đòn Boss."))

        lines = st.get('ending_lines') or _wrap_text(self._fonts['body'], summary, box.w - 188, 3)
        for i, line in enumerate(lines):
            f = self._fonts['body']
            if f.size(line)[0] > box.w - 175:
                f = self._fonts['small']
            s.blit(f.render(line, True, COL_TEXT), (box.x + 162, box.y + 76 + i * 27))

        # Stats bar
        score = int(st.get("score", 0))
        rescued = int(st.get("rescued_count", 0))
        elapsed = float(st.get("elapsed_s", 0.0))
        stat_box = pygame.Rect(box.x + 32, box.y + 186, box.w - 64, 92)
        self._draw_panel(s, stat_box, fill=(18, 28, 42, 225), border=COL_BORDER, radius=8)
        stats = [
            f"Điểm số: {score}",
            f"Đồng đội đã cứu: {rescued} / 3",
            f"Thời gian: {int(elapsed // 60):02d}:{int(elapsed % 60):02d}",
        ]
        col_xs = (22, 196, 442)
        for i, st_txt in enumerate(stats):
            s.blit(self._fonts["h2"].render(st_txt, True, COL_CYAN if i == 1 else COL_TEXT), (stat_box.x + col_xs[i], stat_box.y + 34))

        retry = 'Chơi lại'
        if not victory and st.get('has_checkpoint'):
            retry = 'Thử lại từ mốc'
            note = self._fonts['body_b'].render('Mốc lưu  ·  ' + st.get('checkpoint_name', ''), True, COL_ACCENT)
            s.blit(note, note.get_rect(center=(480,442)))
        b_retry = self._add_btn("result_retry", retry, self._layout_rect("win", 0, (236, 367, 231, 52)), primary=True)
        b_lobby = self._add_btn("result_lobby", "Trở về sảnh", self._layout_rect("win", 1, (490, 367, 231, 52)))
        self._draw_button(s, b_retry, 0)
        self._draw_button(s, b_lobby, 1)


__all__ = [
    "ASSET_ROOT",
    "LAYOUT",
    "RULES",
    "BASE_W",
    "BASE_H",
    "SCREEN_NAMES",
    "SCREEN_ALIASES",
    "UIButton",
    "UIManager",
]
