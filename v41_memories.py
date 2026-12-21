"""Self-contained illustrations between campaign areas. No gameplay state is advanced."""
from functools import lru_cache
from math import sin

import pygame

from v41_sprites import ASSET_ROOT, CLIPS, SpriteEngine

from v41_extension import TITLES as ROOM_TITLES, lines as room_lines

BEAT_SECONDS = 3.5
TITLES = ('Đèn ngoài hành lang', 'Một hơi thở', 'Lời hứa trên kính', ROOM_TITLES[3], ROOM_TITLES[4])
NAMES = ('Linh', 'Minh', 'An')
COLORS = {'Linh': (129, 208, 255), 'Minh': (152, 237, 171), 'An': (255, 211, 133),
          'Ben': (113, 242, 214), 'Loa': (255, 139, 179)}
INK = (6, 13, 25)
WHITE = (240, 247, 255)


def _lines(index, crew, clues):
    if index >= 3:
        return room_lines(index, crew, clues)
    linh, minh, an = crew
    if index == 0:
        return (
            ('Ben', 'Lúc đèn tắt… ai gõ bên kia vách nhỉ?'),
            ('Linh', 'Hồi bé, An cứ sợ tôi đi mất.') if linh else
            ('Ben', 'Linh vẫn trong khoang. Cô ấy vẽ gì kia?'),
            ('Linh', 'Tôi để đèn sáng. Thế là nó biết chị còn đây.') if linh else
            ('Ben', 'Một bóng đèn… và tên An bên cạnh.'),
            ('Linh', 'An thấy đèn rồi. Cảm ơn cậu, Ben.') if linh and clues else
            ('Ben', 'An thấy đèn rồi. Giờ mình phải tìm cô ấy.') if clues else
            ('Linh', 'Ben, thử nháy đèn đi. Em tôi đang đợi.') if linh else
            ('Ben', 'Có lẽ mình vẫn báo được cho An.'),
        )
    if index == 1:
        return (
            ('Minh', 'Tôi nhớ lúc đứt mic. Tôi còn đang ho dở.') if minh else
            ('Ben', 'Dây mic của Minh đứt rồi. Vậy mà…'),
            ('Loa', 'Khụ… An toàn rồi. Cứ cập bến.'),
            ('An', 'Tiếng ho của bác sĩ. Rồi đến giọng anh.') if an else
            ('Ben', 'Nó ghép tiếng ho của Minh với giọng mình.'),
            ('Ben', 'Từng nhịp thở đều khớp. Tín hiệu đến từ tổ.') if clues else
            ('Ben', 'Phía tổ có gì mà loa cứ gọi tàu vào?'),
        )
    return (
        ('Ben', 'Lúc áp tay lên kính, mình đã hứa gì nhỉ?'),
        ('Ben', 'Tôi sẽ đưa cả ba về.'),
        ('An', 'Chị vẫn để đèn cho em à?') if linh and an else
        ('Linh', 'Tôi để đèn sáng. Lúc quay lại, An sẽ thấy.') if linh else
        ('An', 'Anh Ben, mình quay lại đón chị Linh nhé?') if an else
        ('Minh', 'Hai chị em vẫn đang đợi mình, Ben.') if minh else
        ('Ben', 'Ba ô kính lạnh ngắt. Cả ba vẫn đang đợi.'),
        ('Linh', 'Ừ. Lần này chị đi về cùng em.') if all(crew) else
        ('Ben', 'Còn một người. Mình chưa giữ trọn lời.') if sum(crew) == 2 else
        ('Ben', 'Hai người vẫn ở lại. Mình còn nhớ đường về.') if sum(crew) else
        ('Ben', 'Mình phải nhớ cả ba tọa độ.'),
    )

def _voice_keys(index, crew, clues):
    if index >= 3:
        return tuple(f'memory_{index+1}_{n}' for n in range(1, 5))
    linh, minh, an = crew
    if index == 0:
        speaker = '' if linh else '_alone'
        variants = ('', speaker, speaker, speaker + ('_lit' if clues else ''))
    elif index == 1:
        variants = ('' if minh else '_ben', '', '' if an else '_ben', '' if clues else '_uncertain')
    else:
        third = ('' if linh and an else '_linh' if linh else '_an' if an else
                 '_minh' if minh else '_alone')
        variants = ('', '', third, ('_alone', '_one', '_two', '')[sum(crew)])
    return tuple(f'memory_{index+1}_{i+1}{v}' for i, v in enumerate(variants))


