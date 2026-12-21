"""Finite rewards and local warning windows for campaign patrols."""
import math

import pygame


# Permanent first encounters, including for players who never stop moving.
EXTRA_SPAWNS = [('walker', 440), ('flyer', 840), ('flyer', 1600),
                ('walker', 2875), ('walker', 3340), ('flyer', 3680), ('walker', 3850)]


class Patrols:
    warning = 3.
    limits = {'easy': (10., 3), 'normal': (9., 4), 'hard': (8., 5)}

    def __init__(self, spawns, difficulty='normal'):
        self.spawns = list(spawns)
        self.sites = {f'{kind}@{x}': (kind, x) for kind, x in self.spawns
                      if kind in ('walker', 'flyer', 'stealth', 'brute')}
        self.delay, self.capacity = self.limits[difficulty]
        self.timers = {}
        self._warnings = set()
        self._labels = {}

    @property
    def pending(self):
        return next((key for key in self.timers if key in self._warnings), None)

    def defeated(self, enemy):
        key = getattr(enemy, 'spawn_key', None)
        if (key not in self.sites or getattr(enemy, 'raider', False)
                or getattr(enemy, 'relay_id', None) or enemy.kind != self.sites[key][0]):
            return False
        self.timers[key] = self.delay
        return getattr(enemy, 'respawned', False)

    def snapshot(self):
        return {key: round(seconds, 3) for key, seconds in self.timers.items()}

    def restore(self, cp):
        self._warnings.clear()
        self.timers.clear()
        remaining = cp.get('respawn_timers', {})
        for key in cp.get('defeated_enemies', ()):
            if key in self.sites:
                # A patrol absent from the checkpoint (old save or currently
                # patrolling) is never re-created on top of the respawn point.
                self.timers[key] = min(self.delay, max(self.warning, remaining.get(key, self.delay)))

    @staticmethod
    def _blocked(g):
        return (g.mode != 'play' or not g.v41_mode or g.practice_mode or g.paused or
                g.story_prompt or g.memory or g.p.hp <= 0 or g.victory or g.repair or
                g.boss or (g.story.arena and not getattr(g, 'extension', None)) or g.trans or g.timestop > 0 or g.show_journal)

    def _safe(self, g, key, alive):
        _, x = self.sites[key]
        return (g.zones.contains(g, x) and 175 <= abs(g.p.x-x) <= 555 and
                58 <= x-g.cam <= g.screen.get_width()-58 and
                all(getattr(e, 'spawn_key', None) != key and abs(e.x-x) > 82 for e in alive))

    def update(self, g, dt, Enemy):
        if not self.timers or dt <= 0 or self._blocked(g):
            return
        # Reserve a slot for each warning so simultaneous kills can share a countdown.
        alive = [e for e in g.enemies if e.hp > 0 and g.zones.contains(g, e.x)]
        slots = min(self.capacity - sum(abs(e.x-g.p.x) <= 555 for e in alive),
                    2 - sum(bool(getattr(e, 'respawned', False)) for e in alive))
        if (g.nearby_action() or g.gate_hold or g.gas_hold or g.pinch_used or
                g.relay or g.portal is not None):
            slots = 0
        signal = False
        for key in tuple(self.timers):
            seconds = self.timers[key] - dt
            if seconds > self.warning + 1e-8:
                self.timers[key] = seconds
                continue
            if slots <= 0 or not self._safe(g, key, alive):
                self._warnings.discard(key)
                self.timers[key] = self.warning
                continue
            slots -= 1
            if key not in self._warnings:
                self._warnings.add(key)
                signal = True
                if self.timers[key] == self.warning:
                    seconds = self.warning
            self.timers[key] = min(seconds, self.warning)
            if seconds <= 1e-8:
                self._warnings.remove(key)
                del self.timers[key]
                self._spawn(g, key, Enemy)
                alive.append(g.enemies[-1])
        if signal:
            g.audio.play_sfx('warning', .52)

    def _spawn(self, g, key, Enemy):
        kind, x = self.sites[key]
        enemy = Enemy(kind, x)
        enemy.spawn_key, enemy.respawned = key, True
        enemy.cd = max(1.15, enemy.cd)
        enemy.en = 0
        g.enemies.append(enemy)
        g.burst(x, enemy.y-enemy.h/2, (255, 166, 95), 10, 100)

    def draw(self, g, cam, oy):
        if not self._warnings or self._blocked(g):
            return
        for key in self._warnings:
            self._draw_site(g, cam, oy, key)

    def _draw_site(self, g, cam, oy, key):
        kind, site = self.sites[key]
        x, y = round(site-cam), round((200 if kind == 'flyer' else 440)+oy)
        seconds = self.timers[key]
        count = max(1, math.ceil(seconds))
        if count not in self._labels:
            self._labels[count] = g.f_s.render(f'Tái xuất  {count}', True, (255, 235, 197))
        text = self._labels[count]
        box = text.get_rect(center=(x, y-68)).inflate(14, 8)
        ink, amber = (38, 23, 32), (255, 169, 80)
        pygame.draw.rect(g.screen, ink, box, border_radius=6)
        pygame.draw.rect(g.screen, amber, box, 2, border_radius=6)
        g.screen.blit(text, text.get_rect(center=box.center))
        ring = pygame.Rect(x-31, y-11, 62, 17)
        pygame.draw.ellipse(g.screen, ink, ring, 5)
        pygame.draw.ellipse(g.screen, amber, ring, 2)
        radius = round(5+17*seconds/self.warning)
        for sign in (-1, 1):
            cx = x + sign*radius
            pygame.draw.lines(g.screen, amber, False, [(cx+sign*7, y-39), (cx, y-28), (cx+sign*7, y-17)], 3)

