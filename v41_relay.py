"""One playable station along a signal route."""
import math
import pygame


class Relay:
    points = ((1950, 1580, 2080), (4010, 3550, 4060))
    titles = ('Khôi phục hộp đen', 'Phá tín hiệu mồi')
    radius, duration, floor = 82, 5., 440

    def __init__(self, index, step=0):
        self.index, self.step = index, step
        self.target_x = self.points[index][step]
        self.elapsed = 0.
        self.inside = self.boost = self.done = False
        self.direction = 1 if step != 1 else -1
        self._waves = None
        self._spawned = set()
        self.remaining = 0
        self.pulse_in = None
        self.pulse_age = None
        self.pulse_bonus = False

    def _prepare(self, game):
        data = game.save_mgr.data
        difficulty = data['settings']['difficulty']
        defeated = set(data['campaign']['defeated_enemies'])
        self.boost = game.story.crew[0] or game.story.scan
        side = 1 if self.step == 1 else -1
        count = 1 + int(difficulty == 'hard' or (difficulty == 'normal' and self.step == 2))
        self._waves = []
        for slot in range(count):
            key = f'relay:{self.index}:{self.step}:{slot}'
            if key not in defeated:
                self._waves.append((key, 1.15 + 1.95 * slot, side if slot == 0 else -side))

    def _pulse(self, game, dt):
        # Once armed, the pulse follows real encounter time even during a jump.
        if self.pulse_age is not None:
            self.pulse_age += dt
            return
        if self.pulse_in is None:
            if not self.inside or self.elapsed < 1.15:
                return
            self.pulse_in = .98
            game.audio.play_event('power_progress', .65)
            return
        self.pulse_in -= dt
        if self.pulse_in > 1e-8:
            return
        self.pulse_age, self.pulse_in = 0., None
        p = game.p
        self.pulse_bonus = abs(p.x - self.target_x) <= self.radius and bool(p.guard or p.y <= self.floor - 24)
        if self.pulse_bonus:
            self.elapsed = min(self.duration, self.elapsed + .9)
            game.audio.play_event('linh_guard_block', .7)

    def tick(self, game, dt, Enemy):
        if self.done:
            return False
        if self._waves is None:
            self._prepare(game)
        dx = self.target_x - game.p.x
        self.direction = 1 if dx > 0 else -1 if dx < 0 else 0
        self.inside = math.hypot(dx, game.p.y - self.floor) <= self.radius
        if self.inside:
            self.elapsed = min(self.duration, self.elapsed + dt * (1.2 if self.boost else 1.))
            if self.elapsed >= self.duration - 1e-8:
                self.elapsed = self.duration
        if self.index == 1:
            self._pulse(game, dt)
        for key, when, side in self._waves:
            if key in self._spawned or self.elapsed + 1e-8 < when:
                continue
            kind = 'brute' if self.index == self.step == 1 and key.endswith(':0') else 'walker'
            enemy = Enemy(kind, self.target_x + side * 176)
            enemy.relay_id = key
            enemy.face, enemy.cd = -side, .9
            game.enemies.append(enemy)
            self._spawned.add(key)
        self.remaining = len(self._waves) - len(self._spawned)
        for enemy in self._guards(game):
            self.remaining += 1
            # Knockback and patrol cannot send guards out of range.
            enemy.x = max(self.target_x - 192, min(self.target_x + 192, enemy.x))
        self.done = self.elapsed >= self.duration and not self.remaining
        return self.done

    def _guards(self, game):
        return (e for e in game.enemies if e.hp > 0 and getattr(e, 'relay_id', None) in self._spawned)

    def _hint(self):
        if self.elapsed >= self.duration and self.remaining:
            return f'Hạ {self.remaining} lính đánh dấu'
        if self.pulse_in is not None:
            return 'Sóng giả · Nhảy hoặc đỡ'
        if self.pulse_bonus and self.pulse_age < .5:
            return 'Phá sóng  +18%'
        if not self.inside:
            return 'Đi sang phải  >' if self.direction > 0 else '<  Đi sang trái' if self.direction else 'Hạ xuống vòng'
        for key, when, side in self._waves or ():
            if key not in self._spawned and 0 < when - self.elapsed <= 1.15:
                return 'Địch từ trái  >' if side < 0 else '<  Địch từ phải'
        return 'Giữ vị trí  +20%' if self.boost else 'Giữ vị trí'

    def mission(self):
        return f'{self.titles[self.index]} {self.step+1}/3 · {self._hint()}'

    def draw(self, game, cam, oy):
        screen = game.screen
        x, y = round(self.target_x - cam), round(self.floor + oy)
        ink, mint, amber, alert = (8, 26, 39), (86, 251, 206), (255, 210, 105), (255, 103, 114)
        tint = mint if self.inside else amber
        ring = pygame.Rect(x-self.radius, y-15, self.radius*2, 26)
        pygame.draw.ellipse(screen, ink, ring, 5)
        pygame.draw.ellipse(screen, tint, ring, 2)
        if self.pulse_in is not None or (self.pulse_age is not None and self.pulse_age < .6):
            radius = (round(10 + 90 * self.pulse_in) if self.pulse_in is not None
                      else round(10 + 285 * self.pulse_age))
            wave = pygame.Rect(0, 0, 2 * radius, max(10, radius // 2))
            wave.center = (x, y-4)
            pygame.draw.ellipse(screen, mint if self.pulse_bonus else (250, 127, 240), wave, 3)
        for side in (-1, 1):
            edge = x + side * self.radius
            pygame.draw.lines(screen, tint, False, [(edge, y-23), (edge, y), (edge-side*12, y)], 3)
        for enemy in self._guards(game):
            px, py = round(enemy.x-cam), round(enemy.y+oy-enemy.h-22)
            for offset in (0, 7):
                v = [(px-7, py-7-offset), (px, py-offset), (px+7, py-7-offset)]
                pygame.draw.lines(screen, ink, False, v, 5)
                pygame.draw.lines(screen, alert, False, v, 3)
        hint = self._hint()
        color = alert if 'Địch' in hint or 'lính' in hint else tint
        label = game.f_s.render(f'{self.step+1}/3  ·  {hint}', True, (241, 252, 255))
        # Keep the readout above the lamp prompt at x=1680 and the guard markers.
        card = pygame.Rect(0, y-258, max(188, label.get_width()+28), 42)
        card.centerx = max(card.w//2+6, min(screen.get_width()-card.w//2-6, x))
        pygame.draw.rect(screen, ink, card, border_radius=9)
        pygame.draw.rect(screen, color, card, 2, border_radius=9)
        screen.blit(label, label.get_rect(center=(card.centerx, card.y+15)))
        bar = pygame.Rect(card.x+12, card.bottom-12, card.w-24, 5)
        pygame.draw.rect(screen, (46, 78, 97), bar, border_radius=3)
        bar.width = round(bar.width * self.elapsed / self.duration)
        if bar.width:
            pygame.draw.rect(screen, mint, bar, border_radius=3)
