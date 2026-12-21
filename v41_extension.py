"""The archive and navigation decks beyond the queen's nest."""
from functools import lru_cache
from math import cos, sin, tau

import pygame

from v41_world import ASSET_ROOT, GROUND_Y
from v41_zones import HOLD, RADIUS

NAMES = {3: 'Kho lưu âm', 4: 'Đài dẫn đường'}
TITLES = {3: 'Bản thu số bốn', 4: 'Nhịp gõ còn thiếu'}
ROUTES = {
    3: ((4720, 'Đọc bản thu gốc'), (5210, 'Tách giọng giả'),
        (4930, 'Xóa lệnh cập bến'), (5360, 'Sang đài dẫn đường')),
    4: ((4830, 'Ngắt đèn mồi'), (5160, 'Xoay ăng-ten'),
        (4660, 'Gõ đáp tàu cứu hộ'), (5360, 'Mở kênh cứu hộ')),
}
PATROLS = {
    3: [('walker', 4780), ('flyer', 4900), ('walker', 5090), ('brute', 5250), ('flyer', 5400)],
    4: [('flyer', 4760), ('walker', 4890), ('walker', 5030), ('flyer', 5190),
        ('brute', 5310), ('walker', 5430)],
}
ACCENT = {3: (107, 247, 240), 4: (255, 204, 106)}
INK = (7, 19, 34)
SUCCESS = (128, 255, 148)


def lines(index, crew, clues):
    linh, minh, an = crew
    if index == 3:
        return (
            ('Ben', 'Ba khoang. Nhưng máy ghi có bốn đường tiếng.'),
            ('Minh', 'Nghe kỹ đi. Tiếng thứ tư còn có cả tiếng ho của tôi.') if minh else
            ('Ben', 'Tiếng ho của Minh… nó còn ở đây.'),
            ('Loa', 'Một tiếng nếu còn tỉnh… An toàn rồi. Cứ cập bến.'),
            ('Ben', 'Nó dùng cả lời mình dặn để gọi tàu vào tổ!') if clues else
            ('Ben', 'Nó ghép lời mình dặn thành một cái bẫy.'),
        )
    return (
        ('Linh', 'Hồi nhỏ, hai chị em có một mật hiệu.') if linh else
        ('Ben', 'Trên kính có hai vạch ngắn và một vạch dài.'),
        ('An', 'Hai tiếng ngắn, ngừng một nhịp, rồi gõ dài.') if an else
        ('Ben', 'Hai tiếng ngắn, ngừng một nhịp, rồi gõ dài.'),
        ('Ben', 'Tàu gõ trả lời! Lần này họ đợi mình nói trước.'),
        ('Linh', 'Bảo họ mang bốn bộ đồ ra đón mình nhé.') if all(crew) else
        ('Ben', 'Mình sẽ đưa họ tọa độ những khoang còn đóng.'),
    )


@lru_cache(maxsize=2)
def _deck(index):
    """Cache the entire width of a deck. Only indicators move every frame."""
    s = pygame.Surface((1100, 540))
    s.fill(INK)
    archive = index == 3
    zone = 'lab' if archive else 'hangar'
    folder = ASSET_ROOT / '03_world' / zone
    for layer in ('far', 'mid'):
        art = pygame.image.load(str(folder / f'{zone}_{layer}.png'))
        s.blit(pygame.transform.smoothscale(art, (1100, 440)), (0, 0))
    s.fill((100, 151, 180) if archive else (165, 118, 139), special_flags=pygame.BLEND_RGB_MULT)
    if archive:
        # The four tracks share the same clock on the wall above the consoles.
        pygame.draw.rect(s, INK, (285, 110, 530, 169), border_radius=18)
        pygame.draw.rect(s, (47, 114, 132), (285, 110, 530, 169), 3, border_radius=18)
        for i in range(4):
            y = 137 + 38*i
            pygame.draw.line(s, (28, 56, 78), (305, y), (795, y))
            col = (225, 105, 139) if i == 3 else (64, 154, 168)
            for j in range(120):
                h = 1 + round(13 * abs(sin(j*.27 + i) * cos(j*.85)))
                pygame.draw.line(s, col, (310+4*j, y-h), (310+4*j, y+h), 2)
    else:
        # A panoramic observation window looking toward the approaching ship.
        rim = [(130, 98), (970, 98), (1025, 165), (965, 313), (135, 313), (75, 165)]
        pygame.draw.polygon(s, (12, 21, 47), rim)
        for i in range(154):
            pygame.draw.circle(s, (104, 142, 175), (134 + (i*149)%831, 105 + (i*i*23)%203), 1+i%2)
        pygame.draw.circle(s, (172, 111, 90), (745, 204), 91)
        pygame.draw.circle(s, (64, 51, 79), (763, 197), 79)
        pygame.draw.ellipse(s, (222, 166, 124), (596, 184, 298, 40), 2)
        pygame.draw.polygon(s, (128, 110, 118), rim, 5)
        for x in (243, 857):
            pygame.draw.line(s, INK, (x, 99), (x, 313), 11)
    floor = pygame.image.load(str(folder / f'{zone}_floor.png'))
    s.blit(pygame.transform.smoothscale(floor, (1100, 100)), (0, GROUND_Y))
    pygame.draw.line(s, ACCENT[index], (0, GROUND_Y), (1100, GROUND_Y), 2)
    return s


