"""Short illustrated rescue and reunion epilogue after the final signal."""
from __future__ import annotations

import math
from pathlib import Path
import pygame


BEATS = (
    ("TÍN HIỆU ĐÃ ĐƯỢC XÁC THỰC",
     "Tàu cứu hộ nhận được nhịp gõ thật. Động cơ bật sáng giữa màn đêm."),
    ("TÀU CỨU HỘ ĐANG CẬP BẾN",
     "Ben: Tàu đã vào trong. Mọi người, rời trạm thôi!"),
    ("CỬA KHOANG MỞ",
     "An: Anh Ben! Bọn em nghe thấy anh rồi!"),
    ("ĐOÀN TỤ",
     "Linh: Cả nhà đủ mặt rồi. Minh: Lần này không ai bị bỏ lại."),
    ("TRỞ VỀ CÙNG NHAU",
     "Ben: Về nhà thôi. Tiếng gõ thứ tư cuối cùng cũng có lời đáp."),
)


class RescueEnding:
    """Five timed story beats; Enter advances, final beat leads to results."""

    def __init__(self, crew=(True, True, True)):
        self.crew = tuple(bool(saved) for saved in crew)
        self.beats = list(BEATS)
        if not all(self.crew):
            onboard = [name for name, saved in zip(("Linh", "Minh", "An"), self.crew) if saved]
            missing = [name for name, saved in zip(("Linh", "Minh", "An"), self.crew) if not saved]
            reunion = (f"{', '.join(onboard)} lên tàu cùng Ben." if onboard
                       else "Ben là người duy nhất bước lên tàu cứu hộ.")
            reunion += f" Tọa độ của {', '.join(missing)} đã được gửi về đội cứu hộ."
            self.beats[3] = ("ĐỘI CỨU HỘ ĐÃ ĐẾN", reunion)
            self.beats[4] = ("HÀNH TRÌNH TIẾP TỤC",
                            "Ben: Chúng tôi sẽ quay lại đón những người còn mắc kẹt.")
        self.beat = 0
        self.elapsed = 0.0
        self.done = False
        root = Path(__file__).resolve().parent / "assets" / "alien_v4"
        bg = pygame.image.load(str(root / "03_world" / "hangar" / "hangar_far.png")).convert()
        scale = max(540 / bg.get_height(), 960 / bg.get_width())
        bg = pygame.transform.smoothscale(bg, (round(bg.get_width() * scale), 540))
        self.background = bg
        self.background_x = max(0, (bg.get_width() - 960) // 2)
        self.crew_art = []
        for i in range(4):
            path = root / "04_rescue" / "crew_idle" / f"{i:02}.png"
            image = pygame.image.load(str(path)).convert_alpha()
            self.crew_art.append(pygame.transform.smoothscale(image, (174, 174)))
        ben = pygame.image.load(
            str(root / "players" / "human" / "idle" / "00.png")).convert_alpha()
        ben_bounds = ben.get_bounding_rect()
        ben = ben.subsurface(ben_bounds).copy()
        self.ben_art = pygame.transform.smoothscale(ben, (112, 174))
        ship_path = root / "04_rescue" / "rescue_ship.png"
        self.ship_art = None
        if ship_path.exists():
            ship = pygame.image.load(str(ship_path)).convert_alpha()
            ship_w = 420
            ship_h = max(1, round(ship.get_height() * ship_w / ship.get_width()))
            self.ship_art = pygame.transform.smoothscale(ship, (ship_w, ship_h))

    def tick(self, dt):
        if self.done:
            return True
        self.elapsed += max(0.0, dt)
        if self.elapsed >= 4.4:
            self.advance()
        return self.done

    def advance(self):
        if self.done:
            return True
        self.beat += 1
        self.elapsed = 0.0
        if self.beat >= len(BEATS):
            self.done = True
        return self.done

    def draw(self, screen, time_s=0.0, ui=None):
        w, h = screen.get_size()
        if ui is not None:
            ui._ensure_loaded()
        # Reuse the campaign's illustrated hangar art and astronaut portraits.
        approach = min(1.0, (self.beat + self.elapsed / 4.4) / 2.0)
        crop_x = round(approach * (self.background.get_width() - w))
        screen.blit(self.background, (0, 0), pygame.Rect(crop_x, 0, w, h))
        shade = pygame.Surface((w, h), pygame.SRCALPHA)
        shade.fill((4, 12, 23, 28))
        screen.blit(shade, (0, 0))
        if self.ship_art:
            ship_x = round(w + 220 - approach * (w * .28 + 220))
            ship_y = 155 + round(5 * math.sin(time_s * 1.6))
            screen.blit(self.ship_art, (ship_x - self.ship_art.get_width() // 2, ship_y))

        people = [("Ben", 0)] + [
            (name, i + 1) for i, (name, saved) in enumerate(
                zip(("Linh", "Minh", "An"), self.crew)) if saved]
        spacing = 108
        start_x = (w - spacing * (len(people) - 1)) // 2
        for i, (name, crew_idx) in enumerate(people):
            x = start_x + i * spacing
            bob = round(2 * math.sin(time_s * 1.3 + i * .8))
            if crew_idx == 0:
                screen.blit(self.ben_art, (x - 56, 390 - 174 + bob))
            else:
                screen.blit(self.crew_art[crew_idx], (x - 87, 390 - 174 + bob))
            if ui:
                label = ui._fonts["small_b"].render(name, True, (226, 239, 246))
                screen.blit(label, label.get_rect(center=(x, 407)))

        title, dialogue = self.beats[self.beat]
        panel = pygame.Rect(48, 34, w - 96, 126)
        pygame.draw.rect(screen, (7, 16, 27, 226), panel, border_radius=10)
        pygame.draw.rect(screen, (61, 139, 164), panel, 2, border_radius=10)
        if ui:
            title_font, body_font, hint_font = ui._fonts["h1"], ui._fonts["body_b"], ui._fonts["small"]
        else:
            title_font = pygame.font.SysFont("tahoma,segoeui,dejavusans", 23, bold=True)
            body_font = pygame.font.SysFont("tahoma,segoeui,dejavusans", 17, bold=True)
            hint_font = pygame.font.SysFont("tahoma,segoeui,dejavusans", 13)
        head = title_font.render(title, True, (84, 238, 176))
        screen.blit(head, head.get_rect(center=(w // 2, 72)))
        # Wrap dialogue using the same Unicode-capable font as the HUD.
        words, rows, line = dialogue.split(), [], ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if line and body_font.size(candidate)[0] > panel.w - 56:
                rows.append(line)
                line = word
            else:
                line = candidate
        if line:
            rows.append(line)
        for i, text in enumerate(rows[:2]):
            body = body_font.render(text, True, (238, 246, 252))
            screen.blit(body, body.get_rect(center=(w // 2, 112 + i * 22)))
        hint_txt = "ENTER · Tiếp tục     •     Tự chuyển sau vài giây"
        hint = hint_font.render(hint_txt, True, (152, 176, 198))
        screen.blit(hint, hint.get_rect(center=(w // 2, h - 24)))


__all__ = ["BEATS", "RescueEnding"]
