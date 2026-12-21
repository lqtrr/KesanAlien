"""Queen arena hazards. Positions, warnings and collision share one clock."""
import math
import pygame


class QueenPatterns:
    # These bounds match the sealed chamber, not the practice dummy.
    floor, left, right = 440, 4560, 5500
    timings = {'easy': (87, 1.30, 2.1), 'normal': (99, 1.05, 1.85), 'hard': (109, .85, 1.65)}
    attacks = ('wave', 'rain', 'spikes')
    damage = {'wave': 10, 'rain': 12, 'spikes': 11}
    hints = {'wave': 'Sóng sàn  ·  Nhảy hoặc đỡ', 'rain': 'Mưa tinh thể  ·  Né ngang',
             'spikes': 'Gai trồi  ·  Rời vòng hoặc nhảy'}
    colors = {'wave': (255, 177, 72), 'rain': (216, 139, 255), 'spikes': (255, 103, 131)}

    def __init__(self, difficulty):
        self.max_hp, self.warning, self.rest = self.timings[difficulty]
        self.wait = .65
        self.kind = None
        self.elapsed = self.index = 0
        self.zones = ()
        self.centers = ()
        self.hit = False
        self.label = None

    def _arm(self, g):
        b = g.boss
        self.kind = self.attacks[self.index % len(self.attacks)]
        self.index += 1
        self.elapsed, self.hit = -self.warning, False
        self.origin = round(b.x)
        self.speed = 560 if b.phase == 1 else 665
        self.duration = {'wave': (max(self.origin-self.left, self.right-self.origin)+32)/self.speed,
                         'rain': .4, 'spikes': .52}[self.kind]
        x = round(g.p.x)
        spacing = 190 if self.kind == 'rain' else 170
        sign = 1 if x < (self.left+self.right)/2 else -1
        offsets = (0, sign) if b.phase == 1 else (-1, 0, 1)
        self.centers = tuple(x+i*spacing for i in offsets if self.left <= x+i*spacing <= self.right)
        # Keep bullets and charge starts out of the hazard's active window.
        lock = self.warning + self.duration + .12
        b.cd, b.cd2 = max(b.cd, lock), max(b.cd2, lock)
        g.audio.play_event('boss_telegraph', .85)
        self.label = g.f_s.render(self.hints[self.kind], True, (242, 250, 255))

    def _boxes(self, age):
        if self.kind == 'wave':
            r = round(self.speed*age)
            return tuple(pygame.Rect(self.origin+s*r-26, self.floor-34, 52, 34) for s in (-1, 1))
        if self.kind == 'rain':
            y = round(90 + (self.floor-90) * (age/self.duration)**1.6)
            return tuple(pygame.Rect(x-32, y-52, 64, 52) for x in self.centers)
        height = round(92 * min(1, age/.13, (self.duration-age)/.16))
        return tuple(pygame.Rect(x-42, self.floor-height, 84, height) for x in self.centers)

    def update(self, g, dt):
        b = g.boss
        if not b or b.hp <= 0 or g.victory or g.practice_mode:
            self.kind, self.zones = None, ()
            return
        if b.freeze > 0 or g.timestop > 0 or dt <= 0:
            return
        if self.kind is None:
            self.wait -= dt
            if (self.wait <= 0 and not (b.telegraph or b.lunge or getattr(b, 'windup', 0))
                    and getattr(b, 'recovery', 0) <= 0):
                self._arm(g)
            return
        # The phase change can reset the lunge timer during a cast.
        b.cd2 = max(b.cd2, self.duration-self.elapsed+.12)
        previous = self.elapsed
        self.elapsed += dt
        if self.elapsed < -1e-8:
            return
        if previous < 0:
            self.elapsed = max(0., self.elapsed)
            g.audio.play_enemy_attack('boss')
        age = min(self.elapsed, self.duration)
        self.zones = self._boxes(age)
        # Swept collision prevents a missed impact at 20 FPS. Each cast can
        # touch once, even when the hero shields or dashes through both fronts.
        if not self.hit:
            start = self._boxes(max(0, previous))
            player = g.p.rect()
            if any(a.union(bx).colliderect(player) for a, bx in zip(start, self.zones)):
                self.hit = True
                if not g.hurt_player(self.damage[self.kind]) and g.p.guard:
                    g.audio.play_event('linh_guard_block', .6)
        if self.elapsed >= self.duration:
            if self.kind != 'wave':
                for x in self.centers:
                    g.burst(x, self.floor, self.colors[self.kind], 8, 125)
            if b.phase == 2:
                g.reveal_until = max(g.reveal_until, g.t + 2.25)
                b.recovery = max(getattr(b, 'recovery', 0), .6)
            self.kind, self.zones = None, ()
            self.wait = self.rest * (.8 if b.phase == 2 else 1.)

    def draw(self, g, cam, oy):
        if not self.kind or g.victory or not g.boss or g.boss.hp <= 0:
            return
        sc, tint = g.screen, self.colors[self.kind]
        ink, white = (20, 16, 41), (255, 247, 221)
        floor = round(self.floor + oy)
        if self.elapsed < 0:
            progress = 1 + self.elapsed / self.warning
            panel = self.label.get_rect(center=(sc.get_width()//2, 182)).inflate(28, 18)
            pygame.draw.rect(sc, ink, panel, border_radius=9)
            pygame.draw.rect(sc, tint, panel, 2, border_radius=9)
            sc.blit(self.label, self.label.get_rect(center=panel.center))
            pygame.draw.line(sc, tint, (panel.left+9, panel.bottom-5),
                             (panel.left+9+round((panel.width-18)*progress), panel.bottom-5), 3)
            if self.kind == 'wave':
                for sign in (-1, 1):
                    for n in range(12):
                        x = round(self.origin - cam + sign*(30+61*n+progress*48))
                        pts = [(x-13*sign, floor-29), (x, floor-17), (x-13*sign, floor-5)]
                        pygame.draw.lines(sc, ink, False, pts, 7)
                        pygame.draw.lines(sc, tint, False, pts, 3)
                return
            for cx in self.centers:
                x = round(cx-cam)
                radius = 32 if self.kind == 'rain' else 42
                ellipse = pygame.Rect(x-radius, floor-11, radius*2, 18)
                pygame.draw.ellipse(sc, ink, ellipse, 5)
                pygame.draw.ellipse(sc, tint, ellipse, 2)
                pygame.draw.arc(sc, white, ellipse.inflate(8, 6), 0, math.tau*progress, 2)
                if self.kind == 'rain':
                    for y in range(floor-330, floor-16, 42):
                        py = round(y + 18*progress)
                        pygame.draw.lines(sc, tint, False, [(x-8,py-7),(x,py),(x+8,py-7)], 3)
                else:
                    for dx in (-28, 0, 28):
                        pygame.draw.lines(sc, tint, False, [(x+dx-8,floor-10),
                            (x+dx,floor-16-round(24*progress)),(x+dx+8,floor-10)], 3)
            return
        for zone in self.zones:
            r = zone.move(-round(cam), round(oy))
            if self.kind == 'wave':
                side = 1 if zone.centerx > self.origin else -1
                for i in range(1, 6):
                    x = r.centerx - i * 13 * side
                    pygame.draw.line(sc, tint, (x, floor-4), (x, floor-26+4*i), 3)
                pygame.draw.ellipse(sc, ink, r)
                pygame.draw.ellipse(sc, tint, r, 5)
                pygame.draw.ellipse(sc, white, r.inflate(-16,-16))
            elif self.kind == 'rain':
                pygame.draw.lines(sc, tint, False, [(r.left, r.centery), (r.centerx, r.top-40), r.midright], 3)
                pygame.draw.polygon(sc, tint, [r.midleft, r.midtop, r.midright, r.midbottom])
                pygame.draw.polygon(sc, white, [r.midleft, r.midtop, r.midbottom])
            elif r.height > 0:
                for dx in (-28, 0, 28):
                    x = r.centerx + dx
                    top = r.top + (r.height//5 if dx else 0)
                    pygame.draw.polygon(sc, tint, [(x-14,floor),(x,top),(x+14,floor)])
                    pygame.draw.line(sc, white, (x,top),(x-12,floor), 3)