def preload_decks():
    """Decode both extension backgrounds before the first playable frame."""
    for index in NAMES:
        _deck(index)


class Extension:
    def __init__(self, index, step=0):
        self.index = index
        self.step = min(3, max(0, int(step)))
        self.route = ROUTES[index]
        self.spawns = list(PATROLS[index])

    @property
    def target_x(self):
        return self.route[self.step][0]

    @property
    def portal(self):
        return self.target_x if self.step == 3 else None

    def nearby(self, g):
        if (not g.memory and not g.story_prompt and g.p.hp > 0 and g.p.dash_t <= 0
                and abs(g.p.y - GROUND_Y) <= 12 and abs(g.p.x - self.target_x) <= RADIUS):
            return (*self.route[self.step], HOLD)

    def mission(self, g):
        if self.nearby(g) and g.pinch_used:
            return 'Nhả tay rồi giữ lại' if g.inp.name == 'WEBCAM' else 'Thả E rồi giữ lại'
        x, task = self.route[self.step]
        suffix = 'Giữ 0,55 giây' if self.nearby(g) else f'{"→" if x > g.p.x else "←"} {int(abs(x-g.p.x)/10)} m'
        count = f'{self.step+1}/3  ' if not self.portal else ''
        return f'{count}{task} · {suffix}'

    def tick(self, g, dt, s):
        if g.paused or g.show_journal or g.mode != 'play':
            return False
        if s.get('rg') != 'PINCH' or not s.get('has_R', True):
            g.pinch_used = False
            g.zones.progress = 0.
            return False
        if g.pinch_used or not self.nearby(g):
            g.zones.progress = 0.
            return False
        g.p.vx, g.p.moving = 0., False
        g.zones.progress = min(1., g.zones.progress + dt / HOLD)
        if g.zones.progress < 1.-1e-9:
            return True
        g.zones.progress = 0.
        g.pinch_used = True
        g.audio.play_door()
        if self.portal:
            g.enter_extension(self.index + 1)
            return True
        x = self.target_x
        g.burst(x, GROUND_Y-60, ACCENT[self.index], 22, 135)
        if self.index == 3:
            # Matching a recording briefly freezes patrols that hear the playback.
            g.audio.play_event('fake_ben_signal', .55)
            for e in g.enemies:
                if abs(e.x-x) < 360:
                    e.freeze = max(e.freeze, 1.5)
        else:
            # Redirect the beacon to clear incoming projectiles along the deck.
            g.ebullets.clear()
            g.audio.play_event('knock_mystery', .7)
        g.p.inv = max(g.p.inv, 1.25)
        self.step += 1
        g.save_current_checkpoint()
        if self.portal:
            g._start_memory(self.index)
        return True

    def draw(self, g, cam, oy):
        s, accent = g.screen, ACCENT[self.index]
        reduced = g.save_mgr.get_settings()['reduced_flash']
        clock = 0. if reduced else g.t
        left, floor = round(4400 - cam), round(GROUND_Y + oy)
        s.fill(INK)
        s.blit(_deck(self.index), (left, round(oy)))
        if self.index == 3:
            x = left + 310 + int(clock*84 % 480)
            pygame.draw.line(s, accent, (x, floor-320), (x, floor-175), 2)
        else:
            x, y = left + 373 + round(95*sin(clock*.24)), floor - 241 + round(10*sin(clock))
            pygame.draw.polygon(s, (189, 208, 213), [(x-36,y), (x+20,y-12), (x+11,y), (x+20,y+9)])
            pygame.draw.line(s, accent, (x+16,y), (x+42,y), 3)
        for j, (world_x, _) in enumerate(self.route[:3]):
            x, y = round(world_x - cam), floor-62
            col = SUCCESS if j < self.step else accent if j == self.step else (100, 131, 147)
            pygame.draw.rect(s, INK, (x-13, y, 26, 62), border_radius=5)
            pygame.draw.rect(s, col, (x-13, y, 26, 62), 2, border_radius=5)
            pygame.draw.circle(s, INK, (x, y), 23)
            pygame.draw.circle(s, col, (x, y), 22, 3)
            if j < self.step:
                pygame.draw.lines(s, col, False, [(x-11,y), (x-3,y+8), (x+11,y-8)], 3)
            elif self.index == 3:
                for k in range(-2, 3):
                    half = round(7 + 5*sin(clock*4+k))
                    pygame.draw.line(s, col, (x+5*k,y-half), (x+5*k,y+half), 2)
            else:
                pygame.draw.circle(s, col, (x, y+6), 3)
                for r in (8, 14):
                    pygame.draw.arc(s, col, (x-r,y+6-r,r*2,r*2), .6, 2.54, 2)
            if j == self.step:
                tip = y - 41 + round(5*sin(clock*4))
                pygame.draw.polygon(s, col, [(x-11,tip-10), (x+11,tip-10), (x,tip)])
                if g.zones.progress:
                    pygame.draw.arc(s, (255,255,255), (x-30,y-30,60,60),
                                    tau*.25-tau*g.zones.progress, tau*.25, 4)
        if self.portal:
            g.zones._ring(g, round(self.portal-cam), floor, self.index, 1, reduced)
