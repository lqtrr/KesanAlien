"""960 × 540 in-game display. Return content bounds for headless UI checks."""
import sys
import pygame
from form_cues import draw_badge

INK = (12, 22, 40)
LINE = (52, 81, 107)
TEXT = (226, 239, 251)
MINT = (110, 247, 187)
BLUE = (119, 206, 255)
GOLD = (255, 207, 121)
RED = (255, 113, 126)


def draw_hud(g, s):
    # The game may be running as __main__ or imported by the test suite.
    game = sys.modules[type(g).__module__]
    sc, p = g.screen, g.p
    cam = g.inp.name == 'WEBCAM'
    yolo = getattr(g.inp, 'yolo', None) is not None and not s.get('yolo_warning')
    boxes = {}

    def panel(x, y, w, h, border=LINE):
        pygame.draw.rect(sc, INK, (x, y, w, h), border_radius=8)
        pygame.draw.rect(sc, border, (x, y, w, h), 1, border_radius=8)

    def label(key, text, x, cy, width, color=TEXT, font=None, center=False, height=21):
        # Keep font fallbacks, Vietnamese accents and long scores inside their slots.
        font = font or g.f_s
        image = font.render(text, True, color)
        w, h = image.get_size()
        scale = min(1, width / max(1, w), height / h)
        if scale < 1:
            image = pygame.transform.smoothscale(image, (max(1, int(w*scale)), max(1, int(h*scale))))
        rect = image.get_rect(midleft=(x, cy))
        if center:
            rect.centerx = x + width // 2
        sc.blit(image, rect)
        boxes[key] = rect

    def bar(key, x, y, w, h, fraction, color):
        boxes[key] = pygame.Rect(x, y, w, h)
        pygame.draw.rect(sc, LINE, boxes[key], border_radius=3)
        n = round(w * min(1, max(0, fraction)))
        if n:
            pygame.draw.rect(sc, color, (x, y, n, h), border_radius=3)

    panel(10, 10, 303, 74)
    label('chapter', game.CHAPTER_NAMES[max(0, g.chapter)], 22, 24, 279, GOLD, g.f_m)
    label('hp', f'Máu {int(max(0, p.hp))}', 22, 48, 66)
    bar('hp-bar', 93, 44, 205, 8, p.hp / 100, MINT if p.hp > 35 else RED)
    label('score', f'Cứu {sum(g.crew)}/3     Điểm {g.score}     Hạ {g.kills}', 22, 69, 276)

    if cam:
        panel(748, 10, 202, 190)
        if s.get('preview') is not None:
            frame = pygame.surfarray.make_surface(s['preview'].swapaxes(0, 1))
            boxes['preview'] = sc.blit(pygame.transform.scale(frame, (180, 135)), (759, 17))
        else:
            label('offline', 'Đang chờ webcam', 756, 81, 186, GOLD, center=True)
        left = s.get('lg') if s.get('has_L') else '—'
        right = s.get('rg') if s.get('has_R') else '—'
        label('hands', f'Trái {left}   /   Phải {right}', 754, 164, 190, MINT, center=True)
        label('fps', f"{s.get('fps', 0):.0f} FPS", 758, 186, 59, BLUE)
        status = 'YOLO lỗi' if s.get('yolo_warning') else 'YOLO bật' if yolo else 'YOLO tắt'
        label('yolo', status, 824, 186, 116, GOLD if not yolo else BLUE, center=True)
    if s.get('objects'):
        panel(748, 205, 202, 29)
        names = {'book':'sách', 'remote':'điều khiển', 'cup':'cốc', 'bottle':'chai', 'cell phone':'ĐT', 'phone':'ĐT'}
        items = sorted({names.get(item, item) for item in s['objects']})
        label('objects', ', '.join(items), 754, 219, 190, GOLD, center=True)

    ready = p.form == 'human' and p.energy >= 100 and not g.trans
    selecting = ready and (not cam or g.select_t > 0) and not s.get('warning')
    if s.get('warning'):
        panel(323, 10, 414, 42, RED)
        label('warning', s['warning'], 332, 31, 396, GOLD, g.f_m, True, 26)
    elif ready and cam and not selecting:
        panel(323, 10, 414, 42, MINT)
        hint = f'Chọn lại sau {g.select_cd:.1f} s' if g.select_cd else 'Giữ PINCH trái 0,5 s để chọn dạng'
        label('ready', hint, 332, 28, 396, MINT, g.f_m, True)
        bar('arming', 336, 43, 388, 4, g.arm_t / .5, MINT)
    elif p.form == 'bigchill':
        panel(323, 10, 414, 42)
        label('flight', 'Bay bằng cách nâng / hạ cổ tay trái' if cam else 'Bay lên / xuống bằng W / S',
              332, 31, 396, BLUE, g.f_m, True)
    if selecting:
        if cam:
            panel(100, 92, 638, 88, MINT)
            hint = 'Thả PINCH trái' if g.wait_release else 'Giơ 1–5 ngón trái và giữ PINCH phải 0,7 s'
            label('selection', f'{hint}    •    {g.select_t:.1f} s', 110, 108, 618, MINT, g.f_m, True)
            special = 'Hai nắm tay hoặc điện thoại' if yolo else 'Hai nắm tay'
            label('alienx', f'Alien X   /   {special} trong 0,9 s', 110, 155, 618, GOLD, center=True)
            y = 133
        else:
            # Mouse players can always see the keys without a modal over the world.
            panel(323, 10, 627, 66, MINT)
            label('selection', 'Giữ phím 1–6 để chọn dạng', 334, 26, 605, MINT, g.f_m, True)
            y = 50
        x = 110 if cam else 334
        for i, form in game.FINGER_FORM.items():
            number = "" if cam and i == 6 else f"{i}  "
            label(f'form-{i}', number + game.FORMS[form]['vn'], x + (i-1)*101, y, 99,
                  GOLD if g.sel_form == i else TEXT, center=True)
        special_hold = s.get('both_fists') or s.get('objects', set()) & game.KEY_OBJECTS
        duration = .9 if special_hold else .7 if cam else .12
        bar('select-bar', x, 170 if cam else 66, 605, 4, g.sel_hold / duration, MINT)

    if not g.level.gate_open and abs(p.x - game.GATE_X) < 280 and not (cam and selecting):
        panel(140, 185, 590, 34, GOLD)
        action = 'Giữ PINCH phải' if cam else 'Giữ B'
        if cam and yolo:
            action += ' hoặc đưa sách / điều khiển'
        label('gate', f'Mở cửa   /   {action} trong 1 s', 150, 198, 570, GOLD, g.f_m, True)
        bar('gate-bar', 155, 211, 560, 4, g.gate_hold, MINT)
    station = game.OXY_STATION[0] <= p.x <= game.OXY_STATION[1]
    if station or game.GAS[0] < p.x < game.GAS[1]:
        panel(140, 223, 590, 34, GOLD)
        hint = 'Giữ O trong 0,6 s để lấy oxy' if not cam else (
            'Đưa chai / cốc lên 0,6 s để lấy oxy' if yolo else 'Nhanh chóng rời vùng khí độc')
        message = f'Mặt nạ oxy   /   {g.mask_t:.1f} s' if g.mask_t > 0 else 'KHÍ ĐỘC   /   ' + hint
        if station and not g.mask_t:
            action = 'PINCH phải' if cam else 'O'
            message = f'Trạm oxy   /   Giữ {action} trong 0,6 s'
        label('gas', message, 150, 236, 570, MINT if g.mask_t > 0 else GOLD, g.f_m, True)
        bar('gas-bar', 155, 249, 560, 4, g.mask_t / 8 if g.mask_t > 0 else g.gas_hold / .6, MINT)
    if g.msg_t > 0:
        label('message', g.msg, 94, 284, 772, TEXT, g.f_l if g.msg_big else g.f_m, True, 42)
    if g.boss and g.boss.hp > 0:
        top = 81 if selecting and not cam else 55
        panel(319, top, 418, 35)
        label('boss', 'HOÀNG HẬU ALIEN', 328, top + 12, 400, RED, center=True)
        bar('boss-bar', 330, top + 24, 396, 6, g.boss.hp / g.boss.max, RED)

    # Keep the ability strip below the walkable ground (y = 440).
    panel(10, 449, 223, 82)
    form = game.FORMS[p.form]
    human = p.form == 'human'
    meter = f'{int(p.energy)}%' if human else f'{p.form_t:.1f} s'
    draw_badge(sc, p.form, (31,465))
    boxes['badge'] = pygame.Rect(20,454,22,22)
    label('form', f"{form['vn']}   /   {meter}", 48, 465, 174, form['col'], g.f_m)
    bar('energy', 20, 479, 202, 6, p.energy / 100 if human else p.form_t / form['dur'], form['col'])
    label('guard', 'Hồi thủ' if p.guard_lock else 'Phòng thủ', 20, 498, 80, BLUE)
    bar('guard-bar', 106, 495, 116, 6, p.guard_left / 2.5, BLUE)
    if p.form == 'feedback':
        label('charge', 'Điện tích', 20, 518, 80, GOLD)
        bar('charge-bar', 106, 515, 116, 6, p.charge / 100, GOLD)
    else:
        label('mode', 'WEBCAM' if cam else 'CHUỘT / PHÍM', 20, 518, 202, BLUE)
    gestures = ('GUN', 'FIST', 'OPEN', 'V', 'VUỐT')
    keys = gestures if cam else ('Chuột trái', 'F', 'X', 'R', 'Q')
    for i, ability in enumerate(game.ABIL[p.form]):
        x = 241 + 143*i
        active = s.get('r_swipe') if i == 4 else s.get('rg') == gestures[i]
        cd = p.cd[('special', 'dash')[i-3]] if i >= 3 else 0
        panel(x, 449, 137, 54, MINT if active else LINE)
        key = keys[i] + (f'   {cd:.1f} s' if cd > 0 else '')
        label(f'key-{i}', key, x+4, 463, 129, GOLD if cd else MINT, center=True)
        label(f'ability-{i}', ability, x+4, 487, 129, center=True)
    hint = ('Trái   FIST đi trái • GUN đi phải • OPEN dừng • V nhảy      /      Phải   PINCH cứu người' if cam
            else 'A / D di chuyển     •     W / Space nhảy     •     E cứu người     •     Esc tạm dừng')
    if p.form == 'bigchill':
        hint = hint.replace('V nhảy', 'cổ tay để bay').replace('W / Space nhảy', 'W / S bay')
    label('movement', hint, 242, 519, 707, TEXT, center=True)
    return boxes



