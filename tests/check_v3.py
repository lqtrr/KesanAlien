"""Capture SDL evidence. Run from the project root with KeSanAlien/.venv/Scripts/python.exe."""
import os
import random
import sys
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch
from types import ModuleType

import numpy as np
from test_cam_v3 import game as k, pygame, camera, frame

out = Path(__file__).resolve().parents[2] / 'evidence'
out.mkdir(exist_ok=True)
pygame.init()
screen = pygame.display.set_mode((k.W,k.H))
random.seed(3)


def compare(mod):
    cam = camera()
    cam.__class__ = mod.CameraInput
    g=mod.Game(screen,cam)
    g.mode='play'
    p=g.p
    p.x=3200
    for _ in range(120):
        cam.state=frame(lg='GUN',fingers=1,move=1,rg='PINCH')
        g.handle_player(1/60,cam.poll([]))
    print('gate',g.level.gate_open,round(p.x))
    for pose,count in [('GUN',1),('V',2),('OPEN',5)]:
        g.reset()
        g.p.energy=100
        for tick in range(120):
            cam.state=frame(lg=pose,fingers=count,move=int(pose=='GUN'))
            g.handle_player(1/60,cam.poll([]))
            if g.trans: break
        print(pose,'transform',g.trans and tick+1)
    cam.state=frame(captured_at=1,move=1,rg='GUN',jump=True,fly=1)
    s=cam.poll([])
    print('stale',s['move'],s['rg'],s['jump'],s.get('warning'))
    cam.state=frame(wrist_y=.2)
    print('high wrist',cam.poll([])['fly'])
    g.reset()
    g.boss=mod.Enemy('boss',5000)
    g.ebullets=[{}]
    g.enemies=[g.boss]
    g.damage_enemy(g.boss,500,heavy=True)
    print('boss',len(g.ebullets),'bullets, can take damage',g.hurt_player(1))
    for form in ('humungousaur','feedback','human'):
        g.reset()
        p=g.p
        p.x,p.form,p.form_t=500,form,10
        e=mod.Enemy('brute',530)
        e.hp=100
        g.enemies=[e]
        if form=='human':
            g.do_melee()
            print('instant melee damage',100-e.hp)
        else:
            g.do_dash()
            for _ in range(16):
                cam.state=frame()
                g.handle_player(1/60,cam.poll([]))
            print(form,'dash',100-e.hp)


# Bản so sánh V2 nằm trong sao_luu/; không phụ thuộc gói ZIP đã dọn.
old=ModuleType('v2')
old.__file__=k.__file__
v2_source=out.parent/'sao_luu'/'pre_V41_20261214_2121.py'
if not v2_source.is_file():
    print('Không tìm thấy bản V2 để so sánh; bỏ qua bước so sánh V2.')
else:
    exec(compile(v2_source.read_text(encoding='utf-8'),str(v2_source),'exec'),old.__dict__)
    print('V2')
    compare(old)
    print('V3')
    compare(k)


def save(name):
    pygame.image.save(pygame.display.get_surface(),str(out/(name+'.png')))


for name in ('menu','select','gate','gas','signal','mouse','boss','ready'):
    cam=camera() if name!='mouse' else k.MouseInput()
    g=k.Game(screen,cam)
    g.mode='menu' if name=='menu' else 'play'
    s=cam.poll([])
    if name!='mouse':
        s.update(preview=np.full((158,210,3),[30,45,65],np.uint8),lg='OPEN',rg='PINCH')
    if name in ('select','mouse','ready'):
        g.p.energy=100
    if name=='select':
        cam.yolo=True
        s.update(objects={'book','cup','remote','cell phone','bottle'})
        g.select_t,g.sel_form,g.sel_hold=2.3,3,.41
    if name=='signal':
        s.update(warning='Mất tín hiệu webcam',yolo_warning='error',has_L=False,has_R=False)
    if name in ('gate','gas'):
        g.p.x=3283 if name=='gate' else 2400
        g.cam=g.p.x-384
        g.chapter=1
        g.gate_hold=g.gas_hold=.45
    if name=='boss':
        g.p.x,g.cam,g.chapter=4860,4540,2
        g.boss=k.Enemy('boss',5100)
        g.enemies=[g.boss]
        g.p.form,g.p.form_t='bigchill',12
    g.draw(s)
    save(name)

for fps in (30,60):
    g=k.Game(screen,k.MouseInput())
    g.mode='play'
    g.chapter=0
    g.p.x=480
    e=k.Enemy('brute',542)
    g.enemies=[e]
    s=dict(g.inp.poll([]),aim_mouse=None)
    g.do_melee()
    sheet=pygame.Surface((8*180,160))
    seen=set()
    for tick in range(int(.34*fps)+1):
        index=g.action_frame()
        if index not in seen:
            g.draw(s)
            x=180*index
            sheet.blit(screen,(x,0),(int(g.p.x-g.cam)-65,316,180,128))
            label=f'{index}   {1000*tick/fps:.0f} ms   HP {e.hp}'
            sheet.blit(g.f_s.render(label,True,(220,250,230)),(x+5,131))
            print(fps,label)
            seen.add(index)
        g.update(1/fps,s)
    assert len(seen)==8
    pygame.image.save(sheet,str(out/f'melee_{fps}.png'))

pygame.quit()
for args in (['--mouse'],['--cam','99']):
    ticks=[]
    def events():
        ticks.append(1)
        if len(ticks)==2: save('start_'+args[0][2:])
        return [pygame.event.Event(pygame.QUIT)] if len(ticks)>=15 else []
    def keys():
        return defaultdict(bool,{pygame.K_RETURN:len(ticks)==4,pygame.K_p:len(ticks) in (6,10)})
    with patch.object(sys,'argv',['game']+args), patch.object(pygame.event,'get',events), patch.object(pygame.key,'get_pressed',keys):
        k.main()
    assert len(ticks)==15 and not pygame.get_init()
    print('main OK',args)

import cv2
import mediapipe as mp
import time
print('OpenCV',cv2.__version__,'MediaPipe',mp.__version__)
with patch.object(cv2,'VideoCapture') as source:
    source.return_value.read.return_value=(True,np.zeros((480,640,3),np.uint8))
    cam=k.CameraInput()
    try:
        for _ in range(200):
            if cam.poll([])['preview'] is not None: break
            time.sleep(.02)
        s=cam.poll([])
        assert s['preview'] is not None and s['warning'] and not s['move'] and not cam.failed_reason
        print('MediaPipe synthetic frame',s['preview'].shape,s['warning'])
    finally:
        cam.close()
    assert not cam.thread.is_alive()