@lru_cache(maxsize=5)
def _background(index):
    name = ('hangar', 'lab', 'hive', 'lab', 'hangar')[index]
    source = pygame.image.load(str(ASSET_ROOT / 'world' / (name + '.png')))
    crop = pygame.Surface((1080, 540))
    crop.fill(INK)
    crop.blit(source, ((1080 - source.get_width()) // 2, 0))
    crop.fill(((130, 160, 192), (150, 135, 174), (197, 140, 130), (93, 182, 219), (236, 174, 98))[index],
              special_flags=pygame.BLEND_RGB_MULT)
    return crop


@lru_cache(maxsize=3)
def _pod(size):
    source = pygame.image.load(str(ASSET_ROOT / '04_rescue' / 'pod_closed.png')).convert_alpha()
    cropped = source.subsurface(source.get_bounding_rect())
    return pygame.transform.smoothscale(cropped, (round(size * cropped.get_width() / cropped.get_height()), size))


@lru_cache(maxsize=8)
def _light(color, radius):
    light = pygame.Surface((2*radius, 2*radius))
    for r in range(radius, 0, -3):
        pygame.draw.circle(light, tuple(int(c * .8 * (1-r/radius)**2) for c in color), (radius, radius), r)
    return light


def _glow(s, color, pos, radius):
    s.blit(_light(color, radius), (pos[0]-radius, pos[1]-radius), special_flags=pygame.BLEND_RGB_ADD)


class MemoryScene:
    duration = BEAT_SECONDS * 4

    def __init__(self, index, crew, clues):
        if index not in range(5) or len(crew) != 3:
            raise ValueError('Expected a chapter index and the three crew flags')
        self.index = index
        self.crew = tuple(map(bool, crew))
        self.lines = _lines(index, self.crew, clues)
        self.voice_keys = _voice_keys(index, self.crew, clues)
        self.elapsed = 0.
        self._fonts = {}
        self._sprites = SpriteEngine()

    @property
    def beat(self):
        return min(3, int((self.elapsed + 1e-9) / BEAT_SECONDS))

    @property
    def voice_key(self):
        return self.voice_keys[self.beat]

    def tick(self, dt):
        self.elapsed = min(self.duration, self.elapsed + max(0., dt))
        if self.elapsed >= self.duration - 1e-9:
            self.elapsed = self.duration
            return True
        return False

    def _text(self, s, value, pos, size, color=WHITE, align='center'):
        if size not in self._fonts:
            self._fonts[size] = pygame.font.SysFont('tahoma,segoeui,dejavusans', size, bold=True)
        img = self._fonts[size].render(value, True, color)
        rect = img.get_rect(**{align: pos})
        s.blit(img, rect)
        return rect

    def _actor(self, s, name, x, h=155, face=-1, y=395, moving=False):
        key = ('human/' if name == 'Ben' else 'crew/') + ('move' if moving else 'idle')
        spec = CLIPS[key]
        frame = int(self.elapsed * spec['fps'] + (0 if moving else x//40)) % spec['frames']
        pygame.draw.ellipse(s, INK, (x-h//3, y-6, h*2//3, 13))
        self._sprites.draw_clip_direct(s, key, frame, x, y, h, face)
        if name != 'Ben':
            self._text(s, name, (x, y+13), 14, COLORS[name])

    def _capsule(self, s, name, x, h=225):
        pod = _pod(h)
        s.blit(pod, pod.get_rect(midbottom=(x, 399)))
        self._text(s, name + '  ·  Khóa', (x, 409), 14, COLORS[name])

    def _lamp(self, s, calm):
        t = self.elapsed
        color = COLORS['An']
        self._actor(s, 'Ben', 157 + round(110 * min(t / 1.1, 1)), 183, 1, moving=t < 1.1)
        if self.crew[0]:
            self._actor(s, 'Linh', 564, 168)
        else:
            self._capsule(s, 'Linh', 564)
        # The drawing points towards An's room, even if the player walked past Linh.
        pygame.draw.rect(s, (14, 29, 40), (704, 154, 130, 160), border_radius=14)
        pygame.draw.rect(s, (79, 116, 140), (704, 154, 130, 160), 2, 14)
        pygame.draw.circle(s, color, (769, 213), 25, 3)
        for dy in (239, 246, 253):
            pygame.draw.line(s, color, (760, dy), (778, dy), 3)
        self._text(s, 'AN', (769, 282), 20, color)
        if self.beat >= 2:
            _glow(s, color, (769, 213), 118)
        if not calm:
            for start in (.4, 1.2, 7.3, 8.1, 11.2, 12.):
                phase = t - start
                if 0 <= phase < 1.4:
                    pygame.draw.circle(s, color, (769, 213), round(28 + 56*phase), 1)

    def _signal(self, s):
        self._actor(s, 'Ben', 218, 177, 1)
        for i, x in ((1, 602), (2, 774)):
            if self.crew[i]:
                self._actor(s, NAMES[i], x, 159 if i == 1 else 149)
            else:
                self._capsule(s, NAMES[i], x, 206)
        # Two differently coloured fragments of a single transmitted waveform.
        pygame.draw.rect(s, (11, 25, 38), (200, 87, 560, 78), border_radius=12)
        for i in range(90):
            x = 213 + i * 6
            color = COLORS['Minh'] if i < 38 else COLORS['Ben']
            if self.beat in (1, 3) and i <= (self.elapsed % BEAT_SECONDS) * 30:
                color = COLORS['Loa']
            amplitude = abs(sin(i*.21) * sin(i*1.72 + self.elapsed*2))
            h = int(amplitude * 28) + 2 if self.beat or i < 38 else 1
            pygame.draw.line(s, color, (x, 126-h), (x, 126+h), 3)
        if self.beat == 3:
            _glow(s, COLORS['Loa'], (746, 127), 88)

    def _promise(self, s):
        self._actor(s, 'Ben', 187, 176, 1)
        for i, x in enumerate((401, 599, 791)):
            name = NAMES[i]
            if self.elapsed >= 7.0 + .35*i and self.crew[i]:
                self._actor(s, name, x, (151, 165, 141)[i])
            else:
                self._capsule(s, name, x)
            if self.elapsed > 3.5 + i*.68:
                _glow(s, COLORS[name], (x, 144), 75)
                pygame.draw.circle(s, WHITE, (x, 144), 5)

    def draw(self, game):
        s = game.screen
        t = self.elapsed
        calm = (game.save_mgr.get_settings().get('reduced_flash', False)
                if getattr(game, 'save_mgr', None) else False)
        s.blit(_background(self.index), (-round(8 + t*7), 0))
        tint = (COLORS['An'], COLORS['Loa'], COLORS['Ben'], COLORS['Linh'], COLORS['An'])[self.index]
        for i in range(48):
            x = int((i*149 + sin(i+t*.56)*15) % 960)
            y = int(64 + (i*123 - t*(5+i%10)) % 342)
            pygame.draw.circle(s, tint, (x, y), 1+i%2)
        pygame.draw.rect(s, (15, 29, 41), (0, 382, 960, 45))
        pygame.draw.line(s, (89, 130, 145), (0, 382), (960, 382), 2)
        if self.index in (0, 4):
            self._lamp(s, calm)
        elif self.index in (1, 3):
            self._signal(s)
        else:
            self._promise(s)
        pygame.draw.rect(s, INK, (0, 0, 960, 59))
        pygame.draw.rect(s, INK, (0, 425, 960, 115))
        self._text(s, f'KÝ ỨC   0{self.index+1}', (33, 29), 16, tint, 'midleft')
        self._text(s, TITLES[self.index], (169, 28), 23, align='midleft')
        hands = getattr(getattr(game, 'inp', None), 'name', '') == 'WEBCAM'
        self._text(s, 'Làm dấu OK để bỏ qua' if hands else 'Bỏ qua   ·   Enter  /  Bấm chuột  /  OK', (925, 29), 14, (172, 192, 213), 'midright')
        speaker, line = self.lines[self.beat]
        self._text(s, speaker.upper(), (37, 449), 16, COLORS[speaker], 'midleft')
        self._text(s, line, (36, 483), 23, align='midleft')
        for i in range(4):
            x = 36 + 225*i
            s.fill((42, 61, 78), (x, 519, 213, 3))
            s.fill(tint, (x, 519, round(213*min(1., max(0., t/BEAT_SECONDS-i))), 3))
        fade = max(0., 1 - min(t, self.duration-t)/.4)
        if fade:
            overlay = pygame.Surface((960, 540))
            overlay.fill(INK)
            overlay.set_alpha(round(233*fade))
            s.blit(overlay, (0, 0))
