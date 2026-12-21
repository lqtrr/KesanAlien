"""Replay campaign and measured combat drills in the live V4.1 engine.
All saves are created under private temporary directories. No camera required.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve()
GAME_DIR = HERE.parents[1]
PROJECT_DIR = HERE.parents[2]
DEFAULT_BASELINE = PROJECT_DIR / 'sao_luu' / 'truoc_can_bang_20261215_005500.zip'
DIFFICULTIES = ('easy', 'normal', 'hard')
ENCOUNTERS = ('walker', 'flyer', 'stealth', 'brute', 'boss')
SEEDS = (17, 43, 89)
PROFILES = {'rookie': (23, .31), 'regular': (14, .17), 'expert': (7, .05)}
DT = 1 / 60


def state(idle, rg='NONE', **cmd):
    return dict(idle, rg=rg, has_R=True, aim_mouse=None, **cmd)


def click(g, button):
    import pygame
    g.draw(g.inp.poll([]))
    buttons = {b.id:b.rect.center for b in g.ui.buttons if b.enabled}
    if button not in buttons:
        raise AssertionError((button, buttons, g.mode, g.v41_screen))
    for typ in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        g.handle_v41_event(pygame.event.Event(typ, pos=buttons[button], button=1))


def choose(g):
    import pygame
    g.handle_v41_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))


def prepare(g, difficulty):
    settings = g.save_mgr.get_settings()
    g.save_mgr.update_settings(**{k:v for k,v in [('difficulty', difficulty), ('auto_aim', True)] if k in settings})
    if 'difficulty' in settings:
        assert g.save_mgr.get_settings()['difficulty'] == difficulty
    return 'difficulty' in settings


class Pilot:
    def __init__(self, profile, seed):
        self.profile = profile
        self.learn_jammer = False
        self.delay, self.miss = PROFILES[profile]
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        self.wait = self.delay
        self.button = 'NONE'
        self.prepared_portal = None
        self.engaged = False
        self.aim = (1, 0)

    def combat(self, g, idle, move=0, jump=False, focus=None):
        p = g.p
        visible = [e for e in g.enemies if e.hp > 0 and abs(e.x-p.x) <= 390 and g.visible(e)]
        enemy = focus or min(visible, key=lambda e:abs(e.x-p.x), default=None)
        if not enemy:
            self.reset()
        elif self.wait > 0:
            self.wait -= 1
        else:
            self.wait = self.delay + self.rng.randint(-3, 3) - 1
            self.engaged = True
            dist = abs(enemy.x-p.x)
            dx = 1 if enemy.x >= p.x else -1
            self.aim = (dx*.707, -.707) if enemy.kind == 'flyer' else (dx, 0.)
            danger = any(0 < dx*(b['x']-p.x) < 105 and abs(b['y']-p.y+33) < 60 for b in g.ebullets)
            danger = danger or enemy.lunge > 0 or 0 < enemy.telegraph < .32
            hazard = getattr(g, 'queen', None)
            urgent = False
            if hazard and hazard.kind and not hazard.hit:
                impact = (abs(hazard.origin - p.x) / hazard.speed if hazard.kind == 'wave'
                          else .31 if hazard.kind == 'rain' else .02)
                urgent = -.2 < impact - hazard.elapsed < .36
                danger |= urgent
            if self.rng.random() < self.miss:
                self.button = 'NONE'
            elif (self.profile == 'expert' and danger or
                  self.profile == 'regular' and (urgent or self.learn_jammer and danger)) and p.guard_left > .25:
                self.button = 'OPEN'
            elif self.profile != 'rookie' and p.cd['special'] <= 0 and dist <= 240 and (
                    p.form in ('waybig', 'humungousaur', 'swampfire', 'bigchill') or
                    (p.form == 'human' and enemy.kind == 'boss' and enemy.phase == 2 and g.reveal_until < g.t)):
                self.button = 'V'
            elif self.profile == 'expert' and dist < 65 and p.cd['melee'] <= 0:
                self.button = 'FIST'
            else:
                self.button = 'GUN'
        return state(idle, self.button, move=move, jump=jump, aim_vec=self.aim)

    def route(self, game, g, idle):
        p = g.p
        if getattr(g, 'memory', None):
            return state(idle)
        room = getattr(g, 'extension', None)
        if room:
            if g.pinch_used:
                return state(idle)
            if room.nearby(g) and p.on_ground:
                return state(idle, 'PINCH')
            move = int(room.target_x-p.x > 14) - int(p.x-room.target_x > 14)
            return self.combat(g, idle, move)
        portal = getattr(g, 'portal', None)
        if portal is not None and (getattr(g, 'victory', False) or abs(portal-p.x) < 145):
            if portal == 2270 and g.mask_t <= 0 and 2190 <= p.x <= 2310:
                return state(idle, 'PINCH')
            action = g.nearby_action()
            if action and action[0] == portal and p.on_ground:
                if self.prepared_portal != portal:
                    self.prepared_portal = portal
                    return state(idle)
                return state(idle, 'PINCH')
            move = int(portal-p.x > 14) - int(p.x-portal > 14)
            return state(idle, move=move)
        relay = getattr(g, 'relay', None)
        if relay:
            if self.profile!='rookie' and g.at_lamp():
                return state(idle, 'PINCH', move=1)
            dest = relay.target_x
            move = int(dest-p.x > 34) - int(p.x-dest > 34)
            targets = [e for e in g.enemies if getattr(e,'relay_id',None) and e.hp > 0]
            nearest = min(targets, key=lambda e:abs(e.x-p.x), default=None)
            if self.profile != 'rookie' and p.form == 'human' and p.energy >= 100 and not g.trans:
                return state(idle, fingers=(1 if self.profile=='regular' else 2) if relay.index==0 else (4 if self.profile=='regular' else 5))
            if nearest:
                if not g.visible(nearest) and p.form=='human' and p.cd['special'] <= 0:
                    return state(idle, 'V', move=move)
                if abs(nearest.x-p.x) > game.SHOT_RANGE[p.form] - 60:
                    move = 1 if nearest.x > p.x else -1
            return self.combat(g, idle, move, focus=nearest)
        if getattr(g, 'repair', None):
            # Move next to Linh. Alternate blocking the first attackers and firing.
            move = int(p.x < game.Repair.x - 18)
            closest = min((abs(e.x-game.Repair.x) for e in g.enemies if getattr(e, 'raider', False)), default=500)
            if self.profile != 'rookie' and closest < 85 and p.guard_left > .12:
                return state(idle, 'OPEN', move=move)
            return self.combat(g, idle, move)
        if not g.level.gate_open and abs(p.x-game.GATE_X) < 80:
            return state(idle, 'PINCH')
        if any(not g.crew[i] and abs(cx-p.x)<92 for i,cx in enumerate(game.CREW_X)):
            return state(idle, 'PINCH', move=1)
        if self.profile != 'rookie':
            if hasattr(g, 'at_lamp') and g.at_lamp():
                return state(idle, 'PINCH', move=1)
            if 2190 <= p.x <= 2220 and g.mask_t <= 0 and 'portal_0' not in g.story.seen:
                return state(idle, 'PINCH')
            if g.story.power is None and 2380 <= p.x <= 2480:
                return state(idle, 'PINCH', move=1)
            if p.form == 'human' and p.energy >= 100 and not g.trans:
                if 1350 <= p.x < 2100:
                    return state(idle, fingers=1 if self.profile == 'regular' else 2)
                if p.x > game.GATE_X + 150:
                    return state(idle, fingers=2 if self.profile == 'regular' else 5)
        if g.boss:
            if ((self.profile != 'rookie' or self.learn_jammer) and abs(p.x-game.JAMMER_X)<100 and g.jammer_cd <= 0
                    and g.boss.phase == 2 and g.reveal_until <= g.t):
                return state(idle, 'PINCH')
            return self.combat(g, idle, int(p.x < game.JAMMER_X-10), focus=g.boss)
        jump = p.on_ground and any(0 < edge-p.x < 46 for _,edge in game.GROUND_SEGS[:-1])
        return self.combat(g, idle, 1, jump)


def campaign(game, g, difficulty, profile, seed):
    supported = prepare(g, difficulty)
    click(g, 'enter_lobby')
    assert g.v41_screen == 'lobby'
    click(g, 'campaign')
    assert g.story_prompt['key'] == 'intro'
    idle = g.inp.poll([])
    pilot = Pilot(profile, seed)
    segments, prompts, forms, deaths = {}, [], [], []
    previous, retries, hp_linh = None, 0, None
    for tick in range(300*60):
        if g.story_prompt:
            prompts.append(g.story_prompt['key'])
            choose(g)
            pilot.reset()
        if g.mode == 'win':
            break
        if g.mode == 'lose':
            deaths.append(g.last_damage_cause)
            segments[previous]['deaths'] += 1
            if retries >= 3 or not g.load_saved_checkpoint():
                break
            retries += 1
            pilot.learn_jammer = previous in ('boss1', 'boss2')
            pilot.reset()
        repair = getattr(g, 'repair', None)
        memory,relay = getattr(g,'memory',None),getattr(g,'relay',None)
        segment = (f'memory{memory.index+1}' if memory else f'relay{relay.index+1}' if relay else
                   'linh' if repair else f'portal{g.chapter+1}' if getattr(g, 'portal', None) is not None and (g.victory or abs(g.portal-g.p.x) < 145) else 'signal' if g.victory else
                   f'boss{g.boss.phase}' if g.boss else f'ch{max(0, g.chapter)+1}')
        stats = segments.setdefault(segment, dict(ticks=0, damage=0, deaths=0))
        previous = segment
        command = pilot.route(game, g, idle)
        hp = g.p.hp
        if g.p.form not in forms:
            forms.append(g.p.form)
        g.update(DT, command)
        if repair:
            hp_linh = repair.hp
        stats['ticks'] += 1
        stats['damage'] += max(0., hp - g.p.hp)
    won = g.mode == 'win' and g.v41_screen == 'result' and all(g.crew) and g.victory
    for row in segments.values():
        row['seconds'] = round(row.pop('ticks') * DT, 3)
        row['damage'] = round(row['damage'], 3)
    cutscene_s = sum(v['seconds'] for k,v in segments.items() if k.startswith('memory'))
    return dict(gameplay_s=round(tick*DT-cutscene_s,3),memory_s=round(cutscene_s,3),difficulty=difficulty, supports_difficulty=supported, profile=profile, seed=seed,
                won=bool(won), first_try=bool(won and not deaths), end=g.mode, x=round(g.p.x),
                hp=round(g.p.hp, 2), boss_hp=g.boss and g.boss.hp, linh_hp=hp_linh, segments=segments,
                damage=round(sum(r['damage'] for r in segments.values()), 2), forms=forms,
                elapsed_s=round(tick*DT, 3), prompts=prompts, deaths=deaths, crew=g.crew)


def encounter(game, g, difficulty, profile, seed, kind):
    prepare(g, difficulty)
    pilot = Pilot(profile, seed)
    g.mode, g.v41_screen = 'play', 'hud'
    g.enemies.clear()
    g.p.x = 480.
    if kind == 'boss':
        g.p.x = float(game.JAMMER_X)
        g.cam = game.LEVEL_W-game.W
        g.level.gate_open = g.story.gate_open = True
        g.open_story_prompt('arena')
        g.commit_story_choice(1)
        enemy = g.boss
        assert g.level.boss_active and enemy.x >= game.ARENA_L
    else:
        enemy = game.Enemy(kind, 735.)
        g.enemies.append(enemy)
    form = {'rookie':{}, 'regular':{'boss':'swampfire','brute':'humungousaur','flyer':'bigchill'},
            'expert':{'boss':'waybig', 'walker':'swampfire','stealth':'feedback','brute':'humungousaur','flyer':'bigchill'}}[profile].get(kind, 'human')
    if kind == 'stealth' and form == 'feedback':
        g.story.power = 'scan'
    g.p.form, g.p.form_t = form, game.FORMS[form]['dur']
    idle = g.inp.poll([])
    damage, phase2 = 0., False
    for tick in range(60*(55 if kind == 'boss' else 15)):
        cmd = pilot.combat(g, idle, focus=enemy)
        if kind == 'stealth' and not g.visible(enemy) and g.p.cd['special'] <= 0 and form == 'human':
            cmd = state(idle, 'V')
        if (kind == 'boss' and profile != 'rookie' and enemy.phase == 2
                and g.jammer_cd <= 0 and g.reveal_until <= g.t):
            cmd = state(idle, 'PINCH')
        hp = g.p.hp
        g.update(DT, cmd)
        damage += max(0., hp - g.p.hp)
        phase2 |= enemy.phase == 2
        if enemy.hp <= 0 or g.mode == 'lose':
            break
    return dict(difficulty=difficulty, profile=profile, seed=seed, encounter=kind,
                elapsed_s=round((tick+1)*DT,3), won=enemy.hp<=0, deaths=int(g.mode=='lose'),
                damage_taken=round(damage, 2), form=form, remaining_enemy_hp=round(max(0,enemy.hp),2), phase2=phase2)


def stationary(game, g, difficulty, form):
    prepare(g, difficulty)
    g.mode, g.v41_screen, g.practice_mode, g.save_mgr.practice_mode = 'play', 'hud', True, True
    g.p.x, g.p.form = 300., form
    target = game.Enemy('boss', 500.)
    assert target.hp == 75
    g.enemies, g.reveal_until = [target], 90.
    cmd = state(g.inp.poll([]), 'GUN', aim_vec=(1.,0.))
    # Pin only the dummy's movement. Keep campaign damage scaling enabled.
    if (Path(game.__file__).parent / 'v41_pacing.py').exists():
        g.practice_mode = False
        g.p.form_t = 60.
        from copy import copy
        dummy = copy(g)
        dummy.practice_mode = True
        dummy.damage_enemy = g.damage_enemy
        update_target = target.update
        def fixed_move(dt, obj):
            update_target(dt, dummy)
        target.update = fixed_move
    for tick in range(60*25):
        g.t += DT
        g.handle_player(DT, cmd)
        g.update_world(DT, cmd)
        assert target.x == 500 and g.t < g.reveal_until
        if target.hp <= 0:
            break
    return dict(difficulty=difficulty, form=form, won=target.hp<=0, elapsed_s=round((tick+1)*DT,3))


def defense(game, g, difficulty, action):
    prepare(g, difficulty)
    g.mode, g.v41_screen = 'play', 'hud'
    g.enemies.clear()
    g.p.x = float(game.Repair.x)
    g.cam = g.p.x - game.W/2
    g.open_story_prompt('linh')
    g.commit_story_choice(0)
    repair, sides, idle = g.repair, set(), g.inp.poll([])
    fired = guarded = 0
    for ticks in range(12*60):
        closest = min((abs(e.x-game.Repair.x) for e in g.enemies if getattr(e, 'raider', False)), default=500)
        button = action
        if action == 'MIX':
            button = 'OPEN' if (repair.elapsed < 3.1 or closest < 85) else 'GUN'
        g.update(DT, state(idle, button))
        fired += int(button == 'GUN')
        guarded += int(bool(g.p.guard))
        sides.update('left' if e.x < game.Repair.x else 'right' for e in g.enemies if getattr(e, 'raider',False))
        if not g.repair or g.mode == 'lose':
            break
    return dict(difficulty=difficulty, action=action, success=g.repair is None and g.mode=='play',
                elapsed_s=round((ticks+1)*DT, 3), linh_hp_remaining=repair.hp, max_hp=repair.max_hp,
                directions=sorted(sides), waves=repair._next, fired_ticks=fired, guarded_ticks=guarded,
                player_hp_remaining=round(g.p.hp,2))


def worker(root, quick=False):
    os.environ.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', PYGAME_HIDE_SUPPORT_PROMPT='1')
    sys.path.insert(0,str(root))
    import pygame
    import ke_san_alien_contra as game
    assert Path(game.__file__).resolve().parent == root
    pygame.init()
    screen = pygame.display.set_mode((game.W,game.H))
    with tempfile.TemporaryDirectory(prefix='kesan_balance_') as td:
        counter = 0
        def fresh(seed):
            nonlocal counter
            counter += 1
            random.seed(seed)
            return game.Game(screen, game.MouseInput(), v41_mode=True, save_path=Path(td)/f'trial{counter}.json')
        seeds = SEEDS[:1] if quick else SEEDS
        journeys = [campaign(game,fresh(s),d,p,s) for d in DIFFICULTIES for p in PROFILES for s in seeds]
        drills = [encounter(game,fresh(s),d,p,s,k) for d in DIFFICULTIES for p in PROFILES for k in ENCOUNTERS for s in seeds]
        forms = [stationary(game,fresh(17),d,f) for d in DIFFICULTIES for f in game.FORMS]
        defenses = ([defense(game,fresh(17),d,a) for d in DIFFICULTIES for a in ('NONE','OPEN','GUN','MIX')]
                    if hasattr(game,'Repair') else [])
    pygame.quit()
    return dict(campaigns=journeys, encounters=drills, form_ttk=forms, linh_defense=defenses)

def run_worker(root, quick=False):
    proc = subprocess.run([sys.executable, str(HERE), '--worker-root', str(root)] + (['--quick'] if quick else []),
                          cwd=str(root), capture_output=True, text=True, encoding='utf-8',
                          env={**os.environ, 'PYTHONPATH': str(root), 'PYTHONIOENCODING':'utf-8'}, timeout=900)
    if proc.returncode:
        raise RuntimeError(f'Worker {root}: {proc.stdout} {proc.stderr}')
    return json.loads(proc.stdout.strip().splitlines()[-1])


def extract_baseline(archive_path, target):
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            rel = Path(info.filename.replace(chr(92),'/'))
            if (len(rel.parts) != 2 or rel.parts[0] != 'KeSanAlien' or rel.suffix not in ('.py','.json')
                    or rel.name.lower().startswith('save')):
                continue
            (target / rel.name).write_bytes(archive.read(info))
    shutil.copytree(GAME_DIR/'assets', target/'assets', ignore=shutil.ignore_patterns('audio_candidates','audio_new','voice'))
    return target


def make_report(before, after):
    levels = {'easy':'Dễ', 'normal':'Thường', 'hard':'Khó'}
    labels = {'rookie':'Mới', 'regular':'Quen', 'expert':'Thành thạo'}
    def series(data, key, difficulty, profile=None):
        return [r for r in data[key] if r['difficulty']==difficulty and (not profile or r['profile']==profile)]
    def mean(rows, key):
        return f'{statistics.mean(x[key] for x in rows):.2f}' if rows else '—'
    def pair(groups, calc):
        return ' → '.join(str(calc(group)) for group in groups)
    lines = ['# Cân bằng chiến dịch và bảo vệ Linh', '',
        'Đo ở 60 bước/giây với ba bộ số ngẫu nhiên 17, 43, 89 cho mỗi hồ sơ. Mỗi lượt đặt giới hạn 300 giây. Bot vào sảnh, chọn chiến dịch, đi bộ, nhảy, cứu ba người và xác nhận tín hiệu sau trận. Tối đa ba lần thử lại từ mốc bằng tệp lưu riêng. Không dịch chuyển hay bơm năng lượng trong chiến dịch.', '',
        'Bản nền lấy từ truoc_can_bang_20261215_005500.zip, chưa có độ khó và màn nối nguồn. Vì thế cột trước dùng lại cùng số liệu đối chứng cho ba mức. Các lượt được ghép theo hồ sơ và hạt giống. Bảng tính giây chơi, bỏ qua thời gian đọc lựa chọn. Sát thương là tổng giảm máu từng khung, có thể thấp hơn thực tế khi hồi máu ngay trong khung đó.', '',
        'Bot mới dùng Ben, sau khi thua Boss học bật gây nhiễu. Bot quen ưu tiên Swampfire rồi Feedback hoặc Humungousaur. Bot thành thạo ưu tiên Humungousaur rồi Way Big và đỡ theo tín hiệu. Bot đưa ra quyết định mới sau khoảng 383, 233 và 117 ms, dao động ±50 ms. Xác suất bỏ một lần ra đòn lần lượt 31%, 17%, 5%. Điều hướng dùng tọa độ, nên kết quả chỉ đo kịch bản tự động. Chờ người dùng thử bằng webcam.', '',
        '## Từ sảnh đến kết thúc', '',
        '| Mức | Hồ sơ | Thắng trước → sau | Qua ngay trước → sau | Mất HP TB | Lượt thua | Giây TB |',
        '|---|---|---|---|---|---|---|']
    for diff in levels:
        for profile in [None,*PROFILES]:
            groups = [series(data,'campaigns',diff,profile) for data in (before, after)]
            def wins(rows, key):
                n = sum(r[key] for r in rows)
                return f'{n}/{len(rows)} ({n/len(rows):.0%})'
            cells = [levels[diff],labels.get(profile,'Tất cả'), pair(groups,lambda rs:wins(rs,'won')),
                     pair(groups,lambda rs:wins(rs,'first_try')),pair(groups,lambda rs:mean(rs,'damage')),
                     pair(groups,lambda rs:sum(len(r['deaths']) for r in rs)),pair(groups,lambda rs:mean(rs,'elapsed_s'))]
            lines.append('| '+' | '.join(cells)+' |')
    lines += ['', '## Từng đoạn', '', 'Trung bình trên lượt đã tới đoạn, cộng cả thời gian và HP mất khi thử lại. Lượt thua là tổng số lần chết hoặc thất bại bảo vệ. Dấu gạch ngang chỉ đoạn chưa có.', '',
              '| Mức | Đoạn | Giây trước → sau | HP mất | Lượt thua |', '|---|---|---|---|---|']
    stages = dict(portal1='Cổng 1',portal2='Cổng 2',portal3='Cổng 3',memory1='Ký ức 1',memory2='Ký ức 2',memory3='Ký ức 3',relay1='Trạm 1',relay2='Trạm 2',ch1='Chương 1',linh='Nối nguồn',ch2='Chương 2',ch3='Chương 3',boss1='Boss 1',boss2='Boss 2',signal='Tín hiệu')
    for diff in levels:
        for stage,label in stages.items():
            groups = [[r['segments'][stage] for r in series(data,'campaigns',diff) if stage in r['segments']] for data in (before,after)]
            cells = [levels[diff],label,pair(groups,lambda rs:mean(rs,'seconds')),pair(groups,lambda rs:mean(rs,'damage')),
                     pair(groups,lambda rs:sum(r['deaths'] for r in rs) if rs else '—')]
            lines.append('| '+' | '.join(map(str,cells))+' |')
    lines += ['', '## Đối đầu riêng', '', 'Mỗi loại có 9 lượt. Thời gian hạ chỉ tính lượt thắng. Thua hoặc hết giờ được ghi riêng trong dữ liệu gốc. Boss xuất hiện bằng lựa chọn vào tổ, nhân vật đứng tại bảng gây nhiễu, không có đồng đội hỗ trợ. Giới hạn 55 giây cho Boss và 15 giây cho quái. Ben dùng radar khi địch ẩn, Feedback dùng máy quét của trạm.', '',
              '| Mức | Địch | Giây hạ trước → sau | Thắng / 9 | HP mất TB | Chết |', '|---|---|---|---|---|---|']
    for diff in levels:
        for kind in ENCOUNTERS:
            groups = [[r for r in series(data,'encounters',diff) if r['encounter']==kind] for data in (before,after)]
            cells = [levels[diff],kind,pair(groups,lambda rs:mean([r for r in rs if r['won']],'elapsed_s')),
                     pair(groups,lambda rs:sum(r['won'] for r in rs)),pair(groups,lambda rs:mean(rs,'damage_taken')),
                     pair(groups,lambda rs:sum(r['deaths'] for r in rs))]
            lines.append('| '+' | '.join(cells)+' |')
    lines += ['', '## Bắn liên tục vào bia hở giáp 75 HP', '', 'Bia đứng yên, cách tâm 20 m. Đo đòn chính với hệ số chiến dịch trên Boss lộ giáp, tính cả cháy và đóng băng. Cột đầu là số giây cũ ở bản nền. Giữ tầm và hồi chiêu gốc.', '',
              '| Dạng | Tầm (m) | Vai trò | Giây nền | Dễ | Thường | Khó |', '|---|---|---|---|---|---|---|']
    roles = [('Ben',34,'Radar, đỡ'), ('Swampfire',30,'Đốt, hồi phục'),('Humungousaur',26,'Phá giáp, chống chịu'),('Big Chill',32,'Đóng băng, bay'),('Feedback',29,'Điện lan, hấp thu'),('Way Big',38,'Xuyên nhiều địch, đi chậm'),('Alien X',36,'Phá giáp, thời hạn ngắn')]
    for i,(form,reach,role) in enumerate(roles):
        times = [series(before,'form_ttk','normal')[i]] + [series(after,'form_ttk',d)[i] for d in levels]
        lines.append(f"| {form} | {reach} | {role} | "+' | '.join(f"{r['elapsed_s']:.2f}" if r['won'] else '—' for r in times)+' |')
    lines += ['', '## Nối nguồn trong 9 giây', '', 'Bài riêng cho Ben đứng cạnh Linh, tự ngắm bật. Phối hợp giữ đỡ đầu trận rồi bắn và đỡ khi địch tới gần. Hai phía đều có cảnh báo bằng mũi tên và âm thanh lệch kênh.', '',
              '| Mức | Cách chơi | Kết quả | Giây | HP Linh | Đợt đã tới |', '|---|---|---|---|---|---|']
    for r in after['linh_defense']:
        tactic = dict(NONE='Bỏ mặc',OPEN='Giữ đỡ',GUN='Bắn',MIX='Phối hợp')[r['action']]
        lines.append(f"| {levels[r['difficulty']]} | {tactic} | {'Qua' if r['success'] else 'Thua'} | {r['elapsed_s']:.2f} | {r['linh_hp_remaining']}/{r['max_hp']} | {r['waves']} |")
    lines += ['', '## Điều chỉnh và giới hạn', '',
              '- Khó có bảy đợt. Ba địch cuối tới luân phiên trong 0,59 giây. Ở bản đầu, giữ bắn đưa Linh qua với trọn máu. Thử tăng ba địch cuối lên 7 HP làm 2/3 lượt người mới mắc kẹt dù thử lại ba lần. Giảm xuống 5 HP để có thể cứu bằng cách căn đỡ hoặc bắn. Đối chứng ở pre_tuning.json và hard_trial.json.',
              '- Bot mới chỉ dùng Ben. Mỗi lượt có tối đa ba lần thử lại chung cho toàn chiến dịch, kể cả khi thua trước khi vào tổ. Bản mới gợi ý cách mở giáp và cho hồi tối thiểu 65 HP khi trở lại mốc pha hai. Người chơi quen thao tác có thể qua ngay bằng dạng phù hợp. Bắn liên tục tại chỗ với tự ngắm đủ để cứu Linh trong bài riêng, nhưng bot mới vẫn có thể thua khi lỡ nhịp hoặc gặp địch từ hai hướng trong chiến dịch. Cần thử với người chơi thật trước khi tăng sát thương.',
              '- Dữ liệu từng lượt ở review_progress/lab/before.json và after.json. Chạy từ thư mục dự án bằng ./.v3/Scripts/python.exe KeSanAlien/tests/simulate_balance.py --write-report. Nếu thiếu ZIP nền, dùng --current để đo riêng bản hiện tại.', '']
    old = PROJECT_DIR/'review_progress/lab/pre_pacing.json'
    if old.exists():
        previous = json.loads(old.read_text(encoding='utf8'))
        lines += ['## Đối chiếu đợt giảm sát thương và mở rộng chiến dịch', '',
                  'Mỗi lượt thắng có 3 đoạn ký ức, mỗi đoạn 14 giây. Bảng tách thời gian chơi khỏi tổng thời lượng bao gồm ký ức. Chỉ tính lượt thắng ở từng bản, nên số lượt có thể khác nhau. Mốc trước đợt mở rộng chiến dịch nằm trong pre_pacing.json.', '',
                  '| Mức | Thắng trước → sau | Giây chơi trước → sau | Giây cả ký ức trước → sau | Giây Boss riêng trước → sau |', '|---|---|---|---|---|']
        for d in levels:
            group = [series(data,'campaigns',d) for data in (previous,after)]
            bosses = [[r for r in series(data,'encounters',d) if r['encounter']=='boss' and r['won']] for data in (previous,after)]
            lines.append('| '+' | '.join([levels[d],pair(group,lambda rs: str(sum(r['won'] for r in rs))+'/9'),
                       pair(group,lambda rs:mean([dict(r,play=r.get('gameplay_s',r['elapsed_s'])) for r in rs if r['won']],'play')),
                       pair(group,lambda rs:mean([r for r in rs if r['won']],'elapsed_s')),pair(bosses,lambda rs:mean(rs,'elapsed_s'))])+' |')
        lines += ['', 'Sát thương chiến dịch giữ 75/70/65% lên quái thường và 78/74/70% lên Hoàng hậu ở Dễ/Thường/Khó. Quái tấn công Linh giữ 90% để khiên vẫn chặn được trọn đòn trong 9 giây. Không đổi tầm đánh và hồi chiêu. Mục đích là kéo dài giao tranh, đồng thời giữ nguyên cách đỡ địch bảo vệ Linh. Hai tuyến trạm buộc người chơi di chuyển qua sáu vị trí và dọn lính canh, kể cả khi bỏ qua ký ức.', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker-root', type=Path)
    parser.add_argument('--baseline-zip', type=Path, default=DEFAULT_BASELINE)
    parser.add_argument('--write-report', action='store_true')
    parser.add_argument('--quick', action='store_true')
    parser.add_argument('--current', action='store_true')
    args = parser.parse_args()
    if args.worker_root:
        print(json.dumps(worker(args.worker_root.resolve(), args.quick)))
        return
    dest = PROJECT_DIR/'review_progress'/'lab'
    dest.mkdir(parents=True, exist_ok=True)
    for label in ['after'] if args.current else ['before','after']:
        with tempfile.TemporaryDirectory(prefix='kesan_balance_baseline_') as td:
            root = extract_baseline(args.baseline_zip, Path(td)) if label=='before' else GAME_DIR
            result = run_worker(root, args.quick)
        (dest/(label+('_quick' if args.quick else '')+'.json')).write_text(json.dumps(result, indent=2),encoding='utf8')
        for d in DIFFICULTIES:
            group = [a for a in result['campaigns'] if a['difficulty']==d]
            print(label, d, 'won',sum(a['won'] for a in group),'of',len(group),
                  [(a['profile'],a['seed'],a['end'],a['x'],len(a['deaths'])) for a in group],flush=True)
    if args.write_report and not args.quick:
        rows = [json.loads((dest/file).read_text(encoding='utf8')) for file in ['before.json','after.json']]
        (PROJECT_DIR/'CAN_BANG.md').write_text(make_report(*rows),encoding='utf8')


if __name__ == '__main__':
    main()




