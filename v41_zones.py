"""Chapter boundaries, rescue routes and the last transmission console."""
from math import cos, sin, tau

import pygame


# Coordinates are compatible with pre-portal checkpoints and the three old pits.
BOUNDS = ((0, 2400), (2320, 4400), (4400, 5500))
EXITS = (2270, 4355, 5320)
BACK = (None, 2550, 4530)
ACCENT = ((80, 225, 248), (255, 192, 90), (237, 125, 242), (99, 231, 255), (255, 199, 111))
LABELS = ('Sang phòng thí nghiệm', 'Vào tổ Hoàng hậu', 'Vào kho lưu âm')
NEXT = ('Phòng thí nghiệm', 'Tổ Hoàng hậu', 'Kho lưu âm', 'Đài dẫn đường', 'Kênh cứu hộ')
HOLD = .55
RADIUS = 67
GROUND = 440


def area(x):
    return 2 if x >= 4400 else 1 if x >= 2380 else 0


def enabled(g):
    return g.v41_mode and not g.practice_mode


class Zones:
    def __init__(self):
        self.progress = 0.
        self._held = None
        self._from = None
        self._ending = None
        self._banner = None
        self._overlay = None
        self._arrival = -10.
        self._crossed = False

    def portal(self, g):
        if g.extension:
            return None if g.memory or g.story_prompt or g.story.signal else g.extension.portal
        if not enabled(g) or g.memory or g.relay or g.repair or g.story.signal or g.story_prompt:
            return None
        i = area(g.p.x)
        if i == 2:
            return EXITS[i] if g.victory and 'memory_2' in g.story.seen else None
        if i == 0 and 'portal_0' in g.story.seen:
            return None  # the old breach at 2300 remains a playable jump
        if f'memory_{i}' in g.story.seen or g.chapter > i:
            return EXITS[i]
        return None

    @staticmethod
    def _return_target(g):
        i = area(g.p.x)
        if i == 0 or g.story.arena or g.relay or g.repair or g.victory:
            return None
        for j in range(2 if i == 2 else 0, -1, -1):
            if not g.crew[j]:
                return j
        return None

    def nearby(self, g):
        if g.extension:
            return None if g.memory or g.story_prompt or g.p.hp <= 0 else g.extension.nearby(g)
        if (not enabled(g) or g.memory or g.story_prompt or g.p.hp <= 0
                or abs(g.p.y - GROUND) > 12 or g.p.dash_t > 0):
            return None
        x = g.p.x
        i = area(x)
        out = self.portal(g)
        if out and abs(out - x) <= RADIUS:
            if i == 0 and g.mask_t <= 0:
                return None  # oxygen gets the first press
            if i == 1 and x < 4330 and not g.crew[2]:
                return None  # do not hide the deferred pod
            return out, LABELS[i], HOLD
        if i and abs(x - BACK[i]) <= RADIUS:
            target = self._return_target(g)
            if target is not None and (i != 1 or g.story.power):
                return BACK[i], 'Quay lại cứu ' + ('Linh', 'Minh', 'An')[target], HOLD
        return None

    def mission(self, g):
        if g.extension:
            return g.extension.mission(g)
        if not enabled(g):
            return None
        action = self.nearby(g)
        if action:
            if g.pinch_used:
                return 'Nhả tay rồi giữ lại để xác nhận' if g.inp.name == 'WEBCAM' else 'Thả E rồi giữ lại để xác nhận'
            return action[1] + ' · Giữ 0,55 giây'
        out = self.portal(g)
        if out and not g.story_prompt and g.story.return_to is None:
            if out == EXITS[0] and g.mask_t <= 0:
                return 'Nạp oxy trước khi mở cổng →'
            dx = out - g.p.x
            return f'{LABELS[area(out)]} {"→" if dx > 0 else "←"} {int(abs(dx) / 10)} m'
        if 2180 <= g.p.x < 2380 and 'portal_0' in g.story.seen:
            return 'Cổng đã mở · Nhảy qua khe tới bảng điện →'
        return None

    def finish(self, g, index):
        self._ending = (index, g.t)
        self._banner = None
        self.progress, self._held = 0., None
        g.p.inv = max(g.p.inv, 2.25)
        g.audio.play_door()
        if index != 2:
            g.save_current_checkpoint()
        else:
            # The finisher may have caught a flying or jumping character.
            g.p.y, g.p.vy, g.p.on_ground = float(GROUND), 0., True

    def _travel(self, g, target):
        i = area(g.p.x)
        g.release_camera()
        g.pinch_used = True
        g.input_ctrl.reset_holds()
        g.audio.play_door()
        self._arrival = g.t
        if target == EXITS[2]:
            g.enter_extension(3)
            return
        if target == BACK[i]:
            pod = self._return_target(g)
            g.story.return_to = pod
            dest = (1150, 2640, 4140)[pod]
        else:
            token = f'portal_{i}'
            if token not in g.story.seen:
                g.story.seen.append(token)
            dest = (2210, 4420)[i]
        p = g.p
        p.x, p.y, p.vx, p.vy = float(dest), float(GROUND), 0., 0.
        p.on_ground, p.moving, p.inv = True, False, max(p.inv, 1.4)
        p.face = -1 if dest == 1150 else 1
        g.cam = self.camera(g, dest - 384)
        # Projectiles should never leak through a portal into another room.
        g.ebullets.clear()
        g.pshots.clear()
        g.arcs.clear()
        g.followers[:] = [p.x] * len(g.followers)
        g.burst(dest, GROUND - 45, ACCENT[area(dest)], 22, 140)
        if target == EXITS[0]:
            g.checkpoint = max(g.checkpoint, 2240)
            g.save_current_checkpoint()
        elif target == EXITS[1]:
            g.checkpoint = max(g.checkpoint, 4420)
            g.save_current_checkpoint()
        if target == BACK[i] or g.chapter >= area(dest):
            g.audio.play_chapter_bgm(area(dest))

    def tick(self, g, dt, s):
        if not enabled(g):
            return False
        if g.extension:
            return g.extension.tick(g, dt, s)
        p = g.p
        self._from = area(p.x)
        # Pre-portal saves past a relay might not have the new memory flags.
        i = self._from
        if (i < 2 and g.chapter <= i and p.x >= (2280, 4350)[i]
                and (i != 0 or g.mask_t > 0)
                and not g.relay and not g.repair and not g.memory and not g.story_prompt
                and f'memory_{i}' not in g.story.seen and f'relay_{i}_0' not in g.story.seen
                and g.checkpoint >= (1635, 3615)[i] and p.hp > 0):
            g._start_memory(i)
            return True
        pressed = s.get('rg') == 'PINCH' and s.get('has_R', True)
        if not pressed:
            g.pinch_used = False
        action = self.nearby(g)
        if action and pressed and not g.pinch_used:
            if self._held != action[0]:
                self.progress = 0.
                self._held = action[0]
            self.progress = min(1., self.progress + dt / HOLD)
            p.vx, p.moving = 0., False
            if self.progress >= 1. - 1e-9:
                self.progress, self._held = 0., None
                self._travel(g, action[0])
            return True
        self.progress, self._held = 0., None
        if g.victory and self.portal(g):
            # Finishing the boss freezes combat, but the console is playable.
            before = p.x
            p.x = max(4580., min(5465., p.x + s.get('move', 0) * 250 * dt))
            p.moving = before != p.x
            if p.moving:
                p.face = 1 if p.x > before else -1
                p.anim += abs(p.x - before) / 250
            return True
        return False

    def constrain(self, g):
        if not enabled(g):
            return
        i = area(g.p.x) if self._from is None else self._from
        low, high = ((20, 2280), (2400, 4378), (4420, 5480))[i]
        if i == 0 and 'portal_0' in g.story.seen:
            high = 2480
        if i == 1 and g.p.x < 2400:
            low = 2380  # the platform starts 20 px before the power panel
        g.p.x = max(low, min(g.p.x, high))
        if i == 0 and area(g.p.x) == 1:
            self._crossed = True
        if g.p.x >= 2600 or g.p.x < 2180:
            self._crossed = False

    def contains(self, g, x):
        return not enabled(g) or area(x) == area(g.p.x)

    def camera(self, g, cam):
        if not enabled(g):
            return cam
        i = area(g.p.x)
        lo, hi = BOUNDS[i]
        if i == 1 and self._crossed and g.p.x < 2600:
            # Follow the landing smoothly instead of snapping 600 pixels
            # from the hangar to the far side of the pit in a single frame.
            lo = min(lo, 1780 + (g.p.x - 2380) * 2.5)
        if i == 0 and 'portal_0' in g.story.seen and g.p.x > 2120:
            # Only expose the landing ledge once the gate has opened.
            hi += 340
        return max(lo, min(cam, hi - g.screen.get_width()))

    def _ring(self, g, x, y, i, direction, reduced):
        surface, col = g.screen, ACCENT[i]
        if not -65 < x < surface.get_width() + 65:
            return
        if i == 1 and direction == 1:
            x -= 18  # keep the arch inside the laboratory wall
        clock = 0 if reduced else g.t
        base = (x, y - 63)
        dark = (9, 23, 39)
        # Open arch lets the character and the station stay legible.
        for side in (-1, 1):
            pts = [(x + side * dx, y - dy) for dx, dy in ((52, 0), (52, 93), (29, 119), (10, 119))]
            pygame.draw.lines(surface, dark, False, pts, 12)
            pygame.draw.lines(surface, col, False, pts, 3)
            for n in range(4):
                h = (clock * 55 + n * 26) % 99
                pygame.draw.circle(surface, col, (x + side * 44, round(y - h)), 2)
        pygame.draw.line(surface, col, (x - 58, y), (x + 58, y), 3)
        ring = pygame.Rect(x - 37, y - 100, 74, 74)
        for n in range(3):
            a = clock * 1.75 + n * tau / 3
            pygame.draw.arc(surface, col, ring, a, a + 1.52, 3)
        if self.progress > 0:
            pygame.draw.arc(surface, (249, 253, 255), ring.inflate(8, 8),
                            tau * .25 - tau * self.progress, tau * .25, 4)
            return
        for n in (-1, 1):
            x0 = x + direction * (n * 8 + round(3 * sin(clock * 4)))
            pts = [(x0 - direction * 6, base[1] - 11), (x0 + direction * 4, base[1]),
                   (x0 - direction * 6, base[1] + 11)]
            pygame.draw.lines(surface, dark, False, pts, 7)
            pygame.draw.lines(surface, col, False, pts, 3)

    def draw(self, g, cam, oy):
        if not enabled(g) or g.mode != 'play' or g.memory:
            return
        i = area(g.p.x)
        w, h = g.screen.get_size()
        reduced = g.save_mgr.get_settings()['reduced_flash']
        out = self.portal(g)
        if out and not g.extension:
            self._ring(g, round(out - cam), round(GROUND + oy), i, 1, reduced)
        if self._return_target(g) is not None and (i != 1 or g.story.power):
            self._ring(g, round(BACK[i] - cam), round(GROUND + oy), i - 1, -1, reduced)
        if self._ending:
            j, start = self._ending
            elapsed = g.t - start
            if elapsed >= 2.35:
                self._ending = self._banner = None
            else:
                if self._banner is None:
                    self._banner = pygame.Surface((369, 64), pygame.SRCALPHA)
                    pygame.draw.rect(self._banner, (5, 19, 32, 237), self._banner.get_rect(), border_radius=10)
                    pygame.draw.rect(self._banner, ACCENT[j], (0, 9, 4, 46), border_radius=2)
                    lines = ((g.f_m, f'HOÀN TẤT CHƯƠNG 0{j+1}', ACCENT[j], 21),
                             (g.f_s, f'Cổng đã sẵn sàng  ·  {NEXT[j]}', (237, 247, 255), 45))
                    for font, line, color, y in lines:
                        label = font.render(line, True, color)
                        self._banner.blit(label, label.get_rect(center=(185, y)))
                opacity = min(1., elapsed * 6, (2.35 - elapsed) * 4)
                self._banner.set_alpha(round(255 * opacity))
                g.screen.blit(self._banner, ((w - 369)//2, 113 if reduced else 99 + round(14 * opacity)))
                if not reduced:
                    radius = min(1., elapsed) * 88
                    for n in range(16):
                        phase = tau * n / 16
                        x = round(w/2 + (190 + radius)*cos(phase))
                        y = round(145 + (35 + radius/4)*sin(phase))
                        pygame.draw.circle(g.screen, ACCENT[j], (x, y), max(1, round(2 * opacity)))
        if not reduced and 0 <= g.t - self._arrival < .36:
            if self._overlay is None or self._overlay.get_size() != (w, h):
                self._overlay = pygame.Surface((w, h))
                self._overlay.fill((6, 18, 31))
            self._overlay.set_alpha(round(210 * (1 - (g.t - self._arrival) / .36)))
            g.screen.blit(self._overlay, (0, 0))
