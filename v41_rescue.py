"""Linh's nine-second repair encounter. The caller owns the outcome and checkpoint."""
import math

import pygame


class Repair:
    x = 1050
    radius = 104
    duration = 9.0
    _waves = {
        'easy': (4, 100, (.65, 2.25, 3.95, 5.7)),
        'normal': (3, 120, (.65, 2.05, 3.35, 4.5, 5.8)),
        'hard': (3, 142, (.55, 1.94, 3.25, 4.28, 5.46, 5.72, 6.05)),
    }

    def __init__(self, difficulty):
        self.max_hp, self.speed, self.times = self._waves.get(difficulty, self._waves['normal'])
        self.hp = self.max_hp
        self.elapsed = 0.0
        self.covered = False
        self._next = 0
        self._hit_flash = 0.0
        self._last_progress_second = -1

    def tick(self, game, dt, enemy_type):
        self.elapsed += dt
        if self.elapsed >= self.duration - 1e-9:
            self.elapsed = self.duration
        self._hit_flash = max(0.0, self._hit_flash - dt)
        # A quiet one-second pulse confirms that Linh is still connecting the
        # power while keeping the danger warning readable in a dense fight.
        current_second = int(self.elapsed)
        if current_second != self._last_progress_second and current_second > 0 and current_second < int(self.duration):
            self._last_progress_second = current_second
            if hasattr(game, "audio"):
                game.audio.play_event("linh_power_progress", 0.55)
        p = game.p
        self.covered = bool(p.guard) and math.hypot(p.x - self.x, p.y - 440) <= self.radius
        while self._next < len(self.times) and self.elapsed + 1e-9 >= self.times[self._next]:
            e = enemy_type('walker', self.x + (228 if self._next % 2 else -228))
            e.raider = True
            # A brief two-sided rush rewards a timed guard in the hard finale.
            if len(self.times) == 7 and self._next >= 4:
                e.hp = e.max = 5
            e.face = 1 if e.x < self.x else -1
            game.enemies.append(e)
            self._next += 1
            if hasattr(game.audio, 'set_target_pan'):
                game.audio.set_target_pan(-.8 if e.x < self.x else .8)
            game.audio.play_event("linh_targeted")

    def advance(self, game, e, dt):
        e.dx = 0.0
        if e.hp <= 0 or self.hp <= 0:
            return
        e.t += dt
        e.flash = max(0.0, e.flash - dt)
        if e.burn > 0:
            e.btick += min(dt, e.burn)
            e.burn = max(0.0, e.burn - dt)
            while e.btick >= .5 - 1e-9:
                e.btick -= .5
                game.damage_enemy(e, 1)
                if e.hp <= 0:
                    return
        if e.freeze > 0:
            e.freeze = max(0.0, e.freeze - dt)
            return
        e.face = 1 if e.x < self.x else -1
        e.dx = e.face * min(abs(e.x - self.x), self.speed * dt)
        e.x += e.dx
        distance = abs(e.x - self.x)
        if self.covered and distance <= 67:
            if not getattr(e, "_linh_block_cued", False) and hasattr(game, "audio"):
                e._linh_block_cued = True
                game.audio.play_event("linh_guard_block", 0.9)
            game.damage_enemy(e, e.hp + 1, heavy=True)
        elif distance <= 28:
            # A raider that reaches Linh yields neither loot nor a kill.
            self.hp -= 1
            self._hit_flash = .33
            e.hp = 0
            game.sprites.remove_actor(e.uid)
            game.audio.play_event("linh_hit")

    def draw(self, game, cam, oy):
        sc = game.screen
        x, y = round(self.x - cam), round(440 + oy)
        ink, teal, red = (5, 24, 36), (88, 251, 210), (255, 82, 99)
        accent = red if self._hit_flash else teal if self.covered else (255, 211, 102)
        left, right = x - self.radius, x + self.radius
        for edge, step in ((left, 1), (right, -1)):
            pygame.draw.lines(sc, accent, False, [(edge, y - 13), (edge, y), (edge + 16 * step, y)], 3)
        for i in range(left + 20, right - 18, 12):
            pygame.draw.line(sc, accent, (i, y), (i + 7, y), 2)
        if self.covered:
            ring = pygame.Rect(x - 67, y - 116, 134, 126)
            pygame.draw.ellipse(sc, (27, 127, 145), ring, 2)
            for i in range(6):
                angle = self.elapsed * 2 + i * math.tau / 6
                pygame.draw.arc(sc, teal, ring, angle, angle + .62, 3)

        card = pygame.Rect(x - 92, y - 157, 184, 37)
        for e in game.enemies:
            if getattr(e, 'raider', False) and e.hp > 0:
                px = round(e.x - cam)
                py = max(card.bottom + 3, round(e.y - e.h + oy - 31 + 2 * math.sin(9 * self.elapsed)))
                pygame.draw.polygon(sc, ink, [(px - 10, py), (px + 10, py), (px, py + 12)])
                pygame.draw.polygon(sc, red, [(px - 7, py + 1), (px + 7, py + 1), (px, py + 9)])
                # Incoming direction stays visible even behind the squad and FX.
                side = -1 if e.x < self.x else 1
                tip, mid = x + side * 98, card.centery
                for step in (0, 10):
                    head = tip + side * step
                    arrow = [(head + side * 7, mid - 7), (head, mid), (head + side * 7, mid + 7)]
                    pygame.draw.lines(sc, ink, False, arrow, 6)
                    pygame.draw.lines(sc, red, False, arrow, 3)
        # The detailed HP and timer live in the HUD. Keep just a shield bar
        # near the pod, between the incoming direction arrows.
        pygame.draw.rect(sc, ink, (card.x, card.centery-4, card.width, 8), border_radius=4)
        pygame.draw.rect(sc, accent, (card.x+2, card.centery-2, round((card.width-4)*self.elapsed/self.duration), 4), border_radius=2)
